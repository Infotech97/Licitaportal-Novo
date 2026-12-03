from alembic import op

revision = '004'
down_revision = '003'


def upgrade():
    op.execute('''CREATE TABLE ingestao_tarefas (
        id uuid PRIMARY KEY, job_id uuid NOT NULL REFERENCES ingestao_log(id) ON DELETE CASCADE,
        fonte text NOT NULL DEFAULT 'PNCP', uf char(2) NOT NULL,
        modalidade integer NOT NULL, pagina integer NOT NULL CHECK(pagina > 0),
        tentativa integer NOT NULL CHECK(tentativa > 0),
        estado text NOT NULL CHECK(estado IN ('executando','recebida','retry','sucesso','erro','interrompida')),
        proxima_tentativa_em timestamptz, erro_tipo text, http_status integer,
        iniciado_em timestamptz NOT NULL DEFAULT now(), finalizado_em timestamptz,
        request jsonb NOT NULL, response jsonb,
        UNIQUE(job_id,modalidade,pagina,tentativa))''')
    op.execute('CREATE INDEX ix_tarefas_job_estado ON ingestao_tarefas(job_id,estado)')


def downgrade():
    op.execute('DROP TABLE ingestao_tarefas')
