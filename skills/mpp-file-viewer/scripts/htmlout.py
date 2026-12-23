"""The schedule as one web page that works offline: a task list you can fold, search and filter, with a Gantt chart."""
import json
import os

import schedule
from schedule import cell, day


def _data(v, title, source):
    p = v.p
    heads, rows = v.task_table()
    shown = {"ID", "Outline", "Task Name", "Duration", "Start", "Finish", "% Complete", "Predecessors", "Resource Names",
             "Outline Level", "Summary", "Milestone", "Critical"}
    more = [i for i, h in enumerate(heads) if h not in shown or i >= 13]
    tasks = []
    for t, row in zip(v.tasks, rows):
        tasks.append({"i": t.id, "o": t.outline, "n": t.name, "d": schedule.duration(p, t.duration, t.units),
                      "s": t.start.isoformat() if t.start else "", "f": t.finish.isoformat() if t.finish else "",
                      "p": t.percent, "l": max(t.level, 1), "u": int(t.summary), "m": int(t.milestone),
                      "c": int(t.critical), "a": int(t.active), "w": v.who(t), "pr": v.links(t),
                      "su": v.links(t, True), "bs": t.baseline_start.isoformat() if t.baseline_start else "",
                      "bf": t.baseline_finish.isoformat() if t.baseline_finish else "",
                      "x": [[heads[i], cell(row[i])] for i in more if cell(row[i])]})
    rh, rr = v.resource_table()
    tot = v.totals()
    start, finish = v.span()
    facts = [["Start", day(start)], ["Finish", day(finish)], ["Complete", "%d%%" % tot["percent_complete"]],
             ["Tasks", str(tot["tasks"])], ["Milestones", str(tot["milestones"])], ["Critical", str(tot["critical"])]]
    if tot["resources"]:
        facts.append(["Resources", str(tot["resources"])])
    if tot["work_hours"]:
        facts.append(["Work", "%s h" % format(tot["work_hours"], ",.0f")])
    if tot["cost"]:
        facts.append(["Cost", "%s%s" % (p.currency, format(tot["cost"], ",.2f"))])
    return {"title": title, "source": source, "facts": facts, "tasks": tasks, "status": day(p.status_date),
            "rh": rh, "rr": [[cell(c) for c in r] for r in rr]}


def render(v, title, source, printing=False):
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "viewer.html"), encoding="utf-8") as fh:
        page = fh.read()
    data = json.dumps(_data(v, title, source), ensure_ascii=False, separators=(",", ":"))
    data = data.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    safe = title.replace("&", "&amp;").replace("<", "&lt;")
    page = page.replace("@TITLE@", safe).replace("@PRINT@", "true" if printing else "false")
    return page.replace("@DATA@", data)
