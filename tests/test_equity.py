"""The rules of the ledger, proved.

    python3 -m unittest discover -s tests

Two kinds of test live here. The first kind reads the real ledger in this
repository and holds its opening balances, and its schedule book, to the figures
that were booked before the repository existed. Those never stop being true. The
second kind builds small ledgers of its own and proves each rule on them: the
arithmetic, what a file may say, and that nothing merged may change.
"""

import contextlib
import copy
import datetime
import io
import shutil
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import equity  # noqa: E402

TODAY = datetime.date(2027, 6, 1)
DAY = datetime.date(2027, 1, 8)

# The XJ Music founders pool as it was booked on the spreadsheet that kept it,
# and as it was first published in July 2026:
# folder, schedule, hours, cash paid, points, ownership.
BOOKED = [
    ("charney-kaye", "A1", 9894, None, 9894, "76.04"),
    ("jamal-whitaker", "A1", 1885, None, 1885, "14.49"),
    ("jamal-whitaker", "C1", 889, 22225, 586, "4.50"),
    ("jamal-whitaker", "M1", 214, 10700, 70, "0.54"),
    ("jamal-whitaker", "I1", 148, None, 44, "0.34"),
    ("mark-s", "M1", 588, 29400, 194, "1.49"),
    ("ian-h", "M1", 498, 24900, 164, "1.26"),
    ("vernon-g", "D1", 510, 30600, 88, "0.68"),
    ("dave-c", "A2", 146, None, 87, "0.67"),
]

# The schedule book as booked: code, cash rate, points rate.
BOOK = [
    ("A1", None, "1"), ("A2", None, "0.6"), ("C1", 25, "0.66"), ("D1", 60, "0.174"),
    ("D2", 40, "0.312"), ("I1", None, "0.3"), ("I2", 5, "0.198"), ("I3", 18, "0.6"),
    ("L1", 250, "0.171"), ("L2", 350, "0.1326"), ("M1", 50, "0.33"), ("M2", 25, "0.66"),
    ("V1", None, "0.4"),
]


def entry(hours, date=DAY, work="Did the work.", **more):
    return {"date": date, "hours": hours, "work": work, **more}


def people():
    """A small ledger: one contributor on two schedules, another on one."""
    return {
        "ada": ({"name": "Ada Example", "github": "ada"}, {
            "A1": {"opening": {"as_of": datetime.date(2026, 12, 23), "hours": 100},
                   "entries": [entry(6.5), entry(2)]},
            "M1": {"entries": [entry(10)]},
        }),
        "zadie-e": ({"name": "Zadie E."}, {
            "C1": {"entries": [entry(889)]},
        }),
    }


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def write(self, name, who, book=None):
        root = self.tmp / name
        root.mkdir()
        (root / "schedules.yaml").write_text(book or (ROOT / "schedules.yaml").read_text())
        for id, (person, lines) in who.items():
            folder = root / "contributors" / id
            folder.mkdir(parents=True)
            (folder / "contributor.yaml").write_text(yaml.safe_dump(person))
            for code, line in lines.items():
                (folder / f"{code}.yaml").write_text(
                    yaml.safe_dump({"schedule": code, **line}, sort_keys=False))
        return root

    def load(self, who, book=None, name="ledger"):
        return equity.load(self.write(name, who, book), TODAY)

    def refused(self, who, phrase, book=None):
        _, problems = self.load(who, book)
        self.assertTrue(any(phrase in problem for problem in problems),
                        f"expected a problem saying {phrase!r}, got {list(problems)}")

    def compared(self, base, head, head_book=None):
        was, was_problems = self.load(base, name="base")
        now, now_problems = self.load(head, head_book, name="head")
        self.assertEqual([], list(was_problems))
        self.assertEqual([], list(now_problems))
        return list(equity.history(was, now))


