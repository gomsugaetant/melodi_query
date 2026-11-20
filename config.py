from __future__ import annotations

import os
from core import get_prefix_table
from core.db.base_module_tables import BaseModuleTables

MODULE_NAME = "melodi_query"
PREFIX_TABLE = get_prefix_table(MODULE_NAME)


class QueryTables(BaseModuleTables):
    SAVED_QUERIES = f"{PREFIX_TABLE}saved_queries"
    AUDIT_LOGS = f"{PREFIX_TABLE}audit_logs"


DEFAULT_ROW_LIMIT = 500
MAX_ROW_LIMIT = 5000
STATEMENT_TIMEOUT_MS = 10000

# Optional dedicated read-only PostgreSQL URL (e.g. postgresql+asyncpg://ro_user:pass@host/db)
READONLY_DB_URL = os.environ.get("MELODI_QUERY_READONLY_DB_URL", "").strip()

# Tables excluded from schema explorer and direct SQL queries by default
SENSITIVE_TABLES_BLACKLIST = {
    "sessions",
    "user_sessions",
    "tokens",
    "refresh_tokens",
    "api_keys",
    "secrets",
    "password_resets",
}

# Column substrings whose values are masked in query output (case-insensitive)
SENSITIVE_COLUMNS_BLACKLIST = (
    "password",
    "password_hash",
    "hashed_password",
    "secret",
    "secret_key",
    "private_key",
    "api_key",
    "access_token",
    "refresh_token",
    "jwt_secret",
)
