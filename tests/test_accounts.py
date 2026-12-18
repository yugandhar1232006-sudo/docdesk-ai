import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from fastapi.testclient import TestClient
from docdesk import accounts
from docdesk.web import app

ORIGIN="http://localhost"
API={"Origin":ORIGIN}
EMAIL="reader@example.test"
TOKEN={"access_token":"fake-test-provider-token-not-a-secret", "expires_in":3600}

class ManagedAccounts(unittest.TestCase):
    def setUp(self):
        p=patch.dict("os.environ",{"DOCDESK_SUPABASE_URL":"https://testproject.supabase.co",
            "DOCDESK_SUPABASE_KEY":"fake-test-key","DOCDESK_ORIGIN":ORIGIN})
        p.start(); self.addCleanup(p.stop)
        self.client=TestClient(app,base_url=ORIGIN)

    def test_signup_and_confirms_without_granting_workspace_session(self):
        with patch.object(accounts,"call",return_value=TOKEN) as provider:
            self.assertEqual(self.client.post("/api/signup",headers=API,json={
                "email":EMAIL,"password":"first-password"
            }).status_code,200)
            self.assertEqual(self.client.post("/api/signup/confirm",headers=API,json={
                "email":EMAIL,"code":"12345678"
            }).status_code,200)
            self.assertEqual(provider.call_args.args[1]["type"], "email")
            self.assertEqual(self.client.get("/api/sources").status_code,401)

    def test_password_account_session_requires_confirmed_email(self):
        with patch.object(accounts,"call",return_value=TOKEN):
            r=self.client.post("/api/login",headers=API,json={"name":EMAIL,"password":"first-password"})
            self.assertIn("HttpOnly",r.headers["set-cookie"])
        with patch.object(accounts,"call",return_value={"id":"fake-user"}):
            self.assertEqual(self.client.get("/api/sources").status_code,401)
        with patch.object(accounts,"call",return_value={"id":"fake-user","email_confirmed_at":"2026-01-01"}):
            self.assertEqual(self.client.get("/api/sources").status_code,200)

    def test_recovery_non_enumeration_and_separate_cookie(self):
        with patch.object(accounts,"call",side_effect=accounts.ProviderError(400)):
            hidden=self.client.post("/api/recover",headers=API,json={"email":EMAIL})
            self.assertEqual((hidden.status_code,hidden.json()),(200,{"ok":True}))
        self.assertEqual(self.client.post("/api/recover/password",headers=API,json={"password":"replacement-strong"}).status_code,401)
        with patch.object(accounts,"call",return_value=TOKEN):
            r=self.client.post("/api/recover/confirm",headers=API,json={"email":EMAIL,"code":"123456"})
            self.assertIn("dd_recovery",r.headers["set-cookie"])
            self.assertNotIn("dd_account",r.headers["set-cookie"])
            self.assertEqual(self.client.get("/api/sources").status_code,401)
            self.assertEqual(self.client.post("/api/recover/password",headers=API,json={
                "password":"replacement-strong"
            }).status_code,200)
            self.assertIsNone(self.client.cookies.get("dd_recovery"))

    def test_google_pkce_bound_to_same_browser(self):
        self.assertEqual(self.client.get("/auth/google/callback?code=unbound",follow_redirects=False).headers["location"],"/?auth=google-error")
        self.assertEqual(self.client.post("/api/google",headers={"Origin":"https://other.example"}).status_code,403)
        r=self.client.post("/api/google",headers=API)
        self.assertIn("HttpOnly",r.headers["set-cookie"])
        p=urlsplit(r.json()["url"]); q=parse_qs(p.query)
        self.assertEqual(p.netloc,"testproject.supabase.co")
        self.assertEqual(q["redirect_to"],[ORIGIN+"/auth/google/callback"])
        self.assertEqual(q["code_challenge_method"],["s256"])
        verifier=self.client.cookies.get("dd_google_flow")
        self.assertNotIn(verifier,r.json()["url"])
        with patch.object(accounts,"call",return_value=TOKEN) as provider:
            r=self.client.get("/auth/google/callback?code=authorized-code",follow_redirects=False)
            provider.assert_called_once_with("/token?grant_type=pkce",{"auth_code":"authorized-code","code_verifier":verifier})
            self.assertEqual(r.headers["location"],"/")
            self.assertTrue(self.client.cookies.get("dd_account"))
            self.assertIsNone(self.client.cookies.get("dd_google_flow"))

    def test_unconfigured_provider_fails_closed(self):
        with patch.dict("os.environ",{"DOCDESK_SUPABASE_KEY":""}):
            self.assertEqual(self.client.post("/api/google",headers=API).status_code,503)
            self.assertEqual(self.client.post("/api/recover",headers=API,json={"email":EMAIL}).status_code,503)
