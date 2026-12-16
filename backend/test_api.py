import os
import unittest
from unittest.mock import Mock

os.environ.setdefault("APP_PASSWORD", "test-password")
os.environ.setdefault("SESSION_SECRET", "test-session-secret")

from fastapi.testclient import TestClient

import main


class FakeRedis:
    def __init__(self):
        self.hashes = {}
        self.rate_counts = {}

    def eval(self, _script, _key_count, key, _window):
        self.rate_counts[key] = self.rate_counts.get(key, 0) + 1
        return self.rate_counts[key]

    def hset(self, key, mapping):
        self.hashes.setdefault(key, {}).update(mapping)

    def expire(self, _key, _ttl):
        return True

    def hgetall(self, key):
        return self.hashes.get(key, {})


class AnimationApiTests(unittest.TestCase):
    def setUp(self):
        self.original_redis = main.redis_client
        self.original_queue = main.queue
        main.redis_client = FakeRedis()
        main.queue = Mock()
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        main.redis_client = self.original_redis
        main.queue = self.original_queue

    def test_animation_endpoints_require_login(self):
        response = self.client.post("/generate", json={"prompt": "A moving circle"})
        self.assertEqual(response.status_code, 401)

        response = self.client.get("/jobs/not-a-job")
        self.assertEqual(response.status_code, 401)

    def test_login_creates_session_and_queues_job(self):
        login = self.client.post(
            "/auth/login",
            json={"password": "test-password"},
        )
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.json()["authenticated"])
        self.assertIn("httponly", login.headers["set-cookie"].lower())

        response = self.client.post(
            "/generate",
            json={"prompt": "  A moving circle  "},
        )
        self.assertEqual(response.status_code, 202)
        job_id = response.json()["job_id"]
        main.queue.enqueue.assert_called_once()
        queued_args = main.queue.enqueue.call_args
        self.assertEqual(queued_args.args[1:], (job_id, "A moving circle"))

        status = self.client.get(f"/jobs/{job_id}")
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json()["status"], "queued")

    def test_login_rejects_wrong_password(self):
        response = self.client.post(
            "/auth/login",
            json={"password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
