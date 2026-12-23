"""Project XML (the "MSPDI" format): Microsoft Project, ProjectLibre, Project web apps and most planners import it."""
import re
from xml.sax.saxutils import escape

from fieldids import CUSTOM
from mppread import ESTIMATED, LINK_TYPES, RSC_HI, TASK_HI, UNITS
from schedule import View

_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_LINK_CODE = {v: k for k, v in LINK_TYPES.items()}


def _t(v):
    return v.strftime("%Y-%m-%dT%H:%M:%S") if v else None


def _pt(minutes):
    s = int(round((minutes or 0) * 60))
    return "PT%dH%dM%dS" % (s // 3600, s % 3600 // 60, s % 60)


def _num(v):
    return ("%.4f" % v).rstrip("0").rstrip(".")


class _Xml:
    def __init__(self):
        self.out = []

    def add(self, tag, v):
        """One element; nothing when the value is missing."""
        if v is None or v == "":
            return
        if isinstance(v, bool):
            v = int(v)
        elif isinstance(v, float):
            v = _num(v)
        self.out.append("<%s>%s</%s>" % (tag, escape(_BAD.sub("", str(v))), tag))

    def open(self, tag):
        self.out.append("<%s>" % tag)

    def close(self, tag):
        self.out.append("</%s>\n" % tag)


def _clock(m):
    return "%02d:%02d:00" % (m // 60 % 24, m % 60)


def _times(x, ranges):
    if ranges:
        x.open("WorkingTimes")
        for a, b in ranges:
            x.open("WorkingTime")
            x.add("FromTime", _clock(a))
            x.add("ToTime", _clock(b))
            x.close("WorkingTime")
        x.close("WorkingTimes")


def _calendar(x, c):
    x.open("Calendar")
    x.add("UID", c.uid)
    x.add("Name", c.name or "Calendar %d" % c.uid)
    x.add("IsBaseCalendar", c.resource_uid is None)
    x.add("BaseCalendarUID", c.base_uid if c.base_uid and c.base_uid > 0 else -1)
    if any(d is not None for d in c.days):
        x.open("WeekDays")
        for i, d in enumerate(c.days):
            if d is None:
                continue
            x.open("WeekDay")
            x.add("DayType", i + 1)
            x.add("DayWorking", bool(d))
            _times(x, d)
            x.close("WeekDay")
        x.close("WeekDays")
    if c.exceptions:
        x.open("Exceptions")
        for e in c.exceptions:
            a, b, every, more = e.rule
            x.open("Exception")
            x.add("EnteredByOccurrences", False)
            x.open("TimePeriod")
            x.add("FromDate", "%sT00:00:00" % e.start)
            x.add("ToDate", "%sT23:59:00" % e.finish)
            x.close("TimePeriod")
            x.add("Occurrences", e.times or (e.finish - e.start).days + 1)
            x.add("Name", e.name)
            x.add("Type", e.kind)
            if e.kind == 2:
                x.add("Month", a)
                x.add("MonthDay", b)
            elif e.kind == 3:
                x.add("MonthItem", every)
                x.add("MonthPosition", b)
                x.add("Month", a)
            elif e.kind in (4, 5, 6):
                x.add("Period", every)
                if e.kind == 4:
                    x.add("MonthDay", a)
                elif e.kind == 5:
                    x.add("MonthItem", b)
                    x.add("MonthPosition", a)
                else:
                    x.add("DaysOfWeek", a)
            elif e.kind == 7:
                x.add("Period", a | b << 8)
            x.add("DayWorking", bool(e.ranges))
            _times(x, e.ranges)
            x.close("Exception")
        x.close("Exceptions")
    x.close("Calendar")


def _extended(x, custom, kind, hi):
    for label, v in custom.items():
        base = label.rstrip("0123456789")
        fid = CUSTOM[kind][base][int(label[len(base):]) - 1]
        x.open("ExtendedAttribute")
        x.add("FieldID", hi << 16 | fid)
        x.add("Value", _t(v) if hasattr(v, "strftime") else _num(v * 100) if base == "Cost" else v)
        x.close("ExtendedAttribute")


def _task(x, t, p):
    minutes = (t.duration or 0) / 10
    x.open("Task")
    x.add("UID", t.uid)
    x.add("ID", t.id)
    x.add("Name", t.name)
    x.add("Active", t.active)
    x.add("Manual", t.manual)
    x.add("Type", 0)
    x.add("IsNull", False)
    x.add("WBS", t.wbs or t.outline)
    x.add("OutlineNumber", t.outline)
    x.add("OutlineLevel", t.level)
    x.add("Priority", t.priority)
    x.add("Start", _t(t.start))
    x.add("Finish", _t(t.finish))
    x.add("Duration", _pt(minutes))
    if t.manual:
        x.add("ManualStart", _t(t.start))
        x.add("ManualFinish", _t(t.finish))
        x.add("ManualDuration", _pt(minutes))
    x.add("DurationFormat", t.units if (t.units or 0) & ~ESTIMATED in UNITS else 7)
    x.add("Work", _pt((t.work or 0) / 1000))
    x.add("Estimated", t.estimated)
    x.add("Milestone", t.milestone)
    x.add("Summary", t.summary)
    x.add("Critical", t.critical)
    x.add("FixedCost", t.fixed_cost or None)
    x.add("PercentComplete", t.percent)
    x.add("PercentWorkComplete", t.percent_work)
    x.add("Cost", t.cost)
    x.add("ActualStart", _t(t.actual_start))
    x.add("ActualFinish", _t(t.actual_finish))
    x.add("ActualDuration", _pt(minutes * t.percent / 100))
    x.add("ActualCost", t.actual_cost)
    x.add("ActualWork", _pt((t.actual_work or 0) / 1000))
    x.add("RemainingDuration", _pt(minutes * (100 - t.percent) / 100))
    x.add("ConstraintType", t.constraint)
    x.add("CalendarUID", t.calendar_uid if t.calendar_uid in {c.uid for c in p.calendars} else -1)
    x.add("ConstraintDate", _t(t.constraint_date))
    x.add("Deadline", _t(t.deadline))
    if t.link:
        x.add("Hyperlink", t.link)
        x.add("HyperlinkAddress", t.link)
    x.add("Notes", t.notes)
    for ln in t.predecessors:
        x.open("PredecessorLink")
        x.add("PredecessorUID", ln.pred)
        x.add("Type", _LINK_CODE[ln.type])
        x.add("CrossProject", False)
        x.add("LinkLag", ln.lag)
        x.add("LagFormat", ln.lag_units)
        x.close("PredecessorLink")
    _extended(x, t.custom, "task", TASK_HI)
    if t.baseline_start or t.baseline_finish or t.baseline_work or t.baseline_cost:
        x.open("Baseline")
        x.add("Number", 0)
        x.add("Start", _t(t.baseline_start))
        x.add("Finish", _t(t.baseline_finish))
        x.add("Duration", _pt((t.baseline_duration or 0) / 10))
        x.add("Work", _pt((t.baseline_work or 0) / 1000))
        x.add("Cost", t.baseline_cost)
        x.close("Baseline")
    x.close("Task")


def render(p):
    v = View(p)
    x = _Xml()
    x.out.append('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                 '<Project xmlns="http://schemas.microsoft.com/project">')
    start, finish = v.span()
    x.add("SaveVersion", 14)
    x.add("Title", p.title)
    x.add("Company", p.company)
    x.add("Manager", p.manager)
    x.add("Author", p.author)
    x.add("CreationDate", _t(p.created))
    x.add("LastSaved", _t(p.saved))
    x.add("ScheduleFromStart", True)
    x.add("StartDate", _t(p.start or start))
    x.add("FinishDate", _t(p.finish or finish))
    x.add("CurrencySymbol", p.currency)
    base = next((c for c in p.calendars if c.resource_uid is None and c.name == p.calendar),
                next((c for c in p.calendars if c.resource_uid is None), None))
    x.add("CalendarUID", base.uid if base else None)
    x.add("MinutesPerDay", p.min_per_day)
    x.add("MinutesPerWeek", p.min_per_week)
    x.add("DaysPerMonth", p.days_per_month)
    x.add("StatusDate", _t(p.status_date))
    x.open("ExtendedAttributes")
    for kind, hi, rows in (("task", TASK_HI, p.tasks), ("resource", RSC_HI, p.resources)):
        for label in v.custom_labels(kind, rows):
            name = label.rstrip("0123456789")
            x.open("ExtendedAttribute")
            x.add("FieldID", hi << 16 | CUSTOM[kind][name][int(label[len(name):]) - 1])
            x.add("FieldName", label)
            x.add("Alias", p.names[kind].get(label))
            x.close("ExtendedAttribute")
    x.close("ExtendedAttributes")
    x.open("Calendars")
    for c in p.calendars:
        _calendar(x, c)
    x.close("Calendars")
    x.open("Tasks")
    for t in p.tasks:
        _task(x, t, p)
    x.close("Tasks")
    x.open("Resources")
    for r in p.resources:
        x.open("Resource")
        x.add("UID", r.uid)
        x.add("ID", r.id)
        x.add("Name", r.name)
        x.add("Type", 0 if r.type == "Material" else 2 if r.type == "Cost" else 1)
        x.add("IsNull", False)
        x.add("Initials", r.initials)
        x.add("MaterialLabel", r.material_label)
        x.add("Code", r.code)
        x.add("Group", r.group)
        x.add("EmailAddress", r.email)
        x.add("MaxUnits", (r.max_units or 0) / 10000)
        x.add("Work", _pt((r.work or 0) / 1000))
        x.add("StandardRate", r.rate)
        x.add("StandardRateFormat", r.rate_units if r.rate_units and 1 <= r.rate_units <= 8 else 2)
        x.add("Cost", r.cost)
        x.add("OvertimeRate", r.overtime_rate)
        x.add("CostPerUse", r.cost_per_use)
        x.add("CalendarUID", r.calendar_uid if r.calendar_uid in v.calendars else -1)
        x.add("Notes", r.notes)
        _extended(x, r.custom, "resource", RSC_HI)
        x.close("Resource")
    x.close("Resources")
    x.open("Assignments")
    for a in p.assignments:
        x.open("Assignment")
        x.add("UID", a.uid)
        x.add("TaskUID", a.task_uid)
        x.add("ResourceUID", a.resource_uid)
        x.add("ActualWork", _pt((a.actual_work or 0) / 1000))
        x.add("Cost", a.cost)
        x.add("Finish", _t(a.finish))
        x.add("Start", _t(a.start))
        x.add("Units", (a.units or 0) / 10000)
        x.add("Work", _pt((a.work or 0) / 1000))
        x.close("Assignment")
    x.close("Assignments")
    x.out.append("</Project>\n")
    return "".join(x.out)
