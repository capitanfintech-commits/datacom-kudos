import io
import re
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

from app import add_employee, application, connect, initialize


class KudosTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.filename = Path(directory.name) / "test.sqlite3"
        initialize(self.filename)
        with closing(connect(self.filename)) as db, db:
            for login, role in (("one", "employee"), ("two", "employee"), ("admin", "admin")):
                add_employee(db, login, login.title(), role, "local-test")
        self.app = application(self.filename)
        self.cookie = self.csrf = ""

    def request(self, path, data=None, status=200):
        env = {}
        setup_testing_defaults(env)
        env.update(PATH_INFO=path, HTTP_COOKIE=self.cookie)
        if data is not None:
            body = urlencode(data).encode()
            env.update(REQUEST_METHOD="POST", CONTENT_LENGTH=str(len(body)))
            env["wsgi.input"] = io.BytesIO(body)
        result = {}
        def start(code, headers):
            result.update(code=int(code.split()[0]), headers=dict(headers))
        text = b"".join(self.app(env, start)).decode()
        self.assertEqual(result["code"], status, text[:250])
        cookie = result["headers"].get("Set-Cookie")
        if cookie:
            self.cookie = cookie.split(";")[0]
        match = re.search(r'name="csrf" value="([^"]+)"', text)
        if match:
            self.csrf = match[1]
        return text

    def login(self, login):
        self.request("/login", {"login": login, "password": "local-test"}, 303)
        self.request("/")

    def send(self, message="Excellent handover", recipient="2", status=303):
        return self.request("/kudos", {"csrf": self.csrf, "recipient": recipient, "message": message}, status)

    def test_session_and_signout(self):
        self.request("/", status=303)
        self.request("/login", {"login":"one", "password":"wrong"}, 401)
        self.login("one")
        old_cookie = self.cookie
        self.request("/logout", {"csrf": self.csrf}, 303)
        self.cookie = old_cookie
        self.request("/", status=303)

    def test_shared_feed_persists_and_escapes_text(self):
        self.login("one")
        self.send("  <team> thanks  ")
        self.app = application(self.filename)
        self.login("two")
        page = self.request("/")
        self.assertIn("&lt;team&gt; thanks", page)
        self.assertNotIn("<team>", page)
        with closing(connect(self.filename)) as db:
            row = db.execute("SELECT * FROM kudos").fetchone()
            self.assertEqual((row["sender_id"], row["recipient_id"], row["message"], row["is_visible"]),
                             (1, 2, "<team> thanks", 1))

    def test_validation_and_sender_identity(self):
        self.login("one")
        for recipient, message in [("1", "hi"), ("999", "hi"), ("", "hi"), ("2", "  "), ("2", "a"*281)]:
            with self.subTest(recipient=recipient, length=len(message)):
                self.send(message, recipient, 400)
        self.request("/kudos", {"recipient":"2","message":"accepted","csrf":self.csrf,"sender_id":"3"}, 303)
        with closing(connect(self.filename)) as db:
            self.assertEqual([tuple(row) for row in db.execute("SELECT sender_id, message FROM kudos")],
                             [(1, "accepted")])
        self.send("a"*280)

    def test_employee_cannot_moderate(self):
        self.login("one")
        self.send()
        self.request("/moderation", status=403)
        self.request("/moderation/1/delete", status=403)
        for action in ("hide", "delete"):
            self.request("/moderation/1/" + action, {"csrf":self.csrf,"confirm":"delete"}, 403)
        self.assertIn("Excellent handover", self.request("/"))

    def test_admin_hide_then_confirm_delete(self):
        self.login("one")
        self.send()
        self.login("admin")
        self.request("/moderation/1/hide", {"csrf":self.csrf}, 303)
        self.assertNotIn("Excellent handover", self.request("/"))
        self.assertIn("Hidden", self.request("/moderation"))
        self.assertIn("Delete permanently", self.request("/moderation/1/delete"))
        self.request("/moderation/1/delete", {"csrf":self.csrf}, 404)
        self.assertIn("Excellent handover", self.request("/moderation"))
        self.request("/moderation/1/delete", {"csrf":self.csrf,"confirm":"delete"}, 303)
        self.assertNotIn("Excellent handover", self.request("/moderation"))
        self.request("/moderation/1/delete", status=404)

    def test_form_token_required_for_mutations(self):
        self.login("one")
        self.request("/kudos", {"recipient":"2", "message":"invalid"}, 403)
        self.send()
        self.login("admin")
        self.request("/moderation/1/hide", {"csrf":"invalid"}, 403)
        self.request("/moderation/1/delete", {"confirm":"delete"}, 403)
        self.assertIn("Excellent handover", self.request("/"))

    def test_newest_visible_twenty_with_stable_ties(self):
        self.login("one")
        with closing(connect(self.filename)) as db, db:
            for i in range(1, 24):
                db.execute("""INSERT INTO kudos(sender_id,recipient_id,message,created_at,is_visible)
                              VALUES(1,2,?,'2026-01-01 00:00:00',?)""", (f"Thanks {i:02d}", i != 23))
        result = re.findall(r'<p class="message">Thanks (\d+)</p>', self.request("/"))
        self.assertEqual(result, [f"{i:02d}" for i in range(22,2,-1)])


if __name__ == "__main__":
    unittest.main()
