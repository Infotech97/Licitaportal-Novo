# Licitaportal — Etapa 1

Base do portal: FastAPI + SQLAlchemy 2 + Alembic + Postgres 16, ingestor separado e React/Vite/TypeScript/Tailwind. **A interface de busca e filtros ainda não foi implementada**: pertence às Etapas 3–4. Sem autenticação de usuários.

## Executar localmente

Requisitos: Docker Engine com Compose v2. Copie `.env.example` para `.env`. Configure `ADMIN_TOKEN` e `INTERNAL_TOKEN` com dois valores aleatórios diferentes (por exemplo, gerados localmente com `openssl rand -hex 32`). Não publique `.env`. Não há token padrão; sem configuração a ingestão manual retorna 503.

```sh
docker compose up --build
```

Frontend: http://localhost:5173; API/documentação: http://localhost:8004/docs. Postgres acessível somente no loopback 5433 para desenvolvimento. As migrations executam automaticamente antes do backend; depois os seeds idempotentes são aplicados. Dados persistem no volume `postgres_data`.

O ingestor é interno, reinicia com `unless-stopped` e começa unhealthy até concluir a primeira ingestão. `/health` retorna 200 somente quando existe sucesso para a UF configurada há menos de 26h; banco indisponível retorna 503. `/api/ingestao/status` consulta a saúde real do ingestor e lista execuções por UF. Scheduler é opt-in (`SCHEDULER_ENABLED=true`), uma UF (`INGEST_UF=AM`), horário/fuso configuráveis; desativado na prova de conceito para não iniciar cobertura diária antes da Etapa 2.

## Ingestão manual

Envie o token configurado via header `X-Admin-Token` a `POST /api/admin/ingestao?uf=AM&start=2025-12-01&end=2025-12-01`. Datas opcionais usam janela de dois dias anteriores até hoje. O backend delega via header interno; retorna 202 com `job_id` e `status_url`. Consulte esse endereço até status `sucesso`, `erro` ou `interrompida`; 202 não significa conclusão. 409 indica lock ocupado. Token nunca deve ser enviado pelo frontend.

Etapa 1 aceita somente a UF configurada. Todas as 13 modalidades são consultadas sequencialmente, páginas de 50. Transação por página; falha preserva páginas já confirmadas e marca job como erro. Reinício reconcilia jobs interrompidos ao adquirir lock. Esse mecanismo não é uma fila durável: não há retomada automática de jobs interrompidos. Execute novamente a janela; upsert pela chave PNCP evita duplicatas.

Logs de páginas/conclusão são JSON: `uf`, `modalidade`, `paginas`, `registros`, `duracao` em segundos, `status`. `ingestao_paginas` preserva duração de upsert em milissegundos, incluindo leitura de comparação e commit. Se uma página de 50 ultrapassar 2s, investigar processamento em duas fases antes de ampliar ingestão.

## Catálogos e banco

CSV de municípios obtido da API oficial do IBGE, modalidades verificadas no manual oficial; fontes e checksum do manual em [SOURCES.md](backend/data/SOURCES.md). Build nunca consulta IBGE. Seeds registram versão/SHA-256 em `seed_metadata` e informam checksum anterior e `alterado` ao executar:

```sh
docker compose exec backend python -m app.seed
```

Migrations 001: extensões/catálogos/metadata; 002: licitações/índices/trigger; 003: logs e métricas de páginas. `unaccent` + configuração portuguesa alimentam `search_vector` via trigger; índice GIN e trigram. Campos ausentes preservam NULL; CNPJ texto. Horários PNCP sem offset são interpretados como Brasília, preservados também como timestamps; essa convenção deve ser revista se a fonte mudar.

## Testes

```sh
python -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
.venv/bin/python -m pytest
TEST_POSTGRES=1 .venv/bin/python -m pytest
```

Integração usa Postgres 16 migrado; padrão local combina com Compose sem alterações de credenciais. Para outro banco, defina `DATABASE_URL`. Use banco de teste dedicado: fixtures inserem/removem registros próprios e repetem seeds. Não execute contra produção. Sem `TEST_POSTGRES=1`, testes Postgres ficam explicitamente skipped.

```sh
docker compose exec frontend npm run build
```

## Limites e próximas fases

A janela por data de publicação não detecta todas as alterações antigas. Reconciliação periódica e backfill deverão ser definidos na Etapa 2; sincronização histórica completa não é prometida. Ausência na resposta não causa exclusão local. PNCP é variável em latência; retries limitados respeitam Retry-After e não desabilitam TLS. O frontend exibirá cobertura e atualização real em etapas posteriores.

Etapa 3 implementará filtros, paginação OFFSET e desempate por UUID na mesma direção de ordenação, `NULLS LAST`. Reavaliar keyset ao ultrapassar aproximadamente 100 mil registros. Antes de concluir Etapa 3: EXPLAIN ANALYZE de busca textual sem UF, comprovar GIN e registrar evidência.

Fase 2 do produto: perfis e alertas. Fase 3: motor de oportunidade. Identificadores estáveis, municípios/modalidades e timestamps preparam essa evolução, sem antecipar funcionalidades.

## Ambiente Cloud

