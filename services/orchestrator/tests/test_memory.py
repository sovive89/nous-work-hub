from unittest.mock import patch
from uuid import UUID
import pytest
from test_api import client, db, ORG, PROJECT, USER, RUN, AUTH, URL, SCOPE
from workspace.memory import recall_project

MEM = URL.replace('/executions', '/memories')

def item(content, scope='project', org=ORG, project=PROJECT):
    return dict(content=content, scope=scope, organization_id=org, project_id=project)

def test_recall_scope_ranking_and_budget():
    candidates = [item('other org', org=RUN), item('private segredo', scope='private'),
                  item('other project', project=RUN), item('recent'), item('Decisão técnica'),
                  item('decisão antiga')]
    assert recall_project(candidates, 'decisao', ORG, PROJECT, limit=2) == ['Decisão técnica', 'decisão antiga']
    assert recall_project([item('abcdef'), item('abcdef')], 'abc', ORG, PROJECT, budget=4) == ['abcd']

@pytest.mark.parametrize('method,path,kwargs', [('get', MEM, {}), ('post', MEM, {'json': {'content':'x'}}), ('delete', MEM+'/'+RUN, {})])
def test_auth_required(method, path, kwargs):
    assert getattr(client, method)(path, **kwargs).status_code == 401

def test_memory_list_cross_project_denied(db):
    db.return_value = []
    assert client.get(MEM, headers=AUTH).status_code == 404
    assert db.call_count == 1

def test_memory_create_default_private_and_no_forgery(db):
    db.side_effect = [[{'id':PROJECT}], [{'id':RUN}]]
    assert client.post(MEM, headers=AUTH, json={'content':' fact ', 'created_by':RUN,'source':'fake'}).status_code == 201
    assert db.call_args.args[2] == (*SCOPE, 'private', 'fact', 'fact')
    assert '(organization_id,project_id,scope,kind,content)' in db.call_args.args[1]

def test_memory_list_scoped_query(db):
    db.side_effect = [[{'id':PROJECT}], []]
    assert client.get(MEM, headers=AUTH).status_code == 200
    assert db.call_args.args[2] == SCOPE
    assert 'organization_id=%s AND project_id=%s' in db.call_args.args[1]

def test_memory_delete_owner_and_scope(db):
    db.side_effect = [[{'id':PROJECT}], []]
    assert client.delete(MEM+'/'+RUN, headers=AUTH).status_code == 404
    assert db.call_args.args[2] == (UUID(RUN), *SCOPE, USER)
    assert 'created_by=%s' in db.call_args.args[1]

def test_opt_in_recall_only_shared(db):
    db.side_effect = [[{'id':PROJECT}], [{'id':RUN}], [{'id':PROJECT}],
                      [item('allowed', org=UUID(ORG), project=UUID(PROJECT)), item('private', 'private'), item('other', org=RUN)],
                      [{'id':RUN,'status':'completed'}], [{'id':PROJECT}]]
    with patch('workspace.main.run_agent', return_value='answer') as agent:
        assert client.post(URL, headers=AUTH, json={'prompt':'test','use_memory':True}).status_code == 201
        assert agent.call_args.args[2] == ['allowed']
    assert "scope='project'" in db.call_args_list[3].args[1]
    assert db.call_args_list[3].args[2] == SCOPE
