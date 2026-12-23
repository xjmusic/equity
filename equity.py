#!/usr/bin/env python3
"""XJ music's equity table, computed.

Everything the table says is derived here from two things in this repository:
schedules.yaml, the schedule book, and contributors/, where every hour is logged.

    python3 equity.py                        print the table
    python3 equity.py check                  hold every file to the rules
    python3 equity.py check --against DIR    and hold the ledger to an earlier copy
                                             of itself: nothing merged may change
    python3 equity.py build                  rewrite equity.csv and README.md's tables

The arithmetic is three lines, and `compute` below is where they live:

    points     =  hours × points rate, rounded down to a whole point
    cash paid  =  hours × cash rate
    ownership  =  points ÷ everyone's points

Every number is held as an exact fraction, so no cell is ever a rounding accident.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import io
import math
import re
import sys
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent

QUARTER = Fraction(1, 4)
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CODE = re.compile(r"^[A-Z][0-9]+$")
LINK = re.compile(r"^https?://\S+$")
GITHUB = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
STATUSES = ("active", "dormant", "departed")

CSV_COLUMNS = (
    "id", "contributor", "schedule", "hours", "cash_rate", "cash_paid", "points_rate",
    "points", "ownership_pct", "status",
)


# ── What the files hold ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class Base:
    """What an hour in a kind of role earns in points with no cash at all."""

    id: str
    name: str
    points: Fraction


@dataclass(frozen=True)
class Schedule:
    """The bargain a contributor elects: a cash rate and a points rate, per hour."""

    code: str
    name: str
    base: str
    market_rate: Fraction | None
    discount: Fraction | None
    cash_rate: Fraction | None
    points_rate: Fraction


@dataclass(frozen=True)
class Entry:
    """Hours worked: when, how many, on what, and where the work can be seen."""

    date: datetime.date
    start: datetime.date | None
    hours: Fraction
    work: str
    evidence: tuple[str, ...]
    correction: bool


@dataclass(frozen=True)
class Opening:
    """Hours booked before this repository existed, and their detail so far."""

    as_of: datetime.date
    hours: Fraction
    itemized: tuple[Entry, ...]


@dataclass(frozen=True)
class Line:
    """One contributor on one schedule: one row of the table."""

    schedule: str
    opening: Opening | None
    entries: tuple[Entry, ...]

    def hours(self, opening_only: bool = False) -> Fraction:
        total = self.opening.hours if self.opening else Fraction(0)
        if not opening_only:
            total += sum((entry.hours for entry in self.entries), Fraction(0))
        return total


@dataclass
class Contributor:
    id: str
    name: str | None
    github: str | None
    formerly: tuple[str, ...]
    status: str
    lines: dict[str, Line]

    @property
    def shown(self) -> str:
        """A contributor is shown the way their own file names them, and no other way."""
        return self.name or self.id


@dataclass
class Ledger:
    bases: dict[str, Base]
    schedules: dict[str, Schedule]
    contributors: dict[str, Contributor]


# ── Reading the files ───────────────────────────────────────────────────────


class Problems(list):
    def add(self, where: str, message: str) -> None:
        self.append(f"{where}: {message}")


class _Strict(yaml.SafeLoader):
    """Safe YAML, minus the one thing a ledger can't afford: a key written twice."""


def _mapping(loader, node, deep=False):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            twice = key in seen
            seen.add(key)
        except TypeError:
            continue  # an unhashable key: the safe loader refuses it below
        if twice:
            raise yaml.constructor.ConstructorError(
                None, None, f"the key {key!r} is written twice", key_node.start_mark)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def read(path: Path, where: str, problems: Problems) -> dict | None:
    if not path.is_file():
        problems.add(where, "is missing")
        return None
    try:
        document = yaml.load(path.read_text(encoding="utf-8"), Loader=_Strict)
    except (yaml.YAMLError, UnicodeDecodeError) as error:
        problems.add(where, f"is not valid YAML ({' '.join(str(error).split())})")
        return None
    if not isinstance(document, dict):
        problems.add(where, "must be a YAML mapping")
        return None
    return document


def keys(raw: dict, where: str, required: set, optional: set, problems: Problems) -> None:
    for key in raw:
        if key not in required and key not in optional:
            problems.add(where, f"has a key this ledger doesn't know: {key!r}")
    for key in sorted(required - set(raw)):
        problems.add(where, f"is missing {key!r}")


def number(value, where: str, what: str, problems: Problems) -> Fraction | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        problems.add(where, f"{what} must be a number, and it is {value!r}")
        return None
    if isinstance(value, float) and not math.isfinite(value):
        problems.add(where, f"{what} must be a number, and it is {value!r}")
        return None
    return Fraction(str(value))