class TheLedgerAsBooked(unittest.TestCase):
    """The real files in this repository, held to the record."""

    @classmethod
    def setUpClass(cls):
        cls.ledger, cls.problems = equity.load(ROOT)

    def test_the_ledger_holds(self):
        self.assertEqual([], list(self.problems))

    def test_the_opening_balances_are_the_table_as_booked(self):
        table = equity.compute(self.ledger, opening_only=True)
        computed = {}
        for row in table.rows:
            if row.contributor.lines[row.schedule.code].opening is None:
                continue
            names = {row.contributor.id, *row.contributor.formerly}
            folder = next(id for id, *_ in BOOKED if id in names)
            computed[(folder, row.schedule.code)] = (
                row.hours, row.cash_paid, row.points, table.ownership(row))
        booked = {(id, code): (hours, cash, points, share)
                  for id, code, hours, cash, points, share in BOOKED}
        self.assertEqual(booked, computed)
        self.assertEqual(14772, table.hours)
        self.assertEqual(117825, table.cash_paid)
        self.assertEqual(13012, table.pool)

    def test_the_schedule_book_holds_every_schedule_as_booked(self):
        for code, cash, points in BOOK:
            schedule = self.ledger.schedules[code]
            self.assertEqual(cash, schedule.cash_rate, code)
            self.assertEqual(Fraction(points), schedule.points_rate, code)

    def test_no_schedule_earns_more_than_a_point_an_hour(self):
        for schedule in self.ledger.schedules.values():
            self.assertLessEqual(schedule.points_rate, 1, schedule.code)


class TheArithmetic(Case):
    def row(self, table, id, code):
        return next(row for row in table.rows
                    if row.contributor.id == id and row.schedule.code == code)

    def test_points_are_hours_times_the_rate_rounded_down(self):
        ledger, problems = self.load(people())
        self.assertEqual([], list(problems))
        table = equity.compute(ledger)
        self.assertEqual(586, self.row(table, "zadie-e", "C1").points)  # 586.74
        self.assertEqual(108, self.row(table, "ada", "A1").points)  # 108.5 hours
        self.assertEqual(3, self.row(table, "ada", "M1").points)  # 3.3

    def test_a_fraction_of_a_point_waits_in_the_hours(self):
        who = people()
        who["ada"][1]["A1"]["entries"].append(entry(0.5))
        ledger, _ = self.load(who)
        self.assertEqual(109, self.row(equity.compute(ledger), "ada", "A1").points)

    def test_cash_is_hours_times_the_cash_rate_to_the_cent(self):
        who = people()
        who["zadie-e"][1]["C1"]["entries"] = [entry(0.25)]
        ledger, _ = self.load(who)
        table = equity.compute(ledger)
        self.assertEqual(Fraction("6.25"), self.row(table, "zadie-e", "C1").cash_paid)
        self.assertIsNone(self.row(table, "ada", "A1").cash_paid)
        self.assertEqual("$6.25", equity.money(Fraction("6.25")))

    def test_ownership_is_points_over_the_pool(self):
        ledger, _ = self.load(people())
        table = equity.compute(ledger)
        self.assertEqual(108 + 3 + 586, table.pool)
        self.assertEqual("84.07", table.ownership(self.row(table, "zadie-e", "C1")))
        self.assertEqual("15.49", table.ownership(self.row(table, "ada", "A1")))  # 15.4949

    def test_rounding_to_two_places_is_half_up(self):
        self.assertEqual("0.13", equity.fixed(Fraction(1, 8), 2))
        self.assertEqual("76.04", equity.fixed(Fraction(9894 * 100, 13012), 2))

    def test_the_most_points_come_first(self):
        ledger, _ = self.load(people())
        order = [(row.contributor.id, row.schedule.code) for row in equity.compute(ledger).rows]
        self.assertEqual([("zadie-e", "C1"), ("ada", "A1"), ("ada", "M1")], order)


