# Licitaportal Etapa 1 — desenho aprovado

O portal substitui proxy em tempo real por ingestão PNCP e busca no Postgres 16. Escopo desta etapa: base React/Vite/TypeScript/Tailwind, FastAPI/SQLAlchemy/Alembic, três migrations, seeds oficiais versionados/checksummed e ingestão real de uma UF como prova de conceito. API de busca, todas as UFs em operação, reconciliação e filtros de UI pertencem às próximas etapas.

Ingestor separado com APScheduler opt-in foi escolhido em vez de scheduler no backend para evitar duplicação com workers/reload. Endpoint manual autentica por header e delega ao HTTP interno autenticado, retornando 202/job_id/status_url. Advisory lock global do Postgres impede sobreposição entre processos; páginas usam transações independentes. Jobs e métricas são persistidos; reinício marca execução interrompida, sem prometer retomada automática.

Trigger mantém objeto normalizado/unaccent e tsvector português, com GIN; alternativa de coluna gerada não foi adotada devido à mutabilidade de unaccent. Upsert pela chave PNCP preserva NULLs e criado_em, atualiza somente conteúdo alterado. Medir duração real por página; acima de 2s/50 registros avaliar duas fases.

Seeds não dependem da rede no build. Municípios snapshot IBGE e modalidades tabela oficial PNCP, versão/hash no banco. Compose exige PG 16, backend migra no boot, ingestor restart unless-stopped e health <26h desde último sucesso; backend consulta health real. Sem sucesso inicial, health 503 é esperado.

Próximas etapas: paginação OFFSET com id na mesma direção, keyset acima~100k; EXPLAIN ANALYZE busca textual sem UF comprovar GIN antes de fechar Etapa 3. Reconciliação antiga necessária: janela publicação 48h não garante detectar alterações históricas. Sem auth de usuário, alertas, CNAE ou motor de oportunidade nesta fase.