def text(value, where: str, what: str, problems: Problems) -> str | None:
    if not isinstance(value, str) or not value.strip():
        problems.add(where, f"{what} must be written out, and it is {value!r}")
        return None
    return value.strip()


def day(value, where: str, what: str, problems: Problems) -> datetime.date | None:
    if type(value) is not datetime.date:
        problems.add(where, f"{what} must be a date like 2027-01-31, and it is {value!r}")
        return None
    return value


def field(raw: dict, key: str, kind, where: str, problems: Problems):
    """A value of the right kind, or None. A missing key is reported once, by `keys`."""
    return kind(raw[key], where, key, problems) if key in raw else None


def load_schedules(root: Path, problems: Problems):
    """The book, and the codes it lists (a schedule that breaks a rule is listed too)."""
    bases: dict[str, Base] = {}
    schedules: dict[str, Schedule] = {}
    listed: set[str] = set()
    document = read(root / "schedules.yaml", "schedules.yaml", problems)
    if document is None:
        return bases, schedules, listed
    keys(document, "schedules.yaml", {"bases", "schedules"}, set(), problems)

    raw_bases = document.get("bases")
    for id, raw in (raw_bases.items() if isinstance(raw_bases, dict) else ()):
        where = f"schedules.yaml, base {id}"
        if not isinstance(id, str) or not SLUG.match(id):
            problems.add(where, "a base is named in lowercase letters, digits and hyphens")
            continue
        if not isinstance(raw, dict):
            problems.add(where, "must be a mapping")
            continue
        keys(raw, where, {"name", "points"}, set(), problems)
        name = field(raw, "name", text, where, problems)
        points = field(raw, "points", number, where, problems)
        if name is None or points is None:
            continue
        if not 0 < points <= 1:
            problems.add(where, "an hour earns more than no points and never more than "
                                f"one, and this base says {decimal(points)}")
            continue
        bases[id] = Base(id, name, points)

    raw_schedules = document.get("schedules")
    for code, raw in (raw_schedules.items() if isinstance(raw_schedules, dict) else ()):
        where = f"schedules.yaml, schedule {code}"
        listed.add(code)
        if not isinstance(code, str) or not CODE.match(code):
            problems.add(where, "a schedule code is a capital letter and a number, like A1")
            continue
        if not isinstance(raw, dict):
            problems.add(where, "must be a mapping")
            continue
        cash_keys = {"market_rate", "discount", "cash_rate"}
        keys(raw, where, {"name", "base", "points_rate"}, cash_keys, problems)
        name = field(raw, "name", text, where, problems)
        points_rate = field(raw, "points_rate", number, where, problems)
        base = bases.get(raw.get("base")) if isinstance(raw.get("base"), str) else None
        if base is None and "base" in raw:
            problems.add(where, f"names a base that is not in the book: {raw['base']!r}")
        stated = cash_keys & set(raw)
        market = discount = cash = None
        if stated and stated != cash_keys:
            problems.add(where, "a schedule with cash states market_rate, discount and "
                                "cash_rate together")
            continue
        if stated:
            market = number(raw["market_rate"], where, "market_rate", problems)
            discount = number(raw["discount"], where, "discount", problems)
            cash = number(raw["cash_rate"], where, "cash_rate", problems)
            if market is None or discount is None or cash is None:
                continue
            if market <= 0:
                problems.add(where, "market_rate must be more than zero")
                continue
            if not 0 < discount < 1:
                problems.add(where, "discount is a share of the market rate, more than 0 "
                                    "and less than 1")
                continue
        if name is None or points_rate is None or base is None:
            continue
        # The two rates are never negotiated: they follow from the base, the
        # market rate and the discount, and a file that says otherwise is refused.
        if stated:
            expected_cash = Fraction(math.floor(market * (1 - discount)))
            if cash != expected_cash:
                problems.add(where, f"cash_rate is {decimal(cash)}, and market_rate × "
                                    f"(1 − discount), rounded down, is {decimal(expected_cash)}")
                continue
            expected_points = base.points * discount
        else:
            expected_points = base.points
        if points_rate != expected_points:
            problems.add(where, f"points_rate is {decimal(points_rate)}, and its base "
                                f"{'× its discount ' if stated else ''}is "
                                f"{decimal(expected_points)}")
            continue
        schedules[code] = Schedule(code, name, base.id, market, discount, cash, points_rate)
    return bases, schedules, listed


