# Estado preservado — Licitaportal

Data: 03/12/2026 (Manaus). Implementação interrompida por solicitação do usuário. Esta preservação só cria documentação e registra o código já existente; não acrescenta funcionalidade.

## Pronto e evidência

- Base React/Vite/TypeScript/Tailwind, FastAPI/SQLAlchemy e Compose com Postgres 16, backend, frontend e ingestor separado.
- Três migrations aplicadas, revisão 003: extensões, catálogos, licitações/trigger/índices, logs e métricas de páginas.
- Seeds de 5.571 municípios IBGE e 13 modalidades PNCP, CSVs oficiais versionados, idempotência e SHA-256/versão no banco.
- Ingestão por página com normalização, retries limitados/Retry-After, upsert, preservação de NULL e lock global.
- Delegação administrativa autenticada ao ingestor com 202/job_id/status_url; acompanhamento e health real consultado pelo backend.
- Duas execuções reais de AM/01-12-2025: primeira 67 novos, segunda 67 lidos/0 novos/0 atualizados; banco principal contém 67 IDs únicos.
- Benchmark isolado de 50: 107,021 ms insert e 17,656 ms repetição. EXPLAIN por UF usou índice composto, 0,031 ms na amostra pequena.
- 17 testes passaram com Postgres real, sem skipped, e um warning de depreciação do TestClient. Build frontend passou. Comandos e nomes em EVIDENCIAS-ETAPA1.md.
- Base Git anterior: 2b2d2cd5d31fa308a92b46a5c988dbf8797d8c4c (Initial commit). Não havia commit de implementação antes desta preservação. O commit que contém este arquivo preserva o trabalho; obter seu hash por `git log -1 --format='%H %s'`. Nenhum push foi solicitado.

## Pendente da Etapa 1

- **Correção importante pendente (revisão independente):** em backend/app/ingestion.py, fetch_page transforma HTTP 204 em data=[]/totalPaginas=0; run_ingestion verifica fim da paginação antes de rejeitar página vazia. Se a página 1 anunciar duas páginas e a página 2 retornar 204 (ou página final vazia), o job pode marcar sucesso apesar de coleta incompleta e atualizar health indevidamente. Não corrigido nesta preservação. Próxima sessão deve manter a expectativa de páginas observada, rejeitar encerramento vazio/inconsistente após resultados, registrar erro e incluir teste de regressão antes de fechar Etapa 1. Os dois recortes reais preservados não apresentaram esse caso.
- Revisão independente parcial, interrompida por ordem do usuário. Um achado confirmado acima; não afirmar revisão completa ou ausência de outros defeitos.
- Reiniciar e fazer smoke das imagens finais: tag backend/ingestor construída b9bfe75da695685c8f2227a80292b60e099fd7180fcd4bde80c9242463b79d01; containers observados usavam imagem anterior 8aa397c28ca5e4481a9445dc2b62bc00b9572b76f202211ddce8db96b8b97287. As duas ingestões concluíram e o código fonte final passou 17 testes; isso não substitui validar o container final. Não reiniciamos após a ordem de parar.
- Teste de relógio/disparo efetivo do scheduler opt-in não foi executado; health e ingestão manual foram testados. Scheduler está false para a prova de uma UF.
- Reprodução em uma máquina nova sem proxy Cloud ainda não foi executada. Builds e serviços nesta instância foram verificados com adaptação local de confiança TLS.
- Submeter resultados ao usuário antes de qualquer avanço de etapa. Não declarar toda a Fase 1 do portal pronta: busca e interface funcional continuam futuras.

## Bloqueio funcional conhecido

O encerramento silencioso de paginação descrito acima impede declarar Etapa 1 integralmente encerrada. Não iniciar os blocos da Etapa 2 antes de resolver essa pendência e validar o container final com autorização na nova sessão. As evidências históricas de 17 testes passando continuam verdadeiras, mas não cobrem esse cenário específico.

## Não iniciado

- Novo backlog operacional Etapa 2: alertas_admin/acoes_admin/ingestao_tarefas, SMTP, dashboard, detalhe/retry administrativo, auditoria, circuit breaker e Compras.gov.br. Ver TODO-ETAPA2.md.
- Operação de todas as UFs, reconciliação antiga e backfill amplo.
- Busca combinada /api/licitacoes, full-text exposto pela API, paginação real de resultados e EXPLAIN GIN exigido na etapa de busca.
- Interface de filtros/resultados, perfis, alertas de oportunidades, CNAE e motor de oportunidades. O frontend atual é um shell informativo.

## Reproduzir em instalação local

