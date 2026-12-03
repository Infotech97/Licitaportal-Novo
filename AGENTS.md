# Convenções para agentes — Licitaportal

## Leia antes de alterar código

1. STATUS.md: estado real, pendências e captura do Git.
2. EVIDENCIAS-ETAPA1.md e docs/evidence/: o que foi executado e seus limites.
3. TODO-ETAPA2.md: ordem mais recente solicitada pelo usuário.
4. README.md e docs/superpowers/specs/2026-12-03-etapa1-design.md.

O usuário parou a implementação e pediu apenas preservação. Não iniciar novos blocos sem autorização na sessão seguinte. Não confundir backlog com funcionalidade existente. Cada tarefa Cloud já é isolada; usar checkout existente, sem criar worktree a menos que solicitado. Preservar arquivos e alterações do usuário.

## Stack e versões

- Python 3.12 (imagem python:3.12-slim); Postgres 16.
- FastAPI 0.135.1, Uvicorn 0.41.0, SQLAlchemy 2.0.48, Psycopg 3.3.3, Alembic 1.18.4, HTTPX 0.28.1, pydantic-settings 2.13.1, APScheduler 3.11.2.
- pytest 9.0.2, pytest-asyncio 1.3.0, respx 0.22.0 declarados em requirements-dev.txt. Usar os arquivos de requisitos como fonte de instalação; o venv da sessão pode ter versões previamente resolvidas diferentes.
- Node 22; versões resolvidas no package-lock.json: react 19.3.1, react-dom 19.3.1, vite 6.4.6, typescript 5.9.3, tailwindcss 4.3.5. Instalar com npm ci; Dockerfiles usam tags de runtime que podem receber atualizações.

## Estrutura atual

- backend/app/config.py: configuração por env; db.py: engine/reflexão SQLAlchemy.
- backend/app/main.py: API pública de saúde, delegação administrativa e acompanhamento de jobs.
- backend/app/ingestor.py: HTTP interno, agendamento opt-in, lock e health.
- backend/app/ingestion.py: cliente PNCP, normalização, paginação, retries, upsert e logs.
- backend/app/seed.py e backend/data/: seeds idempotentes e fontes versionadas.
- backend/alembic/versions/: 001 catálogos/extensões; 002 licitações/índices/trigger; 003 logs/métricas.
- backend/tests/: testes unitários e de integração com Postgres real.
- frontend/src/: shell React, sem busca/admin implementados; vite.config.ts encaminha /api ao backend.
- docs/evidence/: resultados reais; docs/superpowers/: desenho e plano da etapa original.

## Comandos

Executar na raiz do repositório. Criar .env a partir de .env.example sem sobrescrever um existente; gerar ADMIN_TOKEN e INTERNAL_TOKEN diferentes e manter fora do Git.

```sh
docker compose up --build
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.seed
docker compose exec frontend npm run build
python -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
.venv/bin/python -m pytest -q
TEST_POSTGRES=1 .venv/bin/python -m pytest -q
```

Integração exige banco migrado dedicado e DATABASE_URL apontando para ele; ver comandos completos em STATUS.md. Sem TEST_POSTGRES=1, testes de banco são skipped. Nunca executar testes de escrita contra produção. Backend host 8004, frontend 5173, Postgres loopback 5433; ingestor interno 8010. Evitar portas Cloud reservadas 8000/8001 no host. Docker usa 8000 apenas dentro do container do backend.

## Decisões aprovadas — não reabrir sem necessidade nova

