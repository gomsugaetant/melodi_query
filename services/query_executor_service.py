from __future__ import annotations

import time
import uuid
from datetime import date, datetime, time as dt_time
from decimal import Decimal
from typing import Any
from sqlalchemy import text
from core.orm import create_async_engine, AsyncSession
from ..config import READONLY_DB_URL, SENSITIVE_COLUMNS_BLACKLIST, STATEMENT_TIMEOUT_MS
from ..repositories.query_repository import QueryRepository
from .sql_guard import SqlGuardService, SqlValidationError


class QueryExecutorService:
    """
    Executes validated read-only SQL queries inside a DB-enforced READ ONLY
    transaction with statement timeout, sensitive column masking, and audit logging.
    """

    _readonly_engine = None

    def __init__(self, module_or_app: Any):
        self.app = getattr(module_or_app, "app", module_or_app)
        self.repo = QueryRepository(module_or_app)

    def _get_readonly_session(self) -> tuple[AsyncSession, bool]:
        """Returns (AsyncSession, is_sqlite)."""
        if READONLY_DB_URL:
            url = READONLY_DB_URL
            if url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://")
            if QueryExecutorService._readonly_engine is None:
                if "sqlite" in url:
                    QueryExecutorService._readonly_engine = create_async_engine(
                        url, connect_args={"check_same_thread": False}
                    )
                else:
                    QueryExecutorService._readonly_engine = create_async_engine(url)
            return AsyncSession(QueryExecutorService._readonly_engine, expire_on_commit=False), ("sqlite" in url.lower())

        db_url = str(self.app.config.get_db_url() or "").lower()
        return self.app.db.get_session(), ("sqlite" in db_url)

    async def execute_query(
        self,
        raw_sql: str,
        params: dict[str, Any] | None = None,
        limit: int | None = None,
        user_id: str | None = None,
        user_email: str | None = None,
        log_audit: bool = True,
    ) -> dict[str, Any]:
        started_at = time.perf_counter()
        params = params or {}

        # 1. Lexical & structural read-only validation
        try:
            validated = SqlGuardService.validate(raw_sql, requested_limit=limit)
        except SqlValidationError as exc:
            elapsed_ms = int((time.perf_counter() - started_at) * 1000)
            if log_audit:
                await self._safe_audit_log(
                    user_id=user_id,
                    user_email=user_email,
                    sql_text=raw_sql or "",
                    status="blocked",
                    error_message=str(exc),
                    row_count=0,
                    execution_time_ms=elapsed_ms,
                )
            raise

        # Ensure all required :param placeholders have values
        bound_params = {k: params.get(k) for k in validated.parameters}

        # 2. Execute inside a DB-enforced read-only transaction
        session, is_sqlite = self._get_readonly_session()
        try:
            async with session:
                if is_sqlite:
                    await session.execute(text("PRAGMA query_only = ON"))
                    try:
                        res = await session.execute(text(validated.wrapped_sql), bound_params)
                        raw_rows = [dict(row._mapping) for row in res]
                    finally:
                        await session.execute(text("PRAGMA query_only = OFF"))
                else:
                    async with session.begin():
                        await session.execute(text("SET TRANSACTION READ ONLY"))
                        await session.execute(
                            text(f"SET LOCAL statement_timeout = '{int(STATEMENT_TIMEOUT_MS)}'")
                        )
                        res = await session.execute(text(validated.wrapped_sql), bound_params)
                        raw_rows = [dict(row._mapping) for row in res]

            columns = list(raw_rows[0].keys()) if raw_rows else []
            masked_rows = self._mask_and_serialize_rows(raw_rows, columns)
            elapsed_ms = int((time.perf_counter() - started_at) * 1000)

            if log_audit:
                await self._safe_audit_log(
                    user_id=user_id,
                    user_email=user_email,
                    sql_text=validated.clean_sql,
                    status="success",
                    error_message=None,
                    row_count=len(masked_rows),
                    execution_time_ms=elapsed_ms,
                )

            return {
                "columns": columns,
                "rows": masked_rows,
                "row_count": len(masked_rows),
                "limit": validated.limit,
                "truncated": len(masked_rows) >= validated.limit,
                "execution_time_ms": elapsed_ms,
                "parameters": validated.parameters,
            }
        except SqlValidationError:
            raise
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started_at) * 1000)
            if log_audit:
                await self._safe_audit_log(
                    user_id=user_id,
                    user_email=user_email,
                    sql_text=validated.clean_sql,
                    status="error",
                    error_message=str(exc),
                    row_count=0,
                    execution_time_ms=elapsed_ms,
                )
            raise

    async def _safe_audit_log(self, **kwargs: Any) -> None:
        try:
            await self.repo.log_execution(kwargs)
        except Exception:
            # Audit logging failure should not crash query response
            pass

    @classmethod
    def _mask_and_serialize_rows(
        cls, rows: list[dict[str, Any]], columns: list[str]
    ) -> list[dict[str, Any]]:
        sensitive_cols = {
            col for col in columns if cls._is_sensitive_column(col)
        }
        serialized: list[dict[str, Any]] = []
        for row in rows:
            clean_row: dict[str, Any] = {}
            for col in columns:
                if col in sensitive_cols:
                    clean_row[col] = "***"
                else:
                    clean_row[col] = cls._serialize_value(row.get(col))
            serialized.append(clean_row)
        return serialized

    @staticmethod
    def _is_sensitive_column(col_name: str) -> bool:
        low = col_name.lower()
        return any(pattern in low for pattern in SENSITIVE_COLUMNS_BLACKLIST)

    @staticmethod
    def _serialize_value(val: Any) -> Any:
        if val is None or isinstance(val, (bool, int, float, str)):
            return val
        if isinstance(val, (datetime, date, dt_time)):
            return val.isoformat()
        if isinstance(val, Decimal):
            return float(val)
        if isinstance(val, uuid.UUID):
            return str(val)
        if isinstance(val, (bytes, bytearray)):
            return f"<bytes:{len(val)}>"
        if isinstance(val, (list, dict)):
            return val
        return str(val)
