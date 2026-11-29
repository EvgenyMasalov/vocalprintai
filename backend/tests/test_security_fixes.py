"""Regression tests for steps 1-4 of the Action Plan.

Run from the repository root:
    python -m unittest discover -s backend/tests -v
"""
import asyncio
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from dotenv import dotenv_values  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.future import select  # noqa: E402

import main as backend_main  # noqa: E402
import routers.admin as admin_mod  # noqa: E402
import routers.analysis as analysis_mod  # noqa: E402
import routers.knowledge as knowledge_mod  # noqa: E402
from auth_utils import create_access_token, get_password_hash  # noqa: E402
from database import get_db  # noqa: E402
from models import Base, User  # noqa: E402


class SecurityRegressionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        (self.tmp / "backend" / "routers").mkdir(parents=True, exist_ok=True)

        # Keep result files out of the workspace.
        self._orig_analysis_file = analysis_mod.__file__
        analysis_mod.__file__ = str(self.tmp / "backend" / "routers" / "analysis.py")
        self._orig_admin_file = admin_mod.__file__
        admin_mod.__file__ = str(self.tmp / "backend" / "routers" / "admin.py")
        self._orig_knowledge_file = knowledge_mod.__file__
        knowledge_mod.__file__ = str(self.tmp / "backend" / "routers" / "knowledge.py")

        db_url = "sqlite+aiosqlite:///" + str(self.tmp / "test.db").replace("\\", "/")
        self.engine = create_async_engine(db_url)
        asyncio.run(self._seed())

        backend_main.app.dependency_overrides[get_db] = self._override_db
        self.client = TestClient(backend_main.app)

    def tearDown(self):
        backend_main.app.dependency_overrides.clear()
        asyncio.run(self.engine.dispose())
        analysis_mod.__file__ = self._orig_analysis_file
        admin_mod.__file__ = self._orig_admin_file
        knowledge_mod.__file__ = self._orig_knowledge_file
        self._tmp.cleanup()

    async def _seed(self):
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with AsyncSession(self.engine) as session:
            admin = User(
                username="admin_test",
                email="admin@test.local",
                hashed_password="x",
                is_admin=True,
                balance=0,
            )
            regular = User(
                username="regular_test",
                email="regular@test.local",
                hashed_password=get_password_hash("secret"),
                is_admin=False,
                balance=10,
            )
            victim = User(
                username="victim_test",
                email="victim@test.local",
                hashed_password="x",
                is_admin=False,
                balance=0,
            )
            session.add_all([admin, regular, victim])
            await session.flush()
            self.admin_id, self.victim_id = admin.id, victim.id
            await session.commit()

    async def _override_db(self):
        # Mirror production sessionmaker(database.py): expire_on_commit=False
        async with AsyncSession(self.engine, expire_on_commit=False) as session:
            yield session

    def _auth(self, username):
        token = create_access_token({"sub": username})
        return {"Authorization": f"Bearer {token}"}

    def _counters(self, username):
        async def read():
            async with AsyncSession(self.engine) as session:
                user = (
                    await session.execute(select(User).where(User.username == username))
                ).scalars().first()
                return user.request_count, user.deep_research_count, user.spectral_count

        return asyncio.run(read())

    # --- Step 1 ---------------------------------------------------------
    def test_delete_user_requires_admin(self):
        url = f"/admin/users/{self.victim_id}"
        self.assertEqual(self.client.delete(url).status_code, 401)
        self.assertEqual(
            self.client.delete(url, headers=self._auth("regular_test")).status_code, 403
        )
        self.assertEqual(
            self.client.delete(url, headers=self._auth("admin_test")).status_code, 200
        )

    def test_delete_user_blocks_self_delete(self):
        response = self.client.delete(
            f"/admin/users/{self.admin_id}", headers=self._auth("admin_test")
        )
        self.assertEqual(response.status_code, 403)

    def test_mass_delete_requires_admin(self):
        url = "/admin/users/delete-zero-balance"
        self.assertEqual(self.client.delete(url).status_code, 401)
        self.assertEqual(
            self.client.delete(url, headers=self._auth("regular_test")).status_code, 403
        )
        response = self.client.delete(url, headers=self._auth("admin_test"))
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.json().get("deleted_count"), 1)

    # --- Step 2 ---------------------------------------------------------
    def test_secret_fail_fast_on_short_key(self):
        env = os.environ.copy()
        env["SECRET_KEY"] = "short"
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.path.insert(0, 'backend'); import auth_utils",
            ],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SECRET_KEY must be set to >=32 chars", result.stderr)

    def test_deep_research_uses_single_secret_source(self):
        deep_main = ROOT / "deep-research-gemini-app" / "backend" / "main.py"
        resolved = deep_main.resolve().parents[2] / "backend" / ".env"
        self.assertEqual(resolved.resolve(), (BACKEND_DIR / ".env").resolve())
        values = dotenv_values(resolved)
        self.assertIn("SECRET_KEY", values)
        self.assertGreaterEqual(len(values["SECRET_KEY"]), 32)

    # --- Step 3 ---------------------------------------------------------
    def test_llm_proxy_requires_jwt_and_hides_provider_key(self):
        self.assertEqual(
            self.client.post(
                "/llm/chat/completions", json={"model": "m", "messages": []}
            ).status_code,
            401,
        )

        seen = {}

        class FakeResponse:
            is_success = True

            def json(self):
                return {"choices": [{"message": {"content": "ok"}}]}

        class FakeClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, headers=None, json=None):
                seen.update(url=url, headers=headers, body=json)
                return FakeResponse()

        payload = {"model": "m", "messages": [{"role": "user", "content": "hi"}]}
        with patch.dict(os.environ, {"POLZA_API_KEY": "test-provider-key"}), patch(
            "routers.llm.httpx.AsyncClient", FakeClient
        ):
            response = self.client.post(
                "/llm/chat/completions", json=payload, headers=self._auth("regular_test")
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(seen["headers"]["Authorization"], "Bearer test-provider-key")
        self.assertNotIn("Authorization", seen["body"])

    # --- Step 4 ---------------------------------------------------------
    def test_save_result_contract_and_token_identity(self):
        payload = {
            "artistName": "Test Artist",
            "expertVerdict": "verdict",
            "techniques": [],
            "vocalRange": {"low": "C", "high": "C", "classification": "test"},
            "groundingSources": [{"title": "x", "uri": "https://polza.ai"}],
            "isDeepResearchEnabled": True,
            "username": "admin_test",  # must be ignored: identity comes from JWT
        }
        self.assertEqual(self.client.post("/save_result", json=payload).status_code, 401)

        headers = self._auth("regular_test")
        self.assertEqual(
            self.client.post("/save_result", json=payload, headers=headers).status_code,
            200,
        )
        self.assertEqual(self._counters("regular_test")[:2], (1, 1))
        self.assertEqual(self._counters("admin_test")[0], 0)

        bad = dict(payload)
        bad["groundingSources"] = [{"title": "x", "uri": "javascript:alert(1)"}]
        self.assertEqual(
            self.client.post("/save_result", json=bad, headers=headers).status_code, 422
        )


    # --- Step 5 ---------------------------------------------------------
    def test_ssrf_allowlist(self):
        from routers.analysis import assert_safe_url

        assert_safe_url("https://music.yandex.ru/album/1/track/2")
        for bad in (
            "http://127.0.0.1:8800/admin/users",
            "https://evil.example/x",
            "http://music.yandex.ru/x",
        ):
            with self.assertRaises(HTTPException):
                assert_safe_url(bad)

        response = self.client.post(
            "/analyze_url", json={"url": "http://127.0.0.1:8800/admin/users"}
        )
        self.assertEqual(response.status_code, 400)

    def test_cors_does_not_allow_wildcard(self):
        response = self.client.get("/", headers={"Origin": "http://evil.example"})
        self.assertNotIn("access-control-allow-origin", response.headers)

        response = self.client.get(
            "/", headers={"Origin": "http://127.0.0.1:3000"}
        )
        self.assertEqual(
            response.headers.get("access-control-allow-origin"),
            "http://127.0.0.1:3000",
        )

    # --- Step 6 ---------------------------------------------------------
    def test_replenish_uses_atomic_update(self):
        headers = self._auth("admin_test")
        for _ in range(2):
            response = self.client.post(
                "/user/replenish",
                json={"username": "regular_test", "amount": 5},
                headers=headers,
            )
            self.assertEqual(response.status_code, 200)

        async def read():
            async with AsyncSession(self.engine) as session:
                user = (
                    await session.execute(
                        select(User).where(User.username == "regular_test")
                    )
                ).scalars().first()
                return user.balance, user.replenishment_total

        self.assertEqual(asyncio.run(read()), (20, 10))

    def test_login_count_uses_atomic_update(self):
        for _ in range(2):
            response = self.client.post(
                "/token", data={"username": "regular_test", "password": "secret"}
            )
            self.assertEqual(response.status_code, 200)

        async def read():
            async with AsyncSession(self.engine) as session:
                user = (
                    await session.execute(
                        select(User).where(User.username == "regular_test")
                    )
                ).scalars().first()
                return user.login_count

        self.assertEqual(asyncio.run(read()), 2)

    def test_rag_upload_sanitizes_filename(self):
        with patch("google_drive.upload_file", return_value="fake-id"):
            response = self.client.post(
                "/admin/rag/upload",
                files={"file": ("../../evil.md", b"x", "text/markdown")},
                headers=self._auth("admin_test"),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["filename"], "evil.md")
        self.assertTrue((self.tmp / "backend" / "knowledge" / "evil.md").exists())
        self.assertFalse((self.tmp / "evil.md").exists())

    def test_drive_query_values_are_escaped(self):
        from google_drive import _escape_drive_value

        self.assertEqual(_escape_drive_value("a'b\\c"), "a\\'b\\\\c")


    # --- Step 7 ---------------------------------------------------------
    def test_admin_generations_has_numeric_timestamp(self):
        results = self.tmp / "backend" / "results"
        results.mkdir(parents=True, exist_ok=True)
        report = results / "analysis_X_20260101_000000.json"
        report.write_text('{"artistName": "X"}', encoding="utf-8")
        os.utime(report, (1_700_000_000, 1_700_000_000))

        response = self.client.get(
            "/admin/generations", headers=self._auth("admin_test")
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(all(isinstance(x["timestamp"], (int, float)) for x in data))
        self.assertAlmostEqual(data[0]["timestamp"], 1_700_000_000, delta=1)

    def test_rag_files_last_modified_is_epoch(self):
        knowledge = self.tmp / "backend" / "knowledge"
        knowledge.mkdir(parents=True, exist_ok=True)
        (knowledge / "local.md").write_bytes(b"x")

        drive_items = [
            {"name": "gdrive.pdf", "size": 10, "modifiedTime": "2024-01-02T03:04:05Z"}
        ]
        with patch("google_drive.list_files", return_value=drive_items):
            response = self.client.get(
                "/admin/rag/files", headers=self._auth("admin_test")
            )
        self.assertEqual(response.status_code, 200)

        data = {item["filename"]: item for item in response.json()}
        expected = datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc).timestamp()
        self.assertAlmostEqual(
            data["gdrive.pdf"]["last_modified"], expected, delta=1
        )
        self.assertIsInstance(data["local.md"]["last_modified"], float)

    def test_ai_verified_metadata_contract(self):
        from schemas import SaveResultIn

        payload = {
            "artistName": "A",
            "expertVerdict": "v",
            "vocalRange": {},
            "ai_verified_metadata": True,
        }
        self.assertTrue(SaveResultIn(**payload).model_dump()["ai_verified_metadata"])

        types_src = (ROOT / "types.ts").read_text(encoding="utf-8")
        service_src = (ROOT / "services" / "geminiService.ts").read_text(
            encoding="utf-8"
        )
        self.assertIn("ai_verified_metadata", types_src)
        self.assertIn("ai_verified_metadata: realLibrosaMetrics", service_src)


    # --- Step 8 ---------------------------------------------------------
    def test_ui_cancellation_and_timer_cleanup_sources(self):
        def src(name):
            return (ROOT / "components" / name).read_text(encoding="utf-8")

        admin = src("AdminCMS.tsx")
        self.assertIn("AbortController", admin)
        self.assertIn(".abort()", admin)
        self.assertIn("AbortError", admin)

        support = src("SupportModule.tsx")
        self.assertIn("cancelAnimationFrame", support)
        self.assertIn("clearTimeout", support)

        feature = src("FeatureStore.tsx")
        self.assertIn("busyRef.current", feature)
        self.assertIn("clearTimeout", feature)

        dashboard = src("AnalysisDashboard.tsx")
        self.assertIn("clearTimeout", dashboard)


    # --- Step 9 ---------------------------------------------------------
    def test_server_errors_are_neutral_and_logged(self):
        for name in ("analysis.py", "admin.py", "knowledge.py"):
            text = (BACKEND_DIR / "routers" / name).read_text(encoding="utf-8")
            self.assertNotIn("detail=str(e)", text)
            self.assertIn("log_server_error", text)

        from error_utils import log_server_error

        with patch("builtins.print") as printer:
            request_id = log_server_error("test.scope", ValueError("boom"))
        self.assertRegex(request_id, r"^[0-9a-f]{12}$")
        self.assertIn(request_id, printer.call_args[0][0])

    def test_knowledge_drive_failure_returns_502(self):
        knowledge = self.tmp / "backend" / "knowledge"
        knowledge.mkdir(parents=True, exist_ok=True)
        (knowledge / "stub.md").write_bytes(b"")

        with patch("google_drive.download_file", side_effect=RuntimeError("drive down")):
            response = self.client.get("/knowledge/read/stub.md")
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["detail"], "Knowledge source unavailable")

        with patch("google_drive.download_file", return_value=None):
            response = self.client.get("/knowledge/read/stub.md")
        self.assertEqual(response.status_code, 502)


    # --- CPU separation gate -------------------------------------------
    def test_cpu_separation_requires_explicit_feat(self):
        import services.audio_service as audio_mod
        from starlette.background import BackgroundTasks

        class FakeSeparator:
            device = "cpu"

            def __init__(self):
                self.calls = 0

            def separate_vocals(self, path):
                self.calls += 1
                return None

        async def fake_metadata(*args, **kwargs):
            return {"bpm": None, "key": None}

        separator = FakeSeparator()

        def invoke(force):
            with patch("vocal_separator.get_vocal_separator", return_value=separator), patch(
                "services.audio_service.process_audio", return_value={}
            ), patch(
                "services.metadata_ai_service.get_track_metadata", new=fake_metadata
            ):
                return asyncio.run(
                    audio_mod.run_analysis_pipeline(
                        wav_path=str(self.tmp / "a.wav"),
                        artist="A",
                        track_title="T",
                        is_collaboration=True,
                        feat_info={},
                        background_tasks=BackgroundTasks(),
                        temp_files=[],
                        force_feat=force,
                    )
                )

        skipped = invoke(False)
        self.assertTrue(skipped["collaboration"]["separation_skipped"])
        self.assertIn("CPU", skipped["collaboration"]["separation_warning"])
        self.assertEqual(separator.calls, 0)

        forced = invoke(True)
        self.assertEqual(separator.calls, 1)
        self.assertFalse(forced["collaboration"]["separation_skipped"])
        self.assertIn("принудительно", forced["collaboration"]["separation_warning"])


if __name__ == "__main__":
    unittest.main()
