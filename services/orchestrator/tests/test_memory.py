from unittest.mock import patch
import pytest
from test_api import client, response, ORG, PROJECT, USER, RUN, AUTH, URL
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


@patch('workspace.main.request')
def test_memory_list_cross_project_denied(request):
    request.side_effect = [response({'id':USER}), response([])]
    assert client.get(MEM, headers=AUTH).status_code == 404
    assert request.call_count == 2


@patch('workspace.main.request')
def test_memory_create_default_private_and_no_forgery(request):
    request.side_effect = [response({'id':USER}), response([{'id':PROJECT}]), response([{'id':RUN}], 201)]
    assert client.post(MEM, headers=AUTH, json={'content':' fact ', 'created_by':RUN,'source':'fake'}).status_code == 201
    args = request.call_args.kwargs
    assert args['token'] == 'test-token' and not args.get('admin')
    assert args['json'] == {'organization_id':ORG, 'project_id':PROJECT,'content':'fact','kind':'fact','scope':'private'}


@patch('workspace.main.request')
def test_memory_list_with_rls(request):
    request.side_effect = [response({'id':USER}), response([{'id':PROJECT}]), response([])]
    assert client.get(MEM, headers=AUTH).status_code == 200
    args = request.call_args.kwargs
    assert args['token'] == 'test-token' and not args.get('admin')
    assert args['params']['organization_id'] == 'eq.'+ORG and args['params']['project_id'] == 'eq.'+PROJECT


@patch('workspace.main.request')
def test_memory_delete_owner_and_scope(request):
    request.side_effect = [response({'id':USER}), response([{'id':PROJECT}]), response([])]
    assert client.delete(MEM+'/'+RUN, headers=AUTH).status_code == 404
    args = request.call_args.kwargs
    assert args['token'] == 'test-token' and not args.get('admin')
    assert args['params']['created_by'] == 'eq.'+USER


@patch('workspace.main.run_agent')
@patch('workspace.main.request')
def test_opt_in_recall_only_shared(request, agent):
    agent.return_value = 'answer'
    request.side_effect = [response({'id':USER}), response([{'id':PROJECT}]), response([{'id':RUN}]),
                           response([{'id':PROJECT}]), response([item('allowed'), item('private', 'private'), item('other', org=RUN)]),
                           response([{'id':RUN,'status':'completed'}]), response([{'id':PROJECT}])]
    assert client.post(URL, headers=AUTH, json={'prompt':'test','use_memory':True}).status_code == 201
    assert agent.call_args.args[2] == ['allowed']
    args = request.call_args_list[4].kwargs
    assert args['token'] == 'test-token' and args['params']['scope'] == 'eq.project' and not args.get('admin')