class WhatAFileMaySay(Case):
    def change(self, edit):
        who = people()
        edit(who)
        return who

    def test_the_example_holds(self):
        _, problems = self.load(people())
        self.assertEqual([], list(problems))

    def test_hours_are_quarter_hours(self):
        self.refused(self.change(lambda w: w["ada"][1]["A1"]["entries"].append(entry(1.1))),
                     "quarter hours")

    def test_hours_are_a_number(self):
        self.refused(self.change(lambda w: w["ada"][1]["A1"]["entries"].append(entry("6.5"))),
                     "must be a number")

    def test_only_a_correction_takes_hours_away(self):
        self.refused(self.change(lambda w: w["ada"][1]["A1"]["entries"].append(entry(-2))),
                     "correction: true")
        _, problems = self.load(self.change(
            lambda w: w["ada"][1]["A1"]["entries"].append(entry(-2, correction=True))), name="ok")
        self.assertEqual([], list(problems))

    def test_a_row_never_holds_less_than_no_hours(self):
        self.refused(self.change(lambda w: w["ada"][1]["M1"]["entries"].append(
            entry(-11, correction=True))), "more hours than the row holds")

    def test_the_work_has_not_happened_yet(self):
        self.refused(self.change(lambda w: w["ada"][1]["A1"]["entries"].append(
            entry(1, date=datetime.date(2027, 6, 3)))), "has not happened yet")

    def test_an_entry_says_what_the_work_was(self):
        who = self.change(lambda w: w["ada"][1]["A1"]["entries"].append({"date": DAY, "hours": 1}))
        self.refused(who, "is missing 'work'")
        _, problems = self.load(who, name="once")
        self.assertEqual(1, len(problems), list(problems))

    def test_evidence_is_links(self):
        self.refused(self.change(lambda w: w["ada"][1]["A1"]["entries"].append(
            entry(1, evidence=["the big pull request"]))), "list of links")

    def test_a_span_runs_forward(self):
        self.refused(self.change(lambda w: w["ada"][1]["A1"]["entries"].append(
            {**entry(1), "from": datetime.date(2027, 2, 1)})), "first day")

    def test_a_typo_cannot_hide_hours(self):
        self.refused(self.change(lambda w: w["ada"][1]["A1"]["entries"].append(
            {**entry(1), "hour": 40})), "doesn't know: 'hour'")

    def test_a_key_is_written_once(self):
        root = self.write("twice", people())
        (root / "contributors/ada/M1.yaml").write_text(
            "schedule: M1\nentries:\n  - date: 2027-01-08\n    hours: 1\n    hours: 100\n"
            "    work: Did the work.\n")
        _, problems = equity.load(root, TODAY)
        self.assertTrue(any("written twice" in problem for problem in problems), list(problems))

    def test_the_same_hours_are_never_counted_twice_through_a_link(self):
        root = self.write("linked", people())
        (root / "contributors/ghost").mkdir()
        (root / "contributors/ghost/contributor.yaml").write_text("name: Ghost\n")
        (root / "contributors/ghost/C1.yaml").symlink_to(root / "contributors/zadie-e/C1.yaml")
        (root / "contributors/twin").symlink_to(root / "contributors/ada")
        _, problems = equity.load(root, TODAY)
        self.assertTrue(any("ghost/C1.yaml" in problem for problem in problems), list(problems))
        self.assertTrue(any("contributors/twin" in problem for problem in problems), list(problems))

    def test_a_row_is_on_a_schedule_in_the_book(self):
        self.refused(self.change(lambda w: w["ada"][1].update({"Z9": {"entries": []}})),
                     "not in schedules.yaml")

    def test_a_file_is_named_for_its_schedule(self):
        root = self.write("named", people())
        (root / "contributors/ada/M1.yaml").write_text("schedule: A1\nentries: []\n")
        _, problems = equity.load(root, TODAY)
        self.assertTrue(any("named for its schedule" in problem for problem in problems))

    def test_a_contributor_has_a_name(self):
        self.refused(self.change(lambda w: w.update({"nobody": ({"github": "nobody"}, {})})),
                     "is missing 'name'")

    def test_two_contributors_are_not_shown_alike(self):
        self.refused(self.change(lambda w: w.update(
            {"ada-two": ({"name": "Ada Example"}, {})})), "and so is")

    def test_itemized_hours_never_exceed_the_balance(self):
        day = datetime.date(2026, 1, 1)
        self.refused(self.change(lambda w: w["ada"][1]["A1"]["opening"].update(
            {"itemized": [entry(60, date=day), entry(41, date=day)]})), "itemizes 101 hours")

    def test_itemized_hours_were_worked_before_the_balance(self):
        self.refused(self.change(lambda w: w["ada"][1]["A1"]["opening"].update(
            {"itemized": [entry(5)]})), "after the balance it explains")

    def test_itemizing_adds_no_hours(self):
        who = self.change(lambda w: w["ada"][1]["A1"]["opening"].update(
            {"itemized": [entry(60, date=datetime.date(2026, 1, 1))]}))
        plain, _ = self.load(people(), name="plain")
        detailed, problems = self.load(who, name="detailed")
        self.assertEqual([], list(problems))
        self.assertEqual(equity.compute(plain).pool, equity.compute(detailed).pool)
        self.assertEqual(equity.compute(plain).hours, equity.compute(detailed).hours)


class WhatAScheduleMaySay(Case):
    def book(self, edit):
        book = yaml.safe_load((ROOT / "schedules.yaml").read_text())
        edit(book)
        return yaml.safe_dump(book, sort_keys=False)

    def test_no_base_is_a_multiple(self):
        self.refused(people(), "never more than one", self.book(
            lambda b: b["bases"].update({"double": {"name": "Double", "points": 2}})))

    def test_the_points_rate_is_the_base_times_the_discount(self):
        self.refused(people(), "points_rate is 0.9", self.book(
            lambda b: b["schedules"]["C1"].update({"points_rate": 0.9})))

    def test_the_cash_rate_is_what_the_discount_leaves(self):
        self.refused(people(), "cash_rate is 40", self.book(
            lambda b: b["schedules"]["C1"].update({"cash_rate": 40})))

    def test_a_schedule_without_cash_earns_its_base(self):
        self.refused(people(), "points_rate is 0.5", self.book(
            lambda b: b["schedules"]["A1"].update({"points_rate": 0.5})))

    def test_cash_is_stated_whole(self):
        self.refused(people(), "together", self.book(
            lambda b: b["schedules"]["A1"].update({"cash_rate": 10})))


