"""Local web UI for the planner, served on 127.0.0.1 only."""

import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib.parse import parse_qs

from start_planner.i18n import DEFAULT_LANGUAGE, LANGUAGES, translate
from start_planner.state import PlannerState

UI_PATH = Path(__file__).with_name("ui.html")


class PlannerServer:
    def __init__(
        self,
        state: PlannerState,
        apply_changes: Callable[[], Dict[str, Any]],
        apply_progress: Callable[[], Dict[str, Any]],
    ) -> None:
        self.state = state
        self.apply_changes = apply_changes
        self.apply_progress = apply_progress
        # Any page in the user's browser can reach localhost, so every API call
        # must carry this per-run token taken from the URL we open.
        self.token = secrets.token_urlsafe(16)
        # Page language, set from SportOrg's interface language.
        self.language = DEFAULT_LANGUAGE
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def url(self) -> str:
        assert self._httpd is not None
        port = self._httpd.server_address[1]
        return "http://127.0.0.1:{}/?token={}".format(port, self.token)

    def start(self, port: int = 0) -> str:
        if self._httpd is None:
            handler = _make_handler(self)
            self._httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
            self._httpd.daemon_threads = True
            self._thread = threading.Thread(
                target=self._httpd.serve_forever, name="planner-http", daemon=True
            )
            self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    def handle_api(self, path: str, body: Dict[str, Any]) -> Dict[str, Any]:
        if path == "/api/state":
            return self._view()
        if path == "/api/group":
            self.state.set_group(
                str(body["id"]), str(body.get("first_start", "")), str(body["interval"])
            )
        elif path == "/api/move":
            time = body.get("time")
            self.state.move_person(
                str(body["person"]),
                None if time is None else int(time),
                str(body["swap"]) if body.get("swap") else None,
            )
        elif path == "/api/reset":
            self.state.reset_edits()
        elif path == "/api/layout-by-course":
            self.state.layout_by_course()
        elif path == "/api/rules":
            self.state.set_rules(body)
        elif path == "/api/layout":
            corridors = body.get("corridors")
            if not isinstance(corridors, list):
                raise ValueError("corridors must be a list")
            self.state.set_layout(corridors)
        elif path == "/api/draw":
            seed = body.get("seed")
            self.state.run_draw(int(seed) if seed is not None else None)
        elif path == "/api/apply":
            self.apply_changes()
        else:
            raise LookupError(path)
        return self._view()

    def _view(self) -> Dict[str, Any]:
        view = self.state.view()
        view["apply"] = self.apply_progress()
        return view


def _make_handler(server: PlannerServer):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            # stdout belongs to the plugin protocol; keep the server quiet.
            pass

        def _authorized(self) -> bool:
            query = self.path.partition("?")[2]
            params = dict(p.partition("=")[::2] for p in query.split("&") if p)
            token = params.get("token") or self.headers.get("X-Planner-Token", "")
            return secrets.compare_digest(str(token), server.token)

        def _send(self, status: int, payload: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def _send_json(self, status: int, data: Dict[str, Any]) -> None:
            payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send(status, payload, "application/json; charset=utf-8")

        def do_GET(self) -> None:
            path = self.path.partition("?")[0]
            if not self._authorized():
                self._send(403, b"Forbidden", "text/plain")
                return
            if path == "/":
                # ?lang= picks the page language by hand; else SportOrg's.
                query = parse_qs(self.path.partition("?")[2])
                language = (query.get("lang") or [server.language])[0]
                if language not in LANGUAGES:
                    language = server.language
                page = translate(UI_PATH.read_text(encoding="utf-8"), language)
                self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            elif path == "/api/state":
                self._send_json(200, server.handle_api(path, {}))
            else:
                self._send(404, b"Not found", "text/plain")

        def do_POST(self) -> None:
            path = self.path.partition("?")[0]
            if not self._authorized():
                self._send_json(403, {"error": "forbidden"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("Body must be an object")
                self._send_json(200, server.handle_api(path, body))
            except LookupError:
                self._send_json(404, {"error": "not found"})
            except (ValueError, TypeError) as exc:
                self._send_json(400, {"error": str(exc)})

    return Handler