def load_entries(raw, where: str, latest: datetime.date, problems: Problems):
    entries: list[Entry] = []
    if raw is None:
        return tuple(entries)
    if not isinstance(raw, list):
        problems.add(where, "must be a list of entries")
        return tuple(entries)
    for count, item in enumerate(raw, 1):
        at = f"{where}, entry {count}"
        if not isinstance(item, dict):
            problems.add(at, "must be a mapping with date, hours and work")
            continue
        before = len(problems)
        keys(item, at, {"date", "hours", "work"}, {"from", "evidence", "correction"}, problems)
        date = field(item, "date", day, at, problems)
        start = field(item, "from", day, at, problems)
        hours = field(item, "hours", number, at, problems)
        work = field(item, "work", text, at, problems)
        correction = item.get("correction", False)
        if not isinstance(correction, bool):
            problems.add(at, "correction is true or it is left out")
        evidence = item.get("evidence", [])
        if not isinstance(evidence, list) or not all(
                isinstance(link, str) and LINK.match(link) for link in evidence):
            problems.add(at, "evidence is a list of links, each beginning http:// or https://")
        if date is not None and date > latest:
            problems.add(at, f"is dated {date}, which has not happened yet")
        if date is not None and start is not None and start > date:
            problems.add(at, "from is the first day of the work and date the last")
        if hours is not None:
            if hours % QUARTER:
                problems.add(at, f"hours are logged in quarter hours, and this says {decimal(hours)}")
            if hours == 0:
                problems.add(at, "logs no hours")
            if hours < 0 and correction is not True:
                problems.add(at, "takes hours away, which only an entry marked "
                                 "`correction: true` does")
        if len(problems) == before:
            entries.append(Entry(date, start, hours, work, tuple(evidence), correction))
    return tuple(entries)


def load_line(path: Path, where: str, code: str, listed: set, latest: datetime.date,
              problems: Problems) -> Line | None:
    document = read(path, where, problems)
    if document is None:
        return None
    before = len(problems)
    keys(document, where, {"schedule", "entries"}, {"opening"}, problems)
    if "schedule" in document and document["schedule"] != code:
        problems.add(where, f"says schedule {document.get('schedule')!r}, and a file is "
                            f"named for its schedule: {code}.yaml")
    if code not in listed:
        problems.add(where, f"elects schedule {code}, which is not in schedules.yaml")

    opening = None
    if "opening" in document:
        raw = document["opening"]
        at = f"{where}, opening"
        if not isinstance(raw, dict):
            problems.add(at, "must be a mapping with as_of and hours")
        else:
            keys(raw, at, {"as_of", "hours"}, {"itemized"}, problems)
            as_of = field(raw, "as_of", day, at, problems)
            hours = field(raw, "hours", number, at, problems)
            itemized = load_entries(raw.get("itemized"), f"{at}.itemized", latest, problems)
            if hours is not None and (hours <= 0 or hours % QUARTER):
                problems.add(at, "hours are more than zero, in quarter hours")
            elif as_of is not None and hours is not None:
                detail = Fraction(0)
                for count, entry in enumerate(itemized, 1):
                    detail += entry.hours
                    if entry.date > as_of:
                        problems.add(f"{at}.itemized, entry {count}",
                                     f"is dated after the balance it explains ({as_of}): "
                                     "hours worked since then belong under entries")
                    if detail < 0:
                        problems.add(f"{at}.itemized, entry {count}",
                                     "takes away more hours than are itemized")
                if detail > hours:
                    problems.add(f"{at}.itemized",
                                 f"itemizes {decimal(detail)} hours, and the balance it "
                                 f"explains is {decimal(hours)}")
                opening = Opening(as_of, hours, itemized)

    entries = load_entries(document.get("entries"), f"{where}, entries", latest, problems)
    running = opening.hours if opening else Fraction(0)
    for count, entry in enumerate(entries, 1):
        running += entry.hours
        if running < 0:
            problems.add(f"{where}, entries, entry {count}",
                         "takes away more hours than the row holds")
    if len(problems) != before:
        return None
    return Line(code, opening, entries)


