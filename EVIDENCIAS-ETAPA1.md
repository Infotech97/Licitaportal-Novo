# Evidências da Etapa 1

Coletadas em 03/12/2026. Horários dos artefatos e respostas abaixo estão em UTC; Manaus = UTC−4. São resultados históricos efetivamente executados, não garantias sobre uma execução futura. A implementação foi interrompida a pedido do usuário; pendências em STATUS.md.

## Ingestão real: Amazonas, publicações de 01/12/2025

Fonte: `https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao`. Todas as 13 modalidades oficiais consultadas, tamanho de página 50. Neste recorte cada modalidade coube em uma página; chamadas com zero resultados também contam nas 13 páginas. Banco principal: 67 linhas e 67 números de controle PNCP distintos, todas AM e data de publicação 2025-12-01. Não representa cobertura atual nem histórico completo.

| Modalidade | Registros | Upsert da primeira execução (ms) |
|---|---:|---:|
| 1 | 0 | 0.001 |
| 2 | 0 | 0.002 |
| 3 | 0 | 0.001 |
| 4 | 4 | 82.097 |
| 5 | 0 | 0.001 |
| 6 | 30 | 31.715 |
| 7 | 2 | 18.696 |
| 8 | 20 | 40.915 |
| 9 | 10 | 45.631 |
| 10 | 0 | 0.001 |
| 11 | 0 | 0.002 |
| 12 | 1 | 18.529 |
| 13 | 0 | 0.001 |

### Primeira execução

Executada pelo ingestor no host, com Postgres 16 no Docker. Duração total: 372,188 segundos, predominantemente espera HTTP pelo PNCP.

```json
{
  "id": "c6526f52-2f74-44e9-b86e-a9cd508cd878",
  "uf": "AM",
  "data_inicial": "2025-12-01",
  "data_final": "2025-12-01",
  "status": "sucesso",
  "modalidade_codigo": 13,
  "paginas_processadas": 13,
  "registros_lidos": 67,
  "registros_novos": 67,
  "registros_atualizados": 0,
  "erro": null,
  "iniciado_em": "2026-12-03 15:42:09.332337+00:00",
  "finalizado_em": "2026-12-03 15:48:21.513499+00:00"
}
```

### Segunda execução: backend → ingestor do Compose

Aceita via endpoint administrativo com 202/job_id; realizada pelo serviço separado com confiança TLS configurada para o Cloud. Duração: 307,441 segundos. Releu 67 registros: zero novos, zero atualizados. A contagem principal permaneceu 67; a repetição comprova idempotência para esse recorte.

```json
{
  "id": "17893df2-0215-433b-a0f2-8a50042bf317",
  "uf": "AM",
  "data_inicial": "2025-12-01",
  "data_final": "2025-12-01",
  "status": "sucesso",
  "modalidade_codigo": 13,
  "paginas_processadas": 13,
  "registros_lidos": 67,
  "registros_novos": 0,
  "registros_atualizados": 0,
  "erro": null,
  "iniciado_em": "2026-12-03T15:48:32.704737+00:00",
  "finalizado_em": "2026-12-03T15:53:40.145719+00:00"
}
```

### Exemplos reais preservados

