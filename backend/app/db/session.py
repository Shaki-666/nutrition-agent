from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import database_url


@lru_cache
def engine():
    return create_engine(database_url(), pool_pre_ping=True, hide_parameters=True)


def get_session():
    with sessionmaker(engine(), class_=Session)() as session:
        yield session