def load_contributors(root: Path, listed: set, latest: datetime.date,
                      problems: Problems) -> dict[str, Contributor]:
    contributors: dict[str, Contributor] = {}
    folder = root / "contributors"
    if not folder.is_dir():
        return contributors
    for path in sorted(folder.iterdir()):
        where = f"contributors/{path.name}"
        if path.name.startswith("."):
            continue
        if path.is_symlink() or not path.is_dir():
            problems.add(where, "contributors/ holds one folder per contributor, and nothing else")
            continue
        if not SLUG.match(path.name):
            problems.add(where, "a folder is named in lowercase letters, digits and hyphens")
            continue
        who = None
        if (path / "contributor.yaml").is_symlink():
            problems.add(f"{where}/contributor.yaml", "must be a file of its own")
        else:
            who = read(path / "contributor.yaml", f"{where}/contributor.yaml", problems)
        name = github = None
        formerly: tuple[str, ...] = ()
        status = "active"
        if who is not None:
            at = f"{where}/contributor.yaml"
            keys(who, at, {"name"}, {"github", "formerly", "status"}, problems)
            name = field(who, "name", text, at, problems)
            if "github" in who:
                github = who["github"]
                if not isinstance(github, str) or not GITHUB.match(github):
                    problems.add(at, "github is an account name, without the @")
                    github = None
            if "formerly" in who:
                past = who["formerly"]
                if isinstance(past, list) and all(
                        isinstance(id, str) and SLUG.match(id) for id in past):
                    formerly = tuple(past)
                else:
                    problems.add(at, "formerly is a list of the folder names this "
                                     "contributor had before")
            if "status" in who:
                status = who["status"]
                if status not in STATUSES:
                    problems.add(at, f"status is one of {', '.join(STATUSES)}")
                    status = "active"
        lines: dict[str, Line] = {}
        for file in sorted(path.iterdir()):
            if file.name == "contributor.yaml" or file.name.startswith("."):
                continue
            at = f"{where}/{file.name}"
            if (file.suffix != ".yaml" or not CODE.match(file.stem) or file.is_symlink()
                    or not file.is_file()):
                problems.add(at, "a contributor's folder holds contributor.yaml and one "
                                 "file per schedule, named like A1.yaml")
                continue
            line = load_line(file, at, file.stem, listed, latest, problems)
            if line is not None:
                lines[file.stem] = line
        contributors[path.name] = Contributor(path.name, name, github, formerly, status, lines)

    shown: dict[str, str] = {}
    claimed: dict[str, str] = {}
    for contributor in contributors.values():
        where = f"contributors/{contributor.id}/contributor.yaml"
        label = contributor.shown.casefold()
        if label in shown:
            problems.add(where, f"is shown as {contributor.shown!r}, and so is "
                                f"contributors/{shown[label]}")
        shown[label] = contributor.id
        for past in contributor.formerly:
            if past in contributors:
                problems.add(where, f"says it was formerly {past!r}, and that folder "
                                    "is still here")
            if past in claimed:
                problems.add(where, f"says it was formerly {past!r}, and so does "
                                    f"contributors/{claimed[past]}")
            claimed[past] = contributor.id
    return contributors


def load(root: Path, today: datetime.date | None = None) -> tuple[Ledger, Problems]:
    """Read the whole ledger, and list everything about it that breaks a rule."""
    problems = Problems()
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    latest = today + datetime.timedelta(days=1)  # it is already tomorrow somewhere
    bases, schedules, listed = load_schedules(root, problems)
    contributors = load_contributors(root, listed, latest, problems)
    return Ledger(bases, schedules, contributors), problems


# ── Nothing merged may change ───────────────────────────────────────────────


def successor(base: Contributor, head: Ledger) -> Contributor | None:
    """The contributor a folder became: itself, or the one that names it in `formerly`."""
    if base.id in head.contributors:
        return head.contributors[base.id]
    for contributor in head.contributors.values():
        if base.id in contributor.formerly:
            return contributor
    return None


def unchanged(before: tuple[Entry, ...], after: tuple[Entry, ...], where: str,
              problems: Problems) -> None:
    for count, entry in enumerate(before, 1):
        if count > len(after):
            problems.add(where, f"entry {count} was merged and is gone. A merged entry "
                                "is never removed: append a correction instead")
            return
        if after[count - 1] != entry:
            problems.add(where, f"entry {count} was merged and has changed. A merged "
                                "entry stays as it is, and new entries go after it: "
                                "append a correction instead")
            return


