"""Local employee recognition portal. Run python app.py --demo to try it."""
import argparse
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from contextlib import closing
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server

import views

ROOT = Path(__file__).resolve().parent
SCHEMA = """
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, login TEXT NOT NULL UNIQUE,
    salt BLOB NOT NULL, digest BLOB NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('employee', 'admin'))
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES employees,
    csrf TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS kudos (
    id INTEGER PRIMARY KEY, sender_id INTEGER NOT NULL REFERENCES employees,
    recipient_id INTEGER NOT NULL REFERENCES employees,
    message TEXT NOT NULL CHECK(length(trim(message)) BETWEEN 1 AND 280),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    is_visible BOOLEAN NOT NULL DEFAULT TRUE CHECK(is_visible IN (0, 1)),
    CHECK(sender_id <> recipient_id)
);
CREATE INDEX IF NOT EXISTS recent_visible ON kudos(is_visible, created_at DESC, id DESC);
"""
POSTS = """SELECT k.*, s.name AS sender, r.name AS recipient FROM kudos k
           JOIN employees s ON s.id=k.sender_id JOIN employees r ON r.id=k.recipient_id """
ORDER = " ORDER BY k.created_at DESC, k.id DESC"


def connect(filename):
    db = sqlite3.connect(filename, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def password_digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)


def add_employee(db, login, name, role, password):
    salt = os.urandom(16)
    return db.execute(
        "INSERT INTO employees(login,name,role,salt,digest) VALUES(?,?,?,?,?)",
        (login, name, role, salt, password_digest(password, salt)),
    ).lastrowid


def initialize(filename, demo=False):
    with closing(connect(filename)) as db, db:
        db.executescript(SCHEMA)
        if demo and not db.execute("SELECT 1 FROM employees LIMIT 1").fetchone():
            members = [("maya", "Maya Chen", "employee"), ("leo", "Leo Rivera", "employee"),
                       ("nora", "Nora Ellis", "admin")]
            ids = []
            for login, name, role in members:
                password = secrets.token_urlsafe(12)
                ids.append(add_employee(db, login, name, role, password))
                print(f"{role:8}  {login:6}  {password}")
            db.execute("INSERT INTO kudos(sender_id,recipient_id,message) VALUES(?,?,?)",
                       (ids[0], ids[1], "Thank you for walking me through my first release."))
            db.execute("INSERT INTO kudos(sender_id,recipient_id,message) VALUES(?,?,?)",
                       (ids[2], ids[0], "Your onboarding notes made the new team feel at home."))


def response(body, status="200 OK", headers=()):
    return status, list(headers), body


def redirect(path, headers=()):
    return response("", "303 See Other", [("Location", path), *headers])


