from start_planner.planner import MINUTE
from start_planner.state import PlannerState

T10 = 10 * 60 * MINUTE


def make_state(race, settings=None):
    saved = []
    state = PlannerState(saved.append)
    state.load(race, settings or {})
    return state, saved


def ids_by_name(race):
    return {g["name"]: g["id"] for g in race["groups"]}


def corridor_layout(state):
    return [(c["corridor"], [g for g in c["groups"]]) for c in state.view()["corridors"]]


def test_layout_comes_from_sportorg_corridor_fields(example_race):
    ids = ids_by_name(example_race)
    for group in example_race["groups"]:
        group["start_corridor"] = 1 if group["name"] in ("Ч49", "Ж50", "Ж49") else 2
    order = {"Ч49": 1, "Ж50": 2, "Ж49": 3, "Ч35": 1, "Ч50": 2, "Ж35": 3}
    for group in example_race["groups"]:
        group["order_in_corridor"] = order[group["name"]]
    state, _ = make_state(example_race)
    assert corridor_layout(state) == [
        (1, [ids["Ч49"], ids["Ж50"], ids["Ж49"]]),
        (2, [ids["Ч35"], ids["Ч50"], ids["Ж35"]]),
    ]
    groups = {g["name"]: g for g in state.view()["groups"]}
    assert groups["Ч49"]["is_first"] and not groups["Ч49"]["auto"]
    # Groups placed in SportOrg keep their SportOrg starts, shown as pinned.
    assert groups["Ж50"]["pinned"] and not groups["Ж50"]["auto"]
    assert groups["Ж50"]["first_start"] == min(
        p["start_time"] for p in example_race["persons"] if p["group_id"] == ids["Ж50"]
    )
    # Unpinning lets it follow Ч49's last start in SportOrg.
    state.set_group(ids["Ж50"], "", "2")
    groups = {g["name"]: g for g in state.view()["groups"]}
    assert groups["Ж50"]["auto"]
    last = max(p["start_time"] for p in example_race["persons"] if p["group_id"] == ids["Ч49"])
    assert groups["Ж50"]["first_start"] == last + 2 * MINUTE


def apply_all(state):
    groups, persons = state.pending_updates()
    state.mark_applied(groups + persons)
    state.on_applied()


def shifted_race(state, minutes):
    race = dict(state.race)
    race["groups"] = list(state.groups.values())
    race["persons"] = [
        dict(p, start_time=p["start_time"] + minutes * MINUTE) for p in state.persons.values()
    ]
    return race


def test_changes_made_in_sportorg_after_apply_win(example_race):
    ids = ids_by_name(example_race)
    state, saved = make_state(example_race)
    state.set_group(ids["Ч35"], "10:00", "2")  # first group of corridor 1
    apply_all(state)
    plan = saved[-1]["races"]["race-1"]
    assert plan["corridor_starts"] == {} and plan["groups"] == {}
    before = {g["id"]: g["first_start"] for g in state.view()["groups"]}

    # The whole start is shifted by a minute in SportOrg, then reloaded.
    race = shifted_race(state, 1)
    state, _ = make_state(race, saved[-1])
    view = state.view()
    assert view["pending"] == 0
    assert {g["id"]: g["first_start"] for g in view["groups"]} == {
        k: v + MINUTE for k, v in before.items()
    }
    auto = {g["name"]: g["auto"] for g in view["groups"]}
    assert auto["Ч49"] and auto["Ж50"] and auto["Ч50"]

    # The same works for updates arriving while the plugin runs.
    for person in shifted_race(state, 1)["persons"]:
        state.apply_update("sportorg.person.update", {"operation": "updated", "entity": person})
    assert state.view()["pending"] == 0

    # An edit moves the automatic groups of the corridor with it.
    state.set_group(ids["Ч35"], "09:00", "2")
    groups = {g["name"]: g for g in state.view()["groups"]}
    assert groups["Ч35"]["first_start_str"] == "09:00:00"
    assert groups["Ч49"]["auto"]


def test_edits_saved_by_old_versions_are_dropped(example_race):
    ids = ids_by_name(example_race)
    old = {"races": {"race-1": {"groups": {}, "layout": {}, "corridor_starts": {"1": 8 * 60 * MINUTE}}}}
    state, _ = make_state(example_race, old)
    first = next(g for g in state.view()["groups"] if g["id"] == ids["Ч35"])
    assert first["first_start_str"] != "08:00:00"