- Portal com ingestão + Postgres, sem proxy PNCP em tempo real nas buscas.
- Ingestor separado; backend delega ao HTTP interno autenticado. 202 contém job_id e status_url; não significa conclusão.
- Advisory lock global Postgres; transação por página; upsert por numero_controle_pncp; preservar NULL e criado_em; atualizar somente conteúdo alterado.
- Estado interrompida é diferente de erro; não prometer retomada automática. Persistência de logs não equivale a fila durável.
- Trigger de português/unaccent para search_vector, índices GIN e trigram; não coluna gerada. Medir batch50; acima de 2s avaliar duas fases.
- CSVs oficiais versionados; sem IBGE no build; versão/checksum no banco. Não inventar endpoints de catálogo.
- Health exige sucesso em menos de 26h; backend consulta o serviço real. restart unless-stopped no ingestor.
- Janela móvel 48h com sobreposição; publicação recente não captura toda alteração antiga. Reconciliação não está implementada.
- Paginação futura OFFSET, desempate por id na mesma direção asc/desc, NULLS LAST; avaliar keyset acima de ~100 mil registros. Exigir EXPLAIN ANALYZE com q sem UF na etapa de busca.
- Sem autenticação de usuários, perfis, alertas de oportunidades, CNAE ou motor de oportunidades neste estado. Alertas administrativos do novo TODO são outro escopo.
- TLS, checksums e assinaturas nunca devem ser desativados para instalar dependências. No Cloud, CA do proxy por segredo de build/mount; nenhum certificado ou segredo da sessão no Git.

## Pendência prioritária da revisão

Correção aplicada nesta sessão de fechamento: cada modalidade mantém o total de páginas inicialmente observado. Total divergente, página posterior vazia/204 ou dados além do total causam erro antes do upsert; resultados já confirmados permanecem. Regressão em backend/tests/test_pagination.py, Postgres real e HTTP simulado. Consulta SQL de OFFSET/ordenação é somente teste de contrato; a API de busca não foi implementada.

## Proxy Cloud — recorrência no fechamento

Em 03/12/2026, após `docker compose down -v`, `docker compose up --build -d` voltou a falhar no pip por `SSLCertVerificationError: self-signed certificate in certificate chain` ao acessar PyPI. Não é ausência da versão FastAPI: o erro de resolução sucede a falha TLS. Build validado com Dockerfiles temporários em `/tmp/licitaportal-{backend,frontend}.Dockerfile`, segredo BuildKit `proxy_ca` apontando ao bundle `/etc/ssl/certs/ca-certificates.crt` e override `/tmp/licitaportal-cloud-compose.yml`. Backend/ingestor usam `PIP_CERT`, frontend `NODE_EXTRA_CA_CERTS` no passo de instalação; ingestor monta bundle read-only e define `SSL_CERT_FILE` em runtime. Executar `docker compose -f docker-compose.yml -f /tmp/licitaportal-cloud-compose.yml up --build -d`. Override inclui `build.dockerfile` e `build.secrets: [proxy_ca]` para os três serviços compilados, e segredo top-level apontando ao bundle. TLS permaneceu habilitado; nenhum certificado/token foi versionado. Arquivos temporários precisam ser recriados se desaparecerem; receita-base em STATUS.md.

Para probes internas via HTTPX no shell do container, usar `trust_env=False` (endereços Docker internos não passam pelo proxy externo); a comunicação backend→ingestor já usa essa configuração. Não alterar proxy/TLS do cliente PNCP.


## Forma de trabalhar

Novas migrations depois de 003: não reescrever migrations já aplicadas. Separar cliente de fonte, persistência e rotas ao ampliar o sistema. Testes devem verificar comportamento, inclusive falhas e concorrência, não apenas estrutura. Registrar comandos e saída real; distinguir teste passado, skipped e não executado. Não iniciar Etapa 2 automaticamente nem adicionar auth de usuário para resolver acesso administrativo.

## Etapa 2 — Bloco 1

Bloco 1 autorizado e implementado em sessão posterior: migrations 004 (tentativas) e 005 (alertas, vínculos, ações, controle de envio). Não reescrever 001–003. `app/tasks.py` captura tentativas via ContextVar durante ingestão; `app/admin/alerts.py` detecta erros definitivos por job; `app/admin/notifications.py` envia digest SMTP e reprocessa pendências por CLI. Os dois últimos compartilham advisory lock transacional para não perder ocorrências durante envio. Grupo de notificação é fonte/erro, entre UFs, conforme instrução atual; alerta permanece fonte/UF/erro. Sem dashboard, Retry administrativo, auditoria obrigatória ou circuit breaker. Ver README para env SMTP e limites de entrega; nunca configurar destinatário real em testes. Use banco dedicado e sink SMTP local/mocks.
