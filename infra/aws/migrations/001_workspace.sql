-- Apply as a separate migration owner, never the API login.
begin;
create role nous_app nologin nobypassrls;
grant usage on schema public to nous_app;
create function public.workspace_user() returns uuid language sql stable
  set search_path = pg_catalog as $$ select nullif(current_setting('nous.user_id', true),'')::uuid $$;
revoke all on function public.workspace_user() from public;
grant execute on function public.workspace_user() to nous_app;
create table public.organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(name) between 1 and 150),
  created_at timestamptz not null default now()
);
create table public.organization_members (
  organization_id uuid not null references public.organizations on delete cascade,
  user_id uuid not null,
  role text not null default 'member' check (role in ('owner','member')),
  primary key (organization_id,user_id)
);
create table public.projects (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations on delete cascade,
  name text not null check (char_length(name) between 1 and 150),
  created_at timestamptz not null default now(),
  unique (organization_id,id)
);
create table public.project_members (
  organization_id uuid not null,
  project_id uuid not null,
  user_id uuid not null,
  primary key (project_id,user_id),
  foreign key (organization_id,project_id) references public.projects(organization_id,id) on delete cascade,
  foreign key (organization_id,user_id) references public.organization_members on delete cascade
);
create table public.executions (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null,
  project_id uuid not null,
  requested_by uuid,
  prompt text not null check (char_length(prompt) between 1 and 12000),
  status text not null default 'running' check (status in ('running','completed','failed')),
  result text,
  error text,
  created_at timestamptz not null default now(),
  finished_at timestamptz,
  foreign key (organization_id,project_id) references public.projects(organization_id,id) on delete cascade,
  check ((status = 'running' and finished_at is null and result is null and error is null) or
         (status = 'completed' and finished_at is not null and result is not null and error is null) or
         (status = 'failed' and finished_at is not null and result is null and error is not null))
);
create index org_members_user_idx on public.organization_members(user_id);
create index project_members_user_idx on public.project_members(user_id);
create index executions_project_created_idx on public.executions(project_id,created_at desc);

alter table public.organizations enable row level security;
alter table public.organization_members enable row level security;
alter table public.projects enable row level security;
alter table public.project_members enable row level security;
alter table public.executions enable row level security;
revoke all on public.organizations, public.organization_members, public.projects, public.project_members, public.executions from public, nous_app;
grant select on public.organizations, public.organization_members, public.projects, public.project_members, public.executions to nous_app;
grant insert(organization_id,project_id,requested_by,prompt), update(status,result,error,finished_at) on public.executions to nous_app;
create policy own_org_membership on public.organization_members for select to nous_app using (user_id = (select public.workspace_user()));
create policy own_project_membership on public.project_members for select to nous_app using (user_id = (select public.workspace_user()));
create policy org_read on public.organizations for select to nous_app using (
  exists (select 1 from public.organization_members m where m.organization_id = organizations.id and m.user_id = (select public.workspace_user()))
);
create policy project_read on public.projects for select to nous_app using (
  exists (select 1 from public.project_members m where m.organization_id = projects.organization_id and m.project_id = projects.id and m.user_id = (select public.workspace_user()))
);
create policy execution_read on public.executions for select to nous_app using (
  exists (select 1 from public.project_members m where m.organization_id = executions.organization_id and m.project_id = executions.project_id and m.user_id = (select public.workspace_user()))
);

create policy execution_create on public.executions for insert to nous_app with check (
  requested_by=public.workspace_user() and exists(select 1 from public.project_members m where m.organization_id=executions.organization_id and m.project_id=executions.project_id and m.user_id=public.workspace_user())
);
create policy execution_finish on public.executions for update to nous_app using (
  requested_by=public.workspace_user() and status='running' and exists(select 1 from public.project_members m where m.organization_id=executions.organization_id and m.project_id=executions.project_id and m.user_id=public.workspace_user())
) with check (requested_by=public.workspace_user() and status in ('completed','failed') and exists(select 1 from public.project_members m where m.organization_id=executions.organization_id and m.project_id=executions.project_id and m.user_id=public.workspace_user()));
create table public.memory_items (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null,
  project_id uuid not null,
  created_by uuid not null default public.workspace_user(),
  scope text not null default 'private' check (scope in ('private','project')),
  kind text not null default 'fact' check (kind in ('fact','decision','preference','procedure')),
  content text not null check (char_length(btrim(content)) between 1 and 4000),
  source text not null default 'manual' check (source = 'manual'),
  created_at timestamptz not null default now(),
  foreign key (organization_id,project_id) references public.projects(organization_id,id) on delete cascade
);
create index memory_items_project_recent_idx on public.memory_items(organization_id,project_id,created_at desc,id);
alter table public.memory_items enable row level security;
revoke all on public.memory_items from public,nous_app;
grant select, delete on public.memory_items to nous_app;
-- The client cannot forge provenance, identity, timestamp or ID.
grant insert(organization_id,project_id,scope,kind,content) on public.memory_items to nous_app;
create policy memory_read on public.memory_items for select to nous_app using (
  exists (select 1 from public.project_members m where m.organization_id=memory_items.organization_id and m.project_id=memory_items.project_id and m.user_id=(select public.workspace_user()))
  and (scope='project' or created_by=(select public.workspace_user()))
);
create policy memory_create on public.memory_items for insert to nous_app with check (
  created_by=(select public.workspace_user()) and exists (select 1 from public.project_members m where m.organization_id=memory_items.organization_id and m.project_id=memory_items.project_id and m.user_id=(select public.workspace_user()))
);
create policy memory_delete on public.memory_items for delete to nous_app using (
  created_by=(select public.workspace_user()) and exists (select 1 from public.project_members m where m.organization_id=memory_items.organization_id and m.project_id=memory_items.project_id and m.user_id=(select public.workspace_user()))
);

commit;