```json
[
  {
    "numero_controle_pncp": "00091652000189-1-000344/2025",
    "objeto": "Fosfato de Potássio PA",
    "municipio_nome": "Manaus",
    "valor_total_estimado": "202.2",
    "data_publicacao": "2025-12-01",
    "link_pncp": "https://pncp.gov.br/app/editais/00091652000189/2025/344"
  },
  {
    "numero_controle_pncp": "00394429000100-1-003737/2025",
    "objeto": "Contratação de empresa especializada na prestação, de forma contínua, de Serviço de Vigilância Patrimonial Desarmada, 12x36,  executados com regime de dedicação exclusiva de mão de obra, na Estação de Controle do Espaço Aéreo de Altamira, Benevides,  Outeiro, Marabá, Viseu e Belém pertencentes ao Quarto Centro Integrado de Defesa Aérea e Controle do Tráfego Aéreo (CINDACTA IV).",
    "municipio_nome": "Manaus",
    "valor_total_estimado": "4294885.44",
    "data_publicacao": "2025-12-01",
    "link_pncp": "https://pncp.gov.br/app/editais/00394429000100/2025/3737"
  },
  {
    "numero_controle_pncp": "00394452000103-1-000434/2026",
    "objeto": "serviço de manutenção de ar-condicionado",
    "municipio_nome": "Barcelos",
    "valor_total_estimado": "3600.0",
    "data_publicacao": "2025-12-01",
    "link_pncp": "https://pncp.gov.br/app/editais/00394452000103/2026/434"
  }
]
```

Payload de evidência da primeira execução: [ingestion-am.json](docs/evidence/ingestion-am.json). O banco completo fica no volume local; o snapshot JSON dos 67 registros deste recorte, os exemplos e as medições ficam no Git. Não há dump SQL do banco.

## Exportação dos 67 registros

Todos os 67 registros reais do banco principal foram exportados somente por leitura para [licitacoes-am-2025-12-01.json](docs/evidence/licitacoes-am-2025-12-01.json), ordenados pelo número de controle. Inclui campos normalizados, UUIDs, datas, valores, links e campos de busca do estado atual. A exportação não contém credenciais. É evidência de dados, não migration, seed ou rotina de restauração automática.

## Testes efetivamente executados

Comando final executado nesta sessão, banco de teste separado já migrado:

```sh
DATABASE_URL=postgresql+psycopg://licitaportal:licitaportal-local@localhost:5433/licitaportal_test TEST_POSTGRES=1 PYTHONPATH=backend .venv/bin/python -m pytest -q
```

Resultado: **17 passed, 1 warning**, em 3,85 s na confirmação de preservação. Warning: Starlette informa depreciação do uso de HTTPX no TestClient. Nenhum teste skipped nessa execução. Sem TEST_POSTGRES=1, os testes de Postgres são explicitamente pulados.

Nomes coletados do runner:

```text
backend/tests/test_api.py::test_internal_requires_configured_token
backend/tests/test_api.py::test_internal_rejects_invalid_uf_before_database
backend/tests/test_api.py::test_wrong_internal_token
backend/tests/test_api.py::test_bad_dates_are_400
backend/tests/test_core.py::test_normalize_preserves_null_and_cnpj
backend/tests/test_core.py::test_page_retries_rate_limit
backend/tests/test_core.py::test_no_content_and_bad_shape
backend/tests/test_core.py::test_nonretryable_error_and_excessive_retry_after
backend/tests/test_core.py::test_timeout_attempts_are_bounded
backend/tests/test_jobs.py::test_backend_authenticates_and_delegates
backend/tests/test_jobs.py::test_multi_page_failure_retains_data_and_releases_lock
backend/tests/test_jobs.py::test_health_fresh_stale_and_database_down
backend/tests/test_jobs.py::test_failed_status_cannot_report_healthy
backend/tests/test_jobs.py::test_two_pages_finish_without_requesting_third
backend/tests/test_postgres.py::test_seed_checksum_and_repeatability
backend/tests/test_postgres.py::test_upsert_trigger_null_and_update
backend/tests/test_postgres.py::test_advisory_lock_session_excludes_other_session
```

## Benchmark de uma página com 50 registros reais

Fonte: AM, modalidade 6, publicações de 01 a 05/12/2025, primeira página de 50 registros; o PNCP informou 86 no total e duas páginas. Apenas a primeira página foi utilizada nesse benchmark. Banco isolado `licitaportal_test`; não misturado com os 67 registros da prova principal.

