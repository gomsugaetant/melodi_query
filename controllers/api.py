from __future__ import annotations

import json
from typing import Any
from core.routing import Request, Response
from core.routing.decorator import require_permission
from modules.melodi_query.services.schema_service import SchemaService
from modules.melodi_query.services.query_executor_service import QueryExecutorService
from modules.melodi_query.services.export_service import ExportService
from modules.melodi_query.services.saved_query_service import SavedQueryService
from modules.melodi_query.services.sql_guard import SqlValidationError


def _get_module(request: Request) -> Any:
    if hasattr(request.app, "module_manager"):
        mod = request.app.module_manager.get_module("melodi_query")
        if mod is not None:
            return mod
    return getattr(request, "module", None) or request.app


def _get_user_info(request: Request) -> tuple[str | None, str | None, bool]:
    user_raw = request.get_session("user_payload") or request.data_context.get("user_payload", None)
    if not user_raw:
        return None, None, False
    user = json.loads(user_raw) if isinstance(user_raw, str) else user_raw
    if not isinstance(user, dict):
        return None, None, False
    uid = user.get("user_id") or user.get("id")
    email = user.get("email") or user.get("username")
    is_sudo = bool(user.get("is_sudo"))
    return (str(uid) if uid else None), (str(email) if email else None), is_sudo


async def _get_json_body(request: Request) -> dict[str, Any]:
    raw_json = getattr(request, "json", None)
    if isinstance(raw_json, dict):
        return raw_json
    if callable(raw_json):
        data = await raw_json()
        return data if isinstance(data, dict) else {}
    if hasattr(request, "get_json") and callable(request.get_json):
        data = request.get_json()
        if hasattr(data, "__await__"):
            data = await data
        return data if isinstance(data, dict) else {}
    return {}


