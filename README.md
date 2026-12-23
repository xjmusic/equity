# XJ music equity

**One hour of work is one point. Ownership is your points divided by the pool.**

This repository is the XJ Music founders pool: XJ music's equity table, kept as source code. Every hour that counts toward ownership of XJ music is in a file here, on the terms it was worked under. The table below is computed from those files each time one of them changes. Nobody types a number into it, the person who merges the changes included.

## The table

<!-- BEGIN equity:pool -->
| Contributor | Schedule | Hours | Cash rate | Cash paid | Points rate | Points | Ownership |
|---|---|---:|---:|---:|---:|---:|---:|
| [Charney Kaye](contributors/charney-kaye/) | [A1](contributors/charney-kaye/A1.yaml) | 9,894 | — | — | 1.000 | 9,894 | 76.04% |
| [Jamal Whitaker](contributors/jamal-whitaker/) | [A1](contributors/jamal-whitaker/A1.yaml) | 1,885 | — | — | 1.000 | 1,885 | 14.49% |
| [Jamal Whitaker](contributors/jamal-whitaker/) | [C1](contributors/jamal-whitaker/C1.yaml) | 889 | $25 | $22,225 | 0.660 | 586 | 4.50% |
| [Jamal Whitaker](contributors/jamal-whitaker/) | [M1](contributors/jamal-whitaker/M1.yaml) | 214 | $50 | $10,700 | 0.330 | 70 | 0.54% |
| [Jamal Whitaker](contributors/jamal-whitaker/) | [I1](contributors/jamal-whitaker/I1.yaml) | 148 | — | — | 0.300 | 44 | 0.34% |
| [Mark S.](contributors/mark-s/) | [M1](contributors/mark-s/M1.yaml) | 588 | $50 | $29,400 | 0.330 | 194 | 1.49% |
| [Ian H.](contributors/ian-h/) | [M1](contributors/ian-h/M1.yaml) | 498 | $50 | $24,900 | 0.330 | 164 | 1.26% |
| [Vernon G.](contributors/vernon-g/) | [D1](contributors/vernon-g/D1.yaml) | 510 | $60 | $30,600 | 0.174 | 88 | 0.68% |
| [Dave C.](contributors/dave-c/) | [A2](contributors/dave-c/A2.yaml) | 146 | — | — | 0.600 | 87 | 0.67% |
| **Total** | | **14,772** | | **$117,825** | | **13,012** | **100%** |
<!-- END equity:pool -->

Each row is one contributor on one schedule. A contributor's name leads to their folder, and a schedule code leads to the file that holds that row's hours. The same table for machines is [`equity.csv`](equity.csv).

## The model, whole

There is one pool, and it is counted in points.

A contributor earns points for hours worked, at the rate of the **schedule** they elected when they joined. The founding schedule, A1, carries the full risk and pays no cash, and it earns one point an hour. A schedule that pays cash earns points at a lower rate, because **cash buys down points**: the more of an hour you take in dollars, the less of it you take in ownership.

Somebody who has worked under more than one bargain has one row for each. Nothing is blended and nothing is averaged.

Three lines of arithmetic produce every cell in the table:

```
points     =  hours × points rate, rounded down to a whole point
cash paid  =  hours × cash rate
ownership  =  points ÷ everyone's points
```

That is the entire model. Nobody's hour earns more than anybody else's on the same schedule, and no hour on any schedule earns more than one point. The person who started XJ music earns one point an hour, the same as every other hour on A1: no founder multiple, no preferred class, no side letter. You don't have to take that on trust, because the hours are in the files.

A row's points are figured on its total hours, so a fraction of a point is never thrown away. It waits in the hours until the row crosses the next whole point.

### Check a cell

Pick any row. Multiply its hours by its points rate and drop the fraction. Divide by the total at the foot of the Points column. You get the ownership the table shows.

To have the machine do the same thing:

```bash
pip install -r requirements.txt
```

```bash
python3 equity.py
```

[`equity.py`](equity.py) is the whole calculation and every rule, in one file written to be read.

## Cash buys down points

A schedule is two numbers, and they are the whole contract: what an hour pays in cash, and what it earns in points. Neither number is negotiated. Both follow from three things the schedule states.

- The **base** is what an hour in that kind of role earns in points with no cash at all. It is never more than one.
- The **market rate** is what an hour in that role would cost in cash alone.
- The **discount** is the share of the market rate the contributor takes in points instead of dollars.

