#!/usr/bin/env python3
"""See what's inside a Microsoft Project (.mpp) file without Microsoft Project, and answer questions about the schedule.

With no filter it prints a summary: dates, progress, task and resource counts, cost, calendars and top-level phases.
Filters print the matching tasks as a table; combine them freely:
  --tasks               every task
  --find TEXT           tasks whose name, notes or custom columns contain TEXT
  --who NAME            tasks assigned to a person or resource
  --critical            the critical path            --milestones   milestones only
  --open                not finished yet             --late         should be finished by --as-of but isn't
  --from / --to DATE    tasks active in a date range (YYYY-MM-DD), for "what happens in March?"
  --id N                one task in full, with notes, links and custom columns
  --resources           the resource list with rates, work and cost

Examples:
  python3 info.py plan.mpp
  python3 info.py plan.mpp --late
  python3 info.py plan.mpp --who "Ann" --from 2026-03-01 --to 2026-03-31
  python3 info.py ~/Documents/Projects            # one summary per file

Exit code: 0 when every file was read, 1 when none was or the input is wrong, 2 for a mistyped option, 3 when some
were and some weren't. Markdown by default, JSON with --json.
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mppkit  # noqa: E402
import schedule  # noqa: E402
from mppread import exception_rule  # noqa: E402
from schedule import cell, day  # noqa: E402


def a_date(s):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError("%r isn't a date like 2026-03-31" % s)


def money(p, v):
    return "%s%s" % (p.currency, format(v, ",.2f"))


def summary(v, label):
    p, tot = v.p, v.totals()
    s, f = v.span()
    out = {"file": label, "title": p.title, "made_with": schedule.VERSION_NAMES[p.fmt], "author": p.author,
           "last_saved": day(p.saved), "start": day(s), "finish": day(f), "status_date": day(p.status_date), **tot,
           "currency": p.currency, "baseline": any(t.baseline_start for t in v.tasks),
           "deadlines": sum(bool(t.deadline) for t in v.tasks), "notes": sum(bool(t.notes) for t in v.tasks),
           "custom_columns": [v.column_name("task", c) + (" (%s)" % c if v.column_name("task", c) != c else "")
                              for c in v.custom_labels("task", v.tasks)],
           "calendars": [], "phases": [], "warnings": p.warnings}
    for c in p.calendars:
        if c.resource_uid is None and not c.name.startswith("Used for Microsoft Project 98"):
            out["calendars"].append({"name": c.name, "week": schedule.week_words(c.days), "default": c.name == p.calendar,
                                     "exceptions": [exc_words(e) for e in c.exceptions]})
    for t in v.tasks:
        if t.level <= 1:
            out["phases"].append({"id": t.id, "name": t.name, "start": day(t.start), "finish": day(t.finish),
                                  "percent": t.percent})
    return out


def exc_words(e):
    rule = exception_rule(e)
    when = str(e.start) if e.start == e.finish else "%s to %s" % (e.start, e.finish)
    return "%s%s%s%s" % (e.name + ": " if e.name else "", when, ", " + rule if rule else "",
                         "" if not e.ranges else " (working)")


def print_summary(p, d):
    print("## %s\n" % d["file"])
    if d["title"]:
        print("- Title: %s" % d["title"])
    print("- Made with: %s%s%s" % (d["made_with"], ", by " + d["author"] if d["author"] else "",
                                   ", last saved " + d["last_saved"] if d["last_saved"] else ""))
    print("- Dates: %s to %s%s" % (d["start"] or "?", d["finish"] or "?",
                                   ", status date " + d["status_date"] if d["status_date"] else ""))
    print("- Tasks: %d (%d summary, %d milestones, %d on the critical path)" % (
        d["tasks"], d["summary_tasks"], d["milestones"], d["critical"]))
    print("- Progress: %d%% complete; %d done, %d in progress, %d not started" % (
        d["percent_complete"], d["complete"], d["in_progress"], d["not_started"]))
    print("- Resources: %d, assignments: %d, links between tasks: %d" % (d["resources"], d["assignments"], d["links"]))
    if d["work_hours"] or d["cost"]:
        print("- Work: %s hours%s" % (format(d["work_hours"], ",.0f"), ", cost: " + money(p, d["cost"]) if d["cost"] else ""))
    extras = []
    if d["baseline"]:
        extras.append("a baseline")
    if d["deadlines"]:
        extras.append("%d deadlines" % d["deadlines"])
    if d["notes"]:
        extras.append("notes on %d tasks" % d["notes"])
    if extras:
        print("- Also has: %s" % ", ".join(extras))
    if d["custom_columns"]:
        print("- Custom columns: %s" % ", ".join(d["custom_columns"]))
    for c in d["calendars"]:
        if c["default"] or c["exceptions"]:
            ex = c["exceptions"]
            print("- Calendar %s%s: %s%s" % (c["name"], " (project default)" if c["default"] else "", c["week"],
                                             "; %d exceptions, e.g. %s" % (len(ex), "; ".join(ex[:3])) if ex else ""))
    for w in d["warnings"]:
        print("- Note: %s" % w)
    if d["phases"]:
        print("\n| ID | Top level | Start | Finish | % |\n|---:|---|---|---|---:|")
        for t in d["phases"][:40]:
            print("| %s | %s | %s | %s | %d |" % (t["id"], t["name"].replace("|", "\\|"), t["start"], t["finish"], t["percent"]))
        if len(d["phases"]) > 40:
            print("\n...and %d more top-level tasks" % (len(d["phases"]) - 40))
    print()


def matches(v, t, a, cutoff):
    if a.id is not None:
        return t.id == a.id
    if a.find:
        hay = " ".join([t.name, t.notes] + [cell(c) for c in t.custom.values()]).lower()
        if a.find.lower() not in hay:
            return False
    if a.who and not any(a.who.lower() in v.res[x.resource_uid].name.lower() for x in t.resources):
        return False
    if a.critical and (not t.critical or t.summary):
        return False
    if a.milestones and not t.milestone:
        return False
    if a.open and t.percent >= 100:
        return False
    if a.late and (t.summary or t.percent >= 100 or not t.active or not t.finish or t.finish >= cutoff):
        return False
    if a.date_from and (not t.finish or t.finish < a.date_from):
        return False
    if a.date_to and (not t.start or t.start >= a.date_to + dt.timedelta(days=1)):
        return False
    if (a.date_from or a.date_to) and t.summary and not a.tasks:
        return False
    return True


def task_dict(v, t, full=False):
    d = {"id": t.id, "name": t.name, "duration": schedule.duration(v.p, t.duration, t.units), "start": cell(t.start),
         "finish": cell(t.finish), "percent": t.percent, "predecessors": v.links(t), "resources": v.who(t)}
    if full:
        heads, rows = v.task_table()
        row = rows[v.tasks.index(t)]
        d = {h: cell(c) for h, c in zip(heads, row) if cell(c)}
        d["Successors"] = v.links(t, True)
        up, chain = v.by_uid.get(t.parent_uid), []
        while up and up is not v.root:
            chain.append(up.name)
            up = v.by_uid.get(up.parent_uid)
        d["Under"] = " > ".join(reversed(chain))
        d = {k: x for k, x in d.items() if x}
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="*", metavar="INPUT",
                    help=".mpp or .mpt files, folders, or .zip files of them (none: list the ones on this computer)")
    ap.add_argument("--tasks", action="store_true", help="list every task")
    ap.add_argument("--find", metavar="TEXT", help="tasks that mention TEXT")
    ap.add_argument("--who", metavar="NAME", help="tasks assigned to NAME")
    ap.add_argument("--critical", action="store_true", help="critical path tasks")
    ap.add_argument("--milestones", action="store_true", help="milestones")
    ap.add_argument("--open", action="store_true", help="tasks that aren't finished")
    ap.add_argument("--late", action="store_true", help="unfinished tasks whose finish date has passed")
    ap.add_argument("--as-of", type=a_date, metavar="DATE", help="the date --late compares with (default today)")
    ap.add_argument("--from", dest="date_from", type=a_date, metavar="DATE", help="active on or after DATE")
    ap.add_argument("--to", dest="date_to", type=a_date, metavar="DATE", help="active on or before DATE")
    ap.add_argument("--id", type=int, metavar="N", help="one task in full")
    ap.add_argument("--resources", action="store_true", help="list the resources")
    ap.add_argument("--limit", type=int, default=200, metavar="N", help="most rows to print per file (default 200; 0 = all)")
    ap.add_argument("--no-recursive", action="store_true", help="only the top level of folders")
    ap.add_argument("--json", action="store_true", help="JSON instead of Markdown (never cut by --limit)")
    a = ap.parse_args(argv)
    a.limit = max(a.limit, 0)
    if not a.inputs:
        import find_files
        return find_files.main(["--json"] if a.json else [])
    try:
        sources, skipped = mppkit.collect(a.inputs, recursive=not a.no_recursive)
    except mppkit.InputError as e:
        print("Error: %s" % e, file=sys.stderr)
        return 1
    if not sources:
        print("Error: nothing to read: %s" % "; ".join(skipped), file=sys.stderr)
        return 1
    listing = (a.tasks or a.find or a.who or a.critical or a.milestones or a.open or a.late or a.date_from or a.date_to
               or a.id is not None)
    cutoff = a.as_of or dt.datetime.combine(dt.date.today(), dt.time())
    results, failed = [], []
    for src in sources:
        p, err = mppkit.load(src)
        if err:
            failed.append({"file": src.label, "reason": err})
        else:
            results.append((src.label, schedule.View(p)))
    data = {"read": len(results), "unreadable": failed, "skipped": skipped, "files": []}
    if not a.json:
        print("# Project files: %d read, %d unreadable\n" % (len(results), len(failed)))
    for label, v in results:
        if a.resources:
            heads, rows = v.resource_table()
            data["files"].append({"file": label, "resources": [dict(zip(heads, map(cell, r))) for r in rows]})
            if not a.json:
                print("## %s: %d resources\n" % (label, len(rows)))
                if rows:
                    print("| %s |\n|%s" % (" | ".join(heads), "---|" * len(heads)))
                    for r in rows[:a.limit or None]:
                        print("| %s |" % " | ".join(cell(c).replace("|", "\\|").replace("\n", " ") for c in r))
                    if a.limit and len(rows) > a.limit:
                        print("\n...and %d more (raise --limit)" % (len(rows) - a.limit))
                print()
        if listing:
            hits = [t for t in v.tasks if matches(v, t, a, cutoff)]
            data["files"].append({"file": label, "matched": len(hits), "of": len(v.tasks),
                                  "tasks": [task_dict(v, t, a.id is not None) for t in hits]})
            if a.json:
                continue
            if a.id is not None:
                print("## %s: task %d\n" % (label, a.id))
                if not hits:
                    print("No task has that ID.\n")
                for t in hits:
                    for k, x in task_dict(v, t, True).items():
                        print("- %s: %s" % (k, x.replace("\n", "\n  ")))
                    print()
                continue
            print("## %s: %d of %d tasks\n" % (label, len(hits), len(v.tasks)))
            if a.late:
                print("Late means not finished by the end of %s.\n" % (cutoff - dt.timedelta(days=1)).date())
            if hits:
                print("| ID | Task | Duration | Start | Finish | % | After | Resources |\n|---:|---|---|---|---|---:|---|---|")
                for t in hits[:a.limit or None]:
                    ind = "" if len(hits) < len(v.tasks) else "&nbsp;" * 2 * (max(t.level, 1) - 1)
                    print("| %s | %s%s | %s | %s | %s | %d | %s | %s |" % (
                        t.id, ind, " ".join(t.name.split()).replace("|", "\\|"), schedule.duration(v.p, t.duration, t.units),
                        day(t.start), day(t.finish), t.percent, v.links(t), v.who(t).replace("|", "\\|")))
                if a.limit and len(hits) > a.limit:
                    print("\n...and %d more (raise --limit, or use convert.py for the full list)" % (len(hits) - a.limit))
                print()
        elif not a.resources:
            d = summary(v, label)
            data["files"].append(d)
            if not a.json:
                print_summary(v.p, d)
    if a.json:
        print(json.dumps(data, ensure_ascii=False, indent=1))
    else:
        for x in failed:
            print("- **%s**: can't read it: %s" % (x["file"], x["reason"]))
        for s in skipped:
            print("- Skipped: %s" % s)
    return 0 if not failed else 3 if results else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except BrokenPipeError:  # the reader of a pipe (head, less) stopped early
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
