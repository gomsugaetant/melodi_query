from __future__ import annotations

from typing import Any
from sqlalchemy import text
from core.prefix_table import PrefixTable
from ..config import SENSITIVE_TABLES_BLACKLIST


class SchemaService:
    """
    Introspects database tables and columns grouped by MELODI module prefix.
    Supports both PostgreSQL (information_schema) and SQLite (sqlite_master / PRAGMA).
    """

    CACHE_KEY = "melodi_query_schema_snapshot"

    def __init__(self, module_or_app: Any):
        self.app = getattr(module_or_app, "app", module_or_app)

    async def get_schema(self, force_refresh: bool = False) -> dict[str, Any]:
        cache = getattr(self.app, "cache", None)
        if not force_refresh and cache is not None:
            cached = cache.get(self.CACHE_KEY)
            if cached:
                return cached

        db_url = str(self.app.config.get_db_url() or "").lower()
        is_sqlite = "sqlite" in db_url

        if is_sqlite:
            tables = await self._introspect_sqlite()
        else:
            tables = await self._introspect_postgres()

        # Filter out blacklisted sensitive tables
        filtered_tables = [
            t for t in tables if not self._is_table_blacklisted(t["table_name"])
        ]

        # Group by MELODI module prefix
        prefix_map = self._build_prefix_map()
        for tbl in filtered_tables:
            tbl["module_name"] = self._resolve_module_name(tbl["table_name"], prefix_map)

        payload = {
            "tables": filtered_tables,
            "total_tables": len(filtered_tables),
            "dialect": "sqlite" if is_sqlite else "postgresql",
        }

        if cache is not None:
            cache.set(self.CACHE_KEY, payload, ttl=120)

        return payload

    async def _introspect_postgres(self) -> list[dict[str, Any]]:
        sql = text(
            """
            SELECT
                c.table_name,
                c.column_name,
                c.data_type,
                c.is_nullable,
                c.ordinal_position
            FROM information_schema.columns c
            JOIN information_schema.tables t
              ON t.table_schema = c.table_schema
             AND t.table_name = c.table_name
            WHERE c.table_schema = 'public'
              AND t.table_type IN ('BASE TABLE', 'VIEW')
            ORDER BY c.table_name, c.ordinal_position
            """
        )
        async with self.app.db.get_session() as session:
            result = await session.execute(sql)
            rows = [dict(r._mapping) for r in result]

        grouped: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            tname = r["table_name"]
            grouped.setdefault(tname, []).append(
                {
                    "name": r["column_name"],
                    "type": r["data_type"],
                    "nullable": r["is_nullable"] == "YES",
                }
            )

        return [
            {"table_name": tname, "columns": cols, "module_name": "other"}
            for tname, cols in grouped.items()
        ]

    async def _introspect_sqlite(self) -> list[dict[str, Any]]:
        tables_sql = text(
            """
            SELECT name AS table_name
            FROM sqlite_master
            WHERE type IN ('table', 'view')
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        )
        results: list[dict[str, Any]] = []
        async with self.app.db.get_session() as session:
            tbl_res = await session.execute(tables_sql)
            table_names = [r._mapping["table_name"] for r in tbl_res]

            for tname in table_names:
                safe_tname = tname.replace('"', '""')
                cols_res = await session.execute(text(f'PRAGMA table_info("{safe_tname}")'))
                cols = [
                    {
                        "name": c._mapping["name"],
                        "type": c._mapping["type"] or "TEXT",
                        "nullable": not bool(c._mapping["notnull"]),
                    }
                    for c in cols_res
                ]
                results.append(
                    {"table_name": tname, "columns": cols, "module_name": "other"}
                )
        return results

    @staticmethod
    def _is_table_blacklisted(table_name: str) -> bool:
        t_low = table_name.lower()
        for blocked in SENSITIVE_TABLES_BLACKLIST:
            b_low = blocked.lower()
            if t_low == b_low or t_low.endswith(f"_{b_low}"):
                return True
        return False

    @staticmethod
    def _build_prefix_map() -> list[tuple[str, str]]:
        try:
            pt = PrefixTable()
            # Sort longest prefix first so more specific prefixes match before shorter ones
            return sorted(pt.prefixs.items(), key=lambda x: len(x[1]), reverse=True)
        except Exception:
            return []

    @staticmethod
    def _resolve_module_name(table_name: str, prefix_map: list[tuple[str, str]]) -> str:
        for mod_name, prefix in prefix_map:
            if prefix and table_name.startswith(prefix):
                return mod_name
        return "other"
