-- Run with psql -v ON_ERROR_STOP=1 on disposable local Supabase. Rolls back.
begin;
insert into auth.users(id,email) values
('10000000-0000-4000-8000-000000000001','mesh-a@example.invalid'),
('10000000-0000-4000-8000-000000000002','mesh-b@example.invalid');
insert into public.organizations(id,name) values ('20000000-0000-4000-8000-000000000001','A'),('20000000-0000-4000-8000-000000000002','B');
insert into public.organization_members(organization_id,user_id) values
('20000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001'),
('20000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000002'),
('20000000-0000-4000-8000-000000000002','10000000-0000-4000-8000-000000000002');
insert into public.projects(id,organization_id,name) values
('30000000-0000-4000-8000-000000000001','20000000-0000-4000-8000-000000000001','Shared'),
('30000000-0000-4000-8000-000000000002','20000000-0000-4000-8000-000000000001','Restricted'),
('30000000-0000-4000-8000-000000000003','20000000-0000-4000-8000-000000000002','Other org');
insert into public.project_members(organization_id,project_id,user_id) values
('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000001'),
('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000002'),
('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000002','10000000-0000-4000-8000-000000000002'),
('20000000-0000-4000-8000-000000000002','30000000-0000-4000-8000-000000000003','10000000-0000-4000-8000-000000000002');
insert into public.memory_items(organization_id,project_id,created_by,scope,content) values
('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000002','private','private B'),
('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','10000000-0000-4000-8000-000000000002','project','shared B'),
('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000002','10000000-0000-4000-8000-000000000002','project','restricted'),
('20000000-0000-4000-8000-000000000002','30000000-0000-4000-8000-000000000003','10000000-0000-4000-8000-000000000002','project','other org');
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
select set_config('request.jwt.claims','{"sub":"10000000-0000-4000-8000-000000000001","role":"authenticated"}',true);
do $$ begin
  assert (select count(*) from public.memory_items)=1, 'leaked memory';
  assert (select content from public.memory_items)='shared B', 'wrong visible memory';
  assert not has_column_privilege(current_user,'public.memory_items','created_by','INSERT'), 'forgeable creator';
  assert not has_column_privilege(current_user,'public.memory_items','source','INSERT'), 'forgeable provenance';
  assert not has_table_privilege(current_user,'public.memory_items','UPDATE'), 'unexpected update permission';
  begin
    insert into public.memory_items(organization_id,project_id,scope,content) values ('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000002','project','forbidden');
    raise exception 'unauthorized insert accepted';
  exception when insufficient_privilege then null; end;
  insert into public.memory_items(organization_id,project_id,content) values ('20000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','private A');
  assert (select count(*) from public.memory_items)=2, 'owner cannot read private memory';
  delete from public.memory_items where content='shared B';
  assert (select count(*) from public.memory_items where content='shared B')=1, 'deleted another author memory';
  delete from public.memory_items where content='private A';
  assert (select count(*) from public.memory_items)=1, 'owner cannot delete memory';
end $$;
reset role;
set local role anon;
do $$ begin
  assert not has_table_privilege(current_user,'public.memory_items','SELECT'), 'anonymous select granted';
end $$;
rollback;
