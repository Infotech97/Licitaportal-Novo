from typing import Literal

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

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""
    smtp_tls: Literal["starttls", "ssl", "plain"] = "starttls"


settings = Settings()