```
cash rate    =  market rate × (1 − discount), rounded down to a dollar
points rate  =  base × discount
```

Take the Music Director role: a base of one point, a market rate of $75 an hour. On M1 the discount is 0.33, so the hour pays $50 and earns 0.33 of a point. On M2, the stretch version of the same role, the discount is 0.66: $25 and 0.66 of a point. Take no cash and the whole hour is taken in points, at the base. It is one dial, and everyone can see where everyone else set theirs.

<!-- BEGIN equity:schedules -->
| Schedule | Role | Base | Market rate | Discount | Cash rate | Points rate |
|---|---|---|---:|---:|---:|---:|
| A1 | Founder | Senior Direct Participant, 1.000 | — | — | — | 1.000 |
| A2 | Core Collaborator | Senior Hired Contributor, 0.600 | — | — | — | 0.600 |
| C1 | Comms Manager (Stretch) | Senior Direct Participant, 1.000 | $75 | 0.66 | $25 | 0.660 |
| D1 | Front-end Developer | Senior Hired Contributor, 0.600 | $85 | 0.29 | $60 | 0.174 |
| D2 | Front-end Developer (Stretch) | Senior Hired Contributor, 0.600 | $85 | 0.52 | $40 | 0.312 |
| I1 | Intern (Unpaid) | Junior Direct Participant, 0.300 | — | — | — | 0.300 |
| I2 | Intern (Paid/Stretch) | Junior Direct Participant, 0.300 | $15 | 0.66 | $5 | 0.198 |
| I3 | Software Development Intern | Senior Direct Participant, 1.000 | $45 | 0.6 | $18 | 0.600 |
| L1 | Trademark & Copyright Attorney | Senior Hired Contributor, 0.600 | $350 | 0.285 | $250 | 0.171 |
| L2 | Patent Attorney | Senior Hired Contributor, 0.600 | $450 | 0.221 | $350 | 0.1326 |
| M1 | Music Director | Senior Direct Participant, 1.000 | $75 | 0.33 | $50 | 0.330 |
| M2 | Music Director (Stretch) | Senior Direct Participant, 1.000 | $75 | 0.66 | $25 | 0.660 |
| V1 | Advisor | Senior Advisor, 0.400 | — | — | — | 0.400 |
<!-- END equity:schedules -->

The book is [`schedules.yaml`](schedules.yaml). A schedule in it never changes, because people work under it. A different bargain is a new schedule with a new code, which is why the book holds a D1 and a D2.

## What this repository guarantees

A promise that your work is being tracked is worth what you can check. Here is what you can check.

- **Your hours are written where everyone can read them.** Each row of the table is a file under [`contributors/`](contributors/). Each entry in it says when the work was done, how long it took, what it was, and where to see it: the pull request, the commit, the issue.
- **The table is computed, never typed.** After every merge, GitHub Actions runs `equity.py`, rewrites the table above and `equity.csv`, and commits the result. Each of those commits is a dated snapshot of the whole pool, so the table's own history is in the log.
- **What is merged stays merged.** The check fails any change that edits or removes an entry, a row, a contributor or an opening balance that is already on `main`. The ledger only grows. A mistake is put right by appending a correction, and the mistake stays visible beside it.
- **Your rate can't be changed under you.** The check fails a change to any schedule or base that is already merged.
- **No hours arrive without a date.** The rows this ledger opened with each carry an opening balance, explained below. The check fails an opening balance on any row added since, so every hour from here on has its day and its work beside it.
- **No hour earns a multiple.** The check fails a base above one point an hour, and it recomputes every schedule's two rates from its base, market rate and discount.
- **A pull request is judged by the rules already merged.** The check runs `main`'s copy of `equity.py` against the proposed files, so a change can't bring its own kinder rules along with it.
- **The history belongs to everyone who has a copy.** Git chains each commit to the one before it. Anyone who has cloned or forked this repository holds the whole ledger, and nobody can rewrite it without every one of those copies disagreeing. That includes whoever holds the keys here: a check that was overruled would be in the log, and in every copy.

What this repository is not: a contract, or a share certificate. It is the record of who worked, for how long and on what terms. What your points entitle you to is in your agreement with XJ Music Inc.

## How it is kept