```sh
cd /workspace/Licitaportal-Novo
# Se .env não existir, copiar .env.example e configurar credenciais localmente.
# ADMIN_TOKEN e INTERNAL_TOKEN: valores aleatórios distintos; nunca colar no Git.
docker compose up --build -d
docker compose exec backend alembic current
docker compose exec backend python -m app.seed
docker compose exec frontend npm run build
curl -fsS http://localhost:8004/health
curl -fsS http://localhost:8004/api/ingestao/status
```

Health do ingestor retorna 503 até uma primeira ingestão bem-sucedida. No shell local, com ADMIN_TOKEN já exportado de forma segura:

```sh
curl -fsS -X POST -H "X-Admin-Token: $ADMIN_TOKEN" 'http://localhost:8004/api/admin/ingestao?uf=AM&start=2025-12-01&end=2025-12-01'
# Consultar o status_url retornado. Não assumir sucesso pelo 202.
```

Os 67 registros estão preservados também como evidência JSON em docs/evidence/licitacoes-am-2025-12-01.json. Não existe dump SQL nem importador automático: o volume desta instância preserva o banco; em ambiente novo é necessário ingerir novamente para reconstruir o banco pela rotina existente. Não usar docker compose down -v sem decidir explicitamente descartar o banco.

### Testes em banco dedicado

Com Postgres do Compose já ativo, sem credenciais locais personalizadas, criar o banco somente se ainda não existir:

```sh
docker compose exec -T postgres psql -U licitaportal -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='licitaportal_test'"
# Apenas se a consulta não retornar 1:
docker compose exec -T postgres createdb -U licitaportal licitaportal_test
python -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
export DATABASE_URL='postgresql+psycopg://licitaportal:licitaportal-local@localhost:5433/licitaportal_test'
(cd backend && ../.venv/bin/alembic upgrade head)
```

Para seed e testes, usar os comandos completos (o módulo app fica em backend):

```sh
PYTHONPATH=backend .venv/bin/python -m app.seed
TEST_POSTGRES=1 PYTHONPATH=backend .venv/bin/python -m pytest -q
```

Se POSTGRES_PASSWORD/portas forem personalizados, ajustar DATABASE_URL; o exemplo usa somente a senha pública de desenvolvimento do Compose. A integração escreve no banco escolhido.

## Cloud: configuração específica e bloqueios

- Rede PNCP acessível, mas latência variável: primeira ingestão 372s, segunda 307s. Houve timeouts em probes iniciais; não houve erro nas execuções completas preservadas.
- Build padrão no Cloud falhou inicialmente por CA do proxy não presente nas imagens. Correção local testada: cópias temporárias dos Dockerfiles, segredo BuildKit com bundle do host. Nenhuma verificação TLS foi desabilitada. Dockerfiles do repositório continuam portáveis.
- Nesta máquina: `/tmp/licitaportal-backend.Dockerfile`, `/tmp/licitaportal-frontend.Dockerfile` e `/tmp/licitaportal-cloud-compose.yml`; arquivos temporários não são parte do commit e podem desaparecer. Reproduzir abaixo quando necessário, sem incluir certificados no Git.

```sh
python - <<'BUILD'
from pathlib import Path
for name in ('backend','frontend'):
    source=Path(name,'Dockerfile').read_text()
    if name=='backend':
        source=source.replace('RUN pip install', 'RUN --mount=type=secret,id=proxy_ca PIP_CERT=/run/secrets/proxy_ca pip install')
    else:
        source=source.replace('RUN npm ci', 'RUN --mount=type=secret,id=proxy_ca NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca npm ci')
    Path('/tmp',f'licitaportal-{name}.Dockerfile').write_text(source)
Path('/tmp/licitaportal-cloud-compose.yml').write_text('services:\n  ingestor:\n    volumes:\n      - /etc/ssl/certs/ca-certificates.crt:/run/cloud-ca.pem:ro\n    environment:\n      SSL_CERT_FILE: /run/cloud-ca.pem\n')
BUILD
docker build --secret id=proxy_ca,src=/etc/ssl/certs/ca-certificates.crt -f /tmp/licitaportal-backend.Dockerfile -t licitaportal-novo-backend -t licitaportal-novo-ingestor backend
docker build --secret id=proxy_ca,src=/etc/ssl/certs/ca-certificates.crt -f /tmp/licitaportal-frontend.Dockerfile -t licitaportal-novo-frontend frontend
docker compose -f docker-compose.yml -f /tmp/licitaportal-cloud-compose.yml up -d --no-build
```

Esses passos reproduzem a adaptação já utilizada, não prometem disponibilidade futura do serviço remoto. Se o CA/proxy mudar, seguir a configuração da nova máquina, mantendo verificação TLS. Sem tokens configurados os endpoints manuais retornam 503; valores devem ser informados em .env local, não neste documento.

## Estado do Git antes do commit

