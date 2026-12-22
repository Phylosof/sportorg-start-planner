import re
import urllib.request

from start_planner.i18n import EN, UK, language_of, translate
from start_planner.server import UI_PATH

from test_plugin import start

PAGE = UI_PATH.read_text(encoding="utf-8")


def test_every_phrase_is_on_the_page():
    missing = [source for source, _ in UK if source not in PAGE]
    assert missing == []


def test_ukrainian_page_has_no_russian_left():
    page = "\n".join(l for l in translate(PAGE, "uk").splitlines() if 'id="lang"' not in l)
    assert not re.search("[ыэъёЁЫЭЪ]", page)
    for word in ("Группа", "Применить", "Коллектив", "Жеребьёвка", "Конфликты", "Сбросить"):
        assert word not in page


def test_english_page_has_no_cyrillic_outside_the_language_menu():
    assert [s for s, _ in EN] == [s for s, _ in UK]
    lines = [l for l in translate(PAGE, "en").splitlines() if 'id="lang"' not in l]
    assert [l for l in lines if re.search("[А-Яа-яІіЇїЄє]", l)] == []


def test_language_follows_sportorg():
    assert language_of("ru_RU") == "ru"
    assert language_of("uk_UA") == "uk"
    assert language_of("en_US") == "en"
    assert language_of("de_DE") == "uk"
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
        page = urllib.request.urlopen(opened[0] + "&lang=en", timeout=10).read().decode("utf-8")
        assert "Start planner" in page and '<html lang="en">' in page
    finally:
        plugin.server.stop()
