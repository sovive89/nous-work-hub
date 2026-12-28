from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from workspace.main import app
from workspace.agent import memory_namespace, run_agent
import importlib.util
import pytest

ORG = "20000000-0000-4000-8000-000000000001"
PROJECT = "30000000-0000-4000-8000-000000000001"
USER = "10000000-0000-4000-8000-000000000001"
RUN = "40000000-0000-4000-8000-000000000001"
URL = f"/v1/organizations/{ORG}/projects/{PROJECT}/executions"
AUTH = {"Authorization": "Bearer test-token"}
client = TestClient(app)


def response(data, code=200):
    return httpx.Response(code, json=data)


def test_health_and_unauthenticated():
    assert client.get("/health").status_code == 200
    assert client.get("/v1/projects").status_code == 401
    assert client.post(URL, json={"prompt": "x"}).status_code == 401


@patch("workspace.main.request", return_value=response({}, 401))
def test_invalid_token(request):
    assert client.get("/v1/projects", headers=AUTH).status_code == 401


@patch("workspace.main.run_agent")
@patch("workspace.main.request")
def test_project_denial(request, agent):
    request.side_effect = [response({"id": USER}), response([])]
    assert client.post(URL, headers=AUTH, json={"prompt": "x"}).status_code == 404
    agent.assert_not_called()
    assert request.call_count == 2


@patch("workspace.main.run_agent")
@patch("workspace.main.request")
def test_rpc_revoked_membership(request, agent):
    request.side_effect = [response({"id": USER}), response([{"id": PROJECT}]), response([])]
    assert client.post(URL, headers=AUTH, json={"prompt": "x"}).status_code == 404
    agent.assert_not_called()


@pytest.mark.parametrize("failure", [False, True])
@patch("workspace.main.run_agent")
@patch("workspace.main.request")
def test_execution_persists_state(request, agent, failure):
    status = "failed" if failure else "completed"
    agent.side_effect = RuntimeError("secret") if failure else None
    agent.return_value = "answer"
    request.side_effect = [response({"id": USER}), response([{"id": PROJECT}]), response([{"id": RUN}]),
                           response([{"id": RUN, "status": status}]), response([{"id": PROJECT}])]
    result = client.post(URL, headers=AUTH, json={"prompt": "test"})
    assert result.status_code == 201 and result.json()["status"] == status
    agent.assert_called_once_with("test", memory_namespace(ORG, PROJECT, USER))
    assert request.call_args_list[2].kwargs["json"]["p_user_id"] == USER
    update = request.call_args_list[3].kwargs["json"]
    assert update["status"] == status and "secret" not in str(update)


@patch("workspace.main.request")
def test_history_uses_user_token_and_scope(request):
    request.side_effect = [response({"id": USER}), response([{"id": PROJECT}]), response([])]
    assert client.get(URL, headers=AUTH).status_code == 200
    args = request.call_args.kwargs
    assert args["token"] == "test-token" and args["params"]["project_id"] == f"eq.{PROJECT}"
    assert not args.get("admin")


def test_memory_scope():
    assert memory_namespace(ORG, PROJECT, USER) != memory_namespace(ORG, PROJECT, RUN)
    assert memory_namespace(ORG, PROJECT, USER) != memory_namespace(ORG, RUN, USER)


@pytest.mark.skipif(importlib.util.find_spec("langgraph") is None, reason="LangGraph unavailable")
def test_demo_graph(monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "demo")
    monkeypatch.setenv("MEMORY_ENABLED", "false")
    assert run_agent("hello", "scope") == "[DEMO — sem IA] Solicitação recebida: hello"
