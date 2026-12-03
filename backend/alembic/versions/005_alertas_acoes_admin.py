from alembic import op

revision = '005'
down_revision = '004'


def upgrade():
    op.execute('''CREATE TABLE alertas_admin (
        id uuid PRIMARY KEY, tarefa_id uuid REFERENCES ingestao_tarefas(id) ON DELETE SET NULL,
        fonte text NOT NULL, uf char(2) NOT NULL, erro_tipo text NOT NULL,
        severidade text NOT NULL CHECK(severidade IN ('info','warning','critical')),
        primeira_ocorrencia timestamptz NOT NULL DEFAULT now(),
        ultima_ocorrencia timestamptz NOT NULL DEFAULT now(), contagem integer NOT NULL DEFAULT 1,
        estado text NOT NULL DEFAULT 'aberto',
        status_notificacao text NOT NULL DEFAULT 'pendente'
            CHECK(status_notificacao IN ('pendente','notificado','falha_envio')),
        tentativas_envio integer NOT NULL DEFAULT 0, ultima_tentativa_em timestamptz,
        ultimo_envio_em timestamptz, erro_envio text,
        UNIQUE(fonte,uf,erro_tipo))''')
    op.execute('''CREATE TABLE alertas_tarefas (
        tarefa_id uuid PRIMARY KEY REFERENCES ingestao_tarefas(id) ON DELETE CASCADE,
        alerta_id uuid NOT NULL REFERENCES alertas_admin(id) ON DELETE CASCADE)''')
    op.execute('''CREATE TABLE acoes_admin (
        id uuid PRIMARY KEY, operacao text NOT NULL, ator text NOT NULL,
        tarefa_id uuid REFERENCES ingestao_tarefas(id) ON DELETE SET NULL,
        alerta_id uuid REFERENCES alertas_admin(id) ON DELETE SET NULL,
        resultado text NOT NULL, criado_em timestamptz NOT NULL DEFAULT now(), justificativa text)''')
    op.execute('''CREATE TABLE notificacao_grupos (
        fonte text NOT NULL, erro_tipo text NOT NULL, ultimo_envio_em timestamptz,
        PRIMARY KEY(fonte,erro_tipo))''')


def downgrade():
    op.execute('DROP TABLE notificacao_grupos, acoes_admin, alertas_tarefas, alertas_admin')
