"""Start planning logic: group start windows, conflict checks and the draw.

All times are milliseconds since midnight, the same unit SportOrg uses for
``Person.start_time`` in its JSON serialization.
"""

import bisect
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

MINUTE = 60 * 1000
DAY = 24 * 60 * MINUTE


@dataclass
class GroupPlan:
    group_id: str
    name: str
    course_key: str
    course_name: str
    first_start: Optional[int] = None
    interval: int = 2 * MINUTE
    person_ids: List[str] = field(default_factory=list)
    # Starts the group already has in SportOrg, by person. They are used
    # as they are while the group starts where SportOrg has it, so uneven gaps
    # made in SportOrg are not "corrected" into a planned change.
    kept_times: Optional[Dict[str, int]] = None
    # Starts set for single people by hand (dragged on the start grid).
    overrides: Dict[str, int] = field(default_factory=dict)

    def _kept(self) -> bool:
        kept = self.kept_times
        return (
            bool(kept)
            and all(p in kept for p in self.person_ids)
            and self.first_start == min(kept.values())
        )

    @property
    def size(self) -> int:
        return len(self.person_ids)

    @property
    def is_planned(self) -> bool:
        return self.first_start is not None and self.interval > 0

    def start_times(self) -> List[int]:
        if self.first_start is None:
            return []
        if self._kept():
            times = [self.kept_times[p] for p in self.person_ids]
        else:
            times = [self.first_start + i * self.interval for i in range(self.size)]
        if self.overrides:
            times = [self.overrides.get(p, t) for p, t in zip(self.person_ids, times)]
        return times

    def last_start(self) -> Optional[int]:
        if self.first_start is None or not self.person_ids:
            return None
        return max(self.start_times())


@dataclass
class Rules:
    # Two starters of different groups on one course must be at least this far
    # apart; 2 minutes means "not in the same minute and not in adjacent minutes".
    min_course_gap: int = 2 * MINUTE
    # Same-club starters must not be neighbours on the course start timeline.
    separate_clubs: bool = True
    # 0 disables the limit on how many people may start in one minute.
    max_per_minute: int = 0


@dataclass
class Start:
    time: int
    group_id: str
    person_id: str
    course_key: str


@dataclass
class Conflict:
    kind: str  # "course" | "club" | "capacity"
    time: int
    course_key: str
    group_ids: List[str]
    person_ids: List[str]
    other_time: Optional[int] = None


