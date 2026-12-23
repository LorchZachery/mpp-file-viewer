"""The .mpp reader, on real files from Project 365 and on small files in the older layouts."""
import datetime as dt
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "skills", "mpp-file-viewer", "scripts"))
sys.path.insert(0, HERE)
import make_mpp  # noqa: E402
import mppread  # noqa: E402
import schedule  # noqa: E402

D = dt.datetime


def fx(name):
    with open(os.path.join(HERE, "fixtures", name), "rb") as fh:
        return fh.read()


TASKS = [
    dict(uid=0, id=0, name="Shed", level=0, start=D(2004, 3, 1, 8), finish=D(2004, 3, 12, 17), days=10),
    dict(uid=1, id=1, name="Build", level=1, start=D(2004, 3, 1, 8), finish=D(2004, 3, 9, 17), days=7),
    dict(uid=2, id=2, name="Dig \u017bwir", level=2, start=D(2004, 3, 1, 8), finish=D(2004, 3, 3, 17), days=3, pct=50,
         texts={51: "North lot"}),
    dict(uid=3, id=3, name="Old idea", level=2, start=D(2004, 3, 1, 8), finish=D(2004, 3, 1, 17), deleted=True),
    dict(uid=4, id=3, name="Pour", level=2, start=D(2004, 3, 5, 8), finish=D(2004, 3, 9, 17), days=3, bits=[19]),
    dict(uid=5, id=4, name="Done", level=1, start=D(2004, 3, 9, 17), finish=D(2004, 3, 9, 17), days=0, bits=[24]),
]


class OldFormats(unittest.TestCase):
    def both(self):
        for v in ("9", "12"):
            data = make_mpp.plan(v, TASKS, [dict(uid=1, id=1, name="Ann"), dict(uid=2, id=2, name="Permit", kind="Cost")],
                                 [(2, 1, 50, 12)], [(2, 4, 1, 1), (4, 5, 1, 0)])
            yield v, mppread.load(data)

    def test_tasks_links_and_people(self):
        for v, p in self.both():
            with self.subTest(v):
                self.assertEqual(p.fmt, "MPP" + v)
                self.assertEqual([t.name for t in p.tasks], ["Shed", "Build", "Dig \u017bwir", "Pour", "Done"])
                view = schedule.View(p)
                dig, pour, done = view.tasks[1:]
                self.assertEqual((dig.start, dig.finish, dig.percent), (D(2004, 3, 1, 8), D(2004, 3, 3, 17), 50))
                self.assertEqual(schedule.duration(p, dig.duration, dig.units), "3 days")
                self.assertEqual((view.links(pour), view.links(done), view.links(dig, True)), ("2FS+1d", "3", "3FS+1d"))
                self.assertEqual(view.who(dig), "Ann[50%]")
                self.assertEqual(schedule.hours(dig.resources[0].work), 12)
                self.assertEqual([t.outline for t in view.tasks], ["1", "1.1", "1.2", "2"])
                self.assertTrue(view.tasks[0].summary and pour.critical and done.milestone and not dig.critical)

    def test_deleted_tasks_stay_out(self):
        for v, p in self.both():
            self.assertNotIn("Old idea", [t.name for t in p.tasks], v)

    def test_custom_text_column(self):
        for v, p in self.both():
            self.assertEqual(p.tasks[2].custom, {"Text1": "North lot"}, v)

    def test_cost_resource_in_2007(self):
        p = dict(self.both())["12"]
        self.assertEqual({r.name: r.type for r in p.resources}["Permit"], "Cost")

    def test_password(self):
        with self.assertRaisesRegex(mppread.MppError, "password"):
            mppread.load(make_mpp.plan("9", TASKS, password=True))