def test_first_group_sets_corridor_start_and_others_follow(example_race):
    ids = ids_by_name(example_race)
    state, saved = make_state(example_race)
    state.set_layout([{"corridor": 9, "groups": [ids["Ж35"], ids["Ч50"]]}])
    state.set_group(ids["Ж35"], "11:00", "3")
    groups = {g["name"]: g for g in state.view()["groups"]}
    assert groups["Ж35"]["last_start_str"] == "11:45:00"
    assert groups["Ч50"]["first_start_str"] == "11:48:00"
    plan = saved[-1]["races"]["race-1"]
    assert plan["corridor_starts"]["9"] == 11 * 60 * MINUTE
    assert plan["layout"][ids["Ч50"]] == {"corridor": 9, "order": 2}


def test_pin_and_unpin(example_race):
    ids = ids_by_name(example_race)
    state, _ = make_state(example_race)
    state.set_layout([{"corridor": 9, "groups": [ids["Ж35"], ids["Ч50"]]}])
    state.set_group(ids["Ж35"], "10:00", "2")
    state.set_group(ids["Ч50"], "12:00", "2")
    g = next(g for g in state.view()["groups"] if g["id"] == ids["Ч50"])
    assert g["pinned"] and not g["auto"] and g["first_start_str"] == "12:00:00"
    state.set_group(ids["Ч50"], "", "2")
    g = next(g for g in state.view()["groups"] if g["id"] == ids["Ч50"])
    assert g["auto"] and g["first_start_str"] == "10:32:00"


def test_reordering_keeps_corridor_start(example_race):
    ids = ids_by_name(example_race)
    state, _ = make_state(example_race)
    state.set_layout([{"corridor": 9, "groups": [ids["Ж35"], ids["Ч50"]]}])
    state.set_group(ids["Ж35"], "09:30", "2")
    state.set_layout([{"corridor": 9, "groups": [ids["Ч50"], ids["Ж35"]]}])
    groups = {g["name"]: g for g in state.view()["groups"]}
    assert groups["Ч50"]["first_start_str"] == "09:30:00"
    assert groups["Ж35"]["first_start_str"] == "10:00:00"  # after 15 starters


def test_draw_and_pending_updates(example_race):
    for person in example_race["persons"]:
        person["start_time"] = None
    ids = ids_by_name(example_race)
    state, _ = make_state(example_race)
    state.set_rules({"earliest": "10:00", "min_course_gap": "2"})
    state.set_layout([
        {"corridor": 1, "groups": [ids["Ч49"], ids["Ж50"], ids["Ж49"]]},
        {"corridor": 2, "groups": [ids["Ч50"], ids["Ж35"], ids["Ч35"]]},
    ])
    state.run_draw(seed=3)
    view = state.view()
    assert [c for c in view["conflicts"] if c["kind"] == "course"] == []
    assert [c for c in view["conflicts"] if c["kind"] == "club"] == []
    groups, persons = state.pending_updates()
    assert len(persons) == len(example_race["persons"])
    assert {g["start_corridor"] for g in groups} == {1, 2}
    assert all(set(u) == set(example_race["persons"][0]) for u in persons)
    state.mark_applied(groups + persons)
    assert state.view()["pending"] == 0


def test_person_update_moves_between_groups(example_race):
    state, _ = make_state(example_race)
    groups = {g["name"]: g["id"] for g in example_race["groups"]}
    person = dict(example_race["persons"][0], group_id=groups["Ч35"])
    state.apply_update("sportorg.person.update", {"operation": "updated", "entity": person})
    assert person["id"] in state.orders[groups["Ч35"]]
    assert person["id"] not in state.orders[groups["Ч49"]]
    state.apply_update("sportorg.person.update", {"operation": "deleted", "entity": {"object": "Person", "id": person["id"]}})
    assert person["id"] not in state.orders[groups["Ч35"]]


def test_draw_survives_race_metadata_update(example_race):
    state, _ = make_state(example_race)
    state.run_draw(seed=1)
    orders = {k: list(v) for k, v in state.orders.items()}
    state.apply_update("sportorg.race.update", {"operation": "updated", "entity": example_race})
    assert state.orders == orders


def test_without_sportorg_corridors_each_course_gets_a_corridor(example_race):
    state, _ = make_state(example_race)
    view = state.view()
    names = {g["id"]: g["name"] for g in view["groups"]}
    layout = [(c["corridor"], sorted(names[g] for g in c["groups"])) for c in view["corridors"]]
    assert layout == [(1, ["Ч35", "Ч49"]), (2, ["Ж49", "Ж50"]), (3, ["Ж35", "Ч50"])]
    groups, _ = state.pending_updates()
    assert {g["name"]: g["start_corridor"] for g in groups}["Ж50"] == 2


