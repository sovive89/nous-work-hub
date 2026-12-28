# NøüS Workspace — refatoração v0.1

Nova camada de aplicação, independente do CLI `nous_dev` que já existe no repositório. O núcleo anterior não foi removido nem conectado automaticamente a este MVP. A próxima etapa é migrar seus adaptadores para um contrato comum, após os testes de integração. O site do Lovable não foi importado: apenas o conceito de painéis e a identidade visual foram usados.

## Arquitetura

```
apps/web                 Next.js / TS / Tailwind / Supabase Auth
services/orchestrator    FastAPI / LangGraph / Mem0 opcional
supabase/migrations      Postgres: organizações, membros, projetos, execuções
supabase/tests           teste SQL de RLS e RPC
infra                    Compose de desenvolvimento
.github/workflows        CI de API e web
```

Fluxo: navegador autentica via Supabase → envia JWT ao FastAPI → FastAPI valida o token com `/auth/v1/user` → consulta projeto com JWT/RLS → RPC privilegiada verifica a associação e cria a execução → grafo recall/execute/remember → grava estado final → verifica acesso antes de responder. O histórico usa exclusivamente o JWT do usuário. A chave de serviço fica no backend.

Cada membro precisa estar vinculado à organização e ao projeto. Ser proprietário da organização não concede automaticamente acesso a todos os projetos. O histórico é compartilhado entre membros do projeto; memória é privada por organização + projeto + usuário. O backend gera o namespace a partir de IDs validados. Não há ferramentas de terminal, acesso a arquivos ou ações externas no agente. A operação é síncrona, sem fila ou retry automático. O modo demo é explicitamente identificado e não usa IA.

## Instalação (desenvolvimento)

Requisitos: Git, Docker com Compose v2, Supabase CLI (para ambiente local), Node 22+ e Python 3.12 se executar sem Docker. Não utilize um projeto Supabase de produção para validar esta migração inicial.

1. Na raiz do monorepo, execute `supabase init` se ainda não houver `supabase/config.toml`. O CLI não estava disponível no ambiente de autoria; o arquivo de configuração deve ser gerado localmente. Execute `supabase start` e `supabase db reset` **somente no ambiente descartável local**. O reset apaga os dados desse ambiente. Para um Supabase remoto de desenvolvimento, revise o SQL e aplique apenas após conferir o projeto e suas migrações existentes.
2. Execute `supabase status` e copie o URL e as chaves **legacy anon JWT** e **legacy service_role JWT** para o arquivo local. Esta primeira implementação espera as chaves JWT legadas; não coloque `sb_secret_...` em um cabeçalho Bearer. Nunca publique a chave de serviço.
3. Em `infra`, copie `.env.example` para `.env` (`Copy-Item .env.example .env` no PowerShell ou `cp .env.example .env` no Linux). No Supabase CLI local, use `http://localhost:54321` como `NEXT_PUBLIC_SUPABASE_URL` e `http://host.docker.internal:54321` como `SUPABASE_URL`. Para um Supabase remoto, use o mesmo URL HTTPS nos dois. Confirme se o container alcança o host no seu sistema.
4. No painel de Auth/Studio, crie um usuário de teste com e-mail e senha confirmados. No SQL Editor do **ambiente de desenvolvimento**, crie a organização, o projeto e o vínculo do usuário, substituindo o UUID abaixo pelo ID real do usuário:

```sql
begin;
with org as (
  insert into public.organizations(name) values ('Minha organização') returning id
), member as (
  insert into public.organization_members(organization_id,user_id,role)
  select id, '<UUID_DO_USUARIO>'::uuid, 'owner' from org
  returning organization_id,user_id
), project as (
  insert into public.projects(organization_id,name)
  select organization_id,'Primeiro projeto' from member returning id,organization_id
)
insert into public.project_members(organization_id,project_id,user_id)
select p.organization_id,p.id,m.user_id from project p join member m using (organization_id);
commit;
```

5. Na raiz: `docker compose --env-file infra/.env -f infra/compose.yaml up --build`. Acesse `http://localhost:3000`; API em `http://localhost:8000/docs`. Login por e-mail/senha; selecione o projeto, envie uma solicitação e confira o resultado e o histórico. Para encerrar, `docker compose --env-file infra/.env -f infra/compose.yaml down`.

### Provedor e memória

Por padrão, `AGENT_MODE=demo` e `MEMORY_ENABLED=false`: nenhuma chamada ao OpenAI/Mem0. Para respostas reais, configure `AGENT_MODE=openai`, `OPENAI_API_KEY` e `OPENAI_MODEL` (modelo com Chat Completions habilitado na conta). Para usar Mem0 hospedado, configure `MEMORY_ENABLED=true` e `MEM0_API_KEY`. Isso envia conteúdo de solicitações e respostas ao fornecedor de memória; habilite apenas com autorização e política de retenção adequada. A integração não foi testada contra a API real. Não há Memory Mesh nem armazenamento vetorial local neste MVP. O Mem0 poderá extrair memórias de forma assíncrona; a disponibilidade imediata não é garantida.

### Testes

```bash
cd services/orchestrator
python -m venv .venv
# Ative a venv para seu sistema.
python -m pip install -r requirements.txt
python -m pytest -q
```

```bash
cd apps/web
npm install
npm run typecheck
npm run build
```

No banco descartável, após as migrações, execute `psql "$DB_URL" -v ON_ERROR_STOP=1 -f supabase/tests/workspace_rls.sql` na raiz (obtenha `DB_URL` via `supabase status -o env`, sem versionar a saída). O script insere fixtures e reverte a transação. Verifica que outro projeto da mesma organização e outro tenant não são visíveis e que o RPC não é executável pelo cliente autenticado.

Resultados efetivamente observados no ambiente de autoria: API com FastAPI 0.128.2, Python 3.13 e HTTPX 0.28.1: 8 testes passaram e 1 foi ignorado (LangGraph ausente). Supabase real, Docker, build web, Mem0 e OpenAI não foram executados. Os testes da API usam mocks de HTTP e do agente; não comprovam RLS nem chamadas externas. CI foi criada, mas não executada neste ambiente. O instalador não teve acesso aos registries para gerar lockfiles; gere e versione os lockfiles e revise a resolução de dependências antes de publicar ou implantar.

## Limites e próximos passos

- Provisionamento de organizações/projetos e associação de membros é administrativo, sem tela de convites.
- Não há execução durável/filas: queda do processo pode deixar uma execução `running`; reconciliar após implementar worker/idempotência.
- Sem rate limiting, quotas, gerenciamento de custos e cancelamento; não exponha publicamente sem estes controles.
- Chaves somente em `infra/.env` e variáveis do servidor; nunca no Git. Antes de compartilhar um log, remova tokens e conteúdo confidencial.
- Ainda não migramos `nous_dev`, adaptadores, IDE, conectores nem integrações multicontas. Os commits são incrementais e reversíveis.
