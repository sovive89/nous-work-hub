from unittest.mock import patch
from uuid import UUID
import importlib.util
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from workspace.main import app
from workspace.agent import memory_namespace, run_agent

ORG = "20000000-0000-4000-8000-000000000001"
PROJECT = "30000000-0000-4000-8000-000000000001"
USER = "10000000-0000-4000-8000-000000000001"
RUN = "40000000-0000-4000-8000-000000000001"
SCOPE = (UUID(ORG), UUID(PROJECT))
URL = f"/v1/organizations/{ORG}/projects/{PROJECT}/executions"
AUTH = {"Authorization": "Bearer test-token"}
client = TestClient(app)

@pytest.fixture
def db():
    with patch("workspace.main.verify", return_value=USER) as verify, patch("workspace.main.query") as query:
        yield query
        verify.assert_called_once_with("test-token")
        assert all(call.args[0] == USER for call in query.call_args_list)

def test_health_and_unauthenticated():
    assert client.get("/health").status_code == 200
    assert client.get("/v1/projects").status_code == 401
    assert client.post(URL, json={"prompt": "x"}).status_code == 401

def test_invalid_token():
    with patch("workspace.main.verify", side_effect=HTTPException(401, "Invalid session")), patch("workspace.main.query") as query:
        assert client.get("/v1/projects", headers=AUTH).status_code == 401
        query.assert_not_called()

def test_project_denial(db):
    db.return_value = []
    with patch("workspace.main.run_agent") as agent:
        assert client.post(URL, headers=AUTH, json={"prompt": "x"}).status_code == 404
        agent.assert_not_called()
    assert db.call_count == 1
    assert db.call_args.args[2] == SCOPE

def test_revoked_membership_before_insert(db):
    db.side_effect = [[{"id": PROJECT}], []]
    with patch("workspace.main.run_agent") as agent:
        assert client.post(URL, headers=AUTH, json={"prompt": "x"}).status_code == 404
        agent.assert_not_called()
    assert "WHERE EXISTS" in db.call_args.args[1]

@pytest.mark.parametrize("failure", [False, True])
def test_execution_persists_state(db, failure):
    status = "failed" if failure else "completed"
    db.side_effect = [[{"id": PROJECT}], [{"id": RUN}], [{"id": RUN, "status": status}], [{"id": PROJECT}]]
    with patch("workspace.main.run_agent") as agent:
        agent.side_effect = RuntimeError("secret") if failure else None
        agent.return_value = "answer"
        result = client.post(URL, headers=AUTH, json={"prompt": "test"})
        assert result.status_code == 201 and result.json()["status"] == status
        agent.assert_called_once_with("test", memory_namespace(ORG, PROJECT, USER))
    assert db.call_args_list[1].args[2] == (*SCOPE, USER, "test", *SCOPE)
    update = db.call_args_list[2].args[2]
    assert update == (status, None if failure else "answer", "Agent execution failed" if failure else None, RUN, *SCOPE, USER)
    assert "secret" not in str(update)

def test_history_uses_authenticated_identity_and_scope(db):
    db.side_effect = [[{"id": PROJECT}], []]
    assert client.get(URL, headers=AUTH).status_code == 200
    assert db.call_args.args[2] == SCOPE
    assert "organization_id=%s AND project_id=%s" in db.call_args.args[1]

def test_revoked_membership_after_run(db):
    db.side_effect = [[{"id": PROJECT}], [{"id": RUN}], [{"id": RUN, "status": "completed"}], []]
    with patch("workspace.main.run_agent", return_value="answer"):
        assert client.post(URL, headers=AUTH, json={"prompt": "test"}).status_code == 404

def test_memory_scope():
    assert memory_namespace(ORG, PROJECT, USER) != memory_namespace(ORG, PROJECT, RUN)
    assert memory_namespace(ORG, PROJECT, USER) != memory_namespace(ORG, RUN, USER)

@pytest.mark.skipif(importlib.util.find_spec("langgraph") is None, reason="LangGraph unavailable")
def test_demo_graph(monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "demo")
    monkeypatch.setenv("MEMORY_ENABLED", "false")
    assert run_agent("hello", "scope") == "[DEMO — sem IA] Solicitação recebida: hello"
