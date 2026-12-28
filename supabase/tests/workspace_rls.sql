-- Run as postgres on a disposable Supabase DB after applying the migration.
-- All fixture changes are rolled back. No pgTAP dependency.
begin;
insert into auth.users(id,email) values ('10000000-0000-4000-8000-000000000001','fixture-a@example.invalid'),('10000000-0000-4000-8000-000000000002','fixture-b@example.invalid');
insert into public.organizations(id,name) values ('20000000-0000-4000-8000-000000000001','Org A'),('20000000-0000-4000-8000-000000000002','Org B');
insert into public.organization_members(organization_id,user_id) values ('20000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001'),('20000000-0000-4000-8000-000000000002','10000000-0000-4000-8000-000000000002');
insert into public.projects(id,organization_id,name) values
('30000000-0000-4000-8000-000000000001','20000000-0000-4000-8000-000000000001','Allowed'),
('30000000-0000-4000-8000-000000000002','20000000-0000-4000-8000-000000000001','Same org private'),
('30000000-0000-4000-8000-000000000003','20000000-0000-4000-8000-000000000002','Other org');
insert into public.project_members(organization_id,project_id,user_id) values ('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001'),('20000000-0000-4000-8000-000000000002','30000000-0000-4000-8000-000000000003','10000000-0000-4000-8000-000000000002');
insert into public.executions(organization_id,project_id,prompt) select organization_id,id,'fixture' from public.projects;
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
select set_config('request.jwt.claims','{"sub":"10000000-0000-4000-8000-000000000001","role":"authenticated"}',true);
do $$ begin
  assert (select count(*) from public.organizations)=1, 'organization leak';
  assert (select count(*) from public.projects)=1, 'project leak';
  assert (select count(*) from public.executions)=1, 'execution leak';
  assert not has_table_privilege(current_user,'public.executions','INSERT'), 'forged execution allowed';
  assert not has_function_privilege(current_user,'public.workspace_start_execution(uuid,uuid,uuid,text)','EXECUTE'), 'RPC exposed';
end $$;
reset role;
set local role service_role;
do $$ begin
  assert (select count(*) from public.workspace_start_execution('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000002','10000000-0000-4000-8000-000000000001','blocked'))=0, 'RPC project bypass';
  assert (select count(*) from public.workspace_start_execution('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001','allowed'))=1, 'RPC rejected legitimate member';
end $$;
rollback;