- Inserção de 50 registros novos: **107,021 ms** (aproximadamente 107 ms).
- Repetição/upsert dos mesmos 50: **17,656 ms** (aproximadamente 18 ms), zero novos e zero atualizados.
- Medição inclui comparação, transação, trigger e commit. A repetição sem alterações não mede atualização de 50 objetos modificados; esse caso é validado funcionalmente por teste de upsert, sem benchmark específico.
- Abaixo de 2 segundos: não foi implementado upsert em duas fases.

Artefato completo: [benchmark50.json](docs/evidence/benchmark50.json). O EXPLAIN desse banco de apenas 50 linhas preferiu Seq Scan; não foi forçado outro plano.

## EXPLAIN da consulta por UF

Saída original, após ANALYZE no banco principal com 67 registros. Planner padrão, sem desativar scans sequenciais.

```sql
-- Captured 2026-12-03 after ANALYZE licitacoes; PostgreSQL16, 67 real AM rows
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, objeto, data_publicacao
FROM licitacoes
WHERE uf = 'AM'
ORDER BY data_publicacao DESC, id DESC
LIMIT 20;
```

```text
Limit  (cost=0.14..9.60 rows=20 width=194) (actual time=0.012..0.023 rows=20 loops=1)
  Buffers: shared hit=22
  ->  Index Scan using ix_licitacoes_uf_publicacao on licitacoes  (cost=0.14..31.81 rows=67 width=194) (actual time=0.011..0.021 rows=20 loops=1)
        Index Cond: (uf = 'AM'::bpchar)
        Buffers: shared hit=22
Planning:
  Buffers: shared hit=137
Planning Time: 0.256 ms
Execution Time: 0.031 ms

```

Índice observado: `ix_licitacoes_uf_publicacao`; execução de 0,031 ms para 20 resultados. A amostra é pequena e não comprova desempenho em escala nem uso do GIN em busca textual. EXPLAIN de busca textual pura está pendente da etapa de busca.

## Saúde do ingestor

Resposta real do backend, que consulta `/health` no ingestor:

```json
{
  "ingestor": {
    "healthy": true,
    "ultima_atualizacao": "2026-12-03T15:53:40.145719+00:00",
    "executando": 0,
    "uf": "AM"
  },
  "por_uf": [
    {
      "uf": "AM",
      "status": "sucesso",
      "erro": null,
      "iniciado_em": "2026-12-03T15:48:32.704737+00:00",
      "finalizado_em": "2026-12-03T15:53:40.145719+00:00"
    }
  ]
}
```

Critério implementado: sucesso para a UF configurada há menos de 26 horas. Sem sucesso ou com banco indisponível: HTTP 503. Uma execução em andamento não transforma o status em sucesso. A saúde deve ser consultada de novo em outra sessão; este snapshot não permanece válido indefinidamente. Agendador está desativado nesta prova (`SCHEDULER_ENABLED=false`).

## Outros checks executados

- Postgres 16: Alembic revisão 003; 5.571 municípios e 13 modalidades; duas entradas de versão/SHA-256 em seed_metadata.
- Build frontend: `docker run --rm licitaportal-novo-frontend npm run build` passou (TypeScript + Vite 6.4.6).
- `docker compose config --quiet` e `git diff --check` passaram.
- Quatro serviços ativos: Postgres/backend/ingestor saudáveis; frontend respondeu HTTP 200. Proxy `/api` do Vite retornou o status real do backend.
- Build padrão dentro do Cloud encontrou CA do proxy ausente. Build com segredo BuildKit e mount de CA funcionou sem desabilitar TLS. STATUS.md registra como reproduzir e a pendência de reinício das imagens finais.

## Limite descoberto na revisão (histórico; corrigido no fechamento)

A revisão parcial encontrou possibilidade de sucesso parcial silencioso se uma página posterior retornar 204 ou se a página final estiver vazia, porque o teste de término precede a validação de página vazia. Os 17 testes passando não cobrem essa sequência; não usar o resultado da suite como prova de que ela está tratada. Ver STATUS.md para reprodução e pendência. Não foram alterados código nem serviços depois da ordem de parar.


