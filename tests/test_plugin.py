import io
import json
import threading
import time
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
                threading.Thread(target=self._answer_later, args=(reply,)).start()

    def _answer_later(self, reply):
        time.sleep(0.2)  # SportOrg answers from its GUI timer, not at once
        self.plugin.handle(reply)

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
        started = time.monotonic()
        state = call(url, "/api/apply", {})
        while state["apply"]["running"]:
            time.sleep(0.05)
            state = call(url, "/api/state")
        # Answers take 0.2 s each; sent together they must not add up.
        assert time.monotonic() - started < 3
        apply = state["apply"]
        assert apply["failed"] == 0 and apply["done"] == apply["total"] > 30
        assert state["pending"] == 0
        sent = [m for m in host.sent if m.get("method") in ("sportorg.person.update", "sportorg.group.update")]
        assert len(sent) == apply["total"]
        saved = [m for m in host.sent if m.get("method") == "sportorg.settings.update"]
        plan = saved[-1]["params"]["settings"]["races"][example_race["id"]]
        assert plan["corridor_starts"] == {} and plan["groups"] == {}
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