def test_sportorg_corridors_win_over_course_default(example_race):
    for group in example_race["groups"]:
        group["start_corridor"] = 5 if group["name"] == "Ч49" else 0
    state, _ = make_state(example_race)
    assert [c["corridor"] for c in state.view()["corridors"]] == [0, 5]


def test_layout_by_course_button(example_race):
    for group in example_race["groups"]:
        group["start_corridor"] = 7
    state, _ = make_state(example_race)
    state.layout_by_course()
    assert [c["corridor"] for c in state.view()["corridors"]] == [1, 2, 3]


def test_midnight_start_is_not_reported_as_pending(example_race):
    state, _ = make_state(example_race)
    state.set_group(state.view()["groups"][0]["id"], "00:00", "2")
    groups, persons = state.pending_updates()
    for entity in persons:
        if entity["start_time"] == 0:
            entity["start_time"] = None  # how SportOrg reports a 00:00:00 start
    state.mark_applied(groups + persons)
    view = state.view()
    assert view["starts"][0]["t"] == 0
    assert view["pending"] == 0


def test_reset_edits_shows_sportorg_data_again(example_race):
    ids = ids_by_name(example_race)
    state, saved = make_state(example_race)
    before = state.view()
    state.set_group(ids["Ч35"], "08:00", "3")
    state.run_draw(seed=2)
    assert state.view()["pending"] > 0
    state.reset_edits()
    after = state.view()
    assert after["pending"] == before["pending"]
    assert after["starts"] == before["starts"]
    plan = saved[-1]["races"]["race-1"]
    assert plan["corridor_starts"] == {} and plan["groups"] == {}


def test_uneven_sportorg_starts_are_not_pending(example_race):
    ids = ids_by_name(example_race)
    for group in example_race["groups"]:
        group["order_in_corridor"] = 1
    # A gap and a doubled minute made by hand in SportOrg.
    members = [p for p in example_race["persons"] if p["group_id"] == ids["Ж35"]]
    members.sort(key=lambda p: p["start_time"])
    for person in members[5:]:
        person["start_time"] += 4 * MINUTE
    members[2]["start_time"] = members[1]["start_time"]
    state, _ = make_state(example_race)
    assert state.view()["pending_persons"] == 0
    # A planner edit of the group lays its starts out evenly again.
    state.set_group(ids["Ж35"], "", "3")
    times = sorted(s["t"] for s in state.view()["starts"] if s["g"] == ids["Ж35"])
    assert {b - a for a, b in zip(times, times[1:])} == {3 * MINUTE}


def test_move_and_swap_people_on_the_grid(example_race):
    ids = ids_by_name(example_race)
    state, saved = make_state(example_race)
    starts = {s["p"]: s["t"] for s in state.view()["starts"]}
    group = [s["p"] for s in state.view()["starts"] if s["g"] == ids["Ж35"]]
    a, b = group[0], group[1]
    state.move_person(a, swap_with=b)
    after = {s["p"]: s for s in state.view()["starts"]}
    assert after[a]["t"] == starts[b] and after[b]["t"] == starts[a]
    assert after[a]["moved"] and after[a]["changed"]
    state.move_person(a, time=15 * 60 * MINUTE)
    assert {s["p"]: s["t"] for s in state.view()["starts"]}[a] == 15 * 60 * MINUTE
    group_view = next(g for g in state.view()["groups"] if g["id"] == ids["Ж35"])
    assert group_view["last_start"] == 15 * 60 * MINUTE
    assert saved[-1]["races"]["race-1"]["persons"][a] == 15 * 60 * MINUTE
    # Applying makes SportOrg hold the moved starts; nothing stays pending.
    groups, persons = state.pending_updates()
    state.mark_applied(groups + persons)
    state.on_applied()
    view = state.view()
    assert view["pending"] == 0
    assert {s["p"]: s["t"] for s in view["starts"]}[a] == 15 * 60 * MINUTE


def test_plan_saved_by_0_3_8_loads(example_race):
    old = {"races": {"race-1": {"groups": {}, "layout": {}, "corridor_starts": {}, "edits_version": 2}}}
    state, _ = make_state(example_race, old)
    assert state.view()["starts"]