def history(base: Ledger, head: Ledger) -> Problems:
    """Hold a ledger to an earlier copy of itself. The ledger only ever grows."""
    problems = Problems()
    for id, was in base.bases.items():
        if head.bases.get(id) != was:
            problems.add(f"schedules.yaml, base {id}",
                         "was merged and has changed or gone. A base never changes: "
                         "add a new one")
    for code, was in base.schedules.items():
        if head.schedules.get(code) != was:
            problems.add(f"schedules.yaml, schedule {code}",
                         "was merged and has changed or gone. A schedule never changes, "
                         "because people work under it: a different bargain is a new "
                         "schedule with a new code")
    for was in base.contributors.values():
        now = successor(was, head)
        if now is None:
            problems.add(f"contributors/{was.id}",
                         "was merged and is gone. A contributor is never removed. To "
                         "rename the folder, list its old name under `formerly` in "
                         "contributor.yaml")
            continue
        missing = (set(was.formerly) | ({was.id} if now.id != was.id else set())) - set(now.formerly)
        if missing:
            problems.add(f"contributors/{now.id}/contributor.yaml",
                         f"`formerly` no longer lists {', '.join(sorted(missing))}")
        for code, line in was.lines.items():
            where = f"contributors/{now.id}/{code}.yaml"
            kept = now.lines.get(code)
            if kept is None:
                problems.add(where, "was merged and is gone. A row is never removed: "
                                    "the hours on it were worked")
                continue
            if line.opening is not None:
                if kept.opening is None or (kept.opening.as_of, kept.opening.hours) != (
                        line.opening.as_of, line.opening.hours):
                    problems.add(f"{where}, opening",
                                 "was merged and has changed. An opening balance is "
                                 "what was booked, and it stays as booked")
                else:
                    unchanged(line.opening.itemized, kept.opening.itemized,
                              f"{where}, opening.itemized", problems)
            elif kept.opening is not None:
                problems.add(f"{where}, opening",
                             "is new on a row that was merged without one. Hours "
                             "arrive as entries")
            unchanged(line.entries, kept.entries, f"{where}, entries", problems)
    # An opening balance is a lump of hours with no dates on it. The ledger took
    # them on once, the day it opened, and takes on no more: a new row's hours
    # arrive as entries, each with its day and its work.
    if base.contributors:
        carried = {(successor(was, head).id, code) for was in base.contributors.values()
                   if successor(was, head) for code in was.lines}
        for now in head.contributors.values():
            for code, line in now.lines.items():
                if line.opening is not None and (now.id, code) not in carried:
                    problems.add(f"contributors/{now.id}/{code}.yaml, opening",
                                 "is an opening balance on a new row. Only the rows the "
                                 "ledger opened with have one: hours arrive as entries")
    return problems


# ── The arithmetic ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Row:
    contributor: Contributor
    schedule: Schedule
    hours: Fraction
    cash_paid: Fraction | None
    points: int


@dataclass(frozen=True)
class Table:
    rows: tuple[Row, ...]

    @property
    def hours(self) -> Fraction:
        return sum((row.hours for row in self.rows), Fraction(0))

    @property
    def cash_paid(self) -> Fraction:
        return sum((row.cash_paid or 0 for row in self.rows), Fraction(0))

    @property
    def pool(self) -> int:
        return sum(row.points for row in self.rows)

    def ownership(self, row: Row) -> str:
        """A row's share of the pool, as a percentage to two places."""
        return fixed(Fraction(row.points * 100, self.pool), 2) if self.pool else "0.00"


def compute(ledger: Ledger, opening_only: bool = False) -> Table:
    """The whole model. Three lines of arithmetic produce every cell of the table."""
    rows = []
    for contributor in ledger.contributors.values():
        for line in contributor.lines.values():
            schedule = ledger.schedules[line.schedule]
            hours = line.hours(opening_only)
            points = math.floor(hours * schedule.points_rate)
            cash_paid = None if schedule.cash_rate is None else hours * schedule.cash_rate
            rows.append(Row(contributor, schedule, hours, cash_paid, points))
    # Ownership is each row's points ÷ the pool, and the pool is their sum.
    held: dict[str, int] = {}
    for row in rows:
        held[row.contributor.id] = held.get(row.contributor.id, 0) + row.points
    rows.sort(key=lambda row: (-held[row.contributor.id], row.contributor.id,
                               -row.points, row.schedule.code))
    return Table(tuple(rows))


# ── Writing the numbers out ─────────────────────────────────────────────────


def decimal(value: Fraction) -> str:
    """A fraction as the shortest decimal that says it exactly: 9894, 6.5, 0.174."""
    return format((Decimal(value.numerator) / Decimal(value.denominator)).normalize(), "f")


def fixed(value: Fraction, places: int) -> str:
    """A fraction rounded half up to a fixed number of places: 76.04, 22225.00."""
    scale = 10 ** places
    scaled = math.floor(value * scale + Fraction(1, 2))
    whole, part = divmod(abs(scaled), scale)
    return f"{'-' if scaled < 0 else ''}{whole}.{part:0{places}d}"


def grouped(number_text: str) -> str:
    sign = "-" if number_text.startswith("-") else ""
    whole, dot, part = number_text.lstrip("-").partition(".")
    return f"{sign}{int(whole):,}{dot}{part}"