def format_time(msec: Optional[int]) -> str:
    if msec is None:
        return ""
    total = (msec % DAY) // 1000
    return "{:02}:{:02}:{:02}".format(total // 3600, total % 3600 // 60, total % 60)


def parse_time(text: str) -> Optional[int]:
    """Parse ``HH:MM[:SS]`` into msec; returns None for an empty string."""
    text = text.strip()
    if not text:
        return None
    parts = text.split(":")
    if not 2 <= len(parts) <= 3 or not all(p.strip().isdigit() for p in parts):
        raise ValueError("Time must look like HH:MM or HH:MM:SS")
    numbers = [int(p) for p in parts] + [0] * (3 - len(parts))
    hours, minutes, seconds = numbers
    if hours > 23 or minutes > 59 or seconds > 59:
        raise ValueError("Time is out of range")
    return ((hours * 60 + minutes) * 60 + seconds) * 1000


def parse_interval(text: str) -> int:
    """Parse ``M`` (minutes), ``M:SS`` or ``H:MM:SS`` into msec."""
    text = text.strip()
    if not text:
        raise ValueError("Interval is empty")
    parts = text.split(":")
    if not all(p.strip().isdigit() for p in parts) or len(parts) > 3:
        raise ValueError("Interval must look like 2 or 1:30")
    numbers = [int(p) for p in parts]
    if len(numbers) == 1:
        msec = numbers[0] * MINUTE
    elif len(numbers) == 2:
        msec = (numbers[0] * 60 + numbers[1]) * 1000
    else:
        msec = ((numbers[0] * 60 + numbers[1]) * 60 + numbers[2]) * 1000
    if msec <= 0:
        raise ValueError("Interval must be positive")
    return msec


def collect_starts(groups: List[GroupPlan]) -> List[Start]:
    starts = []
    for group in groups:
        for person_id, time in zip(group.person_ids, group.start_times()):
            starts.append(Start(time, group.group_id, person_id, group.course_key))
    starts.sort(key=lambda s: (s.time, s.course_key, s.group_id))
    return starts


def find_conflicts(
    groups: List[GroupPlan], rules: Rules, club_of: Dict[str, str]
) -> List[Conflict]:
    starts = collect_starts(groups)
    conflicts: List[Conflict] = []

    by_course: Dict[str, List[Start]] = {}
    for start in starts:
        by_course.setdefault(start.course_key, []).append(start)

    for course_key, course_starts in by_course.items():
        conflicts.extend(_course_gap_conflicts(course_key, course_starts, rules))
        if rules.separate_clubs:
            conflicts.extend(_club_conflicts(course_key, course_starts, club_of))

    if rules.max_per_minute > 0:
        per_minute: Dict[int, List[Start]] = {}
        for start in starts:
            per_minute.setdefault(start.time // MINUTE, []).append(start)
        for minute, minute_starts in sorted(per_minute.items()):
            if len(minute_starts) > rules.max_per_minute:
                conflicts.append(
                    Conflict(
                        kind="capacity",
                        time=minute * MINUTE,
                        course_key="",
                        group_ids=sorted({s.group_id for s in minute_starts}),
                        person_ids=[s.person_id for s in minute_starts],
                    )
                )
    return conflicts


def _course_gap_conflicts(
    course_key: str, starts: List[Start], rules: Rules
) -> List[Conflict]:
    conflicts = []
    # Starts are sorted, so the inner loop stops at the first start outside the
    # gap window and the check stays close to linear.
    for i, first in enumerate(starts):
        for second in starts[i + 1 :]:
            if second.time - first.time >= rules.min_course_gap:
                break
            if second.group_id == first.group_id:
                continue
            conflicts.append(
                Conflict(
                    kind="course",
                    time=first.time,
                    other_time=second.time,
                    course_key=course_key,
                    group_ids=[first.group_id, second.group_id],
                    person_ids=[first.person_id, second.person_id],
                )
            )
    return conflicts


def _club_conflicts(
    course_key: str, starts: List[Start], club_of: Dict[str, str]
) -> List[Conflict]:
    conflicts = []
    for first, second in zip(starts, starts[1:]):
        club = club_of.get(first.person_id, "")
        if club and club == club_of.get(second.person_id, ""):
            conflicts.append(
                Conflict(
                    kind="club",
                    time=first.time,
                    other_time=second.time,
                    course_key=course_key,
                    group_ids=sorted({first.group_id, second.group_id}),
                    person_ids=[first.person_id, second.person_id],
                )
            )
    return conflicts


def suggest_first_start(
    group: GroupPlan,
    placed: List[GroupPlan],
    rules: Rules,
    earliest: int,
    step: int = MINUTE,
    horizon: int = 12 * 60 * MINUTE,
) -> Optional[int]:
    """Earliest first start for ``group`` that keeps the course gap rule and
    the per-minute capacity against groups that are already placed."""
    if not group.person_ids:
        return earliest

    same_course = [
        t
        for other in placed
        if other.course_key == group.course_key and other.group_id != group.group_id
        for t in other.start_times()
    ]
    same_course.sort()
    load: Dict[int, int] = {}
    if rules.max_per_minute > 0:
        for other in placed:
            if other.group_id == group.group_id:
                continue
            for t in other.start_times():
                load[t // MINUTE] = load.get(t // MINUTE, 0) + 1

    candidate = earliest
    while candidate <= earliest + horizon:
        trial = GroupPlan(
            group.group_id,
            group.name,
            group.course_key,
            group.course_name,
            candidate,
            group.interval,
            group.person_ids,
            group.kept_times,
            group.overrides,
        )
        if _fits(trial.start_times(), same_course, load, rules):
            return candidate
        candidate += step
    return None


def _fits(
    times: List[int], same_course: List[int], load: Dict[int, int], rules: Rules
) -> bool:
    for t in times:
        index = bisect.bisect_left(same_course, t - rules.min_course_gap + 1)
        if index < len(same_course) and same_course[index] < t + rules.min_course_gap:
            return False
        if rules.max_per_minute > 0 and load.get(t // MINUTE, 0) >= rules.max_per_minute:
            return False
    return True


def draw(
    groups: List[GroupPlan],
    club_of: Dict[str, str],
    rng: Optional[random.Random] = None,
    attempts: int = 200,
) -> Dict[str, List[str]]:
    """Shuffle starters inside each group so that no two neighbours on a
    course start timeline come from the same club, where that is possible.

    Groups that share a course are drawn together because their starts
    interleave. Returns the new person order for every group.
    """
    rng = rng or random.Random()
    result: Dict[str, List[str]] = {}

    by_course: Dict[str, List[GroupPlan]] = {}
    for group in groups:
        key = group.course_key if group.is_planned else "group:" + group.group_id
        by_course.setdefault(key, []).append(group)

    for course_groups in by_course.values():
        slots = _course_slots(course_groups)
        best: Optional[Dict[str, List[str]]] = None
        best_score = None
        for _ in range(attempts):
            order = _fill_slots(slots, course_groups, club_of, rng)
            score = _count_neighbour_clashes(slots, order, club_of)
            if best_score is None or score < best_score:
                best, best_score = order, score
            if score == 0:
                break
        if best is not None:
            result.update(best)
    return result


def _course_slots(groups: List[GroupPlan]) -> List[Tuple[int, str]]:
    slots: List[Tuple[int, str]] = []
    for group in groups:
        if group.is_planned:
            slots.extend((t, group.group_id) for t in group.start_times())
        else:
            slots.extend((i, group.group_id) for i in range(group.size))
    slots.sort()
    return slots


def _fill_slots(
    slots: List[Tuple[int, str]],
    groups: List[GroupPlan],
    club_of: Dict[str, str],
    rng: random.Random,
) -> Dict[str, List[str]]:
    remaining: Dict[str, List[str]] = {}
    for group in groups:
        pool = list(group.person_ids)
        rng.shuffle(pool)
        remaining[group.group_id] = pool
    order: Dict[str, List[str]] = {g.group_id: [] for g in groups}

    previous_club = ""
    for _, group_id in slots:
        pool = remaining[group_id]
        candidates = [p for p in pool if not _same_club(p, previous_club, club_of)]
        if not candidates:
            candidates = pool
        # Picking from the club with the most starters left avoids a tail of
        # same-club runners that could no longer be separated.
        counts: Dict[str, int] = {}
        for person_id in pool:
            club = club_of.get(person_id, "")
            counts[club] = counts.get(club, 0) + 1
        top = max(counts.get(club_of.get(p, ""), 0) for p in candidates)
        heavy = [p for p in candidates if counts.get(club_of.get(p, ""), 0) == top]
        choice = rng.choice(heavy)
        pool.remove(choice)
        order[group_id].append(choice)
        previous_club = club_of.get(choice, "")
    return order


def _same_club(person_id: str, club: str, club_of: Dict[str, str]) -> bool:
    return bool(club) and club_of.get(person_id, "") == club


def _count_neighbour_clashes(
    slots: List[Tuple[int, str]], order: Dict[str, List[str]], club_of: Dict[str, str]
) -> int:
    positions = {g: 0 for g in order}
    sequence = []
    for _, group_id in slots:
        sequence.append(order[group_id][positions[group_id]])
        positions[group_id] += 1
    return sum(
        1 for a, b in zip(sequence, sequence[1:]) if _same_club(b, club_of.get(a, ""), club_of)
    )


def schedule_corridors(
    corridors: List[List[GroupPlan]],
    corridor_starts: List[int],
    pinned: Dict[str, int],
    rules: Rules,
    delays: Optional[Dict[str, int]] = None,
    data_pins: Optional[Dict[str, int]] = None,
) -> Dict[str, bool]:
    """Set ``first_start`` of every group laid out in start corridors.

    The first group of a corridor starts at the corridor start, a pinned group
    at its pinned time. Every other group follows the previous group of its
    corridor (its last start plus its interval) and is pushed later until it
    keeps the course gap and capacity rules against groups placed so far.
    Corridors advance together, earliest pending group first, so groups of
    one course in different corridors see each other.

    Returns, for each group, whether its start was computed automatically.
    ``delays`` receives, for automatic groups, how far the rules pushed the
    group past the end of the previous one.

    ``data_pins`` holds the start each group already has in SportOrg; an
    automatic group whose computed start differs from it keeps that start
    instead and counts as pinned, so the plan reproduces SportOrg's data.
    """
    auto: Dict[str, bool] = {}
    placed: List[GroupPlan] = []
    for groups, start in zip(corridors, corridor_starts):
        for index, group in enumerate(groups):
            if index == 0:
                group.first_start = start
            elif group.group_id in pinned:
                group.first_start = pinned[group.group_id]
            else:
                auto[group.group_id] = True
                continue
            auto[group.group_id] = False
            placed.append(group)

    cursors = [1 for _ in corridors]
    chain = [_end_of(groups[0]) if groups else 0 for groups in corridors]
    while True:
        best = None
        for c, groups in enumerate(corridors):
            # Fixed groups only move the corridor's chain forward.
            while cursors[c] < len(groups) and not auto[groups[cursors[c]].group_id]:
                chain[c] = _end_of(groups[cursors[c]])
                cursors[c] += 1
            if cursors[c] < len(groups) and (best is None or chain[c] < chain[best]):
                best = c
        if best is None:
            return auto
        group = corridors[best][cursors[best]]
        start = suggest_first_start(group, placed, rules, chain[best])
        group.first_start = chain[best] if start is None else start
        data_start = (data_pins or {}).get(group.group_id)
        if data_start is not None and data_start != group.first_start:
            group.first_start = data_start
            auto[group.group_id] = False
        elif delays is not None:
            delays[group.group_id] = group.first_start - chain[best]
        placed.append(group)
        chain[best] = _end_of(group)
        cursors[best] += 1


def _end_of(group: GroupPlan) -> int:
    """When the next group of the same corridor may start at the earliest."""
    assert group.first_start is not None
    last = group.last_start()
    return group.first_start if last is None else last + group.interval