## Fechamento — 03/12/2026

Base confirmada por `git log -1`: c3aed5e3ca516a0f0a6afb2fecc20e39c9b978f7. Antes da limpeza, leitura no banco principal confirmou 67 linhas / 67 controles PNCP distintos.

Regressão reproduzida com Postgres 16 dedicado e respostas HTTP simuladas, reutilizando objeto do snapshot real e introduzindo NULL e duplicatas controladas. Contra ingestion.py de c3aed5e, `TEST_POSTGRES=1 DATABASE_URL=.../licitaportal_test PYTHONPATH=backend .venv/bin/python -m pytest backend/tests/test_pagination.py -q` resultou em **3 failed, 5 passed**: HTTP 204 posterior, página final vazia e total reduzido marcavam sucesso indevido. Saída completa em [regressao-antes.txt](docs/evidence/fechamento-etapa1/regressao-antes.txt).

Correção retém o total de páginas observado por modalidade, rejeita divergências e páginas vazias após anunciar resultados antes de persistir a página inválida. Preserva páginas já confirmadas, registra erro e libera lock. Primeira consulta sem resultados/204 continua válida. Duas páginas completas terminam sem pedir terceira. NULL permanece NULL e controles duplicados não criam novas linhas.

Ordenação/OFFSET: consultas SQL no banco dedicado com objetos do snapshot e valores controlados 0,0,1,1,NULL,NULL. Asc e desc, desempate UUID na mesma direção, NULLS LAST, LIMIT 2 e offsets 0–7 (antes, sobre e após fronteiras e total). São testes do contrato SQL; não há endpoint de busca implementado nesta etapa.

Suite completa: `DATABASE_URL=postgresql+psycopg://licitaportal:licitaportal-local@localhost:5433/licitaportal_test TEST_POSTGRES=1 PYTHONPATH=backend .venv/bin/python -m pytest -q`: **25 passed, 1 warning, zero skipped**. Warning histórico Starlette/TestClient. Saída em [testes.txt](docs/evidence/fechamento-etapa1/testes.txt). `docker compose exec -T frontend npm run build` passou TypeScript e Vite. Alembic 003/head, municípios 5.571 e modalidades 13 confirmados após recriação.

`docker compose down -v` executado por autorização explícita desta sessão. `docker compose up --build -d` falhou por CA do proxy (CERTIFICATE_VERIFY_FAILED no pip). Build e subida concluídos com segredo BuildKit de CA e override temporário, mantendo TLS. Recorrência e reprodução documentadas em AGENTS.md. Nenhum certificado/token versionado. Quatro serviços recriados; backend e frontend HTTP 200. Banco vazio inicialmente: ingestor HTTP 503/healthy false e `/api/ingestao/status` refletiu `healthy:false`, sem jobs. Ingestão real iniciada pelo endpoint administrativo, não por inserção artificial de sucesso.


Smoke final: job `82432d64-d915-4071-aa2d-2018e5232cde`, AM/01-12-2025, 13 modalidades/páginas, 67 lidos/novos e zero atualizados, sucesso sem erro em 251,947s. Banco reconstruído: 67 linhas/67 controles distintos. Health interno 200/healthy true e backend refletiu healthy true, mesmo timestamp de sucesso, executando 0. Respostas inicial/final em [docker-smoke.txt](docs/evidence/fechamento-etapa1/docker-smoke.txt). Imagens backend `ed37696fff10`, ingestor `3f46abfb9f20`, frontend `3af79ef2366d`; fonte ingestion.py nos dois containers corresponde ao SHA-256 local `43002eb76f4b611e17213de1a9df1d0b7c9ecc37b91b734188f013d8ffb6ec18`. Etapa 1 fechada; Etapa 2 não iniciada. Scheduler por relógio e reprodução fora do proxy continuam não testados.
