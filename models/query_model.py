from __future__ import annotations

from datetime import datetime
from sqlalchemy import Text, Integer, Boolean, JSON, Index
from core.orm.model import BaseModel, Mapped, mapped_column, String, DateTime
from ..config import QueryTables


class SavedQueryModel(BaseModel):
    __tablename__ = QueryTables.SAVED_QUERIES

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    sql_text: Mapped[str] = mapped_column(Text, nullable=False)
    parameters_schema: Mapped[list | dict] = mapped_column(JSON, nullable=True)
    is_shared: Mapped[bool] = mapped_column(Boolean, default=False)
    tags: Mapped[list] = mapped_column(JSON, nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    __table_args__ = (
        Index(
            f"ix_{QueryTables.SAVED_QUERIES}_user_shared",
            "created_by_user_id",
            "is_shared",
        ),
    )


class QueryAuditLogModel(BaseModel):
    __tablename__ = QueryTables.AUDIT_LOGS

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(100), nullable=True)
    user_email: Mapped[str] = mapped_column(String(255), nullable=True)
    sql_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="success")  # success | blocked | error
    error_message: Mapped[str] = mapped_column(Text, nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    execution_time_ms: Mapped[int] = mapped_column(Integer, default=0)
    executed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        Index(
            f"ix_{QueryTables.AUDIT_LOGS}_user_date",
            "user_id",
            "executed_at",
        ),
    )