class NothingMergedMayChange(Case):
    def head(self, edit):
        who = copy.deepcopy(people())
        edit(who)
        return who

    def refused(self, head, phrase, head_book=None):
        problems = self.compared(people(), head, head_book)
        self.assertTrue(any(phrase in problem for problem in problems),
                        f"expected a problem saying {phrase!r}, got {problems}")

    def test_an_entry_may_be_appended(self):
        self.assertEqual([], self.compared(people(), self.head(
            lambda w: w["ada"][1]["A1"]["entries"].append(entry(3)))))

    def test_a_merged_entry_may_not_be_edited(self):
        self.refused(self.head(lambda w: w["ada"][1]["A1"]["entries"][0].update({"hours": 8})),
                     "entry 1 was merged and has changed")

    def test_a_merged_entry_may_not_be_reworded(self):
        self.refused(self.head(lambda w: w["ada"][1]["A1"]["entries"][1].update(
            {"work": "Did rather more."})), "entry 2 was merged and has changed")

    def test_a_merged_entry_may_not_be_removed(self):
        self.refused(self.head(lambda w: w["ada"][1]["A1"]["entries"].pop()),
                     "entry 2 was merged and is gone")

    def test_a_new_entry_goes_after_the_merged_ones(self):
        self.refused(self.head(lambda w: w["ada"][1]["A1"]["entries"].insert(0, entry(3))),
                     "entry 1 was merged and has changed")

    def test_an_opening_balance_stays_as_booked(self):
        self.refused(self.head(lambda w: w["ada"][1]["A1"]["opening"].update({"hours": 500})),
                     "stays as booked")

    def test_an_opening_balance_is_not_added_later(self):
        self.refused(self.head(lambda w: w["ada"][1]["M1"].update(
            {"opening": {"as_of": datetime.date(2026, 12, 23), "hours": 500}})),
            "Hours arrive as entries")

    def test_an_opening_balance_may_be_itemized(self):
        self.assertEqual([], self.compared(people(), self.head(
            lambda w: w["ada"][1]["A1"]["opening"].update(
                {"itemized": [entry(60, date=datetime.date(2026, 1, 1))]}))))

    def test_a_row_may_not_be_removed(self):
        self.refused(self.head(lambda w: w["ada"][1].pop("M1")), "A row is never removed")

    def test_a_row_may_be_added(self):
        self.assertEqual([], self.compared(people(), self.head(
            lambda w: w["ada"][1].update({"C1": {"entries": []}}))))

    def test_a_contributor_may_not_be_removed(self):
        self.refused(self.head(lambda w: w.pop("zadie-e")),
                     "A contributor is never removed")

    def test_a_new_row_never_starts_from_a_lump_of_hours(self):
        self.refused(self.head(lambda w: w.update({"grace": ({"name": "Grace Example"}, {
            "A1": {"opening": {"as_of": datetime.date(2027, 1, 1), "hours": 5000},
                   "entries": []}})})), "opening balance on a new row")

    def test_the_ledger_opens_with_its_opening_balances(self):
        opened, problems = self.load(people(), name="opened")
        self.assertEqual([], list(problems))
        self.assertEqual([], list(equity.history(equity.Ledger({}, {}, {}), opened)))

    def test_a_contributor_may_join(self):
        self.assertEqual([], self.compared(people(), self.head(
            lambda w: w.update({"grace": ({"name": "Grace Example"}, {"A1": {"entries": []}})}))))

    def test_a_contributor_may_change_their_name_and_rename_their_folder(self):
        def named(who):
            person, lines = who.pop("zadie-e")
            who["zadie-example"] = ({"name": "Zadie Example", "formerly": ["zadie-e"]}, lines)
        self.assertEqual([], self.compared(people(), self.head(named)))

    def test_a_renamed_folder_says_what_it_was(self):
        def moved(who):
            who["zadie-example"] = who.pop("zadie-e")
        self.refused(self.head(moved), "A contributor is never removed")

    def test_a_schedule_never_changes(self):
        book = yaml.safe_load((ROOT / "schedules.yaml").read_text())
        book["schedules"]["M1"].update({"discount": 0.2, "cash_rate": 60, "points_rate": 0.2})
        self.refused(people(), "A schedule never changes", yaml.safe_dump(book, sort_keys=False))

    def test_a_schedule_may_join_the_book(self):
        book = yaml.safe_load((ROOT / "schedules.yaml").read_text())
        book["schedules"]["M3"] = {"name": "Music Director (Deep Stretch)",
                                   "base": "senior-direct-participant", "market_rate": 75,
                                   "discount": 0.8, "cash_rate": 15, "points_rate": 0.8}
        self.assertEqual([], self.compared(people(), people(), yaml.safe_dump(book, sort_keys=False)))


