-- Canonical, provider-independent memory registry; explicit publication only.
begin;
create table public.memory_items (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null,
  project_id uuid not null,
  created_by uuid not null default auth.uid() references auth.users on delete cascade,
  scope text not null default 'private' check (scope in ('private','project')),
  kind text not null default 'fact' check (kind in ('fact','decision','preference','procedure')),
  content text not null check (char_length(btrim(content)) between 1 and 4000),
  source text not null default 'manual' check (source = 'manual'),
  created_at timestamptz not null default now(),
  foreign key (organization_id,project_id) references public.projects(organization_id,id) on delete cascade
);
create index memory_items_project_recent_idx on public.memory_items(organization_id,project_id,created_at desc,id);
alter table public.memory_items enable row level security;
revoke all on public.memory_items from public,anon,authenticated;
grant select, delete on public.memory_items to authenticated;
-- The client cannot forge provenance, identity, timestamp or ID.
grant insert(organization_id,project_id,scope,kind,content) on public.memory_items to authenticated;
create policy memory_read on public.memory_items for select to authenticated using (
  exists (select 1 from public.project_members m where m.organization_id=memory_items.organization_id and m.project_id=memory_items.project_id and m.user_id=(select auth.uid()))
  and (scope='project' or created_by=(select auth.uid()))
);
create policy memory_create on public.memory_items for insert to authenticated with check (
  created_by=(select auth.uid()) and exists (select 1 from public.project_members m where m.organization_id=memory_items.organization_id and m.project_id=memory_items.project_id and m.user_id=(select auth.uid()))
);
create policy memory_delete on public.memory_items for delete to authenticated using (
  created_by=(select auth.uid()) and exists (select 1 from public.project_members m where m.organization_id=memory_items.organization_id and m.project_id=memory_items.project_id and m.user_id=(select auth.uid()))
);
commit;
