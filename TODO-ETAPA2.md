# Backlog da Etapa 2 — operação administrativa

**Atualização de execução — 03/12/2026:** Bloco 1 (1A–1C) concluído na sessão iniciada em 6f935e1; evidências e limites em STATUS.md. A instrução atual agrupa notificações entre UFs por fonte/erro; alertas individuais continuam por fonte/UF/erro. Bloco 2 e posteriores não iniciados. Os parágrafos de preservação abaixo descrevem o estado histórico, anterior ao fechamento da Etapa 1 e a esta implementação.


Ordem definida pelo usuário em 03/12/2026, após pedir interrupção da implementação. **Nada abaixo foi implementado nesta sessão.** Cada bloco tem estimativa máxima de um dia de trabalho; se não couber, subdividir preservando ordem e aceite. Não executar comandos deste backlog como se os arquivos já existissem: são comandos de verificação a criar junto com cada bloco. Ler STATUS.md e resolver o fechamento pendente da Etapa 1 antes de iniciar, mediante autorização: erro de paginação204/vazia identificado na revisão, regressão correspondente, reinício e smoke das imagens finais. Não foi corrigido nesta sessão.

Esta Etapa 2 é operacional (alertas de ingestão para administradores), diferente dos futuros alertas de oportunidades para usuários. A ordem anterior de expansão de UFs não autoriza ultrapassar a ordem abaixo. Busca pública, filtros e motor de oportunidades permanecem fora destes blocos.

Base ausente importante: hoje existem ingestao_log/ingestao_paginas; **não existe ingestao_tarefas**, erro_tipo, alertas_admin ou acoes_admin. O primeiro bloco cria esse pré-requisito explicitamente. Migrations novas devem seguir 003, sem modificar as três já aplicadas.

Convenções de verificação futura: comandos Python executados na raiz, venv instalado; `DATABASE_URL` deve apontar para Postgres 16 de teste, migrado. `TEST_POSTGRES=1` habilita integração. Testes de frontend usam Vitest e de navegador Playwright, que ainda precisam ser adicionados nos blocos correspondentes. Todos os cenários externos automatizados usarão servidores simulados; provas reais serão registradas separadamente.

## 1. Alertas — tabelas, detecção e SMTP (concluído: 1A–1C)

### 1A — Tarefas rastreáveis e classificação de falhas (até 1 dia)

- **Escopo:** criar ingestao_tarefas, vinculada ao job existente e à fonte PNCP, UF, modalidade e página; estado, tentativa, proxima_tentativa_em, erro_tipo, HTTP status, início/fim e request/response JSON completos. Persistir request/response no cliente; remover Authorization, tokens, cookies e credenciais dos headers. Corpos JSON de domínio ficam completos. Registrar chamadas vazias e falhas sem quebrar upsert/logs atuais. Fonte é PNCP neste bloco.
- **Arquivos:** criar backend/alembic/versions/004_ingestao_tarefas.py, backend/app/tasks.py e backend/tests/test_tasks.py; alterar backend/app/ingestion.py. Erros classificados em rate_limit, timeout, rede, upstream_5xx, resposta_invalida e requisicao_4xx.
- **Aceite testável:** duas páginas geram tarefas correlacionadas; 429 guarda Retry-After e próxima tentativa; resposta com campo no final do corpo é recuperada sem truncamento; token não aparece no banco; falha mantém páginas já confirmadas; rerun mantém idempotência dos 67 registros de referência. Logs anteriores continuam legíveis.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_tasks.py backend/tests/test_jobs.py backend/tests/test_postgres.py -q`.
- **Não fazer:** alertas, SMTP, telas, segunda fonte, reescrever o scheduler ou generalizar todas as UFs.

### 1B — Estado dos alertas e histórico de ações (até 1 dia)

- **Escopo:** criar alertas_admin e acoes_admin. Alerta referencia tarefa, fonte, UF, erro_tipo, severidade, primeira/última ocorrência, contagem, estado e controle de notificação. Ação registra operação, ator administrativo, tarefa/alerta, resultado, data e justificativa (a obrigatoriedade será introduzida em 4A). Detecção a partir de tarefa com falha definitiva; retries transitórios bem-sucedidos não geram alerta definitivo.
- **Arquivos:** criar backend/alembic/versions/005_alertas_acoes_admin.py, backend/app/admin/alerts.py, backend/tests/test_admin_alerts.py; alterar backend/app/tasks.py.
- **Aceite testável:** falha definitiva gera um alerta; processamento repetido do mesmo evento não duplica; duas tarefas com a mesma chave fonte/UF/erro_tipo agregam ocorrências; tentativas que recuperam com sucesso não geram novo alerta de falha definitiva. Integridade referencial comprovada no Postgres.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_admin_alerts.py -q`.
- **Não fazer:** enviar e-mails, montar dashboard, criar autenticação de usuários ou antecipar circuit breaker.