```
schedules.yaml               the schedule book: every bargain on offer, and its arithmetic
contributors/
  <contributor>/
    contributor.yaml         who this is, as the table shows them
    <SCHEDULE>.yaml          one row of the table: the hours worked on that schedule
equity.py                    the calculation and the rules, in one file
equity.csv                   the table for machines: computed, never typed
tests/                       the rules, proved, and the opening balances held to what was booked
.github/workflows/           the check on every pull request, the recompute after every merge
```

## Log your hours

You add an entry to the bottom of your own file and open a pull request. It can all be done in the browser.

```yaml
entries:
  - date: 2027-01-08
    hours: 6.5
    work: Rebuilt the mixer's ducking so a sidechain no longer clicks at a segment boundary.
    evidence:
      - https://github.com/xjmusic/xjmusic/pull/1234
```

The check runs on your pull request, and its summary says what your entry does to the table: your row, the pool, and everyone's ownership before and after. The maintainer reviews it and merges it, and the table recomputes. Every contributor's hours arrive this way, the maintainer's own included.

[CONTRIBUTING.md](CONTRIBUTING.md) has the rest: joining the pool, fixing a mistake, working under a second schedule, and changing how the table shows you.

## Who is named

Charney Kaye and Jamal Whitaker are on the ledger by their full names. Everyone else whose rows the ledger opened with is shown by first name and last initial, and can put their full name on their rows with a pull request of their own. Everything else in every row is exactly as it was booked: the hours, the schedule, the cash, the points.

Anyone who joins from here on is shown by the name they put in their own file.

## Where the opening numbers came from

XJ music has counted ownership this way since its first eight hours of work, when the whole project was eight points. Until now the count was kept in a spreadsheet. The road here was long and winding, and nobody was committing each change to a repository along the way.

So every row that existed when this repository opened starts from an **opening balance**: the hours the spreadsheet carried for it on 2026-12-23, entered as one number. They are the figures XJ music first published in July 2026, and [`tests/`](tests/test_equity.py) holds them to that record for good.

From here on, every hour arrives as a dated entry that says what the work was and links to it. The plan is to itemize the opening balances the same way, working backward, beginning with Charney Kaye's row. An itemized entry documents hours the table already counts and adds none, and a row's itemized hours can never come to more than the balance they explain. This is how far that has got:

<!-- BEGIN equity:opening -->
| Row | Opening balance, hours | Itemized so far, hours |
|---|---:|---:|
| [Charney Kaye, A1](contributors/charney-kaye/A1.yaml) | 9,894 | 0 |
| [Jamal Whitaker, A1](contributors/jamal-whitaker/A1.yaml) | 1,885 | 0 |
| [Jamal Whitaker, C1](contributors/jamal-whitaker/C1.yaml) | 889 | 0 |
| [Jamal Whitaker, M1](contributors/jamal-whitaker/M1.yaml) | 214 | 0 |
| [Jamal Whitaker, I1](contributors/jamal-whitaker/I1.yaml) | 148 | 0 |
| [Mark S., M1](contributors/mark-s/M1.yaml) | 588 | 0 |
| [Ian H., M1](contributors/ian-h/M1.yaml) | 498 | 0 |
| [Vernon G., D1](contributors/vernon-g/D1.yaml) | 510 | 0 |
| [Dave C., A2](contributors/dave-c/A2.yaml) | 146 | 0 |
| **Total** | **14,772** | **0** |
<!-- END equity:opening -->

## The argument

This model was not taken from a book. It was worked out at the start of XJ music, from first principles, and it turned out to have a lineage centuries long. Outright Mental, the studio behind XJ music, makes the full case:

- [Ownership can be arithmetic](https://outrightmental.com/co-op/): the model, with a calculator to try it on.
- [Cash buys down points](https://outrightmental.com/co-op/cash-buys-down-points/): how a schedule works, shown on one contributor's four rows.
- [The tradition we turned out to be part of](https://outrightmental.com/co-op/the-tradition/): patronage, time banking, and the worker cooperatives making games right now.
- [The XJ Music founders pool](https://outrightmental.com/cosign/xj-pool/): where this table was first published.
- [XJ music](https://github.com/xjmusic/xjmusic): the work itself.

*This repository describes how XJ music shares ownership and records who has earned what. It is not legal, tax, securities, or investment advice, and nothing here is an offer or solicitation to buy or sell a security or to invest money.*
