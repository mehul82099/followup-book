# followup-book

A follow-up record for a business too small for a CRM: who you contacted, what came of it, what is due next, and which lead source actually answers.

One JSON file, one Python file, no dependencies, no network, and no clock reads.

## The problem

Razorpay's Fix My Itch list carries this one in **SaaS**: "Why are CRM systems too complex for 3-person businesses?", itch score 74. Checked on the live list on **2026-12-20** (`razorpay.com/m/fix-my-itch`, ALL PROBLEMS, SaaS filter).

The list is curated by Razorpay from what people submitted. The score is theirs, not a demand survey, and this repo does not claim the problem is big or that anyone asked for this tool.

What a three-person business usually needs is not a pipeline. It is: who is waiting on me today, how long has this lead been sitting, and is the source I pay attention to actually replying. That is all this tool records.

## What it does

| Command | What it records |
| --- | --- |
| `add NAME --source S --on DATE [--value R] [--phone P]` | a lead and where it came from |
| `touch LEAD --kind call\|message\|visit\|email --outcome no-reply\|replied\|quoted\|won\|lost --on DATE [--note TEXT]` | one attempt and what came of it |
| `next LEAD --due DATE --what TEXT` | the next step and the day it is due |
| `done ACTION --on DATE` | that step is finished |
| `chase --as-of DATE` | every open step, oldest due first, with days overdue and the lead's value |
| `leads --as-of DATE` | every lead, its last touch, and flags for stale and never touched |
| `report --as-of DATE` | reply rate and median days to first reply per source, plus open and won value |

Nothing else: no pipeline stages, no forecasting, no email or WhatsApp reading, no sending, no sync.

## Quick start

Run in a folder of its own; the book is `followup-book.json` there.

```
$ python3 followup_book.py add "Sharma Interiors" --source referral --on 2026-11-10 --value 45000
added l1 Sharma Interiors (source: referral, value: Rs 45000.00)
$ python3 followup_book.py add "Gupta Cafe" --source instagram --on 2026-12-03 --value 18000
added l2 Gupta Cafe (source: instagram, value: Rs 18000.00)
$ python3 followup_book.py add "Rao Clinic" --source referral --on 2026-11-05 --value 60000
added l3 Rao Clinic (source: referral, value: Rs 60000.00)
$ python3 followup_book.py add "Mehta Textiles" --source referral --on 2026-12-10 --value 30000
added l4 Mehta Textiles (source: referral, value: Rs 30000.00)
$ python3 followup_book.py add "Kapoor Bakery" --source instagram --on 2026-12-12 --value 12000
added l5 Kapoor Bakery (source: instagram, value: Rs 12000.00)
$ python3 followup_book.py touch l1 --kind call --outcome no-reply --on 2026-11-11
t1 call to l1 on 2026-11-11: no-reply
$ python3 followup_book.py touch l1 --kind message --outcome replied --on 2026-11-13
t2 message to l1 on 2026-11-13: replied
$ python3 followup_book.py touch l3 --kind visit --outcome no-reply --on 2026-11-06
t3 visit to l3 on 2026-11-06: no-reply
$ python3 followup_book.py touch l3 --kind message --outcome replied --on 2026-11-09
t4 message to l3 on 2026-11-09: replied
$ python3 followup_book.py touch l2 --kind message --outcome no-reply --on 2026-12-04
t5 message to l2 on 2026-12-04: no-reply
$ python3 followup_book.py touch l2 --kind call --outcome no-reply --on 2026-12-09
t6 call to l2 on 2026-12-09: no-reply
$ python3 followup_book.py touch l5 --kind call --outcome lost --on 2026-12-16
t7 call to l5 on 2026-12-16: lost
lead l5 marked lost
$ python3 followup_book.py next l1 --due 2026-11-20 --what "send the revised quote"
a1 next action for l1 due 2026-11-20: send the revised quote
$ python3 followup_book.py next l2 --due 2026-12-22 --what "ask for the menu photos"
a2 next action for l2 due 2026-12-22: ask for the menu photos
$ python3 followup_book.py next l3 --due 2026-11-20 --what "send the tile samples"
a3 next action for l3 due 2026-11-20: send the tile samples
$ python3 followup_book.py next l3 --due 2026-12-18 --what "confirm the tile sample"
a4 next action for l3 due 2026-12-18: confirm the tile sample
$ python3 followup_book.py done a1 --on 2026-11-20
a1 closed on 2026-11-20
$ python3 followup_book.py done a3 --on 2026-11-19
a3 closed on 2026-11-19
$ python3 followup_book.py touch l1 --kind visit --outcome won --on 2026-12-06
t8 visit to l1 on 2026-12-06: won
lead l1 marked won
$ python3 followup_book.py chase --as-of 2026-12-20
chase list as of 2026-12-20
  a4 2026-12-18 OVERDUE 2 days [Rs 60000.00] Rao Clinic: confirm the tile sample
  a2 2026-12-22 in 2 days [Rs 18000.00] Gupta Cafe: ask for the menu photos
2 open actions, 1 overdue, value at risk Rs 60000.00 across 1 lead
$ python3 followup_book.py leads --as-of 2026-12-20
leads as of 2026-12-20
  l3 Rao Clinic (referral, open) [Rs 60000.00] last touch 2026-11-09 (41 days ago)  STALE
  l1 Sharma Interiors (referral, won) [Rs 45000.00] last touch 2026-12-06 (14 days ago)
  l2 Gupta Cafe (instagram, open) [Rs 18000.00] last touch 2026-12-09 (11 days ago)
  l4 Mehta Textiles (referral, open) [Rs 30000.00] no touch yet  NEVER TOUCHED
  l5 Kapoor Bakery (instagram, lost) [Rs 12000.00] last touch 2026-12-16 (4 days ago)
5 leads, 3 open, 1 stale, 1 never touched
$ python3 followup_book.py report --as-of 2026-12-20
report as of 2026-12-20
by source
  instagram: 2 leads, 0 of 2 touched leads replied (0%), median first reply no reply yet, won Rs 0.00
  referral: 3 leads, 2 of 2 touched leads replied (100%), median first reply 2.5 days, won Rs 45000.00
leads: 5 leads (3 open, 1 won, 1 lost)
open value: Rs 108000.00
won value: Rs 45000.00
follow-ups: 2 open actions, 1 overdue, 1 stale lead (no touch in 21 days)
```