class Project365(unittest.TestCase):
    def test_tracking_file(self):
        p = mppread.load(fx("export-import-tracking.mpp"))
        v = schedule.View(p)
        t = {x.id: x for x in p.tasks}
        self.assertEqual((len(v.tasks), len(p.resources), len(p.assignments), len(p.links)), (44, 12, 55, 36))
        self.assertEqual(t[12].name, "Initial team meeting")
        self.assertEqual(v.links(t[12]), "10FF, 11FF")
        self.assertEqual(v.links(t[11]), "10SS")
        self.assertEqual((t[5].start, t[5].finish), (D(2026, 3, 6, 8), D(2026, 3, 6, 16)))
        self.assertEqual(t[5].baseline_start, D(2026, 3, 6, 8))
        self.assertEqual({r.name: r.type for r in p.resources}["Server hosting"], "Cost")
        self.assertEqual({r.name: r.type for r in p.resources}["Training materials"], "Material")
        self.assertEqual(schedule.rate(p, p.resources[0]), "z\u014280/h")
        tot = v.totals()
        self.assertEqual((tot["cost"], tot["work_hours"], tot["percent_complete"]), (190960.0, 2888.0, 37))

    def test_calendar_with_holidays(self):
        p = mppread.load(fx("wbs-practice.mpp"))
        c = next(c for c in p.calendars if c.name == p.calendar)
        self.assertEqual(schedule.week_words(c.days), "Mon-Fri 09:00-17:00")
        self.assertIn(("Easter Holidays", dt.date(2026, 4, 2), dt.date(2026, 4, 7)),
                      [(e.name, e.start, e.finish) for e in c.exceptions])

    def test_repeating_exceptions_in_words(self):
        def words(kind, *rule):
            return mppread.exception_rule(mppread.Row(kind=kind, rule=bytes(rule + (0,) * (4 - len(rule)))))
        self.assertEqual(words(3, 4, 4, 4), "last Monday of May")
        self.assertEqual(words(2, 6, 4), "July 4 every year")
        self.assertEqual(words(6, 0x20, 0, 1), "Friday every week")
        self.assertEqual(words(5, 0, 9, 7), "first Saturday of every 7 months")
        self.assertEqual(words(4, 12, 1, 1), "day 12 of every month")
        self.assertEqual(words(7, 3), "every 3 days")
        self.assertEqual(words(1), "")


class SecondMeta(unittest.TestCase):
    def test_item_size_comes_from_the_offsets_not_the_stream_length(self):
        """Files saved over and over keep leftovers, so length / count gives the wrong size."""
        items = b"".join(struct.pack("<II", 0, 64 * i) + b"\x44" * 88 for i in range(9))
        raw = struct.pack("<IIII", mppread.MAGIC, 0, 9, 0) + items + b"\x07" * 700
        got = mppread._meta(raw, None, 64 * 9)
        self.assertEqual((len(got), {len(x) for x in got}), (9, {96}))


class NotProjects(unittest.TestCase):
    def test_plain_reasons(self):
        for data, words in ((b"", "empty"), (b"PK\x03\x04", "zip"), (b"%PDF-1.7", "PDF"), (b"MPX,Microsoft", "MPX"),
                            (b"<?xml version='1.0'?><Project/>", "XML"), (b"<!DOCTYPE html><html>", "web page"),
                            (b"hello", "not a Microsoft Project file"),
                            (make_mpp.ole({"WordDocument": b"x"}), "Word"),
                            (make_mpp.ole({"   1/TBkndTask/x": b"x", "Props": b"x"}), "Project 98"),
                            (make_mpp.ole({"Other": b"x"}), "no project in it")):
            with self.assertRaisesRegex(mppread.MppError, words):
                mppread.load(data)

    def test_damaged_files_never_crash(self):
        import mppkit
        data = fx("wbs-practice.mpp")
        for n in range(1, 40):
            cut = data[:len(data) * n // 40]
            p, err = mppkit.load(mppkit.Source("x.mpp", lambda d=cut: d))
            self.assertTrue(p or err)
        broken = bytearray(data)
        for i in range(3000, len(broken), 997):
            broken[i] ^= 0xFF
        p, err = mppkit.load(mppkit.Source("x.mpp", lambda: bytes(broken)))
        self.assertTrue(p or err)

    def test_a_cut_short_file_says_so(self):
        """Its links and holidays sit near the end: they used to vanish without a word."""
        data = fx("wbs-practice.mpp")
        whole, cut = mppread.load(data), mppread.load(data[:len(data) * 39 // 40])
        self.assertEqual((len(whole.links), whole.warnings), (2, []))
        self.assertEqual((len(cut.tasks), len(cut.links)), (len(whole.tasks), 0))
        self.assertIn("part of the file is missing", cut.warnings[0])
        data = fx("export-import-dependencies.mpp")
        with self.assertRaisesRegex(mppread.MppError, "damaged or cut short"):
            mppread.load(data[:len(data) * 34 // 40])


class CustomColumns(unittest.TestCase):
    def test_a_renamed_column_never_replaces_a_real_one(self):
        p = mppread.load(make_mpp.plan("12", TASKS))
        for name in ("Start", "Unique ID"):
            p.names["task"]["Text1"] = name
            heads, rows = schedule.View(p).task_table()
            self.assertEqual(len(set(heads)), len(heads))
            row = dict(zip(heads, rows[1]))
            self.assertEqual((row["Start"], row["Unique ID"], row[name + " (Text1)"]), (D(2004, 3, 1, 8), 2, "North lot"))


class Notes(unittest.TestCase):
    def test_rtf(self):
        raw = rb"{\rtf1\ansi\ansicpg1252{\fonttbl{\f0\fnil Arial;}}\f0 Caf\'e9 \b bold\b0\par Next \u8364? line\par}"
        self.assertEqual(mppread.rtf_text(raw), "Caf\u00e9 bold\nNext \u20ac line")


if __name__ == "__main__":
    unittest.main()
