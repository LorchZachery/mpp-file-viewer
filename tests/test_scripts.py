"""info.py and convert.py end to end, on real Project files."""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from xml.dom import minidom

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "skills", "mpp-file-viewer", "scripts")
sys.path.insert(0, HERE)
sys.path.insert(0, SCRIPTS)
import convert  # noqa: E402
import make_mpp  # noqa: E402
import mppkit  # noqa: E402
import schedule  # noqa: E402
import test_reader  # noqa: E402
import xlsxout  # noqa: E402
import xmlout  # noqa: E402
import mppread  # noqa: E402

TRACK = os.path.join(HERE, "fixtures", "export-import-tracking.mpp")
WBS = os.path.join(HERE, "fixtures", "wbs-practice.mpp")
NO_BROWSER = {"MPP_VIEWER_BROWSER": "/nonexistent/browser"}


def run(script, *args, env=None):
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args), capture_output=True,
                       encoding="utf-8", env={**os.environ, **(env or {})}, timeout=120)
    return p.returncode, p.stdout, p.stderr


def pdf_text(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    out = []
    for m in re.finditer(rb"stream\n(.*?)\nendstream", raw, re.S):
        out.append(zlib.decompress(m.group(1)).decode("latin-1"))
    return out


class Info(unittest.TestCase):
    def test_summary(self):
        code, out, err = run("info.py", TRACK)
        self.assertEqual(code, 0, err)
        for s in ("Tasks: 44 (12 summary, 7 milestones, 10 on the critical path)", "37% complete; 14 done, 2 in progress",
                  "2,888 hours, cost: z\u0142190,960.00", "Export_Import_2026/2027 (project default): Mon-Fri 08:00-16:00"):
            self.assertIn(s, out)

    def ids(self, *args):
        code, out, err = run("info.py", TRACK, "--json", *args)
        self.assertEqual(code, 0, err)
        return [t["id"] for t in json.loads(out)["files"][0]["tasks"]]

    def test_filters(self):
        self.assertEqual(self.ids("--find", "team meeting"), [12])
        self.assertEqual(self.ids("--who", "devops", "--to", "2026-03-31"), [11, 12])
        self.assertIn(24, self.ids("--milestones"))
        self.assertEqual(len(self.ids("--milestones")), 7)
        self.assertEqual(len(self.ids("--critical")), 10)
        self.assertEqual(len(self.ids("--tasks")), 44)
        self.assertEqual(self.ids("--late", "--as-of", "2026-05-25"), [21, 22, 24])
        self.assertEqual(self.ids("--from", "2026-03-04", "--to", "2026-03-06"), [4, 5])

    def test_one_task_in_full(self):
        code, out, _ = run("info.py", TRACK, "--id", "5")
        self.assertEqual(code, 0)
        self.assertIn("- Predecessors: 3, 4", out)
        self.assertIn("- Under: PREPARATORY PHASE > System requirements analysis", out)
        self.assertIn("No task has that ID", run("info.py", TRACK, "--id", "999")[1])

    def test_a_negative_limit_means_all(self):
        out = run("info.py", TRACK, "--tasks", "--limit", "-1")[1]
        self.assertEqual(out, run("info.py", TRACK, "--tasks", "--limit", "0")[1])

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.mpp")
            with open(bad, "w") as fh:
                fh.write("#pragma once\nmodule;\n")
            code, out, _ = run("info.py", WBS, bad)
            self.assertEqual(code, 3)
            self.assertIn("not a Microsoft Project file", out)
            self.assertEqual(run("info.py", bad)[0], 1)
            self.assertEqual(run("info.py", os.path.join(tmp, "none.mpp"))[0], 1)
            self.assertEqual(run("info.py", WBS, "--from", "March")[0], 2)


class Convert(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = os.path.join(self.tmp.name, "out")

    def convert(self, *args, env=NO_BROWSER):
        code, out, err = run("convert.py", *args, "-o", self.out, "--json", env=env)
        return code, (json.loads(out) if out.startswith("{") else out), err

    def path(self, *parts):
        return os.path.join(self.out, *parts)

    def test_everything(self):
        code, rep, err = self.convert(TRACK, "--to", "all")
        self.assertEqual(code, 0, err)
        d = "export-import-tracking"
        self.assertEqual(sorted(rep["files"][0]["written"]), sorted(os.listdir(self.path(d))))
        with open(self.path(d, d + "-tasks.csv"), encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), 44)
        self.assertEqual((rows[4]["Start"], rows[4]["Predecessors"], rows[4]["Baseline Start"]),
                         ("2026-03-06 08:00", "3, 4", "2026-03-06 08:00"))
        with zipfile.ZipFile(self.path(d, d + ".xlsx")) as z:
            for n in z.namelist():
                minidom.parseString(z.read(n))
            sheet = z.read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("Technical specifications document", sheet)
        self.assertIn('<v>46087.3333333333</v>', sheet)  # 2026-03-06 08:00 as a real Excel date
        self.assertIn('outlineLevel="2"', sheet)
        with open(self.path(d, d + ".json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["totals"]["links"], 36)
        with open(self.path(d, d + ".md"), encoding="utf-8") as fh:
            self.assertIn("**PREPARATORY PHASE**", fh.read())

    def test_pdf_has_every_task_and_the_pages_add_up(self):
        self.convert(TRACK, "--to", "pdf")
        pages = pdf_text(self.path("export-import-tracking", "export-import-tracking.pdf"))
        self.assertEqual(len(pages), 2)
        self.assertIn("Page 2 of 2", pages[1])
        text = "".join(pages)
        for s in ("Initial team meeting", "CONTROL POINT - Platform", "Market research Europe-Asia routes"):
            self.assertIn(s, text)

    def test_late_means_the_same_as_in_info(self):
        with open(os.path.join(SCRIPTS, "viewer.html"), encoding="utf-8") as fh:
            late = re.search(r'filt==="late"&&!\((.*?)\)\)return', fh.read()).group(1)
        self.assertIn("&&t.a", late)  # not tasks that are switched off
        self.assertIn("Math.floor(today/DAY)*DAY", late)  # not tasks due today

    def test_html_is_self_contained_and_safe(self):
        nasty = [dict(uid=1, id=1, name="</script><script>alert(1)</script>", level=1, start=test_reader.D(2026, 1, 5, 8),
                      finish=test_reader.D(2026, 1, 6, 17))]
        src = os.path.join(self.tmp.name, "x.mpp")
        with open(src, "wb") as fh:
            fh.write(make_mpp.plan("12", nasty))
        code, _rep, err = self.convert(src, "--to", "html,csv")
        self.assertEqual(code, 0, err)
        with open(self.path("x", "x.html"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertNotIn("<script>alert", page)
        self.assertIn("default-src 'none'", page)
        self.assertNotRegex(page, r'(src|href)="https?:')
        data = json.loads(re.search(r'type="application/json">(.*?)</script>', page, re.S).group(1))
        self.assertEqual(data["tasks"][0]["n"], nasty[0]["name"])

    def test_csv_cells_cannot_run_as_formulas(self):
        t = [dict(uid=1, id=1, name="=1+1", level=1, start=test_reader.D(2026, 1, 5, 8), finish=test_reader.D(2026, 1, 6, 17))]
        src = os.path.join(self.tmp.name, "f.mpp")
        with open(src, "wb") as fh:
            fh.write(make_mpp.plan("9", t))
        self.convert(src, "--to", "csv")
        with open(self.path("f", "f-tasks.csv"), encoding="utf-8-sig") as fh:
            self.assertIn("'=1+1", fh.read())

    def test_excel_headers_are_cleaned_too(self):
        path = os.path.join(self.tmp.name, "h.xlsx")
        xlsxout.write(path, [("Tasks", ["Bad\x02Name"], [["v"]], None, None)])
        with zipfile.ZipFile(path) as z:
            self.assertIn("BadName", minidom.parseString(z.read("xl/worksheets/sheet1.xml")).toxml())

    def test_csv_headers_cannot_run_as_formulas(self):
        path = os.path.join(self.tmp.name, "h.csv")
        convert._csv(path, ["ID", "=1+1"], [[1, -5]])
        with open(path, encoding="utf-8-sig") as fh:
            self.assertEqual(fh.read().split(), ["ID,'=1+1", "1,-5"])

    def test_an_old_pdf_is_not_taken_for_a_new_one(self):
        old = os.path.join(self.tmp.name, "old.pdf")
        with open(old, "wb") as fh:
            fh.write(b"%PDF old")
        self.assertFalse(mppkit.browser_pdf(sys.executable, "page.html", old))  # python is a browser that always fails

    def test_one_bad_file_does_not_stop_the_others(self):
        src = os.path.join(self.tmp.name, "in")
        os.makedirs(src)
        zipped = os.path.join(src, "plans.zip")
        with zipfile.ZipFile(zipped, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(WBS, "bad.mpp")
            z.write(WBS, "good.mpp")
            at = z.getinfo("bad.mpp").header_offset + 30 + len("bad.mpp")
        with open(zipped, "r+b") as fh:
            fh.seek(at)
            fh.write(b"\xff" * 40)
        want = 1
        try:
            os.symlink(os.path.join(src, "gone"), os.path.join(src, "link.mpp"))
            want = 2
        except OSError:
            pass  # Windows allows links only to some users
        code, rep, err = self.convert(src, "--to", "md")
        self.assertEqual((code, err), (3, ""))
        self.assertEqual((rep["converted"], rep["failed"]), (1, want))

    def test_non_western_names_without_a_browser_are_reported(self):
        t = [dict(uid=1, id=1, name="\u0417\u0430\u0434\u0430\u0447\u0430", level=1, start=test_reader.D(2026, 1, 5, 8),
                  finish=test_reader.D(2026, 1, 6, 17))]
        src = os.path.join(self.tmp.name, "ru.mpp")
        with open(src, "wb") as fh:
            fh.write(make_mpp.plan("12", t))
        _c, rep, _e = self.convert(src, "--to", "pdf")
        self.assertIn("6 characters outside Western European text", rep["files"][0]["notes"])

    def test_empty_plan(self):
        src = os.path.join(self.tmp.name, "empty.mpp")
        with open(src, "wb") as fh:
            fh.write(make_mpp.plan("12", [dict(uid=0, id=0, name="Nothing", level=0, start=test_reader.D(2026, 1, 5, 8),
                                               finish=test_reader.D(2026, 1, 5, 8), days=0)]))
        code, rep, err = self.convert(src, "--to", "all")
        self.assertEqual(code, 0, err)
        self.assertIn("no tasks", rep["files"][0]["notes"])

    def test_folder_zip_and_failures(self):
        src = os.path.join(self.tmp.name, "in", "sub")
        os.makedirs(src)
        with zipfile.ZipFile(os.path.join(src, "plans.zip"), "w") as z:
            z.write(WBS, "2026/plan.mpp")
        with open(os.path.join(src, "plan.mpp"), "wb") as fh:
            fh.write(b"PK\x03\x04junk")
        code, rep, _ = self.convert(os.path.join(self.tmp.name, "in"), "--to", "csv")
        self.assertEqual((code, rep["converted"], rep["failed"]), (3, 1, 1))
        with open(self.path("conversion-report.csv"), encoding="utf-8-sig") as fh:
            self.assertIn("zip-based", fh.read())

    def test_overwrite_is_asked_for(self):
        self.assertEqual(self.convert(WBS, "--to", "md")[0], 0)
        code, _out, err = self.convert(WBS, "--to", "md")
        self.assertEqual(code, 1)
        self.assertIn("--overwrite", err)
        self.assertEqual(self.convert(WBS, "--to", "md", "--overwrite")[0], 0)
        self.assertEqual(self.convert(WBS, "--to", "csv")[0], 0)  # other formats can join the same folder


class ProjectXml(unittest.TestCase):
    def test_structure(self):
        with open(TRACK, "rb") as fh:
            p = mppread.load(fh.read())
        doc = minidom.parseString(xmlout.render(p).encode("utf-8"))

        def val(node, tag):
            e = node.getElementsByTagName(tag)
            return e[0].firstChild.data if e and e[0].firstChild else None
        tasks = {val(t, "ID"): t for t in doc.getElementsByTagName("Task")}
        self.assertEqual(len(tasks), 45)  # with the project summary row
        five = tasks["5"]
        self.assertEqual((val(five, "Start"), val(five, "Duration"), val(five, "PercentComplete")),
                         ("2026-03-06T08:00:00", "PT8H0M0S", "100"))
        self.assertEqual([val(x, "Type") for x in tasks["12"].getElementsByTagName("PredecessorLink")], ["0", "0"])
        self.assertEqual(len(doc.getElementsByTagName("Assignment")), 55)
        cal = [c for c in doc.getElementsByTagName("Calendar") if val(c, "Name") == "Export_Import_2026/2027"][0]
        self.assertEqual(len(cal.getElementsByTagName("Exception")), 20)
        self.assertEqual(schedule.View(p).totals()["cost"], float(val(tasks["0"], "Cost")) / 100)


if __name__ == "__main__":
    unittest.main()
