import os
os.environ.setdefault("MONGODB_URL", "mongodb://localhost:27017")
os.environ.setdefault("JWT_SECRET", "test-code-status-secret")

import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.routes.auth import require_user
from app.routes.code import router


class RunnerStatusTests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.app.include_router(router, prefix="/api")
        self.client = TestClient(self.app)

    def test_configuration_is_not_public(self):
        response = self.client.get("/api/code/runner")
        self.assertEqual(response.status_code, 401)

    def test_status_exposes_configuration_without_promising_live_health(self):
        self.app.dependency_overrides[require_user] = lambda: {"_id": "student"}
        config = {"configured": False, "status": "unconfigured", "message": "Sample execution needs a configured isolated runner."}
        with patch("app.routes.code.runner_configuration", return_value=config):
            response = self.client.get("/api/code/runner")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), config)
        self.assertNotIn("url", response.json())
        self.assertNotIn("api_key", response.json())


if __name__ == "__main__":
    unittest.main()
