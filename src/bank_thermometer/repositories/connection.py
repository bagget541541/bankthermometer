"""数据库连接与引擎管理。"""

from functools import lru_cache
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from bank_thermometer.config.settings import get_settings


def get_database_url() -> str:
    s = get_settings()
    if s.get("db_url"):
        return s["db_url"]
    # 用 URL.create 自动做百分号编码，避免密码含 @:/# 时解析错位（审查 #26）
    from sqlalchemy.engine import URL

    return URL.create(
        "postgresql+psycopg2",
        username=s["db_user"],
        password=s["db_password"],
        host=s["db_host"],
        port=s["db_port"],
        database=s["db_name"],
    ).render_as_string(hide_password=False)


@lru_cache(maxsize=4)
def _build_engine(url: str) -> Engine:
    """按 URL 缓存引擎，保证进程内每个 URL 只有一个连接池（审查 #10）。"""
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


def get_engine() -> Engine:
    return _build_engine(get_database_url())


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
