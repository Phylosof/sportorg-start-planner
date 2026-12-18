import random

import pytest

from start_planner.planner import (
    MINUTE, GroupPlan, Rules, draw, find_conflicts, format_time, parse_interval,
    parse_time, schedule_corridors,
)

T10 = 10 * 60 * MINUTE


def plan(gid, course, first, size, interval=2 * MINUTE):
    return GroupPlan(gid, gid, course, course, first, interval,
                     ["{}-{}".format(gid, i) for i in range(size)])


def test_last_start_uses_interval():
    g = plan("A", "1", T10, 5)
    assert g.last_start() == T10 + 8 * MINUTE
    assert format_time(g.last_start()) == "10:08:00"


def test_time_parsing():
    assert parse_time("10:05") == T10 + 5 * MINUTE
    assert parse_time("") is None
    assert parse_interval("2") == 2 * MINUTE
    assert parse_interval("1:30") == 90 * 1000
    with pytest.raises(ValueError):
        parse_time("25:00")
    with pytest.raises(ValueError):
        parse_interval("0")


def test_same_course_groups_in_adjacent_minutes_conflict():
    a = plan("A", "1", T10, 3)               # 10:00, 10:02, 10:04
    b = plan("B", "1", T10 + MINUTE, 3)      # 10:01, 10:03, 10:05
    conflicts = find_conflicts([a, b], Rules(), {})
    assert conflicts and all(c.kind == "course" for c in conflicts)


def test_other_course_may_share_minutes():
    a = plan("A", "1", T10, 3)
    b = plan("B", "2", T10, 3)
    assert find_conflicts([a, b], Rules(), {}) == []


def test_interleaving_with_enough_gap_is_fine():
    a = plan("A", "1", T10, 3, 4 * MINUTE)            # 10:00, 10:04, 10:08
    b = plan("B", "1", T10 + 2 * MINUTE, 3, 4 * MINUTE)  # 10:02, 10:06, 10:10
    assert find_conflicts([a, b], Rules(), {}) == []


def test_club_neighbours_are_reported_across_groups():
    a = plan("A", "1", T10, 1)
    b = plan("B", "1", T10 + 2 * MINUTE, 1)
    clubs = {"A-0": "x", "B-0": "x"}
    kinds = [c.kind for c in find_conflicts([a, b], Rules(), clubs)]
    assert kinds == ["club"]
    assert find_conflicts([a, b], Rules(separate_clubs=False), clubs) == []


def test_capacity_limit():
    groups = [plan(g, g, T10, 1) for g in "ABC"]
    assert [c.kind for c in find_conflicts(groups, Rules(max_per_minute=2), {})] == ["capacity"]


def test_corridor_groups_follow_each_other():
    a, b, c = plan("A", "1", None, 3), plan("B", "2", None, 2), plan("C", "3", None, 4)
    auto = schedule_corridors([[a, b, c]], [T10], {}, Rules())
    assert (a.first_start, b.first_start, c.first_start) == (T10, T10 + 6 * MINUTE, T10 + 10 * MINUTE)
    assert auto == {"A": False, "B": True, "C": True}


def test_pinned_group_keeps_its_time_and_moves_the_chain():
    a, b, c = plan("A", "1", None, 3), plan("B", "2", None, 2), plan("C", "3", None, 1)
    schedule_corridors([[a, b, c]], [T10], {"B": T10 + 30 * MINUTE}, Rules())
    assert b.first_start == T10 + 30 * MINUTE
    assert c.first_start == T10 + 34 * MINUTE


def test_auto_group_is_pushed_past_same_course_in_other_corridor():
    # Corridor 1: X (course 1) from 10:00; corridor 2: Y (course 2), then Z on
    # course 1, which must not start within 2 minutes of X's starters.
    x = plan("X", "1", None, 10)            # 10:00 .. 10:18
    y = plan("Y", "2", None, 2)             # 10:01, 10:03
    z = plan("Z", "1", None, 3)
    schedule_corridors([[x], [y, z]], [T10, T10 + MINUTE], {}, Rules())
    assert z.first_start == T10 + 20 * MINUTE
    assert find_conflicts([x, y, z], Rules(separate_clubs=False), {}) == []


def test_draw_separates_clubs_on_shared_course():
    rng = random.Random(1)
    a = plan("A", "1", T10, 12, 4 * MINUTE)
    b = plan("B", "1", T10 + 2 * MINUTE, 12, 4 * MINUTE)
    clubs = {p: ("x" if i % 2 else "y") for i, p in enumerate(a.person_ids + b.person_ids)}
    clubs.update({p: "z" for p in b.person_ids[:4]})
    orders = draw([a, b], clubs, rng)
    assert sorted(orders["A"]) == sorted(a.person_ids)
    a.person_ids, b.person_ids = orders["A"], orders["B"]
    assert [c for c in find_conflicts([a, b], Rules(), clubs) if c.kind == "club"] == []


def test_draw_does_best_when_impossible():
    a = plan("A", "1", T10, 4)
    clubs = {p: "x" for p in a.person_ids}
    orders = draw([a], clubs, random.Random(0), attempts=5)
    assert sorted(orders["A"]) == sorted(a.person_ids)


def test_delay_is_reported_for_pushed_groups():
    x, y, z = plan("X", "1", None, 10), plan("Y", "2", None, 2), plan("Z", "1", None, 3)
    delays = {}
    schedule_corridors([[x], [y, z]], [T10, T10 + MINUTE], {}, Rules(), delays)
    assert delays == {"Z": 15 * MINUTE}  # chain end 10:05, pushed to 10:20