def hours_text(value: Fraction) -> str:
    return grouped(decimal(value))


def money(value: Fraction) -> str:
    return "$" + grouped(decimal(value) if value.denominator == 1 else fixed(value, 2))


def rate_text(value: Fraction) -> str:
    whole, _, part = decimal(value).partition(".")
    return f"{whole}.{part.ljust(3, '0')}"


def render_text(table: Table) -> str:
    head = ("Contributor", "Schedule", "Hours", "Cash rate", "Cash paid",
            "Points rate", "Points", "Ownership")
    body = [(
        row.contributor.shown, row.schedule.code, hours_text(row.hours),
        "—" if row.schedule.cash_rate is None else money(row.schedule.cash_rate),
        "—" if row.cash_paid is None else money(row.cash_paid),
        rate_text(row.schedule.points_rate), f"{row.points:,}", table.ownership(row) + "%",
    ) for row in table.rows]
    foot = ("Total", "", hours_text(table.hours), "", money(table.cash_paid), "",
            f"{table.pool:,}", "100%" if table.pool else "")
    widths = [max(len(line[column]) for line in (head, *body, foot)) for column in range(8)]

    def set_line(cells) -> str:
        return "  ".join(cell.ljust(widths[at]) if at < 2 else cell.rjust(widths[at])
                         for at, cell in enumerate(cells)).rstrip()

    rule = "  ".join("-" * width for width in widths)
    return "\n".join([set_line(head), rule, *map(set_line, body), rule, set_line(foot)]) + "\n"


def render_pool(table: Table) -> str:
    """The table as README.md shows it. Each row links to the files it comes from."""
    out = ["| Contributor | Schedule | Hours | Cash rate | Cash paid | Points rate | Points | Ownership |",
           "|---|---|---:|---:|---:|---:|---:|---:|"]
    waiting = []
    for row in table.rows:
        folder = f"contributors/{row.contributor.id}"
        if row.hours == 0:
            waiting.append(f"[{row.contributor.shown}]({folder}/) on "
                           f"[{row.schedule.code}]({folder}/{row.schedule.code}.yaml)")
            continue
        note = "" if row.contributor.status == "active" else f" ({row.contributor.status})"
        out.append(
            f"| [{row.contributor.shown}]({folder}/){note} "
            f"| [{row.schedule.code}]({folder}/{row.schedule.code}.yaml) "
            f"| {hours_text(row.hours)} "
            f"| {'—' if row.schedule.cash_rate is None else money(row.schedule.cash_rate)} "
            f"| {'—' if row.cash_paid is None else money(row.cash_paid)} "
            f"| {rate_text(row.schedule.points_rate)} "
            f"| {row.points:,} "
            f"| {table.ownership(row)}% |")
    out.append(f"| **Total** | | **{hours_text(table.hours)}** | | **{money(table.cash_paid)}** "
               f"| | **{table.pool:,}** | **{'100%' if table.pool else ''}** |")
    if waiting:
        out += ["", "Elected a schedule, with no hours logged yet: " + "; ".join(waiting) + "."]
    return "\n".join(out)


def render_schedules(ledger: Ledger) -> str:
    out = ["| Schedule | Role | Base | Market rate | Discount | Cash rate | Points rate |",
           "|---|---|---|---:|---:|---:|---:|"]
    for code in sorted(ledger.schedules):
        schedule = ledger.schedules[code]
        base = ledger.bases[schedule.base]
        paid = schedule.cash_rate is not None
        out.append(
            f"| {code} | {schedule.name} | {base.name}, {rate_text(base.points)} "
            f"| {money(schedule.market_rate) if paid else '—'} "
            f"| {decimal(schedule.discount) if paid else '—'} "
            f"| {money(schedule.cash_rate) if paid else '—'} "
            f"| {rate_text(schedule.points_rate)} |")
    return "\n".join(out)


def render_opening(ledger: Ledger) -> str:
    """How much of each opening balance has been itemized so far."""
    out = ["| Row | Opening balance, hours | Itemized so far, hours |", "|---|---:|---:|"]
    booked = detailed = Fraction(0)
    for row in compute(ledger, opening_only=True).rows:
        opening = row.contributor.lines[row.schedule.code].opening
        if opening is None:
            continue
        detail = sum((entry.hours for entry in opening.itemized), Fraction(0))
        booked += opening.hours
        detailed += detail
        out.append(f"| [{row.contributor.shown}, {row.schedule.code}]"
                   f"(contributors/{row.contributor.id}/{row.schedule.code}.yaml) "
                   f"| {hours_text(opening.hours)} | {hours_text(detail)} |")
    out.append(f"| **Total** | **{hours_text(booked)}** | **{hours_text(detailed)}** |")
    return "\n".join(out)


