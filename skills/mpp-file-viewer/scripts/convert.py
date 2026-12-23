#!/usr/bin/env python3
"""Convert Microsoft Project (.mpp) files to Excel, PDF, a web page, CSV and Project XML, without Microsoft Project.

Each .mpp gets its own folder in the output folder:
  <name>/<name>.html    opens in any browser: task list with a Gantt chart, search, filters, task details
  <name>/<name>.xlsx    Excel or Google Sheets: Tasks, Resources and Assignments sheets with real dates
  <name>/<name>.pdf     Gantt chart ready to print or share
Optional: csv (tasks, resources and assignments), xml (opens in Project, ProjectLibre and most planners),
md (Markdown task list) and json. A conversion-report.csv lists every file and anything that went wrong.

Examples:
  python3 convert.py plan.mpp -o converted
  python3 convert.py ~/Documents/Projects -o converted --to xlsx,pdf      # a whole folder
  python3 convert.py plans.zip -o converted --to all --paper a3

Exit code: 0 when every file converted, 1 when none did or the input/output is wrong, 2 for a mistyped option,
3 when some did and some didn't. Markdown summary by default, JSON with --json.
"""
import argparse
import csv
import datetime as dt
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ganttpdf  # noqa: E402
import htmlout  # noqa: E402
import mppkit  # noqa: E402
import schedule  # noqa: E402
import xlsxout  # noqa: E402
import xmlout  # noqa: E402

FORMATS = ["html", "xlsx", "pdf", "csv", "xml", "md", "json"]
DEFAULT = ["html", "xlsx", "pdf"]
ALIASES = {"excel": "xlsx", "xls": "xlsx", "markdown": "md", "htm": "html", "web": "html", "mspdi": "xml", "gantt": "pdf"}


def parse_formats(value):
    if value.strip().lower() == "all":
        return list(FORMATS)
    out = []
    for part in value.split(","):
        f = part.strip().lower().lstrip(".")
        f = ALIASES.get(f, f)
        if f and f not in FORMATS:
            raise argparse.ArgumentTypeError("unknown format %r (choose from %s, or all)" % (part, ", ".join(FORMATS)))
        if f and f not in out:
            out.append(f)
    if not out:
        raise argparse.ArgumentTypeError("no formats given")
    return out


