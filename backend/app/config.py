from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://licitaportal:licitaportal-local@localhost:5433/licitaportal"
    pncp_base_url: str = "https://pncp.gov.br/api/consulta/v1"
    admin_token: str = ""
    internal_token: str = ""
    ingestor_url: str = "http://ingestor:8010"
    ingest_uf: str = "AC"
    ingest_hour: int = 3
    ingest_timezone: str = "America/Manaus"
    scheduler_enabled: bool = False


settings = Settings()
