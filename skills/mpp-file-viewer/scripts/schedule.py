"""Turn a Project (see mppread) into tables and words the way Microsoft Project shows them."""
import datetime as dt

from mppread import CONSTRAINTS, ESTIMATED, UNITS

_WORDS = {"min": "min", "h": "hr", "d": "day", "w": "wk", "mo": "mon"}


def cell(v):
    """One value as text for CSV, Markdown and the terminal."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else ""
    if isinstance(v, dt.datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, float):
        return ("%.2f" % v).rstrip("0").rstrip(".")
    return str(v)


def day(v):
    return v.strftime("%Y-%m-%d") if v else ""


def _unit(p, code):
    """(name, tenths of a minute in one) for a unit code."""
    name = UNITS.get((code or 7) & ~ESTIMATED, "d")
    base = name.lstrip("e") if name != "e%" else "%"
    if name.startswith("e"):
        size = {"min": 10, "h": 600, "d": 14400, "w": 100800, "mo": 432000}.get(base, 1)
    else:
        size = {"min": 10, "h": 600, "d": p.min_per_day * 10, "w": p.min_per_week * 10,
                "mo": p.min_per_day * p.days_per_month * 10}.get(base, 1)
    return name, base, size


def duration(p, tenths, code):
    """"10 days", "1.5 wks?" (? = estimated), "5 edays" (elapsed: nights and weekends count)."""
    if tenths is None:
        return ""
    name, base, size = _unit(p, code)
    n = cell(round(tenths / size, 2))
    word = _WORDS.get(base, "day")
    return "%s %s%s%s%s" % (n, "e" if name.startswith("e") else "", word, "" if n == "1" else "s",
                            "?" if (code or 0) & ESTIMATED else "")


def lag(p, tenths, code):
    if not tenths:
        return ""
    name, _base, size = _unit(p, code)
    return "%+g%s" % (round(tenths / size, 2), name)


def money(raw):
    return None if raw is None else round(raw / 100, 2)


def hours(raw):
    return None if raw is None else round(raw / 60000, 2)


def rate(p, r):
    """"$45/h" for a resource's standard rate."""
    if not r.rate:
        return ""
    unit, factor = {1: ("min", 1 / 60), 3: ("day", p.min_per_day / 60), 4: ("wk", p.min_per_week / 60),
                    5: ("mon", p.min_per_day * p.days_per_month / 60),
                    7: ("yr", 52 * p.min_per_week / 60)}.get(r.rate_units, ("h", 1))
    if r.type == "Material":
        return "%s%s" % (p.currency, cell(round(r.rate, 2))) + ("/" + r.material_label if r.material_label else "")
    return "%s%s/%s" % (p.currency, cell(round(r.rate * factor, 2)), unit)


