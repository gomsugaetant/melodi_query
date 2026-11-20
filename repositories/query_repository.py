from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any
from sqlalchemy import select, or_, desc, func
from modules.melodi_query.models.query_model import SavedQueryModel, QueryAuditLogModel


class QueryRepository:
    def __init__(self, module_or_app: Any):
        self.app = getattr(module_or_app, "app", module_or_app)

    async def list_saved_queries(
        self,
        user_id: str | None = None,
        search: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        async with self.app.db.get_session() as session:
            stmt = select(SavedQueryModel)
            if user_id:
                stmt = stmt.where(
                    or_(
                        SavedQueryModel.created_by_user_id == user_id,
                        SavedQueryModel.is_shared.is_(True),
                    )
                )
            else:
                stmt = stmt.where(SavedQueryModel.is_shared.is_(True))

            if search:
                pattern = f"%{search.strip()}%"
                stmt = stmt.where(
                    or_(
                        SavedQueryModel.title.ilike(pattern),
                        SavedQueryModel.description.ilike(pattern),
                    )
                )

            stmt = stmt.order_by(desc(SavedQueryModel.updated_at)).limit(limit)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [self._serialize_saved_query(r) for r in rows]

    async def get_saved_query(self, query_id: str) -> dict[str, Any] | None:
        async with self.app.db.get_session() as session:
            stmt = select(SavedQueryModel).where(SavedQueryModel.id == query_id)
            result = await session.execute(stmt)
            row = result.scalar_one_or_none()
            return self._serialize_saved_query(row) if row else None

    async def create_saved_query(self, data: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now()
        record = SavedQueryModel(
            id=data.get("id") or f"qry_{uuid.uuid4().hex[:16]}",
            title=data["title"],
            description=data.get("description") or "",
            sql_text=data["sql_text"],
            parameters_schema=data.get("parameters_schema") or [],
            is_shared=bool(data.get("is_shared", False)),
            tags=data.get("tags") or [],
            created_by_user_id=data.get("created_by_user_id"),
            created_at=now,
            updated_at=now,
        )
        async with self.app.db.get_session() as session:
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return self._serialize_saved_query(record)

    async def update_saved_query(self, query_id: str, data: dict[str, Any]) -> dict[str, Any] | None:
        async with self.app.db.get_session() as session:
            stmt = select(SavedQueryModel).where(SavedQueryModel.id == query_id)
            result = await session.execute(stmt)
            record = result.scalar_one_or_none()
            if not record:
                return None

            for field in ("title", "description", "sql_text", "parameters_schema", "tags"):
                if field in data and data[field] is not None:
                    setattr(record, field, data[field])
            if "is_shared" in data:
                record.is_shared = bool(data["is_shared"])
            record.updated_at = datetime.now()

            await session.commit()
            await session.refresh(record)
            return self._serialize_saved_query(record)

    async def delete_saved_query(self, query_id: str) -> bool:
        async with self.app.db.get_session() as session:
            stmt = select(SavedQueryModel).where(SavedQueryModel.id == query_id)
            result = await session.execute(stmt)
            record = result.scalar_one_or_none()
            if not record:
                return False
            await session.delete(record)
            await session.commit()
            return True

    async def log_execution(self, data: dict[str, Any]) -> dict[str, Any]:
        record = QueryAuditLogModel(
            id=f"log_{uuid.uuid4().hex[:16]}",
            user_id=data.get("user_id"),
            user_email=data.get("user_email"),
            sql_text=data.get("sql_text", ""),
            status=data.get("status", "success"),
            error_message=data.get("error_message"),
            row_count=int(data.get("row_count") or 0),
            execution_time_ms=int(data.get("execution_time_ms") or 0),
            executed_at=datetime.now(),
        )
        async with self.app.db.get_session() as session:
            session.add(record)
            await session.commit()
            return self._serialize_audit_log(record)

    async def list_audit_logs(
        self,
        user_id: str | None = None,
        status: str | None = None,
        page: int = 1,
        per_page: int = 50,
    ) -> dict[str, Any]:
        async with self.app.db.get_session() as session:
            stmt = select(QueryAuditLogModel)
            count_stmt = select(func.count(QueryAuditLogModel.id))

            if user_id:
                stmt = stmt.where(QueryAuditLogModel.user_id == user_id)
                count_stmt = count_stmt.where(QueryAuditLogModel.user_id == user_id)
            if status:
                stmt = stmt.where(QueryAuditLogModel.status == status)
                count_stmt = count_stmt.where(QueryAuditLogModel.status == status)

            total_res = await session.execute(count_stmt)
            total = int(total_res.scalar() or 0)

            offset = max(0, (page - 1) * per_page)
            stmt = stmt.order_by(desc(QueryAuditLogModel.executed_at)).offset(offset).limit(per_page)
            res = await session.execute(stmt)
            items = [self._serialize_audit_log(r) for r in res.scalars().all()]
            total_pages = max(1, (total + per_page - 1) // per_page)
            return {
                "items": items,
                "total": total,
                "page": page,
                "per_page": per_page,
                "total_pages": total_pages,
            }

    @staticmethod
    def _serialize_saved_query(row: SavedQueryModel) -> dict[str, Any]:
        return {
            "id": row.id,
            "title": row.title,
            "description": row.description or "",
            "sql_text": row.sql_text,
            "parameters_schema": row.parameters_schema or [],
            "is_shared": bool(row.is_shared),
            "tags": row.tags or [],
            "created_by_user_id": row.created_by_user_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }

    @staticmethod
    def _serialize_audit_log(row: QueryAuditLogModel) -> dict[str, Any]:
        return {
            "id": row.id,
            "user_id": row.user_id,
            "user_email": row.user_email,
            "sql_text": row.sql_text,
            "status": row.status,
            "error_message": row.error_message,
            "row_count": row.row_count,
            "execution_time_ms": row.execution_time_ms,
            "executed_at": row.executed_at.isoformat() if row.executed_at else None,
        }
