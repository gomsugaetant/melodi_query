from __future__ import annotations

from core.module import ApplicationModule, Permission
from modules.melodi_query.controllers.api import QueryAPIController
from modules.melodi_query.controllers.web import QueryWebController
from modules.melodi_query.models.query_model import SavedQueryModel, QueryAuditLogModel


class MelodiQueryModule(ApplicationModule):
    def __init__(self):
        super().__init__(name="melodi_query", router_name="melodi_query")

    def _get_permissions(self):
        return [
            Permission(self, "query:execute", description="Exécuter des requêtes SQL en lecture seule"),
            Permission(self, "schema:read", description="Explorer le schéma des tables et colonnes"),
            Permission(self, "saved:read", description="Consulter les requêtes sauvegardées"),
            Permission(self, "saved:manage", description="Créer, modifier et supprimer des requêtes sauvegardées"),
            Permission(self, "export:download", description="Exporter les résultats en CSV ou JSON"),
            Permission(self, "audit:read", description="Consulter l'historique d'exécution des requêtes"),
        ]

    async def run_dev_migrations(self):
        await self.app.db.create_all([SavedQueryModel, QueryAuditLogModel])

    async def load(self):
        # 1. API Routes (api_router & api_admin_router)
        for router in (self.api_router, self.api_admin_router):
            router.add_route("/schema", QueryAPIController.get_schema_api, methods=["GET"])
            router.add_route("/execute", QueryAPIController.execute_query_api, methods=["POST"])
            router.add_route("/export", QueryAPIController.export_query_api, methods=["POST"])
            router.add_route("/saved", QueryAPIController.list_saved_api, methods=["GET"])
            router.add_route("/saved", QueryAPIController.create_saved_api, methods=["POST"])
            router.add_route("/saved/<query_id>/update", QueryAPIController.update_saved_api, methods=["POST"])
            router.add_route("/saved/<query_id>/delete", QueryAPIController.delete_saved_api, methods=["POST", "DELETE"])
            router.add_route("/history", QueryAPIController.list_history_api, methods=["GET"])

        # 2. Web SPA Shell Route
        self.admin_router.add_route("/", QueryWebController.index, methods=["GET"])

        # 3. Navigation
        self.add_navigation()

    def add_navigation(self):
        self.register_navigation(
            id="melodi_query_root",
            label="Data Studio SQL",
            icon="name=analytics&fill=white",
            url="/admin/melodi_query/",
            priority=45,
            required_permission="melodi_query.query:execute",
            children=[
                {
                    "label": "Studio SQL",
                    "icon": "name=analytics&fill=white",
                    "url": "/admin/melodi_query/#/studio",
                    "required_permission": "melodi_query.query:execute",
                },
                {
                    "label": "Requêtes sauvegardées",
                    "icon": "name=bookmark&fill=white",
                    "url": "/admin/melodi_query/#/saved",
                    "required_permission": "melodi_query.saved:read",
                },
                {
                    "label": "Historique",
                    "icon": "name=history&fill=white",
                    "url": "/admin/melodi_query/#/history",
                    "required_permission": "melodi_query.audit:read",
                },
            ],
        )


module = MelodiQueryModule()