class View:
    """Look-ups shared by every output."""

    def __init__(self, p):
        self.p = p
        self.by_uid = {t.uid: t for t in p.tasks}
        self.res = {r.uid: r for r in p.resources}
        self.root = next((t for t in p.tasks if t.level == 0 and t.uid == 0), None)
        self.tasks = [t for t in p.tasks if t is not self.root]
        self.calendars = {c.uid: c for c in p.calendars}

    def links(self, t, successors=False):
        """"3", "4FS+2d", "7SS": Project's own shorthand, by task ID."""
        out = []
        for ln in t.successors if successors else t.predecessors:
            other = self.by_uid[ln.succ if successors else ln.pred]
            extra = lag(self.p, ln.lag, ln.lag_units)
            out.append((other.id or 0, "%s%s%s" % (other.id, "" if ln.type == "FS" and not extra else ln.type, extra)))
        return ", ".join(s for _i, s in sorted(out))

    def who(self, t):
        out = []
        for a in t.resources:
            r = self.res[a.resource_uid]
            units = round((a.units or 0) / 100, 1)
            part = "" if r.type != "Work" or units in (0, 100) else "[%s%%]" % cell(units)
            out.append((r.name or "(no name)") + part)
        return ", ".join(out)

    def column_name(self, kind, label):
        return self.p.names[kind].get(label, label)

    def custom_columns(self, kind, rows, cols):
        """[(header, value of a row)]. A name another column has gets the field's own: "Start (Text1)"."""
        used, out = {h for h, _f in cols} | {"Unique ID", "Successors", "Under"}, []
        for label in self.custom_labels(kind, rows):
            name = self.column_name(kind, label)
            name = "%s (%s)" % (name, label) if name in used else name
            used.add(name)
            out.append((name, lambda r, k=label: r.custom.get(k)))
        return out

    def custom_labels(self, kind, rows):
        """Custom columns in use, in Project's order."""
        order = ["Text", "Number", "Date", "Start", "Finish", "Cost", "Flag"]
        used = {k for r in rows for k in r.custom}
        return sorted(used, key=lambda k: (order.index(k.rstrip("0123456789")), int(k.lstrip("".join(
            chr(c) for c in range(65, 123))))))

    def task_table(self):
        """(headers, rows). Always the main columns; the others only when some task uses them."""
        p = self.p
        main = [("ID", lambda t: t.id), ("Outline", lambda t: t.outline), ("Task Name", lambda t: t.name),
                ("Duration", lambda t: duration(p, t.duration, t.units)), ("Start", lambda t: t.start),
                ("Finish", lambda t: t.finish), ("% Complete", lambda t: t.percent),
                ("Predecessors", self.links), ("Resource Names", self.who), ("Outline Level", lambda t: t.level),
                ("Summary", lambda t: t.summary), ("Milestone", lambda t: t.milestone),
                ("Critical", lambda t: t.critical)]
        extra = [("WBS", lambda t: t.wbs if t.wbs != t.outline else ""), ("Work (h)", lambda t: hours(t.work)),
                 ("Cost", lambda t: money(t.cost)), ("Actual Start", lambda t: t.actual_start),
                 ("Actual Finish", lambda t: t.actual_finish), ("Baseline Start", lambda t: t.baseline_start),
                 ("Baseline Finish", lambda t: t.baseline_finish),
                 ("Constraint", lambda t: CONSTRAINTS.get(t.constraint, "") if t.constraint else ""),
                 ("Constraint Date", lambda t: t.constraint_date), ("Deadline", lambda t: t.deadline),
                 ("Priority", lambda t: t.priority if t.priority not in (None, 500) else None),
                 ("Task Mode", lambda t: "Manual" if t.manual else ""), ("Inactive", lambda t: not t.active),
                 ("Hyperlink", lambda t: t.link), ("Notes", lambda t: t.notes)]
        cols = main + [(h, fn) for h, fn in extra if any(fn(t) for t in self.tasks)]
        cols += self.custom_columns("task", self.tasks, cols)
        cols.append(("Unique ID", lambda t: t.uid))
        return [h for h, _f in cols], [[fn(t) for _h, fn in cols] for t in self.tasks]

    def resource_table(self):
        p = self.p
        main = [("ID", lambda r: r.id), ("Resource Name", lambda r: r.name), ("Type", lambda r: r.type)]
        extra = [("Initials", lambda r: r.initials), ("Group", lambda r: r.group), ("Email", lambda r: r.email),
                 ("Max Units %", lambda r: round((r.max_units or 0) / 100, 1) if r.type == "Work" else None),
                 ("Standard Rate", lambda r: rate(p, r)), ("Cost Per Use", lambda r: money(r.cost_per_use)),
                 ("Work (h)", lambda r: hours(r.work) if r.type == "Work" else None),
                 ("Cost", lambda r: money(r.cost)), ("Code", lambda r: r.code), ("Notes", lambda r: r.notes)]
        cols = main + [(h, fn) for h, fn in extra if any(fn(r) for r in p.resources)]
        cols += self.custom_columns("resource", p.resources, cols)
        cols.append(("Unique ID", lambda r: r.uid))
        return [h for h, _f in cols], [[fn(r) for _h, fn in cols] for r in p.resources]

    def assignment_table(self):
        heads = ["Task ID", "Task Name", "Resource Name", "Units %", "Work (h)", "Start", "Finish", "Cost"]
        rows = []
        for a in self.p.assignments:
            t, r = self.by_uid[a.task_uid], self.res[a.resource_uid]
            rows.append([t.id, t.name, r.name, round((a.units or 0) / 100, 1) if r.type == "Work" else None,
                         hours(a.work) if r.type == "Work" else None, a.start, a.finish, money(a.cost)])
        rows.sort(key=lambda x: (x[0] or 0, x[2]))
        return heads, rows

    def span(self):
        """First start and last finish over all tasks (or the project's own dates)."""
        s = [t.start for t in self.tasks if t.start]
        f = [t.finish for t in self.tasks if t.finish]
        return (min(s) if s else self.p.start), (max(f) if f else self.p.finish)

    def totals(self):
        real = [t for t in self.tasks if not t.summary]
        root = self.root
        cost = money(root.cost) if root and root.cost is not None else round(sum(money(t.cost) or 0 for t in real), 2)
        work = hours(root.work) if root and root.work is not None else round(sum(hours(t.work) or 0 for t in real), 2)
        if root:
            pct = root.percent
        else:
            total = sum(t.duration or 0 for t in real)
            pct = round(sum((t.duration or 0) * t.percent for t in real) / total) if total else 0
        return {"tasks": len(self.tasks), "summary_tasks": sum(t.summary for t in self.tasks),
                "milestones": sum(t.milestone for t in self.tasks),
                "complete": sum(t.percent >= 100 for t in real), "in_progress": sum(0 < t.percent < 100 for t in real),
                "not_started": sum(not t.percent for t in real), "critical": sum(t.critical for t in real),
                "percent_complete": pct, "work_hours": work, "cost": cost,
                "resources": len(self.p.resources), "assignments": len(self.p.assignments),
                "links": len(self.p.links)}


VERSION_NAMES = {"MPP9": "Project 2000, 2002 or 2003", "MPP12": "Project 2007", "MPP14": "Project 2010 or later"}

_DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def week_words(days):
    """"Mon-Fri 08:00-12:00, 13:00-17:00"."""
    def hrs(r):
        return ", ".join("%02d:%02d-%02d:%02d" % (a // 60, a % 60, b // 60, b % 60) for a, b in r)
    groups = []
    for i in (1, 2, 3, 4, 5, 6, 0):
        d = days[i]
        if not d:
            continue
        h = hrs(d)
        if groups and groups[-1][2] == h and (groups[-1][1] + 1) % 7 == i:
            groups[-1][1] = i
        else:
            groups.append([i, i, h])
    return "; ".join("%s %s" % (_DAYS[a] if a == b else "%s-%s" % (_DAYS[a], _DAYS[b]), h) for a, b, h in groups) \
        or "no working days"
