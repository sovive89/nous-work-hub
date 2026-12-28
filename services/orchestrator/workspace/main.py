import os
from uuid import UUID
from datetime import datetime, timezone
import httpx
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from .agent import run_agent, memory_namespace
from .memory import MemoryInput, recall_project

app = FastAPI(title="NøüS Workspace", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=[os.getenv("WEB_ORIGIN", "http://localhost:3000")],
                   allow_methods=["GET", "POST", "DELETE"], allow_headers=["Authorization", "Content-Type"])
bearer = HTTPBearer(auto_error=False)


def request(method, path, *, token=None, admin=False, **kwargs):
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY" if admin else "SUPABASE_ANON_KEY"]
    headers = {"apikey": key, "Authorization": f"Bearer {key if admin else token}"}
    headers.update(kwargs.pop("headers", {}))
    try:
        with httpx.Client(timeout=15) as client:
            return client.request(method, os.environ["SUPABASE_URL"].rstrip("/") + path,
                                  headers=headers, **kwargs)
    except httpx.RequestError:
        raise HTTPException(503, "Database/auth unavailable") from None


def identity(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None:
        raise HTTPException(401, "Authentication required")
    token = credentials.credentials
    response = request("GET", "/auth/v1/user", token=token)
    if response.status_code in (400, 401, 403):
        raise HTTPException(401, "Invalid session")
    if not response.is_success:
        raise HTTPException(503, "Authentication unavailable")
    try:
        return str(UUID(response.json()["id"])), token
    except (ValueError, KeyError, TypeError):
        raise HTTPException(401, "Invalid identity") from None


def rows(response):
    if not response.is_success:
        raise HTTPException(502, "Database operation failed")
    return response.json()


def project_access(org: UUID, project: UUID, principal):
    _, token = principal
    filters = {"organization_id": f"eq.{org}", "id": f"eq.{project}", "select": "id"}
    if not rows(request("GET", "/rest/v1/projects", token=token, params=filters)):
        raise HTTPException(404, "Project not found")


class Submission(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    use_memory: bool = False


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/v1/projects")
def projects(principal=Depends(identity)):
    return rows(request("GET", "/rest/v1/projects", token=principal[1],
                        params={"select": "id,organization_id,name", "order": "name.asc", "limit": 200}))


@app.get("/v1/organizations/{org}/projects/{project}/executions")
def history(org: UUID, project: UUID, principal=Depends(identity)):
    project_access(org, project, principal)
    return rows(request("GET", "/rest/v1/executions", token=principal[1], params={
        "organization_id": f"eq.{org}", "project_id": f"eq.{project}",
        "select": "id,prompt,status,result,error,created_at,finished_at", "order": "created_at.desc", "limit": 50}))


MEMORY_FIELDS = "id,organization_id,project_id,created_by,scope,kind,content,source,created_at"
MEMORY_PATH = "/v1/organizations/{org}/projects/{project}/memories"


def memory_rows(org, project, token, shared_only=False):
    params = {"organization_id": f"eq.{org}", "project_id": f"eq.{project}",
              "select": MEMORY_FIELDS, "order": "created_at.desc,id.asc", "limit": 100}
    if shared_only:
        params["scope"] = "eq.project"
    return rows(request("GET", "/rest/v1/memory_items", token=token, params=params))


@app.get(MEMORY_PATH)
def list_memories(org: UUID, project: UUID, principal=Depends(identity)):
    project_access(org, project, principal)
    return memory_rows(org, project, principal[1])


@app.post(MEMORY_PATH, status_code=201)
def create_memory(org: UUID, project: UUID, memory: MemoryInput, principal=Depends(identity)):
    project_access(org, project, principal)
    if not memory.content.strip():
        raise HTTPException(422, "Memory must not be blank")
    data = {"organization_id": str(org), "project_id": str(project),
            "content": memory.content.strip(), "kind": memory.kind, "scope": memory.scope}
    response = request("POST", "/rest/v1/memory_items", token=principal[1],
                       headers={"Prefer": "return=representation"}, json=data)
    if response.status_code in (401, 403):
        raise HTTPException(404, "Project not found")
    created = rows(response)
    if len(created) != 1:
        raise HTTPException(502, "Memory persistence failed")
    return created[0]


@app.delete(MEMORY_PATH + "/{memory_id}")
def delete_memory(org: UUID, project: UUID, memory_id: UUID, principal=Depends(identity)):
    project_access(org, project, principal)
    response = request("DELETE", "/rest/v1/memory_items", token=principal[1],
                       params={"id": f"eq.{memory_id}", "organization_id": f"eq.{org}",
                               "project_id": f"eq.{project}", "created_by": f"eq.{principal[0]}"},
                       headers={"Prefer": "return=representation"})
    if len(rows(response)) != 1:
        raise HTTPException(404, "Memory not found")
    return {"deleted": True}


@app.post("/v1/organizations/{org}/projects/{project}/executions", status_code=201)
def execute(org: UUID, project: UUID, submission: Submission, principal=Depends(identity)):
    user, _ = principal
    project_access(org, project, principal)
    prompt = submission.prompt.strip()
    if not prompt:
        raise HTTPException(422, "Prompt must not be blank")
    created = rows(request("POST", "/rest/v1/rpc/workspace_start_execution", admin=True, json={
        "p_organization_id": str(org), "p_project_id": str(project), "p_user_id": user, "p_prompt": prompt}))
    if not created:
        raise HTTPException(404, "Project not found")
    execution_id = str(UUID(created[0]["id"]))
    try:
        namespace = memory_namespace(str(org), str(project), user)
        if submission.use_memory:
            project_access(org, project, principal)
            candidates = memory_rows(org, project, principal[1], shared_only=True)
            context = recall_project(candidates, prompt, str(org), str(project))
            output = run_agent(prompt, namespace, context)
        else:
            output = run_agent(prompt, namespace)
        update = {"status": "completed", "result": output}
    except Exception:
        update = {"status": "failed", "error": "Agent execution failed"}
    update["finished_at"] = datetime.now(timezone.utc).isoformat()
    finished = rows(request("PATCH", "/rest/v1/executions", admin=True,
        params={"id": f"eq.{execution_id}", "organization_id": f"eq.{org}", "project_id": f"eq.{project}",
                "requested_by": f"eq.{user}", "status": "eq.running"},
        headers={"Prefer": "return=representation"}, json=update))
    if len(finished) != 1:
        raise HTTPException(502, "Execution persistence failed")
    # Recheck membership before disclosing results if access changed mid-run.
    project_access(org, project, principal)
    return finished[0]
