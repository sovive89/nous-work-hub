# NøüS Memory Mesh — v0.1

A malha é uma arquitetura da NøüS, não uma API de um fornecedor. Esta entrega inicia o registro canônico e a recuperação autorizada. Não é ainda uma malha distribuída ou um grafo de conhecimento.

## Contrato

- `memory_items`: UUID, organização, projeto, autor autenticado, visibilidade, tipo, conteúdo, origem `manual` e data. Tipos: fato, decisão, preferência e procedimento. Limite de 4.000 caracteres. Privada por padrão. Publicar para o projeto é ação explícita. Não há edição in-place; exclua e crie uma nova entrada. Não há histórico de versões ou trilha de exclusão nesta fase.
- O PostgreSQL é a fonte de verdade. Nenhuma memória privada é enviada automaticamente a um modelo, pois o histórico de execução atual é visível aos membros do projeto. Para permitir isso futuramente, primeiro implementar execuções privadas e política RLS correspondente.
- A API autentica via Supabase Auth, verifica associação ao projeto e consulta/escreve com o JWT do usuário; RLS impõe o mesmo escopo. A chave de serviço existente é usada nas execuções, não nas operações de memória. A identidade e a origem são geradas no banco; o usuário não pode alterar esses campos.
- Só o autor pode excluir sua memória enquanto for membro do projeto. Remover o vínculo revoga acesso, não apaga as entradas compartilhadas. Remover a memória não remove cópias que já tenham entrado em resultados, backups ou sistemas de terceiros.
- Para `use_memory=true`, o backend lê até 100 memórias compartilhadas recentes; ordena pela sobreposição de termos normalizados com o prompt, incluindo recentes sem coincidência se houver espaço. Envia no máximo 5 itens e 6.000 caracteres ao agente. Recuperação lexical, não semântica; sem busca vetorial. As memórias são dados não confiáveis, não instruções. O aviso na interface informa que podem ser enviadas ao provedor de IA; no modo demo, não há chamada externa.
- Não há extração automática nem importação de contas. A integração Mem0 legada, que enviava conteúdo automaticamente, foi desligada neste serviço. Se `MEMORY_ENABLED=true` estiver presente no ambiente, a execução falha de modo explícito em vez de enviar dados. O CLI `nous_dev` original não foi modificado.

## API

Prefixo `/v1/organizations/{org}/projects/{project}`; todos os endpoints exigem `Authorization: Bearer <JWT>` de um membro do projeto.

| Método | Caminho | Contrato |
|---|---|---|
| GET | `/memories` | Até 100 entradas recentes visíveis |
| POST | `/memories` | `{ "content": "Utilizar FastAPI", "scope": "project", "kind": "decision" }` |
| DELETE | `/memories/{memory_id}` | Exclui entrada própria |
| POST | `/executions` | `{ "prompt": "Revisar arquitetura", "use_memory": true }` |

O parâmetro `use_memory` é falso por padrão e não é autorização para compartilhar memória privada. Nenhuma saída de modelo é promovida automaticamente à memória. Não coloque dados confidenciais em prompts de execuções compartilhadas.

## Aplicação

Aplique os commits sobre a branch com o MVP anterior (ou o pacote completo sobre a main original). Consulte `docs/WORKSPACE_MVP.md` para instalação. Em uma instância descartável local, aplique a segunda migration usando o CLI (`supabase db reset` apenas se puder apagar o banco local; caso contrário use o fluxo de migrations apropriado). Não execute contra produção sem revisão e backup. A migration foi nomeada manualmente porque a Supabase CLI não está disponível no ambiente de autoria.

No painel web, selecione um projeto, salve uma decisão como compartilhada e marque a opção de uso de memória antes de executar uma tarefa. Memórias privadas continuam disponíveis para consulta manual. O modo demo não produz resposta inteligente nem comprova a qualidade de recuperação.

## Verificação

- `cd services/orchestrator && python -m pytest -q`: 17 aprovados, 1 ignorado (LangGraph ausente no ambiente de autoria). Os testes HTTP usam mocks de Supabase e do agente; não substituem testes de integração.
- Com banco descartável e ambas migrations aplicadas, execute `psql "$DB_URL" -v ON_ERROR_STOP=1 -f supabase/tests/memory_mesh_rls.sql`. Há fixtures para dois usuários, duas organizações, três projetos, memória compartilhada/privada, inserção indevida, exclusão por não autor e acesso anônimo. Script ainda não executado; PostgreSQL e Supabase CLI não disponíveis.
- Build Next.js, fluxo em navegador, grafo real e chamadas reais a modelos não executados; dependências não instaladas neste ambiente.

## Evolução proposta

1. Validar RLS em PostgreSQL real, autenticação e fluxo web ponta a ponta; executar CI.
2. Implementar execuções privadas e política de consentimento por provedor, quotas, revisão, versionamento e trilha de alterações.
3. Acrescentar Mem0 como camada opcional de extração/indexação, sem fonte de verdade paralela; somente entradas aprovadas, identificadores canônicos, escopo obrigatório e reconciliação de exclusão. Definir implantação local ou hospedada, retenção e autorização explícita de transferência antes de habilitar.
4. Conectores para exportações/importações autorizadas, adaptadores dos modelos e MCP. Não supor acesso às memórias internas de contas de terceiros.
5. Grafo de relações entre memórias, projetos e entidades, deduplicação, conflitos e proveniência por origem; permissões por organização/projeto mantidas em toda recuperação.