def render_csv(table: Table) -> str:
    """The table for machines: the same rows, in the same order, with nothing rounded off."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for row in table.rows:
        contributor, schedule = row.contributor, row.schedule
        writer.writerow([
            contributor.id,
            contributor.shown,
            schedule.code,
            decimal(row.hours),
            "" if schedule.cash_rate is None else fixed(schedule.cash_rate, 2),
            "" if row.cash_paid is None else fixed(row.cash_paid, 2),
            rate_text(schedule.points_rate),
            row.points,
            table.ownership(row),
            contributor.status,
        ])
    return out.getvalue()


def build(root: Path, ledger: Ledger, verify: bool = False) -> list[str]:
    """Rewrite everything in the repository that is computed. Returns what was stale."""
    table = compute(ledger)
    blocks = {"pool": render_pool(table), "schedules": render_schedules(ledger),
              "opening": render_opening(ledger)}
    readme = (root / "README.md").read_text(encoding="utf-8")
    for name, body in blocks.items():
        begin, end = f"<!-- BEGIN equity:{name} -->", f"<!-- END equity:{name} -->"
        if begin not in readme or end not in readme:
            raise SystemExit(f"README.md has lost its markers for the {name} table: {begin}")
        before, _, rest = readme.partition(begin)
        _, _, after = rest.partition(end)
        readme = f"{before}{begin}\n{body}\n{end}{after}"
    stale = []
    for name, content in (("equity.csv", render_csv(table)), ("README.md", readme)):
        path = root / name
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            stale.append(name)
            if not verify:
                path.write_text(content, encoding="utf-8")
    return stale


# ── What a change does to the table ─────────────────────────────────────────


def arrow(before: str, after: str) -> str:
    return after if before == after else f"{before} → {after}"


def describe(entry: Entry) -> str:
    span = f"{entry.start} to {entry.date}" if entry.start else str(entry.date)
    links = " ".join(f"<{link}>" for link in entry.evidence) or "*no evidence linked*"
    kind = "correction, " if entry.correction else ""
    return f"{kind}{hours_text(entry.hours)} h, {span}. {entry.work} Evidence: {links}"


def report(base: Ledger, head: Ledger, actor: str | None = None) -> str:
    """In plain words and numbers: what a change does to XJ music's equity table."""
    was, now = compute(base), compute(head)
    before = {}
    for row in was.rows:
        kept = successor(row.contributor, head)
        if kept is not None:
            before[(kept.id, row.schedule.code)] = row

    out = ["## What this changes in XJ music's equity table", ""]
    moved = [row for row in now.rows
             if (old := before.get((row.contributor.id, row.schedule.code))) is None
             or old.hours != row.hours or old.points != row.points
             or was.ownership(old) != now.ownership(row)]
    if not moved and was.pool == now.pool:
        out += ["No number in the table moves.", ""]
    else:
        out += [f"The pool: **{arrow(f'{was.pool:,}', f'{now.pool:,}')} points**. "
                f"Hours: {arrow(hours_text(was.hours), hours_text(now.hours))}. "
                f"Cash paid: {arrow(money(was.cash_paid), money(now.cash_paid))}.", "",
                "| Row | Hours | Points | Ownership |", "|---|---:|---:|---:|"]
        for row in moved:
            old = before.get((row.contributor.id, row.schedule.code))
            out.append(
                f"| {row.contributor.shown}, {row.schedule.code} "
                f"| {arrow(hours_text(old.hours), hours_text(row.hours)) if old else hours_text(row.hours) + ' (new row)'} "
                f"| {arrow(f'{old.points:,}', f'{row.points:,}') if old else f'{row.points:,}'} "
                f"| {arrow(was.ownership(old) + '%', now.ownership(row) + '%') if old else now.ownership(row) + '%'} |")
        out += ["", "Every row whose hours, points or ownership moves is listed. A row "
                    "that is not listed keeps every number it had.", ""]

    logged, itemized, other = [], [], []
    former = {id: contributor for contributor in base.contributors.values()
              for id in [getattr(successor(contributor, head), "id", None)] if id}
    for contributor in head.contributors.values():
        old = former.get(contributor.id)
        by = ""
        if actor and actor.casefold() != (contributor.github or "").casefold():
            by = f" Logged by @{actor}."
        if old is None:
            other.append(f"**{contributor.shown}** joins the ledger.")
        else:
            if old.id != contributor.id:
                other.append(f"`contributors/{old.id}` is now `contributors/{contributor.id}`.")
            if old.shown != contributor.shown:
                other.append(f"{old.shown} is now shown as **{contributor.shown}**.")
            if old.status != contributor.status:
                other.append(f"{contributor.shown} is now {contributor.status}.")
        for code, line in contributor.lines.items():
            old_line = old.lines.get(code) if old else None
            label = f"**{contributor.shown}, {code}**"
            if old_line is None:
                schedule = head.schedules[code]
                cash = "no cash" if schedule.cash_rate is None else f"{money(schedule.cash_rate)} an hour"
                other.append(f"{label}: a new row, on {schedule.name} ({cash}, "
                             f"{rate_text(schedule.points_rate)} points an hour).")
            for entry in line.entries[len(old_line.entries) if old_line else 0:]:
                logged.append(f"- {label}: {describe(entry)}{by}")
            if line.opening:
                seen = len(old_line.opening.itemized) if old_line and old_line.opening else 0
                for entry in line.opening.itemized[seen:]:
                    itemized.append(f"- {label}: {describe(entry)}{by}")
    for code in sorted(set(head.schedules) - set(base.schedules)):
        schedule = head.schedules[code]
        cash = "no cash" if schedule.cash_rate is None else f"{money(schedule.cash_rate)} an hour"
        other.append(f"Schedule **{code}**, {schedule.name}, joins the book: {cash}, "
                     f"{rate_text(schedule.points_rate)} points an hour.")
    for id in sorted(set(head.bases) - set(base.bases)):
        other.append(f"Base **{head.bases[id].name}** joins the book: "
                     f"{rate_text(head.bases[id].points)} points an hour.")

    if logged:
        out += ["### Hours logged", "", *logged, ""]
    if itemized:
        out += ["### Opening balances itemized", "",
                "These document hours the table already counts. They add none.", "",
                *itemized, ""]
    if other:
        out += ["### Also", "", *(f"- {line}" for line in other), ""]
    return "\n".join(out)