def route(db, env):
    path = env["PATH_INFO"]
    method = env["REQUEST_METHOD"]
    if method == "GET" and path == "/style.css":
        return response((ROOT / "style.css").read_text(), headers=[("Content-Type", "text/css")])

    cookie = SimpleCookie()
    cookie.load(env.get("HTTP_COOKIE", ""))
    token = cookie["sid"].value if "sid" in cookie else ""
    user = db.execute("""SELECT e.id,e.name,e.role,s.csrf FROM sessions s JOIN employees e
                         ON e.id=s.employee_id WHERE s.token=? AND s.expires>?""",
                      (token, int(time.time()))).fetchone()
    form = {}
    if method == "POST":
        try:
            length = int(env.get("CONTENT_LENGTH") or "0")
        except ValueError:
            length = -1
        if not 0 <= length <= 16384:
            return response("Request too large.", "413 Payload Too Large")
        try:
            pairs = parse_qs(env["wsgi.input"].read(length).decode("utf-8"), keep_blank_values=True)
        except UnicodeError:
            return response("Invalid form.", "400 Bad Request")
        form = {key: values[0] for key, values in pairs.items()}

    if path == "/login" and method == "GET":
        return redirect("/") if user else response(views.login())
    if path == "/login" and method == "POST":
        employee = db.execute("SELECT * FROM employees WHERE login=?", (form.get("login",""),)).fetchone()
        if not employee or not hmac.compare_digest(password_digest(form.get("password",""), employee["salt"]), employee["digest"]):
            return response(views.login("Check your username and password."), "401 Unauthorized")
        session_id = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires <= ? OR token=?", (int(time.time()), token))
        db.execute("INSERT INTO sessions VALUES(?,?,?,?)",
                   (session_id, employee["id"], secrets.token_urlsafe(24), int(time.time())+28800))
        return redirect("/", [("Set-Cookie", f"sid={session_id}; Path=/; HttpOnly; SameSite=Strict")])
    if not user:
        return redirect("/login")
    if method == "POST" and not hmac.compare_digest(form.get("csrf", "").encode(), user["csrf"].encode()):
        return response("Invalid form token. Reload the page and try again.", "403 Forbidden")
    if path == "/logout" and method == "POST":
        db.execute("DELETE FROM sessions WHERE token=?", (token,))
        return redirect("/login", [("Set-Cookie", "sid=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")])

    def dashboard(error="", recipient="", message=""):
        people = db.execute("SELECT id,name FROM employees WHERE id<>? ORDER BY name,id", (user["id"],))
        feed = db.execute(POSTS + " WHERE k.is_visible=1" + ORDER + " LIMIT 20")
        return views.dashboard(user, people, feed, error, recipient, message)

    if path == "/" and method == "GET":
        return response(dashboard())
    if path == "/kudos" and method == "POST":
        message = form.get("message", "").strip()
        recipient = form.get("recipient", "")
        colleague = db.execute("SELECT id FROM employees WHERE id=? AND id<>?", (recipient, user["id"])).fetchone()
        if not colleague:
            return response(dashboard("Choose a colleague from the list.", recipient, message), "400 Bad Request")
        if not 1 <= len(message) <= 280 or "\x00" in message:
            return response(dashboard("Use 1 to 280 characters of plain text.", recipient, message), "400 Bad Request")
        db.execute("INSERT INTO kudos(sender_id,recipient_id,message) VALUES(?,?,?)", (user["id"], colleague["id"], message))
        return redirect("/")

    if path == "/moderation" or path.startswith("/moderation/"):
        if user["role"] != "admin":
            return response("Administrator access required.", "403 Forbidden")
        if path == "/moderation" and method == "GET":
            return response(views.moderation(user, db.execute(POSTS + ORDER)))
        parts = path.strip("/").split("/")
        if len(parts) == 3 and parts[1].isascii() and parts[1].isdecimal() and len(parts[1]) <= 18:
            item = db.execute(POSTS + " WHERE k.id=?", (int(parts[1]),)).fetchone()
            if item and parts[2] == "delete" and method == "GET":
                return response(views.confirm_delete(user, item))
            if item and parts[2] == "hide" and method == "POST":
                db.execute("UPDATE kudos SET is_visible=0 WHERE id=?", (item["id"],))
                return redirect("/moderation")
            if item and parts[2] == "delete" and method == "POST" and form.get("confirm") == "delete":
                db.execute("DELETE FROM kudos WHERE id=?", (item["id"],))
                return redirect("/moderation")
    return response("Page not found.", "404 Not Found")


def application(filename):
    def app(env, start_response):
        with closing(connect(filename)) as db, db:
            status, headers, body = route(db, env)
        if not any(k == "Content-Type" for k, _ in headers):
            headers.append(("Content-Type", "text/html; charset=utf-8"))
        headers.extend([("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                        ("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; form-action 'self'")])
        data = body.encode("utf-8")
        start_response(status, headers + [("Content-Length", str(len(data)))])
        return [data]
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="kudos.sqlite3")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--demo", action="store_true", help="Seed fictional users in an empty database.")
    args = parser.parse_args()
    initialize(args.db, args.demo)
    with make_server("127.0.0.1", args.port, application(args.db)) as server:
        print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