## What the report means

- **Reply rate** per source: leads with at least one reply (`replied`, `quoted`, `won`) divided by leads with at least one touch. A lead you never touched is not counted as ignored.
- **Median first reply**: for each lead that replied, the days between its first touch and its first reply. With an even number of leads the two middle values are averaged, which is why `2.5 days` appears above.
- **Value at risk**: the sum of estimated values of open leads that have at least one overdue next step. Leads with no `--value` contribute nothing.
- **Stale**: an open lead with no touch for 21 days or more. **Never touched**: an open lead created 7 or more days ago with no touch at all.
- **Open value / won value**: sums of `--value` on open and won leads. A lead is `won` or `lost` only when a touch says so.

Every report takes `--as-of`, so the same book gives the same numbers later. The tool never reads the clock; a missing date is an error, not today.

## Limits

- It records what you type. Nothing is read from your phone, inbox or WhatsApp, and nothing is sent for you.
- `replied`, `quoted`, `won` and `lost` are your judgement on the day. The tool does not check them.
- Reply rate is per lead, not per attempt: three unanswered calls and one answered are one lead, replied.
- The median ignores leads that never replied; it is not "days to reply including the ones that never did".
- One JSON file, one person at a time. No locking, no encryption, no history, no undo beyond your own copy.
- Durability is limited to what is tested here: a write goes to a temporary file in the same folder and is then swapped in, so a failed write leaves the old book intact. There is no backup.
- Dates are `YYYY-MM-DD` only, with no timezone handling. Money is rupees, stored as paise.
- Python 3.9 or newer. No third-party packages.

## Landscape, checked 2026-12-20

None of these were installed, tested or compared in detail; they are what a search for this problem turns up, so that nobody mistakes this repo for the only option.

- **Field-service suites with quote follow-up**: Jobber, Housecall Pro, ServiceM8, QuoteIQ, BookingKoala. Subscription products with reminders and automations, aimed at crews that run their whole business in them.
- **FollowUpDesk** publishes a guide arguing that "simple CRM" is the wrong category for a small service business and that follow-up lists are what get used.
- **bbelderbos/simple_crm** on GitHub: a tiny CLI CRM over Markdown files, built on Typer and Rich.

This repo is smaller than all of them on purpose: one file, no dependencies, no account, and the numbers it adds are the follow-up statistics above.

## Tests

```
python -m unittest -v
```

38 tests, standard library only. They cover lead, touch and action rules, the chase ordering and totals, the stale and never-touched flags, reply rate and median arithmetic, money parsing and formatting, corrupt and wrong-version files, and a failed atomic replace leaving the old book intact with no temporary file behind.

CI runs the same suite on ubuntu-24.04 and windows-latest with Python 3.9 and 3.13.

## License

MIT. Copyright (c) 2026 Mehul Jhabak.