### 1C — Entrega SMTP e anti-fadiga de uma hora (até 1 dia)

- **Escopo:** SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, SMTP_TO e modo TLS por env. Entrega rastreável com tentativa/resultado; supressão por fonte/UF/erro_tipo por 1h, com reserva transacional para concorrência. Falha SMTP é reprocessável e não apaga alerta nem marca envio como sucesso. Guardar credenciais apenas no ambiente.
- **Arquivos:** criar backend/app/admin/notifications.py, backend/tests/test_smtp_notifications.py e docker-compose.test.yml com SMTP simulado; alterar backend/app/config.py, .env.example, README.md e backend/app/admin/alerts.py.
- **Aceite testável:** evento envia um e-mail; repetições em 3.599s não enviam outro; aos 3.600s nova ocorrência pode enviar; dois consumidores concorrentes não duplicam notificação; SMTP indisponível mantém pendência e posterior recuperação entrega; TLS não é desabilitado para contornar falhas.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_smtp_notifications.py -q`.
- **Não fazer:** provedores alternativos de e-mail, templates complexos, alertas de oportunidades, dashboards ou circuit breaker.

## 2. Dashboard /admin/saude

### 2A — Endpoint administrativo de saúde por UF (até 1 dia)

- **Escopo:** GET /api/admin/saude com token administrativo existente; agregar última tentativa/sucesso, latência, tarefas pendentes/falhas e alertas por UF. Consultar health real do ingestor; distinguir nunca executada, desatualizada, em execução e saudável. UFs sem ingestão não podem aparecer saudáveis por ausência de erro.
- **Arquivos:** criar backend/app/admin/health.py e backend/tests/test_admin_health.py; alterar backend/app/main.py.
- **Aceite testável:** resposta contém as 27 UFs, mesmo com dados apenas AM; sucesso recente em AM e ausência de dados em outra UF têm estados diferentes; ingestor indisponível afeta a resposta; token inválido retorna 401 e token não configurado 503. Queries não fazem uma chamada PNCP por UF.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_admin_health.py -q`.
- **Não fazer:** expandir ingestão para 27 UFs, corrigir tarefas, criar alertas adicionais ou interface.

### 2B — Tela React de saúde (até 1 dia)

- **Escopo:** rota /admin/saude, tabela por UF, indicadores com texto acessível, última atualização e loading/erro/vazio. Cliente com AbortController/timeout de 30s. Usar token administrativo informado pelo operador e mantido apenas em memória; não colocar ADMIN_TOKEN em VITE_* ou bundle. Adicionar infraestrutura mínima de teste de componentes.
- **Arquivos:** criar frontend/src/admin/SaudePage.tsx, frontend/src/admin/api.ts e frontend/src/admin/SaudePage.test.tsx; alterar frontend/src/main.tsx, frontend/package.json, frontend/package-lock.json e frontend/src/styles.css.
- **Aceite testável:** renderizar UF saudável, desatualizada e sem execução; falha de rede e 401 exibem mensagens distintas; desmontagem cancela chamada; nenhum token em localStorage ou build; rota acessível por navegação direta via Vite.
- **Verificação:** `npm --prefix frontend run test -- src/admin/SaudePage.test.tsx` e `npm --prefix frontend run build`.
- **Não fazer:** cadastro/login de usuários, gráfico histórico complexo, Retry ou página de detalhes.

## 3. Detalhe /admin/tarefa/{id} e Retry

### 3A — Endpoint de detalhe e sugestão por erro_tipo (até 1 dia)