# ── The command line ────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="XJ music's equity table, computed.")
    parser.add_argument("command", nargs="?", default="table", choices=("table", "check", "build"))
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="the ledger to read (default: the folder this file is in)")
    parser.add_argument("--against", type=Path,
                        help="with check: an earlier copy of the ledger, which this one must only add to")
    parser.add_argument("--report", type=Path,
                        help="with check --against: a file to append the report of what changes to")
    parser.add_argument("--actor", help="with check --against: the account proposing the change")
    parser.add_argument("--verify", action="store_true",
                        help="with build: write nothing, and fail if anything computed is out of date")
    parser.add_argument("--today", type=datetime.date.fromisoformat, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    ledger, problems = load(args.root, args.today)
    summary = ""
    if not problems and args.command == "check" and args.against:
        is_ledger = (args.against / "schedules.yaml").exists() or (args.against / "contributors").exists()
        base, base_problems = load(args.against, args.today) if is_ledger else (Ledger({}, {}, {}), Problems())
        if base_problems:
            print("The earlier copy of the ledger does not hold to today's rules, so it "
                  "cannot be compared entry by entry:", file=sys.stderr)
            for problem in base_problems:
                print(f"  {problem}", file=sys.stderr)
            return 1
        problems = history(base, ledger)
        if not problems:
            summary = report(base, ledger, args.actor)

    if problems:
        lines = [f"- {problem}" for problem in problems]
        print(f"The ledger does not hold. {len(problems)} thing(s) to put right:\n", file=sys.stderr)
        print("\n".join(lines), file=sys.stderr)
        if args.report:
            with args.report.open("a", encoding="utf-8") as out:
                out.write("## The ledger does not hold\n\n" + "\n".join(lines) + "\n")
        return 1

    table = compute(ledger)
    if args.command == "table":
        print(render_text(table), end="")
    elif args.command == "check":
        print(f"The ledger holds: {len(ledger.contributors)} contributors, {len(table.rows)} rows, "
              f"{hours_text(table.hours)} hours, {table.pool:,} points.")
        if summary:
            print("\n" + summary)
            if args.report:
                with args.report.open("a", encoding="utf-8") as out:
                    out.write(summary + "\n")
    elif args.command == "build":
        stale = build(args.root, ledger, args.verify)
        if args.verify and stale:
            print(f"Out of date: {', '.join(stale)}. Run `python3 equity.py build`.", file=sys.stderr)
            return 1
        print(f"Rewrote {', '.join(stale)}." if stale else "Everything computed is already current.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
