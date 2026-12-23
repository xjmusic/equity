# Keeping the ledger

Everything here is done the same way. You change a file under `contributors/` and open a pull request. The check runs on it and says, in numbers, what the change does to the table. The maintainer of the ledger (today [@charneykaye](https://github.com/charneykaye)) reviews it and merges it, and the table recomputes.

You can do all of it in the browser: open your file on GitHub, press the pencil, make the change, and choose *Propose changes*.

## Join the pool

Joining is an agreement with XJ Music Inc, and it comes first. The [XJ music README](https://github.com/xjmusic/xjmusic#earning-equity-in-xj-music) says how it starts: do the work in a pull request there, and get in touch.

What you settle before anything else is your **schedule**: what an hour pays you in cash and what it earns in points. The schedule book is [`schedules.yaml`](schedules.yaml), and the README sets it out as a table. Work that takes no cash earns its base in full, and on the founding schedule, A1, that is one point an hour.

Your first pull request here adds your folder, with two files in it:

```
contributors/<you>/contributor.yaml
contributors/<you>/<SCHEDULE>.yaml
```

`contributor.yaml` says who you are, the way you want the table to show you. Name the folder in lowercase letters, digits and hyphens.

```yaml
name: Ada Example
github: ada-example
```

The second file is your row of the table. It is named for your schedule and says so again inside:

```yaml
schedule: A1

entries: []
```

A row with no hours on it yet is how a schedule election is recorded. Once it is merged, the rate on it is yours: the check fails any change to a merged schedule.

## Log hours

Add an entry at the bottom of your row's file. Leave everything above it as it is.

```yaml
entries:
  - date: 2027-01-08
    hours: 6.5
    work: Rebuilt the mixer's ducking so a sidechain no longer clicks at a segment boundary.
    evidence:
      - https://github.com/xjmusic/xjmusic/pull/1234
```

| Key | What it holds |
|---|---|
| `date` | The day you did the work. For work that ran over several days, the last of them. |
| `from` | Optional: the first day, when the work ran over several. |
| `hours` | How long it took, in quarter hours: `2`, `6.5`, `0.25`. |
| `work` | What you did, in a sentence or two that somebody outside the project could follow. If the sentence has a colon in it, put the whole of it in double quotes. |
| `evidence` | Links to where the work can be seen: the pull request, the commit, the issue, the document. |

Link everything you can. The best evidence is a merged pull request in [xjmusic/xjmusic](https://github.com/xjmusic/xjmusic), and an entry per pull request reads well. Work that left no public trace (a rehearsal, a call, a day in the studio) says so in `work`.

Log hours on the row they were worked under. If you have two rows, each entry goes in the file for the schedule you were on that day.

## Fix a mistake

A merged entry is never edited and never removed. Append a correction instead: an entry marked `correction: true`, whose hours may be negative, saying what it puts right.

```yaml
  - date: 2027-01-20
    hours: -1.5
    work: "Correction: the entry of 2027-01-08 counted an hour and a half of travel."
    correction: true
```

The mistake and its correction both stay in the file, in the order they happened.

## Work under a second schedule

A new bargain is a new row. Add a second file to your folder, named for the new schedule, and log hours worked under it there. The first row stays, with every hour and every point it holds.

If the bargain you need is not in the book, the pull request that adds it to `schedules.yaml` states its base, and for a schedule with cash its market rate and discount. The check works out both rates from those and fails the file if they disagree.

## Change how the table shows you

The table shows you by the `name` in your `contributor.yaml`. Some of the contributors whose rows the ledger opened with are shown by first name and last initial. If you are one of them and want your full name on your rows, put it there yourself, in a pull request of your own:

```yaml
name: Your Full Name
github: your-account
```

You may rename your folder in the same pull request. List its old name under `formerly`, which is how the check knows the rows are the same ones:

```yaml
formerly:
  - the-folder-as-it-was
```

Be sure before you do. Once it is merged, a name is in this repository's history, and in every copy of it, for good. If you would rather your GitHub account never appeared beside your rows, ask the maintainer to log your hours for you.

## Itemize an opening balance

A row that existed before this repository starts from an opening balance: one number, carried over from the spreadsheet. Its detail is filled in under `opening.itemized`, with entries written exactly like the ones above.

```yaml
opening:
  as_of: 2026-12-23
  hours: 1200
  itemized:
    - date: 2021-03-31
      from: 2021-03-01
      hours: 42
      work: Wrote the first version of the segment scheduler, and its tests.
      evidence:
        - https://github.com/xjmusic/xjmusic/pull/1234
```

An itemized entry documents hours the table already counts. It adds none, it is dated on or before the balance's `as_of`, and a row's itemized hours can never come to more than its balance. Hours worked before the repository opened and never booked on the spreadsheet are ordinary entries, under `entries`.

## What the check fails

- A file that is not valid YAML, a key written twice, or a key the ledger doesn't know. A typo can't hide hours.
- An entry with no date, no hours or no description; a date that hasn't happened yet; hours that are not quarter hours; hours taken away by anything but a correction.
- A row on a schedule that is not in the book, or a file whose name and `schedule` disagree.
- A schedule whose rates are not the ones its base, market rate and discount give, and a base above one point an hour.
- Any change to what is already merged: an entry, an opening balance, a row, a contributor, a schedule, a base.
- An opening balance on a new row. Only the rows the ledger opened with have one.

It runs `main`'s copy of the rules against your files. A pull request that changes the rules themselves (`equity.py`, the tests, the workflows) is reviewed as that, and merges before any change that depends on it.

## Run it yourself

The calculation needs Python and one library:

```bash
pip install -r requirements.txt
```

Print the table:

```bash
python3 equity.py
```

Hold every file to the rules:

```bash
python3 equity.py check
```

Prove the rules:

```bash
python3 -m unittest discover -s tests
```

`python3 equity.py build` rewrites `equity.csv` and the tables in the README. You don't need to run it: after a merge, GitHub Actions does.
