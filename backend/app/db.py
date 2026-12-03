from sqlalchemy import MetaData, Table, create_engine

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
metadata = MetaData()


def table(name):
    return Table(name, metadata, autoload_with=engine, extend_existing=True)