class WhatGetsWritten(Case):
    def test_the_csv_is_the_table_for_machines(self):
        ledger, _ = self.load(people())
        lines = equity.render_csv(equity.compute(ledger)).splitlines()
        self.assertEqual("id,contributor,schedule,hours,cash_rate,cash_paid,points_rate,"
                         "points,ownership_pct,status", lines[0])
        self.assertEqual("zadie-e,Zadie E.,C1,889,25.00,22225.00,0.660,586,84.07,active", lines[1])
        self.assertEqual("ada,Ada Example,A1,108.5,,,1.000,108,15.49,active", lines[2])

    def test_a_contributor_is_shown_as_their_own_file_names_them(self):
        ledger, _ = self.load(people())
        self.assertEqual("Zadie E.", ledger.contributors["zadie-e"].shown)
        pool = equity.render_pool(equity.compute(ledger))
        self.assertIn("| [Zadie E.](contributors/zadie-e/) | [C1](contributors/zadie-e/C1.yaml) |", pool)

    def test_a_row_with_no_hours_is_named_under_the_table(self):
        who = people()
        who["grace"] = ({"name": "Grace Example"}, {"A1": {"entries": []}})
        ledger, _ = self.load(who)
        pool = equity.render_pool(equity.compute(ledger))
        self.assertIn("no hours logged yet: [Grace Example]", pool)
        self.assertNotIn("| [Grace Example]", pool)

    def test_build_writes_what_is_computed_and_verify_notices_when_it_is_stale(self):
        root = self.write("built", people())
        (root / "README.md").write_text("".join(
            f"<!-- BEGIN equity:{name} -->\nstale\n<!-- END equity:{name} -->\n"
            for name in ("pool", "schedules", "opening")))
        ledger, _ = equity.load(root, TODAY)
        self.assertEqual(["equity.csv", "README.md"], equity.build(root, ledger, verify=True))
        self.assertEqual(["equity.csv", "README.md"], equity.build(root, ledger))
        self.assertEqual([], equity.build(root, ledger, verify=True))
        readme = (root / "README.md").read_text()
        self.assertNotIn("stale", readme)
        self.assertIn("| **Total** | | **1,007.5** | | **$22,725** | | **697** | **100%** |", readme)

    def test_the_report_says_what_a_change_does_to_everyone(self):
        was, _ = self.load(people(), name="was")
        who = people()
        who["ada"][1]["A1"]["entries"].append(
            entry(40, evidence=["https://github.com/xjmusic/xjmusic/pull/1234"]))
        now, _ = self.load(who, name="now")
        said = equity.report(was, now, actor="someone-else")
        self.assertIn("**697 → 737 points**", said)
        self.assertIn("| Ada Example, A1 | 108.5 → 148.5 | 108 → 148 | 15.49% → 20.08% |", said)
        self.assertIn("| Zadie E., C1 | 889 | 586 | 84.07% → 79.51% |", said)
        self.assertIn("<https://github.com/xjmusic/xjmusic/pull/1234>", said)
        self.assertIn("Logged by @someone-else.", said)

    def test_the_command_fails_a_change_to_what_is_merged(self):
        base = self.write("base", people())
        who = people()
        who["ada"][1]["A1"]["entries"][0]["hours"] = 60
        head = self.write("head", who)
        today = ["--today", TODAY.isoformat()]
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            self.assertEqual(0, equity.main(["check", "--root", str(base), *today]))
            self.assertEqual(1, equity.main(
                ["check", "--root", str(head), "--against", str(base), *today]))
            self.assertEqual(0, equity.main(
                ["check", "--root", str(base), "--against", str(self.tmp / "nothing-yet"), *today]))
        self.assertIn("The ledger holds", said.getvalue())
        self.assertIn("entry 1 was merged and has changed", said.getvalue())


if __name__ == "__main__":
    unittest.main()
