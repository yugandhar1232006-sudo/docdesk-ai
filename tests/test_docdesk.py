import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from docdesk.web import app
from docdesk import auth, rag

P = dict(id="D2", title="CSV exports", body="A CSV export link expires after 24 hours.", similarity=0.92)
ORIGIN = {"Origin":"http://localhost"}

class Routes(unittest.TestCase):
    def setUp(self):
        p=patch.dict("os.environ",{"DOCDESK_OWNER":"owner","DOCDESK_PASSWORD_HASH":auth.password_hash("test-pass"),
           "DOCDESK_SESSION_KEY":"s"*48})
        p.start(); self.addCleanup(p.stop)
        self.client=TestClient(app,base_url="http://localhost")

    def login(self):
        with patch.object(auth,"reserve_login",return_value=True):
            return self.client.post("/api/login",headers=ORIGIN,json={"name":"owner","password":"test-pass"})

    def test_signed_out(self):
        self.assertIn("Sign in",self.client.get("/").text)
        self.assertEqual(self.client.get("/api/sources").status_code,401)
        self.assertEqual(self.client.post("/api/ask",headers=ORIGIN,json={"question":"Hi"}).status_code,401)
        self.assertEqual(self.client.get("/assets/index.html").status_code,404)

    def test_login_and_logout(self):
        r=self.login(); self.assertEqual(r.status_code,200)
        self.assertIn("HttpOnly",r.headers["set-cookie"])
        self.assertIn("SameSite=strict",r.headers["set-cookie"])
        self.assertIn("Ask your own documents",self.client.get("/").text)
        self.assertIn("Search the product manual",self.client.get("/handbook").text)
        self.assertEqual(self.client.get("/api/sources").status_code,200)
        self.assertEqual(self.client.post("/api/logout",headers=ORIGIN).status_code,200)
        self.assertEqual(self.client.get("/api/sources").status_code,401)

    def test_wrong_and_rate_limited(self):
        with patch.object(auth,"reserve_login",return_value=True):
            self.assertEqual(self.client.post("/api/login",headers=ORIGIN,json={"name":"owner","password":"incorrect"}).status_code,401)
        with patch.object(auth,"reserve_login",return_value=False):
            self.assertEqual(self.login_without_mock().status_code,429)

    def login_without_mock(self):
        return self.client.post("/api/login",headers=ORIGIN,json={"name":"owner","password":"test-pass"})

    def test_cross_origin_denied(self):
        with patch.object(auth,"reserve_login") as reserve:
            r=self.client.post("/api/login",headers={"Origin":"https://elsewhere.example"},json={"name":"owner","password":"test-pass"})
            self.assertEqual(r.status_code,403); reserve.assert_not_called()

    def test_answer_abstention_and_citation(self):
        self.login()
        with patch.object(rag,"retrieve",return_value=[P]), patch.object(rag,"generate",return_value={
            "supported":True,"source_id":"D2","quote":P["body"]
        }):
            r=self.client.post("/api/ask",headers=ORIGIN,json={"question":"When do links expire?"})
            self.assertEqual((r.json()["status"],r.json()["citation"]),("answered","D2"))
        with patch.object(rag,"retrieve",return_value=[dict(P,similarity=0.1)]), patch.object(rag,"generate") as gen:
            r=self.client.post("/api/ask",headers=ORIGIN,json={"question":"Can it email on Fridays?"})
            self.assertEqual(r.json()["status"],"insufficient");gen.assert_not_called()

    def test_forged_session_and_quote(self):
        token=auth.sign()
        self.assertTrue(auth.valid(token))
        self.assertFalse(auth.valid(token+"x"))
        self.assertIsNone(rag.check_evidence(dict(supported=True,source_id="D2",quote="48 hours"),[P]))

if __name__ == "__main__":
    unittest.main()
