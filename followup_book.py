#!/usr/bin/env python3
"""followup-book - the follow-up record for a business too small for a CRM.

One JSON file, one small CLI. No dependencies, no network, and no clock
reads: every date is written down and every report can be re-run with
--as-of.

Commands:
  add NAME --source S --on DATE [--phone P] [--value RUPEES]
  touch LEAD --kind K --outcome O --on DATE [--note TEXT]
  next LEAD --due DATE --what TEXT
  done ACTION --on DATE
  chase [--as-of DATE]
  leads [--as-of DATE]
  report [--as-of DATE]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import date

DEFAULT_DATA = "followup-book.json"
KINDS = ("call", "message", "visit", "email")
OUTCOMES = ("no-reply", "replied", "quoted", "won", "lost")
REPLY_OUTCOMES = ("replied", "quoted", "won")
CLOSED_STAGES = ("won", "lost")
STALE_DAYS = 21
NEVER_TOUCHED_DAYS = 7


class UserError(Exception):
    """Something the person running the tool can fix."""


def empty_book():
    return {
        "version": 1,
        "leads": {},
        "touches": {},
        "actions": {},
        "counters": {"lead": 0, "touch": 0, "action": 0},
    }


def load(path):
    if not os.path.exists(path):
        return empty_book()
    with open(path, "r", encoding="utf-8") as handle:
        raw = handle.read()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UserError("error: %s is not valid JSON (%s)" % (path, exc.msg))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise UserError("error: %s is not a followup-book file (version 1 expected)" % path)
    for key in ("leads", "touches", "actions"):
        if not isinstance(data.get(key), dict):
            raise UserError("error: %s has no %r section" % (path, key))
    counters = data.get("counters")
    if not isinstance(counters, dict):
        counters = {}
        data["counters"] = counters
    for key in ("lead", "touch", "action"):
        if not isinstance(counters.get(key), int):
            counters[key] = 0
    return data


def save(path, data):
    directory = os.path.dirname(os.path.abspath(path)) or "."
    handle_fd, tmp = tempfile.mkstemp(prefix=".followup-book-", dir=directory)
    try:
        with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONEY_RE = re.compile(r"^\d+(\.\d{1,2})?$")


def parse_date(text, what):
    if not DATE_RE.match(text or ""):
        raise UserError("error: %s needs a date as YYYY-MM-DD, got %r" % (what, text))
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise UserError("error: %s is not a real date: %r" % (what, text))


def parse_money(text):
    if not MONEY_RE.match(text or ""):
        raise UserError("error: --value needs rupees like 45000 or 45000.50, got %r" % text)
    whole, _, frac = text.partition(".")
    return int(whole) * 100 + int((frac + "00")[:2])


def money(paise):
    return "Rs %d.%02d" % (paise // 100, paise % 100)


def plural(count, word, many=None):
    return "%d %s" % (count, word if count == 1 else (many or word + "s"))


def fmt_days(value):
    if value is None:
        return "no reply yet"
    if float(value).is_integer():
        return plural(int(value), "day")
    return "%s days" % ("%.1f" % value)


def require_lead(data, lead_id):
    lead = data["leads"].get(lead_id)
    if lead is None:
        raise UserError("error: no lead %r in this book" % lead_id)
    return lead


def touches_for(data, lead_id):
    found = []
    for touch_id, touch in data["touches"].items():
        if touch.get("lead") == lead_id:
            found.append((touch_id, touch))
    found.sort(key=lambda item: (item[1]["on"], item[0]))
    return found


def last_touch_on(data, lead_id):
    dates = [touch["on"] for _, touch in touches_for(data, lead_id)]
    return max(dates) if dates else None


def idle_days(data, lead_id, as_of):
    """Days since the last touch, or since the lead was created if never touched."""
    last = last_touch_on(data, lead_id)
    if last is None:
        return (as_of - date.fromisoformat(data["leads"][lead_id]["created"])).days
    return (as_of - date.fromisoformat(last)).days


def stale_lead_ids(data, as_of):
    return sorted(
        lead_id
        for lead_id, lead in data["leads"].items()
        if lead["stage"] == "open" and idle_days(data, lead_id, as_of) >= STALE_DAYS
    )


def first_reply_gap(data, lead_id):
    found = touches_for(data, lead_id)
    if not found:
        return None
    start = date.fromisoformat(found[0][1]["on"])
    for _, touch in found:
        if touch.get("outcome") in REPLY_OUTCOMES:
            return (date.fromisoformat(touch["on"]) - start).days
    return None


def cmd_add(data, args):
    name = (args.name or "").strip()
    if not name:
        raise UserError("error: a lead needs a name")
    source = (args.source or "").strip()
    if not source:
        raise UserError("error: --source is required (where this lead came from)")
    created = parse_date(args.on, "--on")
    value = parse_money(args.value) if args.value is not None else None
    phone = (args.phone or "").strip() or None
    data["counters"]["lead"] += 1
    lead_id = "l%d" % data["counters"]["lead"]
    data["leads"][lead_id] = {
        "name": name,
        "source": source,
        "phone": phone,
        "value": value,
        "stage": "open",
        "created": created.isoformat(),
    }
    detail = "source: %s" % source
    if value is not None:
        detail += ", value: %s" % money(value)
    return ["added %s %s (%s)" % (lead_id, name, detail)]


def cmd_touch(data, args):
    lead_id = args.lead
    lead = require_lead(data, lead_id)
    kind = args.kind
    if kind not in KINDS:
        raise UserError("error: --kind must be one of %s" % ", ".join(KINDS))
    outcome = args.outcome
    if outcome not in OUTCOMES:
        raise UserError("error: --outcome must be one of %s" % ", ".join(OUTCOMES))
    on = parse_date(args.on, "--on")
    if lead["stage"] in CLOSED_STAGES:
        raise UserError(
            "error: lead %s is already closed as %s" % (lead_id, lead["stage"])
        )
    data["counters"]["touch"] += 1
    touch_id = "t%d" % data["counters"]["touch"]
    data["touches"][touch_id] = {
        "lead": lead_id,
        "on": on.isoformat(),
        "kind": kind,
        "outcome": outcome,
        "note": (args.note or "").strip(),
    }
    lines = ["%s %s to %s on %s: %s" % (touch_id, kind, lead_id, on.isoformat(), outcome)]
    if outcome in CLOSED_STAGES:
        lead["stage"] = outcome
        lines.append("lead %s marked %s" % (lead_id, outcome))
    return lines


def cmd_next(data, args):
    lead_id = args.lead
    lead = require_lead(data, lead_id)
    due = parse_date(args.due, "--due")
    what = (args.what or "").strip()
    if not what:
        raise UserError("error: --what is required (the next step, in a few words)")
    if lead["stage"] in CLOSED_STAGES:
        raise UserError(
            "error: lead %s is already closed as %s" % (lead_id, lead["stage"])
        )
    data["counters"]["action"] += 1
    action_id = "a%d" % data["counters"]["action"]
    data["actions"][action_id] = {
        "lead": lead_id,
        "due": due.isoformat(),
        "what": what,
        "closed": None,
    }
    return ["%s next action for %s due %s: %s" % (action_id, lead_id, due.isoformat(), what)]


def cmd_done(data, args):
    action_id = args.action
    action = data["actions"].get(action_id)
    if action is None:
        raise UserError("error: no action %r in this book" % action_id)
    if action.get("closed"):
        raise UserError(
            "error: action %r was already closed on %s" % (action_id, action["closed"])
        )
    on = parse_date(args.on, "--on")
    action["closed"] = on.isoformat()
    return ["%s closed on %s" % (action_id, on.isoformat())]


def open_actions(data, as_of):
    rows = []
    for action_id, action in data["actions"].items():
        if action.get("closed"):
            continue
        lead = data["leads"].get(action["lead"])
        if lead is None or lead["stage"] in CLOSED_STAGES:
            continue
        due = date.fromisoformat(action["due"])
        rows.append((due, action_id, action, lead, (due - as_of).days))
    rows.sort(key=lambda row: (row[0], row[1]))
    return rows


def cmd_chase(data, args):
    as_of = parse_date(args.as_of, "--as-of")
    rows = open_actions(data, as_of)
    if not rows:
        return ["chase list as of %s: no open next actions" % as_of.isoformat()]
    lines = ["chase list as of %s" % as_of.isoformat()]
    overdue = 0
    at_risk = {}
    for due, action_id, action, lead, days in rows:
        if days < 0:
            status = "OVERDUE %s" % plural(-days, "day")
            overdue += 1
            if lead.get("value") is not None:
                at_risk[action["lead"]] = lead["value"]
        elif days == 0:
            status = "DUE TODAY"
        else:
            status = "in %s" % plural(days, "day")
        value = "" if lead.get("value") is None else " [%s]" % money(lead["value"])
        lines.append(
            "  %s %s %s%s %s: %s"
            % (action_id, due.isoformat(), status, value, lead["name"], action["what"])
        )
    total = sum(at_risk.values())
    tail = "%s, %s" % (plural(len(rows), "open action"), plural(overdue, "overdue"))
    if total:
        tail += ", value at risk %s across %s" % (money(total), plural(len(at_risk), "lead"))
    lines.append(tail)
    return lines


def cmd_leads(data, args):
    as_of = parse_date(args.as_of, "--as-of")
    if not data["leads"]:
        return ["no leads in this book"]
    lines = ["leads as of %s" % as_of.isoformat()]
    open_count = stale = never = 0
    for lead_id in sorted(data["leads"], key=lambda key: (data["leads"][key]["created"], key)):
        lead = data["leads"][lead_id]
        last = last_touch_on(data, lead_id)
        flags = []
        if lead["stage"] == "open":
            open_count += 1
        if last is None:
            idle = (as_of - date.fromisoformat(lead["created"])).days
            when = "no touch yet"
            if lead["stage"] == "open" and idle >= NEVER_TOUCHED_DAYS:
                flags.append("NEVER TOUCHED")
                never += 1
        else:
            idle = (as_of - date.fromisoformat(last)).days
            when = "last touch %s (%s)" % (last, "today" if idle == 0 else "%s ago" % plural(idle, "day"))
            if lead["stage"] == "open" and idle >= STALE_DAYS:
                flags.append("STALE")
                stale += 1
        value = "" if lead.get("value") is None else " [%s]" % money(lead["value"])
        suffix = ("  " + " ".join(flags)) if flags else ""
        lines.append(
            "  %s %s (%s, %s)%s %s%s"
            % (lead_id, lead["name"], lead["source"], lead["stage"], value, when, suffix)
        )
    lines.append(
        "%s, %s open, %s stale, %s never touched"
        % (plural(len(data["leads"]), "lead"), open_count, stale, never)
    )
    return lines


def median(values):
    if not values:
        return None
    ordered = sorted(values)
    count = len(ordered)
    if count % 2:
        return float(ordered[count // 2])
    return (ordered[count // 2 - 1] + ordered[count // 2]) / 2.0


def cmd_report(data, args):
    as_of = parse_date(args.as_of, "--as-of")
    if not data["leads"]:
        return ["report as of %s: no leads in this book" % as_of.isoformat()]
    sources = {}
    for lead_id, lead in data["leads"].items():
        row = sources.setdefault(
            lead["source"], {"leads": 0, "touched": 0, "replied": 0, "gaps": [], "won": 0}
        )
        row["leads"] += 1
        touched = bool(touches_for(data, lead_id))
        if touched:
            row["touched"] += 1
        gap = first_reply_gap(data, lead_id)
        if gap is not None:
            row["replied"] += 1
            row["gaps"].append(gap)
        if lead["stage"] == "won" and lead.get("value") is not None:
            row["won"] += lead["value"]
    lines = ["report as of %s" % as_of.isoformat(), "by source"]
    for source in sorted(sources):
        row = sources[source]
        if row["touched"]:
            rate = "%d%%" % round(100.0 * row["replied"] / row["touched"])
            replied = "%s of %s replied" % (row["replied"], plural(row["touched"], "touched lead"))
        else:
            rate = "n/a"
            replied = "no touches yet"
        lines.append(
            "  %s: %s, %s (%s), median first reply %s, won %s"
            % (
                source,
                plural(row["leads"], "lead"),
                replied,
                rate,
                fmt_days(median(row["gaps"])),
                money(row["won"]),
            )
        )
    open_leads = [lead for lead in data["leads"].values() if lead["stage"] == "open"]
    won_leads = [lead for lead in data["leads"].values() if lead["stage"] == "won"]
    lost_leads = [lead for lead in data["leads"].values() if lead["stage"] == "lost"]
    open_value = sum(lead.get("value") or 0 for lead in open_leads)
    won_value = sum(lead.get("value") or 0 for lead in won_leads)
    overdue = [row for row in open_actions(data, as_of) if row[4] < 0]
    stale = len(stale_lead_ids(data, as_of))
    lines.append(
        "leads: %s (%s open, %s won, %s lost)"
        % (plural(len(data["leads"]), "lead"), len(open_leads), len(won_leads), len(lost_leads))
    )
    lines.append("open value: %s" % money(open_value))
    lines.append("won value: %s" % money(won_value))
    lines.append(
        "follow-ups: %s, %s, %s (no touch in %s)"
        % (plural(len(open_actions(data, as_of)), "open action"), plural(len(overdue), "overdue"),
           plural(stale, "stale lead"), plural(STALE_DAYS, "day"))
    )
    return lines


def build_parser():
    parser = argparse.ArgumentParser(
        prog="followup-book",
        description="Follow-up record for a business too small for a CRM.",
    )
    parser.add_argument("--data", default=DEFAULT_DATA, help="path to the book (default %s)" % DEFAULT_DATA)
    sub = parser.add_subparsers(dest="command")

    add = sub.add_parser("add", help="record a new lead")
    add.add_argument("name")
    add.add_argument("--source", required=True)
    add.add_argument("--on", required=True)
    add.add_argument("--phone")
    add.add_argument("--value")
    add.set_defaults(func=cmd_add)

    touch = sub.add_parser("touch", help="record a call, message, visit or email and what came of it")
    touch.add_argument("lead")
    touch.add_argument("--kind", required=True)
    touch.add_argument("--outcome", required=True)
    touch.add_argument("--on", required=True)
    touch.add_argument("--note")
    touch.set_defaults(func=cmd_touch)

    nxt = sub.add_parser("next", help="set the next step for a lead")
    nxt.add_argument("lead")
    nxt.add_argument("--due", required=True)
    nxt.add_argument("--what", required=True)
    nxt.set_defaults(func=cmd_next)

    done = sub.add_parser("done", help="close a next action")
    done.add_argument("action")
    done.add_argument("--on", required=True)
    done.set_defaults(func=cmd_done)

    chase = sub.add_parser("chase", help="open next actions, oldest due first")
    chase.add_argument("--as-of", dest="as_of")
    chase.set_defaults(func=cmd_chase)

    leads = sub.add_parser("leads", help="every lead with its last touch and flags")
    leads.add_argument("--as-of", dest="as_of")
    leads.set_defaults(func=cmd_leads)

    report = sub.add_parser("report", help="reply rate and median first reply per source")
    report.add_argument("--as-of", dest="as_of")
    report.set_defaults(func=cmd_report)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help(sys.stderr)
        return 2
    if args.command in ("chase", "leads", "report") and not args.as_of:
        parser.error("--as-of is required for %s (YYYY-MM-DD); this tool never reads the clock" % args.command)
    try:
        data = load(args.data)
        lines = args.func(data, args)
        if args.command in ("add", "touch", "next", "done"):
            save(args.data, data)
        for line in lines:
            print(line)
    except UserError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
