import json
import unittest
from unittest.mock import MagicMock
from sqlalchemy import text
from core.orm import create_async_engine, AsyncSession
from core.routing import Request, Response
from modules.melodi_query.models.query_model import SavedQueryModel, QueryAuditLogModel
from modules.melodi_query.services.sql_guard import SqlGuardService, SqlValidationError
from modules.melodi_query.services.query_executor_service import QueryExecutorService
from modules.melodi_query.services.export_service import ExportService
from modules.melodi_query.services.saved_query_service import SavedQueryService
from modules.melodi_query.controllers.api import QueryAPIController


class _FakeDb:
    def __init__(self, engine):
        self.engine = engine

    def get_session(self) -> AsyncSession:
        return AsyncSession(self.engine, expire_on_commit=False)


class _FakeApp:
    def __init__(self, engine):
        self.db = _FakeDb(engine)
        self.config = MagicMock()
        self.config.get_db_url.return_value = "sqlite+aiosqlite:///:memory:"
        self.cache = {}


class TestSqlGuard(unittest.TestCase):
    def test_allows_select_with_explain_and_strings(self):
        v1 = SqlGuardService.validate("SELECT id, name FROM users WHERE status != 'delete';")
        self.assertEqual(v1.statement_kind, "SELECT")
        self.assertIn("LIMIT 500", v1.wrapped_sql)

        v2 = SqlGuardService.validate(
            "/* comment with update */ WITH cte AS (SELECT 1 AS n) SELECT * FROM cte WHERE n = :num"
        )
        self.assertEqual(v2.statement_kind, "WITH")
        self.assertEqual(v2.parameters, ["num"])

        v3 = SqlGuardService.validate("SELECT created_at::text FROM orders WHERE id = :order_id")
        self.assertEqual(v3.parameters, ["order_id"])

        v4 = SqlGuardService.validate("EXPLAIN SELECT 1")
        self.assertEqual(v4.statement_kind, "EXPLAIN")

    def test_blocks_destructive_and_unsafe_queries(self):
        forbidden_queries = [
            "DELETE FROM ml_base_users",
            "PUT /something",
            "UPDATE ml_base_users SET is_active = 0",
            "INSERT INTO ml_base_users (id) VALUES ('1')",
            "DROP TABLE ml_base_users",
            "ALTER TABLE ml_base_users ADD COLUMN x TEXT",
            "TRUNCATE TABLE ml_base_users",
            "CREATE TABLE evil (id INT)",
            "SELECT 1; DELETE FROM ml_base_users",
            "WITH d AS (DELETE FROM ml_base_users RETURNING *) SELECT * FROM d",
            "SELECT pg_sleep(10)",
            "SELECT * FROM ml_base_sessions",
            "SELECT * FROM api_keys",
            "",
            "   -- only comment",
        ]
        for sql in forbidden_queries:
            with self.subTest(sql=sql):
                with self.assertRaises(SqlValidationError):
                    SqlGuardService.validate(sql)


class TestQueryExecutorAndServices(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with self.engine.begin() as conn:
            await conn.run_sync(SavedQueryModel.metadata.create_all)
            await conn.run_sync(QueryAuditLogModel.metadata.create_all)
            await conn.execute(
                text(
                    "CREATE TABLE sample_customers (id TEXT PRIMARY KEY, name TEXT, password_hash TEXT, balance REAL)"
                )
            )
            await conn.execute(
                text(
                    "INSERT INTO sample_customers (id, name, password_hash, balance) VALUES "
                    "('c1', 'Alice', 'secret123', 150.5), ('c2', 'Bob', 'hash456', 320.0)"
                )
            )
        self.app = _FakeApp(self.engine)

    async def asyncTearDown(self):
        await self.engine.dispose()

    async def test_execute_select_masks_sensitive_cols_and_logs_audit(self):
        svc = QueryExecutorService(self.app)
        res = await svc.execute_query(
            "SELECT id, name, password_hash, balance FROM sample_customers WHERE id = :cid",
            params={"cid": "c1"},
            user_id="u1",
            user_email="analyst@melodi.local",
        )
        self.assertEqual(res["row_count"], 1)
        self.assertEqual(res["rows"][0]["name"], "Alice")
        self.assertEqual(res["rows"][0]["password_hash"], "***")

        # Blocked query should also be recorded in audit log
        with self.assertRaises(SqlValidationError):
            await svc.execute_query(
                "DELETE FROM sample_customers",
                user_id="u1",
                user_email="analyst@melodi.local",
            )

        saved_svc = SavedQueryService(self.app)
        history = await saved_svc.list_history(user_id="u1")
        self.assertEqual(history["total"], 2)
        statuses = {item["status"] for item in history["items"]}
        self.assertEqual(statuses, {"success", "blocked"})

    async def test_saved_queries_crud_and_export(self):
        saved_svc = SavedQueryService(self.app)
        created = await saved_svc.create_saved(
            title="Top Customers",
            sql_text="SELECT id, name, balance FROM sample_customers WHERE balance >= :min_bal",
            is_shared=True,
            user_id="u1",
        )
        self.assertEqual(created["parameters_schema"], [{"name": "min_bal", "default": ""}])

        items = await saved_svc.list_saved(user_id="u2")
        self.assertEqual(len(items), 1)

        csv_bytes = ExportService.to_csv_bytes(["id", "name"], [{"id": "c1", "name": "Alice"}])
        self.assertTrue(csv_bytes.startswith("\ufeff".encode("utf-8")))
        self.assertIn(b"Alice", csv_bytes)

        json_bytes = ExportService.to_json_bytes(["id", "name"], [{"id": "c1", "name": "Alice"}])
        parsed = json.loads(json_bytes.decode("utf-8"))
        self.assertEqual(parsed["row_count"], 1)

    async def test_api_controller_blocks_delete_and_checks_permissions(self):
        req = MagicMock(spec=Request)
        req.app = self.app
        req.type_request = "api"
        req.data_context = {}
        req.get_session = MagicMock(return_value={"user_id": "u1", "email": "a@b.c", "is_sudo": True})

        req.json = {"sql": "DELETE FROM sample_customers"}

        resp = MagicMock(spec=Response)
        resp.send_json = MagicMock(side_effect=lambda data: data)

        data = await QueryAPIController.execute_query_api(req, resp)
        self.assertFalse(data["success"])
        self.assertTrue(data.get("blocked"))
        resp.set_status.assert_called_with(403)
