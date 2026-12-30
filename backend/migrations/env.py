from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from adeguard.config import get_settings
from adeguard.db.models import Base

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Tests pass their own URL; everything else uses the application settings.
url = config.attributes.get("database_url") or get_settings().database_url

with create_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
