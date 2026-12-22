import re
import urllib.request

from start_planner.i18n import UK, language_of, translate
from start_planner.server import UI_PATH

from test_plugin import start

PAGE = UI_PATH.read_text(encoding="utf-8")


def test_every_phrase_is_on_the_page():
    missing = [source for source, _ in UK if source not in PAGE]
    assert missing == []


def test_ukrainian_page_has_no_russian_left():
    page = translate(PAGE, "uk")
    assert not re.search("[ыэъёЁЫЭЪ]", page)
    for word in ("Группа", "Применить", "Коллектив", "Жеребьёвка", "Конфликты", "Сбросить"):
        assert word not in page


def test_language_follows_sportorg():
    assert language_of("ru_RU") == "ru"
    assert language_of("uk_UA") == "uk"
    assert language_of("en_US") == "uk"
    assert language_of("") == "uk"


def test_page_is_served_in_sportorg_language(example_race):
    plugin, host, opened = start(example_race)  # SportOrg in Russian
    plugin.handle({"jsonrpc": "2.0", "id": 3, "method": "plugin.menu.execute", "params": {"id": "open"}})
    try:
        page = urllib.request.urlopen(opened[0], timeout=10).read().decode("utf-8")
        assert "Планировщик старта" in page
        plugin.handle({"jsonrpc": "2.0", "id": 4, "method": "plugin.menu.get", "params": {"language": "uk_UA"}})
        page = urllib.request.urlopen(opened[0], timeout=10).read().decode("utf-8")
        assert "Планувальник старту" in page and "Застосувати в SportOrg" in page
    finally:
        plugin.server.stop()