- **Escopo:** GET /api/admin/tarefas/{id}, protegido, com request/response completos armazenados por 1A, tentativas e correlação do job. Mapear sugestão objetiva por erro_tipo: aguardar Retry-After para429, verificar serviço para5xx, investigar formato para resposta_invalida; desconhecido recebe orientação genérica sem inventar diagnóstico.
- **Arquivos:** criar backend/app/admin/task_details.py e backend/tests/test_admin_task_details.py; alterar backend/app/main.py.
- **Aceite testável:** ID inexistente404, UUID inválido400, acesso inválido401; campos e corpo completos são recuperados sem tokens; sugestão correta por tipo, incluindo desconhecido; não executar nova chamada externa ao consultar detalhes.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_admin_task_details.py -q`.
- **Não fazer:** Retry, nova tentativa automática, circuit breaker ou análise de erro com IA.

### 3B — Retry autenticado no ingestor (até 1 dia)

- **Escopo:** POST /api/admin/tarefas/{id}/retry delega ao ingestor; retornar202 com nova tarefa/job e status_url, manter vínculo com tarefa anterior e histórico em acoes_admin. Usar o mesmo serviço de ingestão e advisory lock; bloquear tarefa já em execução e respeitar proxima_tentativa_em/Retry-After.
- **Arquivos:** criar backend/app/admin/retry.py e backend/tests/test_admin_retry.py; alterar backend/app/main.py, backend/app/ingestor.py e backend/app/tasks.py.
- **Aceite testável:** retry cria tentativa nova sem apagar falha anterior; duplicação concorrente retorna409; fonte ainda limitada PNCP; ingestor indisponível não finge conclusão; Retry-After futuro não é ignorado; páginas repetidas não duplicam licitações.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_admin_retry.py -q`.
- **Não fazer:** superar bloqueios de circuito ainda não implementados, retry em massa, executar no processo do backend ou alterar regras de upsert.

### 3C — Tela de detalhe e botão Retry (até 1 dia)

- **Escopo:** rota React /admin/tarefa/{id}, painéis request/response, tentativas, sugestão e botão Retry com estado pendente e confirmação de aceite202. Reutilizar cliente/token em memória de2B. Estruturar campo de justificativa para posterior exigência em4A.
- **Arquivos:** criar frontend/src/admin/TarefaPage.tsx e frontend/src/admin/TarefaPage.test.tsx; alterar frontend/src/main.tsx e frontend/src/admin/api.ts.
- **Aceite testável:** corpos longos exibidos integralmente em painel rolável; botão não duplica envio durante loading;202 mostra acompanhamento em vez de sucesso final;409/503 têm mensagens específicas; vínculo para tarefa nova permanece visível.
- **Verificação:** `npm --prefix frontend run test -- src/admin/TarefaPage.test.tsx` e `npm --prefix frontend run build`.
- **Não fazer:** editor de payload, execução arbitrária de URLs, exportação de credenciais ou auditoria completa.

## 4. Auditoria /admin/auditoria e justificativa obrigatória

### 4A — Justificativa e consulta de auditoria no backend (até 1 dia)

