from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""CREATE TABLE ingestao_log (
      id uuid PRIMARY KEY, uf char(2) NOT NULL, data_inicial date NOT NULL,
      data_final date NOT NULL, status text NOT NULL,
      modalidade_codigo integer, paginas_processadas integer NOT NULL DEFAULT 0,
      registros_lidos integer NOT NULL DEFAULT 0, registros_novos integer NOT NULL DEFAULT 0,
      registros_atualizados integer NOT NULL DEFAULT 0, erro text,
      iniciado_em timestamptz NOT NULL DEFAULT now(), finalizado_em timestamptz)""")
    op.execute(
        "CREATE INDEX ix_ingestao_uf_inicio ON ingestao_log(uf,iniciado_em DESC)"
    )
    op.execute(
        "CREATE TABLE ingestao_paginas (job_id uuid REFERENCES ingestao_log(id), modalidade integer, pagina integer, registros integer, duracao_ms numeric, PRIMARY KEY(job_id,modalidade,pagina))"
    )


def downgrade():
    op.execute("DROP TABLE ingestao_paginas, ingestao_log")
