"""Planner state built from the SportOrg race snapshot and saved plugin settings."""

import copy
import random
import statistics
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple

from start_planner import __version__
from start_planner.planner import (
    MINUTE,
    GroupPlan,
    Rules,
    draw,
    find_conflicts,
    format_time,
    parse_interval,
    parse_time,
    schedule_corridors,
)

NO_COURSE_PREFIX = "group:"
DEFAULT_EARLIEST = 10 * 60 * MINUTE
# Plans saved before 0.3.5 kept every edit forever, so they hid later changes
# made in SportOrg; such edits are dropped once when a race is loaded.
EDITS_VERSION = 2
EDIT_KEYS = ("groups", "layout", "corridor_starts", "persons")


class PlannerState:
    """Thread-safe holder of the race snapshot and the start plan.

    The stdio loop feeds entity updates in; the web UI reads views and
    edits the plan. ``save_settings`` persists plugin settings in SportOrg.

    SportOrg's data is the source of truth: the plan stores only edits made
    in the planner that are not applied yet, and drops them once SportOrg
    holds the same starts.
    """

    def __init__(self, save_settings: Callable[[Dict[str, Any]], None]) -> None:
        self._lock = threading.RLock()
        self._save_settings = save_settings
        self.settings: Dict[str, Any] = {}
        self.race: Dict[str, Any] = {}
        self.persons: Dict[str, Dict[str, Any]] = {}
        self.groups: Dict[str, Dict[str, Any]] = {}
        self.courses: Dict[str, Dict[str, Any]] = {}
        self.organizations: Dict[str, Dict[str, Any]] = {}
        self.orders: Dict[str, List[str]] = {}
        self._delays: Dict[str, int] = {}
        # A draw reorders starters before their times change in SportOrg;
        # until it is applied, orders must not follow SportOrg's start times.
        self._draw_pending = False

    # Snapshot handling

    def load(self, race: Dict[str, Any], settings: Dict[str, Any]) -> None:
        with self._lock:
            self.settings = copy.deepcopy(settings) if settings else {}
            self._load_race(race)
            plan = self._race_plan()
            if plan.get("edits_version") != EDITS_VERSION:
                for key in EDIT_KEYS:
                    plan[key] = {}
                # Saved with the next edit; SportOrg is not ready for requests
                # before it has the answer to initialize.
                plan["edits_version"] = EDITS_VERSION

    def _load_race(self, race: Dict[str, Any]) -> None:
        if str((race or {}).get("id", "")) != self.race_id:
            # Draw orders belong to one race; keep them across full reloads of
            # the same race so a metadata edit does not undo an unapplied draw.
            self.orders = {}
            self._draw_pending = False
        self.race = race or {}
        self.persons = _index(self.race.get("persons", []))
        self.groups = _index(self.race.get("groups", []))
        self.courses = _index(self.race.get("courses", []))
        self.organizations = _index(self.race.get("organizations", []))
        self._sync_orders()

    def apply_update(self, method: str, params: Dict[str, Any]) -> None:
        entity = params.get("entity")
        if not isinstance(entity, dict):
            return
        operation = str(params.get("operation", "updated"))
        object_name = str(entity.get("object", ""))
        with self._lock:
            if object_name == "Race":
                if "persons" in entity or entity.get("id") != self.race.get("id"):
                    self._load_race(entity)
                else:
                    self.race.update(entity)
                return
            target = {
                "Person": self.persons,
                "Group": self.groups,
                "Course": self.courses,
                "Organization": self.organizations,
            }.get(object_name)
            if target is None:
                return
            entity_id = str(entity.get("id", ""))
            if operation == "deleted":
                target.pop(entity_id, None)
            else:
                target[entity_id] = entity
            self._sync_orders()

    def _sync_orders(self) -> None:
        """Keep each group's start order in step with its current members.

        Without an unapplied draw the order is SportOrg's start order. After a
        draw, people who left are dropped and newcomers appended by start."""
        members: Dict[str, List[Dict[str, Any]]] = {}
        for person in self.persons.values():
            group_id = person.get("group_id")
            if group_id:
                members.setdefault(group_id, []).append(person)

        for group_id in list(self.orders):
            if group_id not in members:
                del self.orders[group_id]

        for group_id, people in members.items():
            if not self._draw_pending:
                people.sort(key=_start_sort_key)
                self.orders[group_id] = [p["id"] for p in people]
                continue
            current = [p for p in self.orders.get(group_id, []) if p in self.persons]
            current = [p for p in current if self.persons[p].get("group_id") == group_id]
            known = set(current)
            newcomers = [p for p in people if p["id"] not in known]
            newcomers.sort(key=_start_sort_key)
            self.orders[group_id] = current + [p["id"] for p in newcomers]

    # Plan storage

    @property
    def race_id(self) -> str:
        return str(self.race.get("id", ""))

    def _race_plan(self) -> Dict[str, Any]:
        races = self.settings.setdefault("races", {})
        plan = races.setdefault(self.race_id, {})
        for key in ("groups", "layout", "corridor_starts"):
            plan.setdefault(key, {})
        return plan

    def rules(self) -> Rules:
        raw = self.settings.get("rules", {})
        return Rules(
            min_course_gap=int(raw.get("min_course_gap", 2 * MINUTE)),
            separate_clubs=bool(raw.get("separate_clubs", True)),
            max_per_minute=int(raw.get("max_per_minute", 0)),
        )

    def earliest(self) -> int:
        plan = self._race_plan()
        if plan.get("earliest") is not None:
            return int(plan["earliest"])
        starts = [p.get("start_time") for p in self.persons.values() if p.get("start_time")]
        return min(starts) if starts else DEFAULT_EARLIEST

    def _corridor_of(self, group_id: str) -> int:
        layout = self._race_plan()["layout"].get(group_id)
        if layout is not None:
            return int(layout["corridor"])
        own = int(self.groups[group_id].get("start_corridor") or 0)
        if own or self._has_sportorg_corridors():
            return own
        return self._course_corridor(group_id)

    def _has_sportorg_corridors(self) -> bool:
        """Whether corridors were set up in SportOrg; if not, groups default
        to one corridor per course."""
        return any(int(g.get("start_corridor") or 0) for g in self.groups.values())

    def _course_corridor(self, group_id: str) -> int:
        """Corridor numbered by the course's position in the race, as
        SportOrg's own "guess corridors" does; groups without a course get 0."""
        course_id = self.groups[group_id].get("course_id")
        for index, course_id_in_race in enumerate(self.courses, start=1):
            if course_id_in_race == course_id:
                return index
        return 0

    def _order_of(self, group_id: str) -> int:
        layout = self._race_plan()["layout"].get(group_id)
        if layout is not None:
            return int(layout["order"])
        return int(self.groups[group_id].get("order_in_corridor") or 0)

    def _interval_of(self, group_id: str) -> int:
        stored = self._race_plan()["groups"].get(group_id, {})
        if stored.get("interval"):
            return int(stored["interval"])
        return self._data_interval(group_id)

    def _data_interval(self, group_id: str) -> int:
        group = self.groups[group_id]
        if group.get("start_interval"):
            return int(group["start_interval"])
        times = self._start_times(group_id)
        diffs = [b - a for a, b in zip(times, times[1:]) if b > a]
        return int(statistics.median(diffs)) if diffs else 2 * MINUTE

    def _kept_times(self, group_id: str) -> Optional[Dict[str, int]]:
        """SportOrg's starts of a group, if they can be shown unchanged: every
        member has one, no draw reorders them and the interval is not edited."""
        if self._draw_pending or self._interval_of(group_id) != self._data_interval(group_id):
            return None
        kept = {}
        for person_id in self.orders.get(group_id, []):
            start = self.persons[person_id].get("start_time")
            if not start:
                return None
            kept[person_id] = int(start)
        return kept or None

    def _start_times(self, group_id: str) -> List[int]:
        return sorted(
            self.persons[p]["start_time"]
            for p in self.orders.get(group_id, [])
            if self.persons[p].get("start_time")
        )

    def _corridor_start(self, corridor: int, group_ids: List[str]) -> int:
        stored = self._race_plan()["corridor_starts"].get(str(corridor))
        if stored is not None:
            return int(stored)
        if group_ids and self._start_times(group_ids[0]):
            return self._start_times(group_ids[0])[0]
        times = [t for g in group_ids for t in self._start_times(g)]
        return min(times) if times else self.earliest()

    def _layout(self) -> List[Tuple[int, List[str]]]:
        corridors: Dict[int, List[str]] = {}
        for group_id in self.groups:
            corridors.setdefault(self._corridor_of(group_id), []).append(group_id)
        result = []
        for corridor in sorted(corridors):
            ids = corridors[corridor]
            ids.sort(key=lambda g: (self._order_of(g), str(self.groups[g].get("name", ""))))
            result.append((corridor, ids))
        return result

    def _compute(self):
        """Group plans with start times, laid out by corridor."""
        layout = self._layout()
        by_id = {}
        corridors = []
        for corridor, group_ids in layout:
            plans = []
            for group_id in group_ids:
                group = self.groups[group_id]
                course_id = group.get("course_id")
                course = self.courses.get(course_id) if course_id else None
                plan = GroupPlan(
                    group_id=group_id,
                    name=str(group.get("name", "")),
                    course_key=course_id if course else NO_COURSE_PREFIX + group_id,
                    course_name=str(course.get("name", "")) if course else "",
                    first_start=None,
                    interval=self._interval_of(group_id),
                    person_ids=list(self.orders.get(group_id, [])),
                    kept_times=self._kept_times(group_id),
                    overrides={
                        p: int(t)
                        for p, t in self._race_plan()["persons"].items()
                        if self.persons.get(p, {}).get("group_id") == group_id
                    },
                )
                plans.append(plan)
                by_id[group_id] = plan
            corridors.append((corridor, plans))
        edits = self._race_plan()["groups"]
        pinned = {
            group_id: int(stored["pinned"])
            for group_id, stored in edits.items()
            if stored.get("pinned") is not None and group_id in by_id
        }
        # Groups already placed in SportOrg (they have an order in their
        # corridor) keep the start they have there until it is edited here.
        data_pins = {}
        for group_id in by_id:
            times = self._start_times(group_id)
            placed = int(self.groups[group_id].get("order_in_corridor") or 0) > 0
            if placed and "pinned" not in edits.get(group_id, {}) and times:
                data_pins[group_id] = times[0]
        self._delays = {}
        auto = schedule_corridors(
            [plans for _, plans in corridors],
            [self._corridor_start(c, [p.group_id for p in plans]) for c, plans in corridors],
            pinned,
            self.rules(),
            self._delays,
            data_pins,
        )
        return corridors, auto

    def _materialize(self) -> None:
        """Turn the starts derived from SportOrg into explicit edits, so an
        edit moves the automatic groups that follow instead of leaving them
        where SportOrg has them."""
        plan = self._race_plan()
        corridors, auto = self._compute()
        for corridor, plans in corridors:
            if plans:
                plan["corridor_starts"].setdefault(str(corridor), plans[0].first_start)
            for index, group_plan in enumerate(plans):
                stored = plan["groups"].setdefault(group_plan.group_id, {})
                stored.setdefault("interval", group_plan.interval)
                if index > 0 and "pinned" not in stored:
                    stored["pinned"] = None if auto[group_plan.group_id] else group_plan.first_start

    def on_applied(self) -> None:
        """Forget the edits once SportOrg holds everything they planned."""
        with self._lock:
            groups, persons = self.pending_updates()
            if not groups and not persons:
                self.reset_edits()

    def reset_edits(self) -> None:
        """Drop every unapplied edit and draw, showing SportOrg's data again.
        The rules (gap, capacity, clubs) stay as they are."""
        with self._lock:
            plan = self._race_plan()
            for key in EDIT_KEYS:
                plan[key] = {}
            plan.pop("earliest", None)
            self._draw_pending = False
            self._sync_orders()
            self._persist()

    def group_plans(self) -> List[GroupPlan]:
        corridors, _ = self._compute()
        return [plan for _, plans in corridors for plan in plans]

    def _persist(self) -> None:
        self._save_settings(copy.deepcopy(self.settings))

    # Edits from the UI

    def set_group(self, group_id: str, first_start: str, interval: str) -> None:
        """Change a group's interval and start.

        For the first group of a corridor the start is the corridor start;
        for any other group a time pins it there and an empty value lets it
        follow the previous group again."""
        with self._lock:
            if group_id not in self.groups:
                raise KeyError("Unknown group")
            self._materialize()
            plan = self._race_plan()
            # The group's starts are laid out anew, so hand-moved starts of
            # its people no longer fit.
            for person_id in self.orders.get(group_id, []):
                plan["persons"].pop(person_id, None)
            stored = plan["groups"].setdefault(group_id, {})
            stored["interval"] = parse_interval(interval)
            start = parse_time(first_start)
            corridor = self._corridor_of(group_id)
            first_in_corridor = dict(self._layout())[corridor][0] == group_id
            if first_in_corridor:
                if start is None:
                    plan["corridor_starts"].pop(str(corridor), None)
                else:
                    plan["corridor_starts"][str(corridor)] = start
            else:
                stored["pinned"] = start
            self._persist()

    def set_layout(self, corridors: List[Dict[str, Any]]) -> None:
        """Store a new corridor/order layout, as produced by drag and drop."""
        with self._lock:
            self._materialize()
            plan = self._race_plan()
            before = {c: ids[0] if ids else None for c, ids in self._layout()}
            starts = {c: self._corridor_start(c, ids) for c, ids in self._layout()}
            for item in corridors:
                corridor = int(item["corridor"])
                if corridor < 0:
                    raise ValueError("Corridor must not be negative")
                for order, group_id in enumerate(item["groups"], start=1):
                    if group_id not in self.groups:
                        raise KeyError("Unknown group")
                    plan["layout"][group_id] = {"corridor": corridor, "order": order}
                    _place_pin(plan, group_id, order)
            # Keep each corridor starting where it did when its head changes.
            for corridor, ids in self._layout():
                if ids and before.get(corridor) != ids[0] and corridor in starts:
                    plan["corridor_starts"].setdefault(str(corridor), starts[corridor])
            self._persist()

    def layout_by_course(self) -> None:
        """Put every group into its course's corridor, ordered by name."""
        with self._lock:
            self._materialize()
            plan = self._race_plan()
            corridors: Dict[int, List[str]] = {}
            for group_id in self.groups:
                corridors.setdefault(self._course_corridor(group_id), []).append(group_id)
            for corridor, ids in corridors.items():
                ids.sort(key=lambda g: str(self.groups[g].get("name", "")))
                for order, group_id in enumerate(ids, start=1):
                    plan["layout"][group_id] = {"corridor": corridor, "order": order}
                    _place_pin(plan, group_id, order)
            self._persist()

    def set_rules(self, values: Dict[str, Any]) -> None:
        with self._lock:
            self._materialize()
            rules = self.settings.setdefault("rules", {})
            if "min_course_gap" in values:
                rules["min_course_gap"] = parse_interval(str(values["min_course_gap"]))
            if "separate_clubs" in values:
                rules["separate_clubs"] = bool(values["separate_clubs"])
            if "max_per_minute" in values:
                rules["max_per_minute"] = max(0, int(values["max_per_minute"] or 0))
            if "earliest" in values:
                self._race_plan()["earliest"] = parse_time(str(values["earliest"]))
            self._persist()

    def move_person(self, person_id: str, time: Optional[int] = None, swap_with: Optional[str] = None) -> None:
        """Set one person's start by hand, or swap starts with another person."""
        with self._lock:
            if person_id not in self.persons or (swap_with and swap_with not in self.persons):
                raise KeyError("Unknown person")
            self._materialize()
            current = self._current_starts()
            if person_id not in current:
                raise ValueError("The person has no group")
            moved = self._race_plan()["persons"]
            if swap_with:
                if swap_with not in current:
                    raise ValueError("The person has no group")
                moved[person_id], moved[swap_with] = current[swap_with], current[person_id]
            elif time is None:
                raise ValueError("Start time is required")
            else:
                moved[person_id] = int(time)
            self._persist()

    def _current_starts(self) -> Dict[str, int]:
        return {
            person_id: time
            for plan in self.group_plans()
            for person_id, time in zip(plan.person_ids, plan.start_times())
        }

    def run_draw(self, seed: Optional[int] = None) -> None:
        with self._lock:
            self._materialize()
            self._race_plan()["persons"] = {}
            self._draw_pending = True
            club_of = self._club_of()
            orders = draw(self.group_plans(), club_of, random.Random(seed))
            self.orders.update(orders)

    def _club_of(self) -> Dict[str, str]:
        return {
            person_id: str(person.get("organization_id") or "")
            for person_id, person in self.persons.items()
        }

    # Applying to SportOrg

    def _group_entity(self, group_id: str) -> Dict[str, Any]:
        entity = copy.deepcopy(self.groups[group_id])
        entity["start_corridor"] = self._corridor_of(group_id)
        entity["order_in_corridor"] = self._order_of(group_id)
        entity["start_interval"] = self._interval_of(group_id)
        return entity

    def _group_changed(self, group_id: str) -> bool:
        group = self.groups[group_id]
        entity = self._group_entity(group_id)
        return any(
            int(group.get(key) or 0) != int(entity[key])
            for key in ("start_corridor", "order_in_corridor", "start_interval")
        )

    def pending_updates(self) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Full group and person entities that differ from the plan."""
        with self._lock:
            groups = [self._group_entity(g) for g in self.groups if self._group_changed(g)]
            persons = []
            for plan in self.group_plans():
                for person_id, time in zip(plan.person_ids, plan.start_times()):
                    person = self.persons[person_id]
                    if _start_of(person) != time:
                        entity = copy.deepcopy(person)
                        entity["start_time"] = time
                        persons.append(entity)
            return groups, persons

    def mark_applied(self, entities: List[Dict[str, Any]]) -> None:
        with self._lock:
            for entity in entities:
                target = self.groups if entity.get("object") == "Group" else self.persons
                target[entity["id"]] = entity

    # View for the UI

    def view(self) -> Dict[str, Any]:
        with self._lock:
            corridors, auto = self._compute()
            plans = [plan for _, plans in corridors for plan in plans]
            rules = self.rules()
            conflicts = find_conflicts(plans, rules, self._club_of())
            conflict_count: Dict[str, int] = {}
            for conflict in conflicts:
                for group_id in conflict.group_ids:
                    conflict_count[group_id] = conflict_count.get(group_id, 0) + 1

            starts = []
            pending_persons = 0
            for plan in plans:
                for person_id, time in zip(plan.person_ids, plan.start_times()):
                    person = self.persons[person_id]
                    changed = _start_of(person) != time
                    pending_persons += int(changed)
                    starts.append(
                        {
                            "t": time,
                            "g": plan.group_id,
                            "p": person_id,
                            "name": _person_name(person),
                            "club": self._club_name(person),
                            "bib": person.get("bib") or 0,
                            "changed": changed,
                            "moved": person_id in plan.overrides,
                        }
                    )
            pending_groups = sum(1 for g in self.groups if self._group_changed(g))

            corridor_views = []
            for corridor, corridor_plans in corridors:
                ends = [p.last_start() for p in corridor_plans if p.last_start() is not None]
                corridor_views.append(
                    {
                        "corridor": corridor,
                        "start_str": format_time(corridor_plans[0].first_start),
                        "end_str": format_time(max(ends)) if ends else "",
                        "groups": [p.group_id for p in corridor_plans],
                    }
                )

            data = self.race.get("data", {}) or {}
            return {
                "version": __version__,
                "race": {
                    "id": self.race_id,
                    "title": data.get("short_title") or data.get("title") or "",
                },
                "rules": {
                    "min_course_gap": rules.min_course_gap,
                    "separate_clubs": rules.separate_clubs,
                    "max_per_minute": rules.max_per_minute,
                    "earliest": self.earliest(),
                },
                "corridors": corridor_views,
                "courses": [
                    {"key": key, "name": name}
                    for key, name in sorted({(p.course_key, p.course_name) for p in plans})
                ],
                "groups": [
                    {
                        "id": plan.group_id,
                        "name": plan.name,
                        "course_key": plan.course_key,
                        "course_name": plan.course_name,
                        "corridor": corridor,
                        "is_first": index == 0,
                        "auto": auto.get(plan.group_id, False),
                        "pinned": index > 0 and not auto.get(plan.group_id, False),
                        "size": plan.size,
                        "first_start": plan.first_start,
                        "interval": plan.interval,
                        "last_start": plan.last_start(),
                        "first_start_str": format_time(plan.first_start),
                        "last_start_str": format_time(plan.last_start()),
                        "interval_str": _format_interval(plan.interval),
                        "conflicts": conflict_count.get(plan.group_id, 0),
                        "changed": self._group_changed(plan.group_id),
                        "delay": self._delays.get(plan.group_id, 0),
                    }
                    for corridor, corridor_plans in corridors
                    for index, plan in enumerate(corridor_plans)
                ],
                "starts": starts,
                "conflicts": [
                    {
                        "kind": c.kind,
                        "t": c.time,
                        "t2": c.other_time,
                        "course_key": c.course_key,
                        "groups": c.group_ids,
                        "persons": c.person_ids,
                    }
                    for c in conflicts
                ],
                "pending": pending_persons + pending_groups,
                "pending_persons": pending_persons,
                "pending_groups": pending_groups,
            }

    def _club_name(self, person: Dict[str, Any]) -> str:
        org = self.organizations.get(str(person.get("organization_id") or ""))
        return str(org.get("name", "")) if org else ""


def _place_pin(plan: Dict[str, Any], group_id: str, order: int) -> None:
    """A group that becomes first takes the corridor start, so its own pin no
    longer applies; a former first group moved down follows the one before."""
    stored = plan["groups"].setdefault(group_id, {})
    if order == 1:
        stored.pop("pinned", None)
    else:
        stored.setdefault("pinned", None)


def _index(items: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {str(item["id"]): item for item in items if isinstance(item, dict) and "id" in item}


def _start_of(person: Dict[str, Any]) -> int:
    """SportOrg sends a 00:00:00 start as null and cannot store 0 from a
    plugin either, so both mean the same start here."""
    return int(person.get("start_time") or 0)


def _start_sort_key(person: Dict[str, Any]):
    start = person.get("start_time")
    return (start is None or start == 0, start or 0, person.get("bib") or 0)


def _person_name(person: Dict[str, Any]) -> str:
    parts = [person.get("surname"), person.get("name")]
    return " ".join(str(p) for p in parts if p)


def _format_interval(msec: int) -> str:
    seconds = msec // 1000
    if seconds % 60 == 0:
        return str(seconds // 60)
    return "{}:{:02}".format(seconds // 60, seconds % 60)
