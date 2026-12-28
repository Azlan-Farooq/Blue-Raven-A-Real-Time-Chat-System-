from alembic import context
from sqlalchemy import create_engine

from app.config import settings

cfg = settings()
if cfg.migration_database_url is None:
    raise RuntimeError("Set MIGRATION_DATABASE_URL to dedicated migrator credentials")
url = cfg.migration_database_url.get_secret_value()
if context.is_offline_mode():
    context.configure(url=url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
