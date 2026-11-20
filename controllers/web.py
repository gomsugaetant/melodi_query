from __future__ import annotations

from core.routing import Request, Response
from core.routing.decorator import require_permission
from core.page_builder import Page, Component
from base.components import admin_layout


class QueryWebController:
    @staticmethod
    @require_permission("melodi_query.query:execute")
    async def index(request: Request, response: Response):
        """
        GET /admin/melodi_query/
        SPA Shell Route pour le Data Studio SQL Lecture Seule (§8.6).
        """
        content = Component(module_name="melodi_query", name="query_shell")
        content.add_template("spa/query_shell.html")
        page = Page("Data Studio SQL", admin_layout(content))
        return await response.render_page(page)