Captura real acrescentada abaixo após a criação dos quatro documentos. `git diff --stat` não inclui arquivos novos não rastreados; registrar também o diff staged completo. O commit solicitado inclui código existente, fontes, lockfile, testes, evidências e estes documentos; não inclui .env, certificados, venv, node_modules ou volumes.

### git status (antes de staging)

```text
On branch work
Changes not staged for commit:
  (use "git add <file>..." to update what will be committed)
  (use "git restore <file>..." to discard changes in working directory)
	modified:   README.md

Untracked files:
  (use "git add <file>..." to include in what will be committed)
	.env.example
	.gitignore
	AGENTS.md
	EVIDENCIAS-ETAPA1.md
	STATUS.md
	TODO-ETAPA2.md
	backend/
	docker-compose.yml
	docs/
	frontend/
	pytest.ini

no changes added to commit (use "git add" and/or "git commit -a")
```

### git diff --stat (antes de staging)

```text
 README.md | 69 ++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++-
 1 file changed, 68 insertions(+), 1 deletion(-)
```

### Inventário completo staged antes da inclusão deste bloco

`git diff --stat` acima não inclui arquivos não rastreados. Após staging do código existente e documentos, `git diff --cached --stat` produziu:

```text
 .env.example                                       |    7 +
 .gitignore                                         |    6 +
 AGENTS.md                                          |   68 +
 EVIDENCIAS-ETAPA1.md                               |  210 +
 README.md                                          |   69 +-
 STATUS.md                                          |  143 +
 TODO-ETAPA2.md                                     |  147 +
 backend/.dockerignore                              |    2 +
 backend/Dockerfile                                 |    5 +
 backend/alembic.ini                                |    3 +
 backend/alembic/env.py                             |    7 +
 backend/alembic/versions/001_catalogs.py           |   23 +
 backend/alembic/versions/002_licitacoes.py         |   50 +
 backend/alembic/versions/003_jobs.py               |   24 +
 backend/app/__init__.py                            |    0
 backend/app/config.py                              |   16 +
 backend/app/db.py                                  |   10 +
 backend/app/ingestion.py                           |  260 +
 backend/app/ingestor.py                            |  167 +
 backend/app/main.py                                |  101 +
 backend/app/seed.py                                |   53 +
 backend/data/SOURCES.md                            |    8 +
 backend/data/modalidades.csv                       |   14 +
 backend/data/municipios.csv                        | 5572 ++++++++++++++++++++
 backend/requirements-dev.txt                       |    4 +
 backend/requirements.txt                           |    8 +
 backend/tests/test_api.py                          |   35 +
 backend/tests/test_core.py                         |   92 +
 backend/tests/test_jobs.py                         |  293 +
 backend/tests/test_postgres.py                     |   77 +
 docker-compose.yml                                 |   54 +
 docs/evidence/benchmark50.json                     |   22 +
 docs/evidence/explain-uf.txt                       |   17 +
 docs/evidence/ingestion-am.json                    |  141 +
 docs/superpowers/plans/2026-12-03-etapa1.md        |   24 +
 docs/superpowers/specs/2026-12-03-etapa1-design.md |   11 +
 frontend/.dockerignore                             |    2 +
 frontend/Dockerfile                                |    6 +
 frontend/index.html                                |    1 +
 frontend/package-lock.json                         | 1980 +++++++
 frontend/package.json                              |    1 +
 frontend/src/main.tsx                              |    4 +
 frontend/src/styles.css                            |    2 +
 frontend/tsconfig.json                             |    1 +
 frontend/vite.config.ts                            |    3 +
 pytest.ini                                         |    3 +
 46 files changed, 9745 insertions(+), 1 deletion(-)
```

O número de linhas de STATUS.md aumenta ao incluir esta própria captura. O commit de preservação tem a mensagem exata `chore: estado Etapa 1 preservado para continuidade`. Checkboxes do plano original ainda estão desmarcados; STATUS.md e EVIDENCIAS-ETAPA1.md são a referência factual de conclusão parcial, não essas caixas.

### Verificação de whitespace no conteúdo staged

`git diff --cached --check` retornou 2, com 5.572 avisos de trailing whitespace no CSV de municípios, devido a finais de linha CRLF. O CSV existente foi preservado para não alterar seu checksum nem implementar mudanças após a ordem de parar. O `git diff --check` anterior passou quando os arquivos novos ainda não estavam rastreados; não confundir com esta verificação completa. A checagem que reconhece CR no fim de linha, `git -c core.whitespace=cr-at-eol diff --cached --check`, foi executada separadamente.

Exportação adicional de documentação: docs/evidence/licitacoes-am-2025-12-01.json preserva os 67 registros completos, lidos do banco sem alterar dados. Criada depois da captura staged acima; por isso o inventário final inclui esse arquivo adicional.