Neste ambiente há proxyTLS com CA própria. O build portátil padrão foi mantido; validação Cloud usou cópias temporárias dos Dockerfiles com segredo BuildKit contendo o bundle de CAs, sem copiar certificados à imagem e sem desabilitar verificação. Containers que acessarem PNCP nesse ambiente precisam receber a CA por mount e `SSL_CERT_FILE` (não necessário em uma instalação comum sem proxy interceptador).

## Evidência da Etapa 1

Prova real: UF **AM**, publicações de **01/12/2025**, todas as **13 modalidades**, **13 páginas consultadas**, **67 registros novos**, nenhum erro. A consulta histórica é uma prova de integração; não representa cobertura atual ou backfill completo. Primeira execução levou 372,188s, predominantemente espera pelo PNCP.

- [Execução e tempos por página](docs/evidence/ingestion-am.json).
- [EXPLAIN ANALYZE por UF](docs/evidence/explain-uf.txt): `Index Scan using ix_licitacoes_uf_publicacao`, 20 registros, 0,031ms de execução na amostra de 67 registros. Isso não comprova desempenho em escala; o planner pode preferir scan sequencial em outras amostras pequenas.
- [Benchmark com 50 registros reais](docs/evidence/benchmark50.json), banco isolado: 107,021ms para inserir 50 registros com trigger/índices, 17,656ms para repetição idempotente. Abaixo do limite de 2s; não foi necessário upsert em duas fases. Fonte: primeira página de AM/modalidade 6 no período 01–05/12/2025 (86 resultados totais, duas páginas); apenas essa página foi usada no benchmark, sem misturar com os 67 registros da prova principal.

## Etapa 2 — Bloco 1: confiabilidade e alertas administrativos

Migrations novas 004/005 adicionam `ingestao_tarefas` (uma linha por tentativa de página), `alertas_admin`, `alertas_tarefas`, `acoes_admin` e `notificacao_grupos`. As migrations 001–003 não mudam. No boot, o backend aplica `alembic upgrade head`; instalações existentes devem reconstruir backend e ingestor para usar o código novo.

Cada tarefa registra job, fonte PNCP, UF, modalidade, página, tentativa, estado, timestamps, erro classificado, HTTP status, próxima tentativa e request/response JSON. Corpos são preservados sem truncamento; cabeçalhos de autorização, tokens, cookies e chaves são removidos antes da persistência. Falhas definitivas geram alertas ao final do job; retries que recuperam e consultas vazias válidas não geram alertas. Alertas preservam fonte/UF/erro, contagem e vínculos com tarefas; detectar novamente a mesma tarefa não aumenta a contagem.

Notificações `warning`/`critical` agrupam alertas pendentes por fonte e erro, reunindo todas as UFs disponíveis no momento do envio. A chave de e-mail omite UF por decisão do Bloco 1; alertas individuais continuam separados por UF. Uma janela móvel de 3.600 segundos após o último envio bem-sucedido suprime novos envios do mesmo grupo. Ocorrências suprimidas permanecem pendentes. A próxima finalização de ingestão ou o comando abaixo reavalia a janela; este bloco não introduz worker de fila ou dashboard.

Configure em `.env` (não versionar credenciais): `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TO` (aceita lista separada por vírgulas), `SMTP_TLS=starttls` (ou `ssl` na porta 465). STARTTLS/SSL verificam CA e hostname; não há fallback para texto puro. `plain` é uma opção explícita para o sink local de testes, sem credenciais. SMTP ausente ou falho deixa `status_notificacao='falha_envio'`, incrementa tentativas e registra o resultado em `acoes_admin`. Nenhuma falha de e-mail transforma um job de ingestão em sucesso ou apaga seus alertas.

Para reprocessar notificações pendentes/falhas após ajustar SMTP, respeitando a mesma janela:

```sh
docker compose exec ingestor python -m app.admin.notifications
```

A reserva usa lock transacional do Postgres, mantido durante o envio com timeout SMTP de 10s por operação. Consumidores concorrentes não enviam o mesmo grupo simultaneamente. SMTP não fornece idempotência ponta a ponta: queda após aceite SMTP e antes do commit pode gerar duplicação numa recuperação. “Notificado” significa aceito pelo servidor SMTP, não entrega confirmada na caixa postal. Falhas de detecção são registradas no log; tarefas persistidas permitem reexecutar `detect_alerts(job_id)` sem duplicar ocorrências. Não há retry administrativo HTTP/UI neste bloco.

Testes com Postgres dedicado migrado:

```sh
DATABASE_URL=postgresql+psycopg://licitaportal:licitaportal-local@localhost:5433/licitaportal_test .venv/bin/alembic -c backend/alembic.ini upgrade head
DATABASE_URL=postgresql+psycopg://licitaportal:licitaportal-local@localhost:5433/licitaportal_test TEST_POSTGRES=1 PYTHONPATH=backend .venv/bin/python -m pytest -q
```

SMTP local opcional, sem relay ou e-mails externos:

```sh
docker compose -p licitaportal-bloco1-test -f docker-compose.test.yml up -d
# Host 127.0.0.1:1025, SMTP_TLS=plain, sem usuário/senha; somente destinatários example.test.
docker compose -p licitaportal-bloco1-test -f docker-compose.test.yml down
```

O teste unitário de agrupamento usa mock; a suite também testa SMTP em socket local, falha_envio/recuperação no Postgres, fronteira da hora e consumidores concorrentes. Dashboard/Admin (Bloco 2) não foi implementado.
