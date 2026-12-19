import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from docdesk import accounts, profiles, rag
from docdesk.web import app

USER_ID = "00000000-0000-4000-8000-000000000001"
SAMPLE = {
    "id": USER_ID,
    "email_confirmed_at": "2026-12-01T12:00:00+00:00",
    "email": "reader@example.test",
    "created_at": "2026-12-01T12:00:00+00:00",
    "last_sign_in_at": "2026-12-19T02:00:00+00:00",
    "user_metadata": {"full_name": "<Test Reader> @@ACCOUNT_EMAIL@@", "private": "must-not-appear"},
    "access_token": "must-not-appear",
}


class Profiles(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="https://docdesk-test.vercel.app")
        case = patch.object(accounts, "enabled", return_value=True)
        case.start()
        self.addCleanup(case.stop)

    def test_signed_out_or_unconfirmed_is_blocked(self):
        self.assertEqual(self.client.get("/profile", follow_redirects=False).status_code, 303)
        self.assertEqual(self.client.get("/api/profile").status_code, 401)
        self.client.cookies.set("dd_account", "synthetic-session")
        with patch.object(accounts, "call", return_value=dict(SAMPLE, email_confirmed_at=None)):
            self.assertEqual(self.client.get("/api/profile").status_code, 401)

    def test_only_current_identity_reaches_profile_lookup(self):
        self.client.cookies.set("dd_account", "synthetic-session")
        with patch.object(accounts, "call", return_value=SAMPLE) as provider, patch.object(
            profiles, "audit_history", return_value=["2026-12-19T02:00:00+00:00"]
        ) as audit:
            result = self.client.get("/api/profile", params={"email": "other@example.test"})
            provider.assert_called_once_with("/user", token="synthetic-session", method="GET")
            audit.assert_called_once_with(USER_ID)
            self.assertIn("no-store", result.headers["Cache-Control"])
            self.assertEqual(result.json()["email"], "reader@example.test")
            self.assertEqual(result.json()["last_sign_in_at"], "2026-12-19T02:00:00+00:00")
            self.assertEqual(result.json()["sign_ins"], ["2026-12-19T02:00:00+00:00"])
            self.assertNotIn("must-not-appear", result.text)

    def test_profile_html_escapes_metadata_and_reports_unavailable_history(self):
        self.client.cookies.set("dd_account", "synthetic-session")
        with patch.object(accounts, "call", return_value=SAMPLE), patch.object(profiles, "audit_history", return_value=None):
            result = self.client.get("/profile")
        self.assertEqual(result.status_code, 200)
        self.assertIn("&lt;Test Reader&gt; @@ACCOUNT_EMAIL@@", result.text)
        self.assertIn("Sign-in history is unavailable right now.", result.text)
        self.assertNotIn("must-not-appear", result.text)

    def test_history_scope_requires_verified_identity_on_all_three_pages(self):
        self.assertNotIn("data-history-scope", self.client.get("/").text)
        self.assertEqual(self.client.get("/handbook", follow_redirects=False).status_code, 303)
        scope = profiles.history_scope(USER_ID)
        self.assertRegex(scope, r"^[0-9a-f]{64}$")
        self.assertNotEqual(scope, profiles.history_scope("11111111-1111-4111-8111-111111111111"))
        self.assertEqual(profiles.history_scope("owner"), "")
        self.client.cookies.set("dd_account", "synthetic-session")
        with patch.object(accounts, "call", return_value=SAMPLE), patch.object(
            profiles, "audit_history", return_value=[]
        ):
            for path in ("/", "/handbook", "/profile"):
                with self.subTest(path=path):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn(f'data-history-scope="{scope}"', response.text)
                    self.assertNotIn(USER_ID, response.text)
                    self.assertIn("no-store", response.headers["Cache-Control"])

    def test_query_is_bound_to_actor_and_returns_timestamps_only(self):
        con = MagicMock()
        con.__enter__.return_value = con
        con.execute.return_value.fetchall.return_value = [(datetime(2026, 12, 19, 2, tzinfo=timezone.utc),)]
        with patch.object(rag, "HOSTED", True), patch.object(rag, "connect", return_value=con):
            self.assertEqual(profiles.audit_history(USER_ID), ["2026-12-19T02:00:00+00:00"])
        query, parameters = con.execute.call_args.args
        self.assertIn("payload->>'actor_id') = %s", query)
        self.assertIn("payload->>'action') = 'login'", query)
        self.assertIn("SELECT created_at", query)
        self.assertEqual(parameters, (USER_ID,))


if __name__ == "__main__":
    unittest.main()