def _csv(path, heads, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:  # the BOM makes Excel read accents correctly
        w = csv.writer(fh)
        for r in [heads] + rows:
            cells = [schedule.cell(c) for c in r]
            # a leading = + - @ would run as a formula when the CSV is opened in a spreadsheet
            w.writerow(["'" + s if isinstance(c, str) and s[:1] in ("=", "+", "-", "@") else s
                        for c, s in zip(r, cells)])


def _md_cell(v):
    return schedule.cell(v).replace("|", "\\|").replace("\n", " ")


def markdown(v, title):
    p = v.p
    s, f = v.span()
    tot = v.totals()
    out = ["# %s" % title, "", "%s to %s, %d tasks, %d%% complete" % (
        schedule.day(s) or "?", schedule.day(f) or "?", tot["tasks"], tot["percent_complete"]), "",
        "| ID | Task | Duration | Start | Finish | % | After | Resources |", "|---:|---|---|---|---|---:|---|---|"]
    for t in v.tasks:
        name = "&nbsp;" * 4 * (max(t.level, 1) - 1) + ("**%s**" % _md_cell(t.name) if t.summary and t.name else _md_cell(t.name))
        out.append("| %s | %s | %s | %s | %s | %d | %s | %s |" % (
            t.id, name, schedule.duration(p, t.duration, t.units), schedule.day(t.start), schedule.day(t.finish),
            t.percent, v.links(t), _md_cell(v.who(t))))
    notes = [t for t in v.tasks if t.notes]
    if notes:
        out += ["", "## Notes", ""]
        out += ["- **%s %s:** %s" % (t.id, _md_cell(t.name), " ".join(t.notes.split())) for t in notes]
    return "\n".join(out) + "\n"


def as_json(v, title, source):
    def table(heads, rows):
        return [{h: (c.isoformat() if isinstance(c, dt.datetime) else c) for h, c in zip(heads, r)} for r in rows]
    p = v.p
    s, f = v.span()
    return {"title": title, "source": source, "format": p.fmt, "author": p.author, "start": schedule.day(s),
            "finish": schedule.day(f), "currency": p.currency, "warnings": p.warnings, "totals": v.totals(), "tasks": table(*v.task_table()),
            "resources": table(*v.resource_table()), "assignments": table(*v.assignment_table()),
            "calendars": [{"name": c.name, "resource": v.res[c.resource_uid].name if c.resource_uid else None,
                           "week": schedule.week_words(c.days) if c.resource_uid is None else None,
                           "exceptions": len(c.exceptions)} for c in p.calendars]}


def make_pdf(v, title, source, path, paper):
    """Returns a note, or "". Text the built-in font can't write goes through a browser when one is installed."""
    pdf = ganttpdf.GanttPDF(v, title, paper)
    if not pdf.unprintable:
        pdf.save(path)
        return ""
    browser = mppkit.find_browser()
    if browser:
        with tempfile.TemporaryDirectory() as tmp:
            page = os.path.join(tmp, "print.html")
            with open(page, "w", encoding="utf-8") as fh:
                fh.write(htmlout.render(v, title, source, printing=True))
            if mppkit.browser_pdf(browser, page, path):
                return "PDF printed with a browser because of non-Western characters"
    pdf.save(path)
    return ("%d characters outside Western European text show as ? in the PDF; print the .html from a browser instead"
            % pdf.unprintable)


def outputs(stem, formats):
    names = [stem + "." + f for f in formats if f != "csv"]
    if "csv" in formats:
        names += [stem + "-tasks.csv", stem + "-resources.csv", stem + "-assignments.csv"]
    return names


def convert_one(src, outdir, stem, formats, paper):
    row = {"file": src.label, "status": "failed", "folder": "", "format": "", "tasks": None, "resources": None,
           "start": "", "finish": "", "written": [], "notes": ""}
    p, err = mppkit.load(src)
    if err:
        row["notes"] = err
        return row
    v = schedule.View(p)
    folder = os.path.join(outdir, stem)
    os.makedirs(folder, exist_ok=True)
    file_title = os.path.splitext(os.path.basename(src.label))[0]
    title = p.title or (v.root.name if v.root and v.root.name else "") or file_title
    notes = list(p.warnings)
    if not v.tasks:
        notes.append("the file has no tasks in it")
    s, f = v.span()
    done = []

    def path(suffix):
        done.append(stem + suffix)
        return os.path.join(folder, stem + suffix)

    def text(suffix, content):
        with open(path(suffix), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
    source = os.path.basename(src.label)
    for fmt in formats:
        if fmt == "html":
            text(".html", htmlout.render(v, title, source))
        elif fmt == "xlsx":
            th, tr = v.task_table()
            rh, rr = v.resource_table()
            ah, ar = v.assignment_table()
            xlsxout.write(path(".xlsx"), [
                ("Tasks", th, tr, [max(t.level - 1, 0) for t in v.tasks], [t.summary for t in v.tasks]),
                ("Resources", rh, rr, None, None), ("Assignments", ah, ar, None, None)])
        elif fmt == "pdf":
            note = make_pdf(v, title, source, path(".pdf"), paper)
            if note:
                notes.append(note)
        elif fmt == "csv":
            for name, table in (("tasks", v.task_table()), ("resources", v.resource_table()),
                                ("assignments", v.assignment_table())):
                _csv(path("-%s.csv" % name), *table)
        elif fmt == "xml":
            text(".xml", xmlout.render(p))
        elif fmt == "md":
            text(".md", markdown(v, title))
        else:
            text(".json", json.dumps(as_json(v, title, source), ensure_ascii=False, indent=1))
    row.update(status="ok", folder=stem, format=p.fmt, tasks=len(v.tasks), resources=len(p.resources),
               start=schedule.day(s), finish=schedule.day(f), written=done, notes="; ".join(notes))
    return row


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", metavar="INPUT", help=".mpp or .mpt files, folders, or .zip files of them")
    ap.add_argument("-o", "--out", required=True, help="output folder (created if needed)")
    ap.add_argument("--to", type=parse_formats, default=DEFAULT, metavar="LIST",
                    help="comma list from %s, or all (default %s)" % (",".join(FORMATS), ",".join(DEFAULT)))
    ap.add_argument("--paper", choices=sorted(ganttpdf.PAPER), default="letter", help="PDF paper size, landscape")
    ap.add_argument("--no-recursive", action="store_true", help="only the top level of folders")
    ap.add_argument("--overwrite", action="store_true", help="replace files this tool made earlier with the same names")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    a = ap.parse_args(argv)
    try:
        sources, skipped = mppkit.collect(a.inputs, recursive=not a.no_recursive)
    except mppkit.InputError as e:
        print("Error: %s" % e, file=sys.stderr)
        return 1
    if not sources:
        print("Error: nothing to convert: %s" % "; ".join(skipped), file=sys.stderr)
        return 1
    if os.path.exists(a.out) and not os.path.isdir(a.out):
        print("Error: %s is a file; -o needs a folder" % a.out, file=sys.stderr)
        return 1
    used = set()
    stems = [mppkit.safe_stem(s.label, used) for s in sources]
    if not a.overwrite:
        clash = [os.path.join(st, n) for st in stems for n in outputs(st, a.to)
                 if os.path.exists(os.path.join(a.out, st, n))]
        if clash:
            print("Error: %s already has %s; pick another -o or add --overwrite" % (a.out, clash[0]), file=sys.stderr)
            return 1
    try:
        os.makedirs(a.out, exist_ok=True)
        rows = [convert_one(s, a.out, st, a.to, a.paper) for s, st in zip(sources, stems)]
        report = os.path.join(a.out, "conversion-report.csv")
        _csv(report, ["file", "status", "folder", "format", "tasks", "resources", "start", "finish", "written", "notes"],
             [[r[k] if k != "written" else ", ".join(r[k]) for k in r] for r in rows])
    except OSError as e:
        print("Error: couldn't write to %s (%s)" % (a.out, e.strerror or e), file=sys.stderr)
        return 1
    ok = [r for r in rows if r["status"] == "ok"]
    if a.json:
        print(json.dumps({"converted": len(ok), "failed": len(rows) - len(ok), "output": a.out, "files": rows,
                          "skipped": skipped}, ensure_ascii=False, indent=1))
    else:
        print("# Converted %d of %d Project files" % (len(ok), len(rows)))
        print("\nOutput folder: %s\n" % a.out)
        for r in rows:
            if r["status"] == "ok":
                print("- **%s**: %d tasks, %d resources, %s to %s" % (
                    r["file"], r["tasks"], r["resources"], r["start"] or "?", r["finish"] or "?"))
                print("  - in `%s/`: %s" % (r["folder"], ", ".join(r["written"])))
                if r["notes"]:
                    print("  - Note: %s" % r["notes"])
            else:
                print("- **%s**: not converted, %s" % (r["file"], r["notes"]))
        for s in skipped:
            print("- Skipped: %s" % s)
        print("\nFull list: %s" % report)
    return 0 if len(ok) == len(rows) else 3 if ok else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
