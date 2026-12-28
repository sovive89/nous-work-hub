import os
from uuid import UUID
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from .auth import verify
from .db import query
from .agent import run_agent, memory_namespace
from .memory import MemoryInput, recall_project

app = FastAPI(title="NøüS Workspace", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=[os.getenv("WEB_ORIGIN", "http://localhost:3000")],
                   allow_methods=["GET", "POST", "DELETE"], allow_headers=["Authorization", "Content-Type"])
bearer = HTTPBearer(auto_error=False)

def identity(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None:
        raise HTTPException(401, "Authentication required")
    return verify(credentials.credentials)

def project_access(org, project, user):
    if not query(user, "SELECT id FROM public.projects WHERE organization_id=%s AND id=%s", (org, project)):
        raise HTTPException(404, "Project not found")

class Submission(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    use_memory: bool = False

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/v1/projects")
def projects(user=Depends(identity)):
    return query(user, "SELECT id,organization_id,name FROM public.projects ORDER BY name LIMIT 200")

ROOT = "/v1/organizations/{org}/projects/{project}"
MEMORY_FIELDS = "id,organization_id,project_id,created_by,scope,kind,content,source,created_at"

@app.get(ROOT + "/executions")
def history(org: UUID, project: UUID, user=Depends(identity)):
    project_access(org, project, user)
    return query(user, "SELECT id,prompt,status,result,error,created_at,finished_at FROM public.executions WHERE organization_id=%s AND project_id=%s ORDER BY created_at DESC LIMIT 50", (org, project))

def memory_rows(org, project, user, shared_only=False):
    sql = f"SELECT {MEMORY_FIELDS} FROM public.memory_items WHERE organization_id=%s AND project_id=%s"
    if shared_only:
        sql += " AND scope='project'"
    return query(user, sql + " ORDER BY created_at DESC,id ASC LIMIT 100", (org, project))

@app.get(ROOT + "/memories")
def list_memories(org: UUID, project: UUID, user=Depends(identity)):
    project_access(org, project, user)
    return memory_rows(org, project, user)

@app.post(ROOT + "/memories", status_code=201)
def create_memory(org: UUID, project: UUID, memory: MemoryInput, user=Depends(identity)):
    project_access(org, project, user)
    if not memory.content.strip():
        raise HTTPException(422, "Memory must not be blank")
    created = query(user, f"INSERT INTO public.memory_items(organization_id,project_id,scope,kind,content) VALUES (%s,%s,%s,%s,%s) RETURNING {MEMORY_FIELDS}",
                    (org, project, memory.scope, memory.kind, memory.content.strip()))
    if not created:
        raise HTTPException(404, "Project not found")
    return created[0]

@app.delete(ROOT + "/memories/{memory_id}")
def delete_memory(org: UUID, project: UUID, memory_id: UUID, user=Depends(identity)):
    project_access(org, project, user)
    if not query(user, "DELETE FROM public.memory_items WHERE id=%s AND organization_id=%s AND project_id=%s AND created_by=%s RETURNING id", (memory_id, org, project, user)):
        raise HTTPException(404, "Memory not found")
    return {"deleted": True}

@app.post(ROOT + "/executions", status_code=201)
def execute(org: UUID, project: UUID, submission: Submission, user=Depends(identity)):
    project_access(org, project, user)
    prompt = submission.prompt.strip()
    if not prompt:
        raise HTTPException(422, "Prompt must not be blank")
    created = query(user, """INSERT INTO public.executions(organization_id,project_id,requested_by,prompt)
      SELECT %s,%s,%s,%s WHERE EXISTS (SELECT 1 FROM public.projects WHERE organization_id=%s AND id=%s)
      RETURNING id""", (org, project, user, prompt, org, project))
    if not created:
        raise HTTPException(404, "Project not found")
    execution_id = created[0]["id"]
    try:
        namespace = memory_namespace(str(org), str(project), user)
        if submission.use_memory:
            project_access(org, project, user)
            candidates = [{**r, 'organization_id': str(r['organization_id']), 'project_id': str(r['project_id'])} for r in memory_rows(org, project, user, shared_only=True)]
            context = recall_project(candidates, prompt, str(org), str(project))
            output = run_agent(prompt, namespace, context)
        else:
            output = run_agent(prompt, namespace)
        status, result, error = "completed", output, None
    except Exception:
        status, result, error = "failed", None, "Agent execution failed"
    finished = query(user, """UPDATE public.executions SET status=%s,result=%s,error=%s,finished_at=now()
      WHERE id=%s AND organization_id=%s AND project_id=%s AND requested_by=%s AND status='running' RETURNING *""",
      (status,result,error,execution_id,org,project,user))
    if not finished:
        raise HTTPException(404, "Execution not found or access revoked")
    project_access(org, project, user)
    return finished[0]
