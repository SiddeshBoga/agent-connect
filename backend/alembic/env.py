import asyncio
from logging.config import fileConfig
from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine
from app.core.config import settings
from app.models.entities import Base

config=context.config
if config.config_file_name: fileConfig(config.config_file_name)
target_metadata=Base.metadata

def run_migrations_offline():
    context.configure(url=settings.database_url, target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle":"named"}, compare_type=True)
    with context.begin_transaction(): context.run_migrations()

def do_run(connection):
    context.configure(connection=connection,target_metadata=target_metadata,compare_type=True)
    with context.begin_transaction(): context.run_migrations()

async def run_migrations_online():
    connectable=create_async_engine(settings.database_url,poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        # Let Alembic own the transaction. Executing SQL on this connection first
        # implicitly starts an outer transaction; closing it later rolls back all
        # migration DDL, including alembic_version.
        await connection.run_sync(do_run)
    await connectable.dispose()

if context.is_offline_mode(): run_migrations_offline()
else: asyncio.run(run_migrations_online())
