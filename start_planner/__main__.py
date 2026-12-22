"""SportOrg start planner plugin: stdio JSON-RPC entry point."""

import io
import json
import os
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict

if not __package__:
    # Started as a file path (SportOrg's "executable + arguments" setup), so
    # make the package importable from its parent folder.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from start_planner import __version__
from start_planner.i18n import language_of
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
        self._pending: Dict[str, Callable[[Dict[str, Any]], None]] = {}
        self._progress_lock = threading.Lock()
        self.progress: Dict[str, Any] = {"running": False, "total": 0, "done": 0, "failed": 0, "errors": []}
        self._open_browser = open_browser
        self.state = PlannerState(self.save_settings)
        self.server = PlannerServer(self.state, self.apply_changes, self.apply_progress)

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
            if isinstance(settings, dict) and settings.get("language"):
                self.server.language = language_of(str(settings["language"]))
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
            if params.get("language"):
                self.server.language = language_of(str(params["language"]))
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
        with self._write_lock:
            callback = self._pending.pop(str(message.get("id")), None)
        if callback is not None:
            callback(message)

    # Outgoing messages

    def _new_id(self) -> str:
        with self._write_lock:
            self._next_id += 1
            return "planner-{}".format(self._next_id)

    def save_settings(self, settings: Dict[str, Any]) -> None:
        # Fire and forget: called with the state lock held, and the answer
        # only says "saved".
        self.write_message(
            {"jsonrpc": "2.0", "id": self._new_id(), "method": "sportorg.settings.update", "params": {"settings": settings}}
        )

    def apply_changes(self) -> Dict[str, Any]:
        """Send every pending change to SportOrg at once and return.

        SportOrg applies plugin updates on its once-a-second GUI timer, so
        waiting for each answer before sending the next took a second per
        starter. All requests go out together; answers update the progress
        and the plan as they arrive, including late ones.
        """
        with self._progress_lock:
            if self.progress.get("running"):
                return dict(self.progress)
            groups, persons = self.state.pending_updates()
            updates = [("sportorg.group.update", g) for g in groups] + [
                ("sportorg.person.update", p) for p in persons
            ]
            self.progress = {"running": bool(updates), "total": len(updates), "done": 0, "failed": 0, "errors": []}
            snapshot = dict(self.progress)
        for method, entity in updates:
            key = self._new_id()
            with self._write_lock:
                self._pending[key] = self._apply_callback(entity)
            self.write_message(
                {
                    "jsonrpc": "2.0",
                    "id": key,
                    "method": method,
                    "params": {"operation": "updated", "race_id": self.state.race_id, "entity": entity},
                }
            )
        return snapshot

    def _apply_callback(self, entity: Dict[str, Any]):
        def on_answer(message: Dict[str, Any]) -> None:
            if "error" in message:
                error = message.get("error") or {}
                with self._progress_lock:
                    self.progress["failed"] += 1
                    if len(self.progress["errors"]) < 5:
                        self.progress["errors"].append(str(error.get("message", "error")))
            else:
                self.state.mark_applied([entity])
                with self._progress_lock:
                    self.progress["done"] += 1
            with self._progress_lock:
                answered = self.progress["done"] + self.progress["failed"]
                finished = answered >= self.progress["total"] and self.progress["running"]
                clean = finished and not self.progress["failed"]
            if clean:
                # SportOrg now holds the plan, so later changes made there
                # must show up instead of being hidden by stored edits.
                self.state.on_applied()
            if finished:
                with self._progress_lock:
                    self.progress["running"] = False

        return on_answer

    def apply_progress(self) -> Dict[str, Any]:
        with self._progress_lock:
            return dict(self.progress, errors=list(self.progress.get("errors", [])))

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


def _open_std_streams() -> None:
    """Make stdin/stdout usable in a windowed (no console) Windows build.

    SportOrg passes pipes as the standard handles, but a GUI-subsystem
    executable may start with ``sys.stdin``/``sys.stdout`` set to None.
    """
    if os.name == "nt" and (sys.stdin is None or sys.stdout is None):
        import ctypes
        import msvcrt

        kernel32 = ctypes.windll.kernel32
        if sys.stdin is None:
            handle = kernel32.GetStdHandle(-10)
            sys.stdin = io.open(msvcrt.open_osfhandle(handle, os.O_RDONLY), "r", encoding="utf-8")
        if sys.stdout is None:
            handle = kernel32.GetStdHandle(-11)
            sys.stdout = io.open(msvcrt.open_osfhandle(handle, 0), "w", encoding="utf-8")
    if sys.stderr is None:
        # Nowhere to log to; keep writes from failing.
        sys.stderr = open(os.devnull, "w")
    # SportOrg talks UTF-8; Windows consoles may default to another code page.
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def main() -> None:
    _open_std_streams()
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
