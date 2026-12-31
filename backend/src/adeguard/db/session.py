from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from adeguard.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        # Cloud databases sleep when idle and sit behind a pooler that moves a client between
        # connections, so statements prepared on one may be missing on the next.
        pool_recycle=240,
        connect_args={"prepare_threshold": None},
    )


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
