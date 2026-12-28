-- Workspace MVP. Apply with Supabase CLI; no production data changes by default.
begin;
create table public.organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(name) between 1 and 150),
  created_at timestamptz not null default now()
);
create table public.organization_members (
  organization_id uuid not null references public.organizations on delete cascade,
  user_id uuid not null references auth.users on delete cascade,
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
  requested_by uuid references auth.users on delete set null,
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
revoke all on public.organizations, public.organization_members, public.projects, public.project_members, public.executions from public, anon, authenticated;
grant select on public.organizations, public.organization_members, public.projects, public.project_members, public.executions to authenticated;
grant all on public.organizations, public.organization_members, public.projects, public.project_members, public.executions to service_role;
create policy own_org_membership on public.organization_members for select to authenticated using (user_id = (select auth.uid()));
create policy own_project_membership on public.project_members for select to authenticated using (user_id = (select auth.uid()));
create policy org_read on public.organizations for select to authenticated using (
  exists (select 1 from public.organization_members m where m.organization_id = organizations.id and m.user_id = (select auth.uid()))
);
create policy project_read on public.projects for select to authenticated using (
  exists (select 1 from public.project_members m where m.organization_id = projects.organization_id and m.project_id = projects.id and m.user_id = (select auth.uid()))
);
create policy execution_read on public.executions for select to authenticated using (
  exists (select 1 from public.project_members m where m.organization_id = executions.organization_id and m.project_id = executions.project_id and m.user_id = (select auth.uid()))
);
-- Privileged write endpoint: membership is checked again atomically with INSERT.
-- SECURITY INVOKER; executable only with the server-side service role.
create function public.workspace_start_execution(p_organization_id uuid,p_project_id uuid,p_user_id uuid,p_prompt text)
returns setof public.executions language sql security invoker set search_path = '' as $$
  insert into public.executions(organization_id,project_id,requested_by,prompt)
  select p_organization_id,p_project_id,p_user_id,p_prompt
  where exists (select 1 from public.project_members m where m.organization_id=p_organization_id and m.project_id=p_project_id and m.user_id=p_user_id)
  returning *;
$$;
revoke all on function public.workspace_start_execution(uuid,uuid,uuid,text) from public,anon,authenticated;
grant execute on function public.workspace_start_execution(uuid,uuid,uuid,text) to service_role;
commit;