class QueryAPIController:
    @staticmethod
    @require_permission("melodi_query.schema:read")
    async def get_schema_api(request: Request, response: Response):
        """GET /api/melodi_query/schema"""
        try:
            query = getattr(request, "query", {}) or {}
            force_refresh = str(query.get("refresh", "")).lower() in ("1", "true", "yes")
            svc = SchemaService(_get_module(request))
            schema = await svc.get_schema(force_refresh=force_refresh)
            return response.send_json({"success": True, **schema})
        except Exception as exc:
            response.set_status(500)
            return response.send_json({"success": False, "error": str(exc), "tables": []})

    @staticmethod
    @require_permission("melodi_query.query:execute")
    async def execute_query_api(request: Request, response: Response):
        """POST /api/melodi_query/execute"""
        try:
            payload = await _get_json_body(request)
            sql_text = payload.get("sql", "")
            params = payload.get("params") or {}
            limit = payload.get("limit")
            if limit is not None:
                limit = int(limit)

            user_id, user_email, _ = _get_user_info(request)
            svc = QueryExecutorService(_get_module(request))
            result = await svc.execute_query(
                raw_sql=sql_text,
                params=params if isinstance(params, dict) else {},
                limit=limit,
                user_id=user_id,
                user_email=user_email,
            )
            return response.send_json({"success": True, **result})
        except SqlValidationError as exc:
            response.set_status(403)
            return response.send_json({"success": False, "blocked": True, "error": str(exc)})
        except Exception as exc:
            response.set_status(400)
            return response.send_json({"success": False, "error": str(exc)})

    @staticmethod
    @require_permission("melodi_query.export:download")
    async def export_query_api(request: Request, response: Response):
        """POST /api/melodi_query/export"""
        try:
            payload = await _get_json_body(request)
            sql_text = payload.get("sql", "")
            params = payload.get("params") or {}
            fmt = str(payload.get("format", "csv")).lower()
            limit = payload.get("limit")
            if limit is not None:
                limit = int(limit)

            user_id, user_email, _ = _get_user_info(request)
            svc = QueryExecutorService(_get_module(request))
            result = await svc.execute_query(
                raw_sql=sql_text,
                params=params if isinstance(params, dict) else {},
                limit=limit,
                user_id=user_id,
                user_email=user_email,
            )

            columns = result["columns"]
            rows = result["rows"]

            if fmt == "json":
                raw_bytes = ExportService.to_json_bytes(columns, rows)
                content_type = "application/json; charset=utf-8"
                ext = "json"
            else:
                raw_bytes = ExportService.to_csv_bytes(columns, rows)
                content_type = "text/csv; charset=utf-8"
                ext = "csv"

            return await response.make_response(
                raw_bytes,
                200,
                {
                    "Content-Type": content_type,
                    "Content-Disposition": f'attachment; filename="melodi_query_export.{ext}"',
                },
            )
        except SqlValidationError as exc:
            response.set_status(403)
            return response.send_json({"success": False, "blocked": True, "error": str(exc)})
        except Exception as exc:
            response.set_status(400)
            return response.send_json({"success": False, "error": str(exc)})

    @staticmethod
    @require_permission("melodi_query.saved:read")
    async def list_saved_api(request: Request, response: Response):
        """GET /api/melodi_query/saved"""
        try:
            query = getattr(request, "query", {}) or {}
            search = query.get("search")
            user_id, _, _ = _get_user_info(request)
            svc = SavedQueryService(_get_module(request))
            items = await svc.list_saved(user_id=user_id, search=search)
            return response.send_json({"success": True, "items": items})
        except Exception as exc:
            response.set_status(500)
            return response.send_json({"success": False, "error": str(exc), "items": []})

    @staticmethod
    @require_permission("melodi_query.saved:manage")
    async def create_saved_api(request: Request, response: Response):
        """POST /api/melodi_query/saved"""
        try:
            payload = await _get_json_body(request)
            user_id, _, _ = _get_user_info(request)
            svc = SavedQueryService(_get_module(request))
            item = await svc.create_saved(
                title=payload.get("title", ""),
                sql_text=payload.get("sql_text", ""),
                description=payload.get("description", ""),
                is_shared=bool(payload.get("is_shared", False)),
                tags=payload.get("tags") or [],
                user_id=user_id,
            )
            return response.send_json({"success": True, "item": item})
        except SqlValidationError as exc:
            response.set_status(403)
            return response.send_json({"success": False, "blocked": True, "error": str(exc)})
        except Exception as exc:
            response.set_status(400)
            return response.send_json({"success": False, "error": str(exc)})

    @staticmethod
    @require_permission("melodi_query.saved:manage")
    async def update_saved_api(request: Request, response: Response):
        """POST /api/melodi_query/saved/<query_id>/update"""
        try:
            query_id = request.params.get("query_id")
            payload = await _get_json_body(request)
            user_id, _, is_sudo = _get_user_info(request)
            svc = SavedQueryService(_get_module(request))
            item = await svc.update_saved(query_id, payload, user_id=user_id, is_sudo=is_sudo)
            if not item:
                response.set_status(404)
                return response.send_json({"success": False, "error": "Requête introuvable."})
            return response.send_json({"success": True, "item": item})
        except PermissionError as exc:
            response.set_status(403)
            return response.send_json({"success": False, "error": str(exc)})
        except SqlValidationError as exc:
            response.set_status(403)
            return response.send_json({"success": False, "blocked": True, "error": str(exc)})
        except Exception as exc:
            response.set_status(400)
            return response.send_json({"success": False, "error": str(exc)})

    @staticmethod
    @require_permission("melodi_query.saved:manage")
    async def delete_saved_api(request: Request, response: Response):
        """DELETE/POST /api/melodi_query/saved/<query_id>/delete"""
        try:
            query_id = request.params.get("query_id")
            user_id, _, is_sudo = _get_user_info(request)
            svc = SavedQueryService(_get_module(request))
            deleted = await svc.delete_saved(query_id, user_id=user_id, is_sudo=is_sudo)
            if not deleted:
                response.set_status(404)
                return response.send_json({"success": False, "error": "Requête introuvable."})
            return response.send_json({"success": True})
        except PermissionError as exc:
            response.set_status(403)
            return response.send_json({"success": False, "error": str(exc)})
        except Exception as exc:
            response.set_status(400)
            return response.send_json({"success": False, "error": str(exc)})

    @staticmethod
    @require_permission("melodi_query.audit:read")
    async def list_history_api(request: Request, response: Response):
        """GET /api/melodi_query/history"""
        try:
            query = getattr(request, "query", {}) or {}
            page = int(query.get("page", 1))
            per_page = int(query.get("per_page", 50))
            status = query.get("status")
            user_id, _, is_sudo = _get_user_info(request)
            svc = SavedQueryService(_get_module(request))
            result = await svc.list_history(
                user_id=None if is_sudo else user_id,
                status=status,
                page=page,
                per_page=per_page,
            )
            return response.send_json({"success": True, **result})
        except Exception as exc:
            response.set_status(500)
            return response.send_json({"success": False, "error": str(exc), "items": []})
