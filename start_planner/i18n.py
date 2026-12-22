"""Interface languages of the planner page.

The page is written in Russian; other languages are produced by replacing
whole phrases, longest first, so the page keeps a single source.
"""

from typing import List, Tuple

DEFAULT_LANGUAGE = "uk"

UK: List[Tuple[str, str]] = [
    ('<html lang="ru">', '<html lang="uk">'),
    ("Планировщик старта", "Планувальник старту"),
    ("Старт нового коридора", "Старт нового коридору"),
    ("Зазор между группами одной дистанции, мин", "Проміжок між групами однієї дистанції, хв"),
    ("Макс. стартующих в минуту (0 — без ограничения)", "Макс. стартуючих за хвилину (0 — без обмеження)"),
    ("Коллективы не подряд", "Колективи не поспіль"),
    (
        "Разложить все группы по коридорам по дистанциям: одна дистанция — один коридор",
        "Розкласти всі групи по коридорах за дистанціями: одна дистанція — один коридор",
    ),
    (">По дистанциям<", ">За дистанціями<"),
    ("Перемешать участников внутри групп, разводя коллективы", "Перемішати учасників усередині груп, розводячи колективи"),
    (">Жеребьёвка<", ">Жеребкування<"),
    (
        "Забыть все неприменённые правки и жеребьёвку и показать то, что сейчас в SportOrg",
        "Забути всі незастосовані зміни та жеребкування і показати те, що зараз у SportOrg",
    ),
    ("Сбросить правки", "Скинути зміни"),
    ("Применить в SportOrg", "Застосувати в SportOrg"),
    ("Группы по стартовым коридорам", "Групи за стартовими коридорами"),
    (
        "Если коридоры в SportOrg не заданы, каждая дистанция получает свой коридор. Перетаскивайте группы за ⋮⋮, "
        "чтобы менять порядок и коридор. Первый старт задаётся у первой группы коридора, следующие группы "
        "рассчитываются автоматически. Чтобы закрепить группу на своём времени, впишите его; × вернёт "
        "автоматический расчёт.",
        "Якщо коридори в SportOrg не задані, кожна дистанція отримує свій коридор. Перетягуйте групи за ⋮⋮, "
        "щоб змінювати порядок і коридор. Перший старт задається для першої групи коридору, наступні групи "
        "розраховуються автоматично. Щоб закріпити групу на її часі, впишіть його; × поверне "
        "автоматичний розрахунок.",
    ),
    ("<th>Группа</th><th>Дистанция</th><th class=\"num\">Участников</th><th>Первый старт</th>"
     "<th class=\"num\">Интервал, мин</th>",
     "<th>Група</th><th>Дистанція</th><th class=\"num\">Учасників</th><th>Перший старт</th>"
     "<th class=\"num\">Інтервал, хв</th>"),
    ("<th>Последний старт</th><th class=\"num\">Конфликты</th>",
     "<th>Останній старт</th><th class=\"num\">Конфлікти</th>"),
    ("Шкала старта", "Шкала старту"),
    ("Полоса — окно старта группы, отметки — стартующие.", "Смуга — вікно старту групи, позначки — ті, хто стартує."),
    ("слишком близко к другой группе этой дистанции", "занадто близько до іншої групи цієї дистанції"),
    ("один коллектив подряд", "один колектив поспіль"),
    ("<h2>Шахматка</h2>", "<h2>Шахматка</h2>"),
    (
        "Минуты по строкам, коридоры по столбцам. Перетащите участника на другую минуту своего коридора, чтобы "
        "перенести его старт, или на другого участника, чтобы поменять их местами. Перенесённые вручную показаны "
        "курсивом, неприменённые отмечены ●, конфликты подсвечены красным.",
        "Хвилини по рядках, коридори по стовпцях. Перетягніть учасника на іншу хвилину його коридору, щоб "
        "перенести його старт, або на іншого учасника, щоб поміняти їх місцями. Перенесені вручну показані "
        "курсивом, незастосовані позначені ●, конфлікти підсвічені червоним.",
    ),
    ("Стартовый протокол (нажмите на группу, чтобы отфильтровать)", "Стартовий протокол (натисніть на групу, щоб відфільтрувати)"),
    ("Стартовый протокол", "Стартовий протокол"),
    ("Показать все группы", "Показати всі групи"),
    ("<h2>Конфликты</h2>", "<h2>Конфлікти</h2>"),
    ("`Дистанция ${course.name}` : \"Без дистанции\"", "`Дистанція ${course.name}` : \"Без дистанції\""),
    ("`дист. ${group.course_name}`", "`дист. ${group.course_name}`"),
    ("\"  ·  версия \"", "\"  ·  версія \""),
    ("`Конфликтов: ${conflictCount}` : \"Конфликтов нет\"", "`Конфліктів: ${conflictCount}` : \"Конфліктів немає\""),
    ("`Не применено: ${", "`Не застосовано: ${"),
    ("view.pending_groups + \" гр.\"", "view.pending_groups + \" гр.\""),
    ("view.pending_persons + \" стартов\"", "view.pending_persons + \" стартів\""),
    ("\"Всё применено\"", "\"Усе застосовано\""),
    ("`Коридор ${corridor.corridor}<span class=\"sub\">${groups.length} гр., ${total} уч., старт ${corridor.start_str}"
     "${corridor.end_str ? \" — последний \"",
     "`Коридор ${corridor.corridor}<span class=\"sub\">${groups.length} гр., ${total} уч., старт ${corridor.start_str}"
     "${corridor.end_str ? \" — останній \""),
    ("Перетащите группу сюда, чтобы открыть новый коридор", "Перетягніть групу сюди, щоб відкрити новий коридор"),
    ("\"Старт коридора\"", "\"Старт коридору\""),
    ("\"Закреплено. × — рассчитывать автоматически\"", "\"Закріплено. × — розраховувати автоматично\""),
    ("\"Рассчитано автоматически. Впишите время, чтобы закрепить\"", "\"Розраховано автоматично. Впишіть час, щоб закріпити\""),
    ("`. Сдвинуто на ${delayMin} мин, чтобы не пересекаться с той же дистанцией в другом коридоре`",
     "`. Зсунуто на ${delayMin} хв, щоб не перетинатися з тією ж дистанцією в іншому коридорі`"),
    ("title=\"Перетащите\"", "title=\"Перетягніть\""),
    ("Коридор, порядок или интервал ещё не применены в SportOrg", "Коридор, порядок або інтервал ще не застосовані в SportOrg"),
    ("placeholder=\"чч:мм:сс\"", "placeholder=\"гг:хх:сс\""),
    ("+${delayMin} мин</span>", "+${delayMin} хв</span>"),
    ("title=\"Закреплено\"", "title=\"Закріплено\""),
    ("title=\"Рассчитывать автоматически\"", "title=\"Розраховувати автоматично\""),
    ("Задайте первый старт хотя бы одной группе.", "Задайте перший старт хоча б одній групі."),
    (">В минуту</text>", ">За хвилину</text>"),
    ("— стартуют ${n}\"", "— стартують ${n}\""),
    (">Коридор ${corridor.corridor}</text>", ">Коридор ${corridor.corridor}</text>"),
    ("первый старт не задан", "перший старт не задано"),
    ("Пока нечего показать.", "Поки що нічого показати."),
    ("<th class=\"time\">Время</th>", "<th class=\"time\">Час</th>"),
    ("\"Без коридора\"", "\"Без коридору\""),
    ("Участник стартует только в коридоре своей группы.", "Учасник стартує лише в коридорі своєї групи."),
    ("Нет конфликтов", "Немає конфліктів"),
    (".join(\" и \")", ".join(\" і \")"),
    ("\"стартуют в одну минуту\"", "\"стартують в одну хвилину\""),
    ("`стартуют с зазором ${fmtInterval(c.t2 - c.t)} мин`", "`стартують з проміжком ${fmtInterval(c.t2 - c.t)} хв`"),
    ("— стартуют ${c.persons.length}, больше допустимого`", "— стартують ${c.persons.length}, більше допустимого`"),
    ("<th class=\"num\">Старт</th><th>Группа</th><th class=\"num\">Номер</th><th>Участник</th><th>Коллектив</th>",
     "<th class=\"num\">Старт</th><th>Група</th><th class=\"num\">Номер</th><th>Учасник</th><th>Колектив</th>"),
    ("Ещё не применено в SportOrg", "Ще не застосовано в SportOrg"),
    ("`Применено ${a.done} из ${a.total}, ошибок ${a.failed}: ${a.errors.join(\"; \")}` : `Применено в SportOrg: ${a.done}`",
     "`Застосовано ${a.done} з ${a.total}, помилок ${a.failed}: ${a.errors.join(\"; \")}` : `Застосовано в SportOrg: ${a.done}`"),
    ("Если в SportOrg ничего не изменилось, сохраните и переоткройте файл соревнования.",
     "Якщо в SportOrg нічого не змінилося, збережіть і перевідкрийте файл змагань."),
    ("`Применяю в SportOrg: ${a.done + a.failed} из ${a.total}`", "`Застосовую в SportOrg: ${a.done + a.failed} з ${a.total}`"),
    ("Сбросить все неприменённые правки и показать данные из SportOrg?", "Скинути всі незастосовані зміни та показати дані з SportOrg?"),
    ("Разложить все группы по коридорам по дистанциям? Текущая раскладка будет заменена.",
     "Розкласти всі групи по коридорах за дистанціями? Поточне розкладання буде замінено."),
    ("Жеребьёвка выполнена. Проверьте и нажмите «Применить».", "Жеребкування виконано. Перевірте й натисніть «Застосувати»."),
    ("Нет связи с плагином: ", "Немає зв'язку з плагіном: "),
]

