from __future__ import annotations

from typing import Any
from ..repositories.query_repository import QueryRepository
from .sql_guard import SqlGuardService


class SavedQueryService:
    """Manages saved analyst queries and execution audit logs."""

    def __init__(self, module_or_app: Any):
        self.repo = QueryRepository(module_or_app)

    async def list_saved(
        self, user_id: str | None = None, search: str | None = None
    ) -> list[dict[str, Any]]:
        return await self.repo.list_saved_queries(user_id=user_id, search=search)

    async def create_saved(
        self,
        title: str,
        sql_text: str,
        description: str = "",
        is_shared: bool = False,
        tags: list[str] | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        if not title or not title.strip():
            raise ValueError("Le titre de la requête est obligatoire.")
        validated = SqlGuardService.validate(sql_text)
        params_schema = [{"name": p, "default": ""} for p in validated.parameters]
        return await self.repo.create_saved_query(
            {
                "title": title.strip(),
                "description": description.strip() if description else "",
                "sql_text": validated.clean_sql,
                "parameters_schema": params_schema,
                "is_shared": is_shared,
                "tags": tags or [],
                "created_by_user_id": user_id,
            }
        )

    async def update_saved(
        self,
        query_id: str,
        data: dict[str, Any],
        user_id: str | None = None,
        is_sudo: bool = False,
    ) -> dict[str, Any] | None:
        existing = await self.repo.get_saved_query(query_id)
        if not existing:
            return None
        if not is_sudo and existing.get("created_by_user_id") not in (None, user_id):
            raise PermissionError("Vous ne pouvez modifier que vos propres requêtes.")

        update_payload = dict(data)
        if "sql_text" in update_payload and update_payload["sql_text"]:
            validated = SqlGuardService.validate(update_payload["sql_text"])
            update_payload["sql_text"] = validated.clean_sql
            update_payload["parameters_schema"] = [
                {"name": p, "default": ""} for p in validated.parameters
            ]
        return await self.repo.update_saved_query(query_id, update_payload)

    async def delete_saved(
        self,
        query_id: str,
        user_id: str | None = None,
        is_sudo: bool = False,
    ) -> bool:
        existing = await self.repo.get_saved_query(query_id)
        if not existing:
            return False
        if not is_sudo and existing.get("created_by_user_id") not in (None, user_id):
            raise PermissionError("Vous ne pouvez supprimer que vos propres requêtes.")
        return await self.repo.delete_saved_query(query_id)

    async def list_history(
        self,
        user_id: str | None = None,
        status: str | None = None,
        page: int = 1,
        per_page: int = 50,
    ) -> dict[str, Any]:
        return await self.repo.list_audit_logs(
            user_id=user_id, status=status, page=page, per_page=per_page
        )
