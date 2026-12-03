from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")
    op.execute(
        "CREATE TABLE modalidades (codigo integer PRIMARY KEY, nome text NOT NULL)"
    )
    op.execute(
        "CREATE TABLE municipios_ibge (codigo_ibge integer PRIMARY KEY, nome text NOT NULL, uf char(2) NOT NULL)"
    )
    op.execute("CREATE INDEX ix_municipios_uf_nome ON municipios_ibge(uf,nome)")
    op.execute(
        "CREATE TABLE seed_metadata (nome text PRIMARY KEY, versao text NOT NULL, checksum text NOT NULL, aplicado_em timestamptz NOT NULL DEFAULT now())"
    )


def downgrade():
    op.execute("DROP TABLE seed_metadata, municipios_ibge, modalidades")
