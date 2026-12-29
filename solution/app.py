"""HTTP-сервер учебного приложения. Запуск из корня: python solution/app.py."""
import argparse
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from common import ROOT, RequestError, SubmissionFailure
from controllers import Router
from database import connect, initialize
from policy import FingerprintingPolicy
from sessions import SessionService

STATIC = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css")}
for script in ["app", "login", "applicant", "officer", "admin", "cards", "fields"]:
    STATIC[f"/{script}.js"] = (f"{script}.js", "text/javascript")
for script in (ROOT / "forms").glob("*.js"):
    STATIC[f"/forms/{script.name}"] = (f"forms/{script.name}", "text/javascript")


class Handler(BaseHTTPRequestHandler):
    def send_content(self, status, data, mime, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def json_response(self, result, status=200, cookie=None):
        self.send_content(status, json.dumps(result, ensure_ascii=False, default=asdict).encode(),
                          "application/json; charset=utf-8", cookie)

    def token(self):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        return cookies["session"].value if "session" in cookies else ""

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in STATIC:
            name, mime = STATIC[path]
            self.send_content(200, (ROOT / name).read_bytes(), mime + "; charset=utf-8")
            return
        try:
            with closing(connect(self.server.database)) as db, db:
                db.execute("BEGIN")
                result = Router(db, self.server.policy).get(self.token(), path)
            if path.startswith("/api/file/"):
                self.send_content(200, result["data"], result["mime"])
            else:
                self.json_response(result)
        except RequestError as error:
            self.json_response({"error": str(error)}, error.status)
        except sqlite3.Error:
            self.json_response({"error": "Не удалось прочитать данные. Попробуйте ещё раз."}, 503)

    def do_POST(self):
        action = urlsplit(self.path).path.removeprefix("/api/")
        dispatched = False
        try:
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise RequestError("Ожидаются данные формы.")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 24 * 1024 * 1024:
                raise RequestError("Слишком большой или пустой запрос.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise RequestError("Ожидаются данные формы.")
            with closing(connect(self.server.database)) as db, db:
                # При подаче блокировку берёт beginAndLockSlot после валидации (UC22).
                if action != "submit":
                    db.execute("BEGIN" if action == "preview" else "BEGIN IMMEDIATE")
                router = Router(db, self.server.policy)
                dispatched = True
                result, token = router.post(self.token(), action, data)
            cookie = None
            if token is not None:
                ttl = SessionService.sessionSeconds if token else 0
                cookie = f"session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={ttl}"
            self.json_response(result, cookie=cookie)
        except SubmissionFailure as error:
            self.json_response({"error": str(error), "outcome": error.outcome}, error.status)
        except RequestError as error:
            self.json_response({"error": str(error)}, error.status)
        except (ValueError, UnicodeError):
            self.json_response({"error": "Проверьте данные формы."}, 400)
        except sqlite3.IntegrityError:
            self.json_response({"error": "Данные уже изменились. Проверьте выбор."}, 409)
        except sqlite3.Error:
            if action == "submit":
                failure = SubmissionFailure("unknown" if dispatched else "rolledBack")
                self.json_response({"error": str(failure), "outcome": failure.outcome}, failure.status)
            else:
                self.json_response({"error": "Не удалось выполнить действие. Обновите данные."}, 503)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=ROOT / "data.sqlite3")
    args = parser.parse_args()
    policy = FingerprintingPolicy()
    initialize(args.db)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.database = args.db
        server.policy = policy
        print(f"Откройте http://127.0.0.1:{args.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
