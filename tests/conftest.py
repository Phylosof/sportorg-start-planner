import csv
import uuid
from pathlib import Path
from typing import Dict, List, Optional

import pytest

DATA = Path(__file__).parent / "data"

# Groups that share a course in the demo race; the start list itself does not
# say which courses exist.
DEMO_COURSES = {"1": ["Ч49", "Ч35"], "2": ["Ж50", "Ж49"], "3": ["Ч50", "Ж35"]}


def _person(pid, name, group_id, org_id, bib, start_time):
    return {
        "object": "Person", "id": pid, "name": name, "surname": "", "middle_name": "",
        "card_number": 0, "bib": bib, "birth_date": None, "year": 0, "birthday": None,
        "group_id": group_id, "organization_id": org_id, "world_code": None,
        "national_code": None, "qual": 0, "is_out_of_competition": False, "is_paid": False,
        "is_rented_card": False, "is_personal": False, "comment": "",
        "start_time": start_time, "start_group": 0, "sex": 0,
    }


def build_race(rows: List[Dict[str, str]], courses: Optional[Dict[str, List[str]]] = None,
               keep_times: bool = True) -> dict:
    courses = courses if courses is not None else DEMO_COURSES
    ids = iter(str(uuid.UUID(int=i)) for i in range(1, 100000))
    course_objs, group_objs, org_objs, persons = {}, {}, {}, []
    course_of = {g: c for c, groups in courses.items() for g in groups}
    for row in rows:
        group = row["group"]
        if group not in group_objs:
            cname = course_of.get(group)
            if cname and cname not in course_objs:
                course_objs[cname] = {"object": "Course", "id": next(ids), "name": cname,
                                      "bib": 0, "length": 0, "climb": 0, "corridor": 0, "controls": []}
            group_objs[group] = {"object": "Group", "id": next(ids), "name": group,
                                 "course_id": course_objs[cname]["id"] if cname else None,
                                 "start_interval": 0, "start_corridor": 0, "order_in_corridor": 0}
        if row["club"] not in org_objs:
            org_objs[row["club"]] = {"object": "Organization", "id": next(ids), "name": row["club"]}
        h, m, s = (int(x) for x in row["time"].split(":"))
        start = (10 * 3600 + h * 3600 + m * 60 + s) * 1000 if keep_times else None
        persons.append(_person(next(ids), row["name"], group_objs[group]["id"],
                               org_objs[row["club"]]["id"], int(row["bib"]), start))
    return {
        "object": "Race", "id": "race-1", "data": {"title": "Демо-старт"}, "settings": {},
        "organizations": list(org_objs.values()), "courses": list(course_objs.values()),
        "groups": list(group_objs.values()), "results": [], "persons": persons,
    }


def load_rows() -> List[Dict[str, str]]:
    rows = []
    with open(DATA / "example_start_list.csv", encoding="utf-8") as f:
        for rec in csv.reader(line for line in f if not line.startswith("//")):
            if rec:
                rows.append({"name": rec[0], "club": rec[1], "group": rec[2], "bib": rec[3], "time": rec[4]})
    return rows


@pytest.fixture
def example_rows():
    return load_rows()


@pytest.fixture
def example_race(example_rows):
    return build_race(example_rows)
