from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""CREATE TABLE licitacoes (
    id uuid PRIMARY KEY, numero_controle_pncp text NOT NULL UNIQUE,
    objeto text NOT NULL, uf char(2) NOT NULL, codigo_municipio_ibge integer,
    municipio_nome text, orgao_cnpj text, orgao_nome text,
    modalidade_codigo integer NOT NULL, modalidade_nome text,
    valor_total_estimado numeric, data_publicacao date NOT NULL,
    data_abertura_proposta date, data_encerramento_proposta date,
    abertura_original timestamptz, encerramento_original timestamptz,
    link_pncp text, criado_em timestamptz NOT NULL DEFAULT now(),
    atualizado_em timestamptz NOT NULL DEFAULT now(),
    objeto_normalizado text NOT NULL DEFAULT '', search_vector tsvector)""")
    for field in (
        "uf",
        "codigo_municipio_ibge",
        "modalidade_codigo",
        "valor_total_estimado",
        "data_publicacao",
        "data_abertura_proposta",
    ):
        op.execute(f"CREATE INDEX ix_licitacoes_{field} ON licitacoes({field})")
    op.execute(
        "CREATE INDEX ix_licitacoes_uf_publicacao ON licitacoes(uf,data_publicacao DESC,id DESC)"
    )
    op.execute(
        "CREATE INDEX ix_licitacoes_search ON licitacoes USING gin(search_vector)"
    )
    op.execute(
        "CREATE INDEX ix_licitacoes_trgm ON licitacoes USING gin(objeto_normalizado gin_trgm_ops)"
    )
    op.execute("""CREATE FUNCTION update_licitacao_search() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      NEW.objeto_normalizado := lower(public.unaccent(NEW.objeto));
      NEW.search_vector := to_tsvector('portuguese'::regconfig, NEW.objeto_normalizado);
      RETURN NEW;
    END $$""")
    op.execute(
        "CREATE TRIGGER licitacao_search BEFORE INSERT OR UPDATE OF objeto ON licitacoes FOR EACH ROW EXECUTE FUNCTION update_licitacao_search()"
    )


def downgrade():
    op.execute("DROP TABLE licitacoes")
    op.execute("DROP FUNCTION update_licitacao_search()")
