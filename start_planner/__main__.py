"""SportOrg start planner plugin: stdio JSON-RPC entry point."""

import json
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Dict, List

if not __package__:
    # Started as a file path (SportOrg's "executable + arguments" setup), so
    # make the package importable from its parent folder.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from start_planner import __version__
from start_planner.server import PlannerServer
from start_planner.state import PlannerState

PLUGIN_INFO = {
    "id": "phylosof.start_planner",
    "name": "Start planner",
    "version": __version__,
}

MENU_GROUP = "Start planner"

LABELS = {
    "ru": {"open": "Планировщик старта", "tooltip": "Первый и последний старт групп, конфликты, жеребьёвка"},
    "uk": {"open": "Планувальник старту", "tooltip": "Перший і останній старт груп, конфлікти, жеребкування"},
    "en": {"open": "Start planner", "tooltip": "Group start windows, conflicts and draw"},
}


class StartPlannerPlugin:
    def __init__(self, out=None, open_browser=webbrowser.open) -> None:
        self._out = out or sys.stdout
        self._write_lock = threading.Lock()
        self._next_id = 0
        self._pending: Dict[str, threading.Event] = {}
        self._responses: Dict[str, Dict[str, Any]] = {}
        self._open_browser = open_browser
        self.state = PlannerState(self.save_settings)
        self.server = PlannerServer(self.state, self.apply_changes)

    # Incoming messages

    def handle(self, message: Dict[str, Any]) -> None:
        if "method" in message and "id" in message:
            self.handle_request(message)
        elif "method" in message:
            self.handle_notification(message)
        elif "id" in message:
            self.handle_response(message)

    def handle_request(self, message: Dict[str, Any]) -> None:
        method = str(message.get("method", ""))
        request_id = message.get("id")
        params = message.get("params") or {}
        if not isinstance(params, dict):
            self.write_error(request_id, -32602, "Invalid params")
            return

        if method == "plugin.initialize":
            settings = params.get("settings") or {}
            plugin_settings = settings.get("plugin") if isinstance(settings, dict) else {}
            self.state.load(params.get("race") or {}, plugin_settings or {})
            self.write_result(
                request_id,
                {
                    "plugin": PLUGIN_INFO,
                    "capabilities": {
                        "menu": True,
                        "race_updates": True,
                        "person_updates": True,
                        "group_updates": True,
                        "organization_updates": True,
                        "course_updates": True,
                        "result_updates": False,
                        "settings": True,
                    },
                },
            )
            return

        if method == "plugin.menu.get":
            labels = _labels(str(params.get("language", "")))
            self.write_result(
                request_id,
                {
                    "items": [
                        {
                            "id": "open",
                            "label": labels["open"],
                            "tooltip": labels["tooltip"],
                            "enabled": True,
                            "visible": True,
                            "group": MENU_GROUP,
                            "order": 100,
                        }
                    ]
                },
            )
            return

        if method == "plugin.menu.execute":
            if params.get("id") != "open":
                self.write_error(request_id, -32601, "Unknown menu action")
                return
            url = self.server.start()
            self._open_browser(url)
            self.write_result(request_id, {"status": "ok", "message": url})
            return

        self.write_error(request_id, -32601, "Method not found")

    def handle_notification(self, message: Dict[str, Any]) -> None:
        method = str(message.get("method", ""))
        if method == "plugin.shutdown":
            self.server.stop()
            raise SystemExit(0)
        params = message.get("params")
        if method.startswith("sportorg.") and method.endswith(".update") and isinstance(params, dict):
            self.state.apply_update(method, params)

    def handle_response(self, message: Dict[str, Any]) -> None:
        key = str(message.get("id"))
        event = self._pending.pop(key, None)
        if event is not None:
            self._responses[key] = message
            event.set()

    # Outgoing messages

    def request(self, method: str, params: Dict[str, Any], timeout: float = 10.0) -> Dict[str, Any]:
        """Send a request to SportOrg and wait for its answer.

        Must not be called from the stdin thread, which delivers the answer.
        """
        with self._write_lock:
            self._next_id += 1
            key = "planner-{}".format(self._next_id)
        event = threading.Event()
        self._pending[key] = event
        self.write_message({"jsonrpc": "2.0", "id": key, "method": method, "params": params})
        if not event.wait(timeout):
            self._pending.pop(key, None)
            return {"error": {"message": "timeout"}}
        return self._responses.pop(key)

    def save_settings(self, settings: Dict[str, Any]) -> None:
        # Fire and forget: called with the state lock held, and the answer
        # only says "saved".
        with self._write_lock:
            self._next_id += 1
            key = "planner-{}".format(self._next_id)
        self.write_message(
            {"jsonrpc": "2.0", "id": key, "method": "sportorg.settings.update", "params": {"settings": settings}}
        )

    def apply_changes(self) -> Dict[str, Any]:
        groups, persons = self.state.pending_updates()
        applied: List[Dict[str, Any]] = []
        errors: List[str] = []
        # Groups first: corridor, order and interval, then the start times.
        for method, entity in [("sportorg.group.update", g) for g in groups] + [
            ("sportorg.person.update", p) for p in persons
        ]:
            answer = self.request(
                method,
                {"operation": "updated", "race_id": self.state.race_id, "entity": entity},
            )
            if "error" in answer:
                errors.append(str(answer["error"].get("message", "error")))
            else:
                applied.append(entity)
        self.state.mark_applied(applied)
        applied_groups = sum(1 for e in applied if e.get("object") == "Group")
        return {
            "applied": len(applied) - applied_groups,
            "groups": applied_groups,
            "errors": errors[:5],
            "failed": len(errors),
        }

    def write_result(self, request_id: Any, result: Dict[str, Any]) -> None:
        self.write_message({"jsonrpc": "2.0", "id": request_id, "result": result})

    def write_error(self, request_id: Any, code: int, message: str) -> None:
        self.write_message({"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}})

    def write_message(self, message: Dict[str, Any]) -> None:
        line = json.dumps(message, ensure_ascii=False) + "\n"
        with self._write_lock:
            self._out.write(line)
            self._out.flush()


def _labels(language: str) -> Dict[str, str]:
    return LABELS.get(language[:2].lower(), LABELS["en"])


def main() -> None:
    # SportOrg talks UTF-8; Windows consoles may default to another code page.
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
    plugin = StartPlannerPlugin()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stderr.write("Invalid JSON: {}\n".format(exc))
            sys.stderr.flush()
            continue
        if isinstance(message, dict):
            try:
                plugin.handle(message)
            except SystemExit:
                raise
            except Exception as exc:  # keep the plugin alive on a bad message
                sys.stderr.write("Error handling message: {!r}\n".format(exc))
                sys.stderr.flush()


if __name__ == "__main__":
    main()
