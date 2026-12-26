"""Verify bootstrap behavior without real service credentials or network access."""

import os
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from personainsight.cli import bootstrap_admin as admin


class BootstrapTests(TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                MEM0_BOOTSTRAP_ADMIN="1",
                ADMIN_USERNAME="",
                ADMIN_EMAIL="",
                ADMIN_PASSWORD="",
            )
        )
        self.messages = []
        self.client = Mock()
        self.status = self.client.get.return_value.raise_for_status.return_value
        self.status.json.return_value = {"needsSetup": True}
        self.secret = self.enterContext(
            patch.object(admin, "secret", return_value=uuid4().hex)
        )

    def test_disabled_or_remote_does_not_send_credentials(self):
        with patch.object(admin.httpx, "Client") as client:
            with patch.dict(os.environ, MEM0_BOOTSTRAP_ADMIN="0"):
                admin.bootstrap_admin(self.messages.append)
            with patch.object(admin, "SERVER_URL", "https://remote.example.com"):
                admin.bootstrap_admin(self.messages.append)
            client.assert_not_called()
        self.secret.assert_not_called()

    def test_generated_password(self):
        admin.register_initial_admin(self.client, self.messages.append)
        self.secret.assert_called_once_with("dashboard.password")
        self.client.post.assert_called_once_with(
            "/auth/register",
            json={
                "name": "admin",
                "email": "admin@example.com",
                "password": self.secret.return_value,
            },
        )
        self.assertNotIn(self.secret.return_value, str(self.messages))

    def test_custom_password_and_concurrent_initialization(self):
        self.status.json.side_effect = [{"needsSetup": True}, {"needsSetup": False}]
        self.client.post.return_value.status_code = 403
        password = uuid4().hex
        with patch.dict(os.environ, ADMIN_PASSWORD=password):
            admin.register_initial_admin(self.client, self.messages.append)
        self.secret.assert_not_called()
        self.assertIn("跳过", self.messages[0])
        self.assertNotIn(password, str(self.messages))

    def test_invalid_password(self):
        for password in ("short", " " * 10, "密" * 25):
            with (
                patch.dict(os.environ, ADMIN_PASSWORD=password),
                self.assertRaisesRegex(ValueError, "ADMIN_PASSWORD"),
            ):
                admin.register_initial_admin(self.client, self.messages.append)
        self.client.post.assert_not_called()
        self.secret.assert_not_called()
