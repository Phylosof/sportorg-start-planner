import io
import json
import threading
import urllib.request

from start_planner.__main__ import StartPlannerPlugin


class FakeHost:
    """Plays SportOrg: answers plugin requests written to the plugin's stdout."""

    def __init__(self):
        self.plugin = None
        self.sent = []

    def write(self, text):
        for line in text.splitlines():
            message = json.loads(line)
            self.sent.append(message)
            if "method" in message and "id" in message:
                reply = {"jsonrpc": "2.0", "id": message["id"], "result": {"updated": True}}
                threading.Thread(target=self.plugin.handle, args=(reply,)).start()

    def flush(self):
        pass


def start(example_race):
    host = FakeHost()
    opened = []
    plugin = StartPlannerPlugin(out=host, open_browser=opened.append)
    host.plugin = plugin
    plugin.handle({"jsonrpc": "2.0", "id": 1, "method": "plugin.initialize",
                   "params": {"protocol_version": 1, "settings": {"language": "ru_RU", "plugin": {}}, "race": example_race}})
    return plugin, host, opened


def call(url, path, body=None):
    base, _, query = url.partition("?")
    request = urllib.request.Request(base.rstrip("/") + path + "?" + query,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())


def test_initialize_and_menu(example_race):
    plugin, host, _ = start(example_race)
    init = host.sent[0]["result"]
    assert init["plugin"]["id"] == "phylosof.start_planner"
    plugin.handle({"jsonrpc": "2.0", "id": 2, "method": "plugin.menu.get", "params": {"language": "ru_RU"}})
    assert host.sent[-1]["result"]["items"][0]["label"] == "Планировщик старта"


def test_open_edit_and_apply_through_web_ui(example_race):
    plugin, host, opened = start(example_race)
    plugin.handle({"jsonrpc": "2.0", "id": 3, "method": "plugin.menu.execute", "params": {"id": "open"}})
    url = opened[0]
    try:
        state = call(url, "/api/state")
        gid = state["groups"][0]["id"]
        state = call(url, "/api/group", {"id": gid, "first_start": "12:00", "interval": "2"})
        assert next(g for g in state["groups"] if g["id"] == gid)["first_start_str"] == "12:00:00"
        state = call(url, "/api/apply", {})
        assert state["applied"]["failed"] == 0
        assert state["applied"]["applied"] > 0 and state["pending"] == 0
        updates = [m for m in host.sent if m.get("method") == "sportorg.person.update"]
        assert len(updates) == state["applied"]["applied"]
        assert any(m.get("method") == "sportorg.settings.update" for m in host.sent)
    finally:
        plugin.server.stop()


def test_api_requires_token(example_race):
    plugin, _, opened = start(example_race)
    plugin.handle({"jsonrpc": "2.0", "id": 3, "method": "plugin.menu.execute", "params": {"id": "open"}})
    base = opened[0].partition("?")[0]
    try:
        try:
            urllib.request.urlopen(base + "api/state", timeout=5)
            raise AssertionError("expected 403")
        except urllib.error.HTTPError as error:
            assert error.code == 403
    finally:
        plugin.server.stop()