- **Escopo:** exigir justificativa não vazia (trim, mínimo10/máximo1.000 caracteres) em mutações administrativas, incluindo Retry; GET /api/admin/auditoria paginado com filtros de período/tarefa/ação. Acrescentar migration para novas ações, sem invalidar registros históricos sem justificativa: marcá-los como anteriores à política. Registrar intenção e resultado, inclusive tentativa recusada, sem credenciais.
- **Arquivos:** criar backend/app/admin/audit.py, backend/alembic/versions/006_audit_policy.py e backend/tests/test_admin_audit.py; alterar backend/app/admin/retry.py e backend/app/main.py.
- **Aceite testável:** justificativa ausente/branca/curta retorna400 sem executar ingestão; ação válida registra ator administrativo identificado de forma não secreta, horário, alvo, justificativa e resultado; histórico não pode ser alterado pelos endpoints; listagem paginada estável; tokens não aparecem no log.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_admin_audit.py backend/tests/test_admin_retry.py -q`.
- **Não fazer:** autenticação multiusuário/RBAC; não alegar identidade individual verificável com um token administrativo compartilhado. Não apagar ou inventar justificativas antigas.

### 4B — Tela de auditoria e exigência no Retry (até 1 dia)

- **Escopo:** /admin/auditoria com tabela, filtros e paginação; Retry exige justificativa no formulário e apresenta validação retornada pelo backend. Identificar operações anteriores à política sem ocultá-las.
- **Arquivos:** criar frontend/src/admin/AuditoriaPage.tsx e frontend/src/admin/AuditoriaPage.test.tsx; alterar frontend/src/admin/TarefaPage.tsx, frontend/src/admin/api.ts e frontend/src/main.tsx.
- **Aceite testável:** formulário vazio não envia; validação do servidor continua efetiva mesmo sem validação local; ação concluída é visível no histórico; filtros reiniciam paginação; ação recusada mantém resultado correto.
- **Verificação:** `npm --prefix frontend run test -- src/admin/AuditoriaPage.test.tsx src/admin/TarefaPage.test.tsx` e `npm --prefix frontend run build`.
- **Não fazer:** edição/exclusão de auditoria, dashboards adicionais, perfis de usuários ou exportação em massa.

## 5. Circuit breaker por fonte

### 5A — Estado persistente e pausa de 30min (até 1 dia)

- **Escopo:** contar três falhas HTTP 5xx consecutivas por fonte (cada resposta5xx de tentativa conta); abrir circuito por 30min, emitir critical e impedir novas chamadas agendadas/manuais nessa fonte. Sucesso zera sequência;429 não conta como5xx. Estado no Postgres compartilhado por processos; após pausa permitir uma única sondagem half-open, sucesso fecha e falha reabre.
- **Arquivos:** criar backend/alembic/versions/007_source_circuit.py, backend/app/sources/circuit.py e backend/tests/test_source_circuit.py; alterar backend/app/ingestion.py, backend/app/admin/alerts.py, backend/app/admin/retry.py e backend/app/admin/health.py.
- **Aceite testável:** terceiro 5xx abre circuito e gera critical; chamadas durante 1.799s não atingem PNCP; após 1.800s apenas um processo sonda; sucesso recupera; nova falha pausa novamente; reinício preserva pausa;429 não abre circuito. Anti-fadiga continua válida e registra severidade/ocorrências sem apagar critical.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_source_circuit.py backend/tests/test_admin_alerts.py -q`.
- **Não fazer:** circuit breaker por UF, bypass manual silencioso, failover automático para fonte diferente ou incluir outras falhas no contador 5xx sem nova decisão.

## 6. Teste e2e —429 → retry → alerta → Retry administrativo

### 6A — Cenário integrado reproduzível (até 1 dia)

- **Escopo:** PNCP simulado retorna429 com Retry-After curto até esgotar tentativas; verificar tarefas, alerta e e-mail no SMTP simulado. Depois responder200 e executar Retry pela tela administrativa com justificativa; acompanhar até sucesso, dados idempotentes e auditoria. Criar Playwright e Compose de teste isolado, sem usar o PNCP real ou credenciais de produção.
- **Arquivos:** criar e2e/admin-ingestao.spec.ts, e2e/pncp_stub.py, playwright.config.ts e package.json/package-lock.json da raiz para e2e; alterar docker-compose.test.yml e README.md. O script `test:e2e:admin` deverá subir fixtures/serviços de teste e preservar código de saída, com cleanup dos seus próprios recursos.
- **Aceite testável:** sem sleeps fixos para relógio/retry, usar relógio controlado ou polling com deadline; provar ordem429→tentativas→falha definitiva→alerta/e-mail→Retry manual202→sucesso; audit contém justificativa; nenhuma duplicata;429 não aciona circuito 5xx; suite retorna falha se notificação ou auditoria forem omitidas.
- **Verificação:** `npm ci && npm run test:e2e:admin` (documentar instalação dos browsers Playwright no mesmo bloco).
- **Não fazer:** segunda fonte, testar produção, usar e-mail externo, contornar Retry-After ou iniciar nova funcionalidade para mascarar falha de teste.

## 7. Compras.gov.br — segunda fonte e deduplicação

### 7A — Contrato oficial e amostra verificável (até 1 dia)

