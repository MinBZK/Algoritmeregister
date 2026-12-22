import os
from logging.config import fileConfig

# nltk>=3.10 blocks any nltk-initiated import that resolves inside the current
# working directory. `backend/.venv` sits inside `backend/`, so every nltk
# dependency looks like a CWD hijack and alembic dies while importing the
# revision that pulls in the embedding model. Set before those imports happen;
# `setdefault` so an explicit value from the environment still wins.
os.environ.setdefault("NLTK_DISABLE_IMPORT_SECURITY", "1")

from sqlalchemy import engine_from_config, pool, text

from alembic import context
from app.db.database import Base
from common.database_url import get_database_url

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    configuration = config.get_section(config.config_ini_section)
    configuration["sqlalchemy.url"] = get_database_url()  # ty: ignore[invalid-assignment]
    connectable = engine_from_config(
        configuration,  # ty: ignore[invalid-argument-type]
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            # Transaction-scoped, not session-scoped: the connection runs through
            # the CNPG pooler, which may hand the session to another client.
            connection.execute(text("SELECT pg_advisory_xact_lock(hashtext('algreg-alembic'))"))
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
