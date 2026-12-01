"""Asynchronous PostgreSQL engine construction."""

from sqlalchemy import event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from zentronic.core.config import Settings


_RESTRICTED_ROLE_SQL = """
SELECT current_user = session_user
   AND NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)
   AND NOT pg_has_role(session_user, 'pg_read_all_data', 'MEMBER')
   AND NOT pg_has_role(session_user, 'pg_write_all_data', 'MEMBER')
   AND NOT has_schema_privilege(session_user, 'public', 'CREATE')
   AND NOT EXISTS (
       SELECT 1 FROM pg_catalog.pg_database
       WHERE datname = current_database()
         AND pg_has_role(session_user, datdba, 'MEMBER')
   )
   AND NOT EXISTS (
       SELECT 1
       FROM pg_catalog.pg_class AS relation
       JOIN pg_catalog.pg_namespace AS namespace ON namespace.oid = relation.relnamespace
       WHERE namespace.nspname = 'public'
         AND relation.relkind IN ('r', 'p')
         AND pg_has_role(session_user, relation.relowner, 'MEMBER')
   )
FROM pg_catalog.pg_roles
WHERE rolname = session_user
"""


def _require_restricted_role(connection: DBAPIConnection, _record: ConnectionPoolEntry) -> None:
    cursor = connection.cursor()
    try:
        cursor.execute(_RESTRICTED_ROLE_SQL)
        row = cursor.fetchone()
    finally:
        cursor.close()
        connection.rollback()
    if row is None or row[0] is not True:
        raise RuntimeError("Application database login must use a restricted runtime role")


def create_database_engine(settings: Settings) -> AsyncEngine:
    """Create the process-owned database engine.

    Enable pool pre-ping and apply the configured connection limits. The caller
    owns engine disposal; constructing the engine does not establish readiness.
    Physical connections in deployed environments reject privileged logins.

    Args:
        settings: Database URL and connection-pool configuration.

    Returns:
        Asynchronous SQLAlchemy engine for the application database.

    """

    engine = create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
    )
    if settings.environment != "test":
        event.listen(engine.sync_engine, "connect", _require_restricted_role)
    return engine