- **Escopo:** verificar documentação pública oficial vigente, endpoint real, autenticação, limites, paginação, identificadores e campos que permitem correlação com PNCP. Fazer consulta somente leitura e preservar amostra pública mínima e metadados de fonte/versão. Não inventar URL de API. Se acesso exigir credencial inexistente, registrar bloqueio e concluir somente partes independentes; não declarar integração pronta.
- **Arquivos:** criar docs/sources/compras-gov.md, backend/tests/fixtures/compras_gov_sample.json e backend/tests/test_compras_contract.py.
- **Aceite testável:** documentação cita URL oficial exata e data; fixture corresponde a resposta observada; teste valida tipos, ID, datas e valores ausentes; explicar quais registros podem ser correlacionados com PNCP e onde não há chave confiável.
- **Verificação:** `.venv/bin/python -m pytest backend/tests/test_compras_contract.py -q`; comando real de consulta, sem credencial, deve ser registrado em docs/sources/compras-gov.md após confirmação do contrato.
- **Não fazer:** implementar adaptador sobre hipótese, mudar esquema de licitações, deduplicação aproximada, scraping de sessão autenticada ou trocar a fonte principal.

### 7B — Identidade por fonte e deduplicação determinística (até 1 dia)

- **Escopo:** criar licitacao_fontes com chave única(fonte,id_externo), vínculo para registro canônico e metadados de origem. Permitir registro sem numero_controle_pncp quando a segunda fonte não o fornece, mantendo unicidade dos números não nulos existentes. Deduplicar entre fontes somente por identificador comum confirmado em7A; sem chave confiável, manter separado e marcar possível correspondência, sem fusão automática. PNCP prevalece em conflitos dos campos já ingeridos; não sobrescrever valor conhecido por NULL.
- **Arquivos:** criar backend/alembic/versions/008_licitacao_fontes.py, backend/app/sources/identity.py e backend/tests/test_source_dedup.py; alterar backend/app/ingestion.py para registrar origem PNCP sem alterar IDs existentes.
- **Aceite testável:** os 67 registros preservam UUID e controlePNCP; mesma chave externa não duplica; duas fontes com chave comum confirmada resultam em um canônico e duas origens; objetos parecidos sem chave não são fundidos; conflito/NULL segue regra explícita; migration funciona em banco contendo dados da Etapa 1.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_source_dedup.py backend/tests/test_postgres.py -q`.
- **Não fazer:** matching por IA, CNAE, fuzzy merge automático, destruir proveniência ou refazer os dados históricos sem registro.

### 7C — Adaptador, integração operacional e prova real limitada (até 1 dia)

- **Escopo:** implementar cliente Compras.gov.br a partir de7A, normalizar e ingerir recorte pequeno. Reutilizar tarefas, alertas, retries, circuit breaker por fonte e auditoria. Demonstrar falha de uma fonte sem interromper a outra, respeitando o lock e a serialização existentes. Expor fonte no dashboard/detalhe.
- **Arquivos:** criar backend/app/sources/compras_gov.py e backend/tests/test_compras_ingestion.py; alterar backend/app/ingestor.py, backend/app/tasks.py, backend/app/config.py, .env.example, frontend/src/admin/SaudePage.tsx, README.md e docs/sources/compras-gov.md.
- **Aceite testável:** ingestão simulada multipágina idempotente; circuito de uma fonte não bloqueia outra; duas fontes correlacionadas não duplicam oportunidade; prova real limitada registra recorte, contagens e IDs, distinguindo resultados reais de fixtures. Sem acesso real, registrar pendência e não fechar bloco como integração validada.
- **Verificação:** `TEST_POSTGRES=1 .venv/bin/python -m pytest backend/tests/test_compras_ingestion.py backend/tests/test_source_dedup.py backend/tests/test_source_circuit.py -q` e `npm --prefix frontend run build`; consulta real/acionamento será o comando documentado após7A, nunca endpoint presumido.
- **Não fazer:** backfill nacional, paralelismo irrestrito, motor de oportunidades, busca por CNAE, alertas a usuários ou iniciar Etapa 3 sem aprovação.

## Fora deste backlog ordenado

Expansão diária para 27 UFs, reconciliação de alterações antigas, API de busca com OFFSET/ordenação e tela pública continuam pendentes do plano original. Não foram implementadas nem devem ser silenciosamente incluídas nos blocos acima; priorização posterior com o usuário. Antes de fechar a etapa de busca, comprovar com EXPLAIN ANALYZE o uso do GIN para q sem UF e registrar resultado real.
