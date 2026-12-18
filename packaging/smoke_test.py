"""Start the built executable the way SportOrg does and check it answers."""

import json
import subprocess
import sys

EXE = sys.argv[1]

process = subprocess.Popen(
    [EXE],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    encoding="utf-8",
    bufsize=1,
)
race = {"object": "Race", "id": "r", "persons": [], "groups": [], "courses": [], "organizations": []}
for message in (
    {"jsonrpc": "2.0", "id": 1, "method": "plugin.initialize",
     "params": {"protocol_version": 1, "settings": {"plugin": {}}, "race": race}},
    {"jsonrpc": "2.0", "id": 2, "method": "plugin.menu.get", "params": {"language": "ru_RU"}},
):
    process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
    process.stdin.flush()
    answer = json.loads(process.stdout.readline())
    print(json.dumps(answer))  # ASCII-only: the CI console is cp1252
    assert answer["id"] == message["id"] and "result" in answer, answer

assert answer["result"]["items"][0]["label"] == "Планировщик старта"
process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "plugin.shutdown", "params": {}}) + "\n")
process.stdin.flush()
assert process.wait(timeout=20) == 0
print("smoke test passed")