_EN_TARGETS = [
    '<html lang="en">',
    "Start planner",
    "Start of a new corridor",
    "Gap between groups of one course, min",
    "Max starters per minute (0 = no limit)",
    "Keep clubs apart",
    "Put every group into its course's corridor: one course, one corridor",
    ">By course<",
    "Shuffle starters inside groups, keeping clubs apart",
    ">Draw<",
    "Forget all unapplied edits and the draw and show what SportOrg has now",
    "Reset edits",
    "Apply to SportOrg",
    "Groups by start corridor",
    "If SportOrg has no corridors, each course gets its own corridor. Drag groups by ⋮⋮ to change order and "
    "corridor. The first group of a corridor sets its start; the next groups are calculated automatically. "
    "To pin a group to a time, type it in; × returns it to automatic.",
    '<th>Group</th><th>Course</th><th class="num">Starters</th><th>First start</th><th class="num">Interval, min</th>',
    '<th>Last start</th><th class="num">Conflicts</th>',
    "Start timeline",
    "Bar: the group's start window; ticks: starters.",
    "too close to another group of this course",
    "same club in a row",
    "<h2>Start grid</h2>",
    "Minutes in rows, corridors in columns. Drag a starter to another minute of their corridor to move their "
    "start, or onto another starter to swap them. Starts moved by hand are in italics, unapplied ones are marked ●, "
    "conflicts are red.",
    "Start list (click a group to filter)",
    "Start list",
    "Show all groups",
    "<h2>Conflicts</h2>",
    '`Course ${course.name}` : "No course"',
    "`course ${group.course_name}`",
    '"  ·  version "',
    '`Conflicts: ${conflictCount}` : "No conflicts"',
    "`Not applied: ${",
    'view.pending_groups + " groups"',
    'view.pending_persons + " starts"',
    '"All applied"',
    '`Corridor ${corridor.corridor}<span class="sub">${groups.length} groups, ${total} starters, start '
    '${corridor.start_str}${corridor.end_str ? " — last "',
    "Drag a group here to open a new corridor",
    '"Corridor start"',
    '"Pinned. × to calculate automatically"',
    '"Calculated automatically. Type a time to pin it"',
    "`. Moved by ${delayMin} min to keep clear of the same course in another corridor`",
    'title="Drag"',
    "Corridor, order or interval not applied to SportOrg yet",
    'placeholder="hh:mm:ss"',
    "+${delayMin} min</span>",
    'title="Pinned"',
    'title="Calculate automatically"',
    "Set the first start of at least one group.",
    ">Per minute</text>",
    '— ${n} start"',
    ">Corridor ${corridor.corridor}</text>",
    "first start not set",
    "Nothing to show yet.",
    '<th class="time">Time</th>',
    '"No corridor"',
    "A starter can only start in their group's corridor.",
    "No conflicts",
    '.join(" and ")',
    '"start in the same minute"',
    "`start ${fmtInterval(c.t2 - c.t)} min apart`",
    "— ${c.persons.length} start, more than allowed`",
    '<th class="num">Start</th><th>Group</th><th class="num">Bib</th><th>Starter</th><th>Club</th>',
    "Not applied to SportOrg yet",
    '`Applied ${a.done} of ${a.total}, errors ${a.failed}: ${a.errors.join("; ")}` : `Applied to SportOrg: ${a.done}`',
    "If nothing changed in SportOrg, save and reopen the race file.",
    "`Applying to SportOrg: ${a.done + a.failed} of ${a.total}`",
    "Reset all unapplied edits and show the data from SportOrg?",
    "Put every group into its course's corridor? The current layout will be replaced.",
    "Draw done. Check it and press “Apply”.",
    "No connection to the plugin: ",
]
assert len(_EN_TARGETS) == len(UK)
EN: List[Tuple[str, str]] = [(source, target) for (source, _), target in zip(UK, _EN_TARGETS)]

TABLES = {"uk": UK, "en": EN}
LANGUAGES = ("uk", "ru", "en")


def language_of(sportorg_language: str) -> str:
    """Page language for SportOrg's interface language (e.g. "ru_RU")."""
    code = (sportorg_language or "")[:2].lower()
    return code if code in LANGUAGES else DEFAULT_LANGUAGE


def translate(page: str, language: str) -> str:
    table = TABLES.get(language)
    if not table:
        return page
    for source, target in sorted(table, key=lambda pair: -len(pair[0])):
        page = page.replace(source, target)
    return page
