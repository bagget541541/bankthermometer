"""数据库连接与引擎管理。"""

from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from bank_thermometer.config.settings import get_settings


def get_database_url() -> str:
    s = get_settings()
    if s.get("db_url"):
        return s["db_url"]
    return (
        f"postgresql+psycopg2://{s['db_user']}:{s['db_password']}"
        f"@{s['db_host']}:{s['db_port']}/{s['db_name']}"
    )


def get_engine() -> Engine:
    url = get_database_url()
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


def get_session_factory(engine: Engine | None = None) -> sessionmaker:
    if engine is None:
        engine = get_engine()
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


@contextmanager
def session_scope(engine: Engine | None = None) -> Session:
    """事务范围：提交成功自动 commit，异常回滚（见工程设计 17.2）。"""
    if engine is None:
        engine = get_engine()
    session = get_session_factory(engine)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
