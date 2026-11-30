from alembic import context
from sqlalchemy import create_engine, pool

from libs.messenger_common.repositories import metadata
from libs.messenger_common.settings import Settings

url = Settings().database_connection()

if context.is_offline_mode():
    context.configure(url=url, target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
