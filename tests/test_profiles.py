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
            self.assertEqual(result.json()["history_scope"], profiles.history_scope(USER_ID))
            self.assertEqual(result.json()["last_sign_in_at"], "2026-12-19T02:00:00+00:00")
            self.assertEqual(result.json()["sign_ins"], ["2026-12-19T02:00:00+00:00"])
            self.assertNotIn("must-not-appear", result.text)

    def test_profile_html_escapes_metadata_and_reports_unavailable_history(self):
        self.client.cookies.set("dd_account", "synthetic-session")
        with patch.object(accounts, "call", return_value=SAMPLE), patch.object(profiles, "audit_history", return_value=None):
            result = self.client.get("/profile")
        self.assertEqual(result.status_code, 200)
        self.assertIn("&lt;Test Reader&gt; @@ACCOUNT_EMAIL@@", result.text)
        self.assertIn("Older sign-in history is unavailable right now.", result.text)
        self.assertIn("19 Dec 2026, 02:00 UTC", result.text)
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

    def test_workspace_and_handbook_offer_an_inline_profile_with_shared_fields(self):
        self.assertNotIn("profile-dialog", self.client.get("/").text)
        self.client.cookies.set("dd_account", "synthetic-session")
        with patch.object(accounts, "call", return_value=SAMPLE), patch.object(
            profiles, "recorded_history"
        ) as history:
            for path in ("/", "/handbook"):
                with self.subTest(path=path):
                    result = self.client.get(path)
                    self.assertIn('id="profile-open" aria-haspopup="dialog"', result.text)
                    self.assertIn('<dialog id="profile-dialog"', result.text)
                    self.assertIn('id="profile-close" autofocus', result.text)
                    self.assertIn('id="profile-fields" hidden', result.text)
                    self.assertIn('id="question"', result.text)
                    self.assertNotIn('reader@example.test', result.text)
                    self.assertNotIn('target="_blank"', result.text)
                    self.assertNotIn('@@PROFILE', result.text)
            history.assert_not_called()

    def test_profile_records_and_reads_only_current_account_sign_ins(self):
        con = MagicMock()
        con.__enter__.return_value = con
        con.execute.return_value.fetchall.return_value = [(datetime(2026, 12, 19, 2, tzinfo=timezone.utc),)]
        self.client.cookies.set("dd_account", "test-session")
        with patch.object(rag, "HOSTED", True), patch.object(rag, "connect", return_value=con), patch.object(
            accounts, "call", return_value=SAMPLE
        ):
            result = self.client.get("/api/profile", params={"id": "other-account"})
        self.assertEqual(result.json()["sign_ins"], ["2026-12-19T02:00:00+00:00"])
        self.assertTrue(result.json()["history_available"])
        (seed, seed_args), (select, select_args) = (c.args for c in con.execute.call_args_list)
        self.assertIn("ON CONFLICT (owner_id, signed_in_at) DO NOTHING", seed)
        self.assertEqual(seed_args, (USER_ID, SAMPLE["last_sign_in_at"]))
        self.assertIn("WHERE owner_id = %s ORDER BY signed_in_at DESC LIMIT 15", select)
        self.assertEqual(select_args, (USER_ID,))

    def test_successful_password_login_records_provider_timestamp_but_survives_db_failure(self):
        exchange = {"access_token": "provider-token-aaaaaaa", "user": SAMPLE}
        with patch.object(rag, "HOSTED", True), patch.object(rag, "connect", side_effect=RuntimeError) as db, patch.object(
            accounts, "app_origin", return_value="https://docdesk-test.vercel.app"
        ), patch.object(accounts, "call", return_value=exchange):
            result = self.client.post("/api/login", headers={"Origin": "https://docdesk-test.vercel.app"},
                                      json={"name": "reader@example.test", "password": "test-password"})
        self.assertEqual(result.status_code, 200)
        self.assertIn("HttpOnly", result.headers["Set-Cookie"])
        db.assert_called_once()

    def test_google_callback_verifies_thin_exchange_before_recording(self):
        token = "provider-token-aaaaaaa"
        self.client.cookies.set("dd_google_flow", "v" * 43)
        with patch.object(rag, "HOSTED", True), patch.object(
            accounts, "call", side_effect=[{"access_token": token}, SAMPLE]
        ) as provider, patch.object(profiles, "record_sign_in") as record:
            result = self.client.get("/auth/google/callback?code=synthetic", follow_redirects=False)
        self.assertEqual(result.status_code, 303)
        self.assertEqual(result.headers["Location"], "/")
        self.assertEqual(provider.call_args.args, ("/user",))
        self.assertEqual(provider.call_args.kwargs, {"token": token, "method": "GET"})
        record.assert_called_once_with(SAMPLE)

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
