"""The schedule as a PDF: task list on the left, Gantt bars on the right, as many pages as it needs.

Standard library only. Uses the built-in Helvetica font, so it covers Western European text; other characters print
as "?" and are counted so the caller can say so (or print the web page with a browser instead).
"""
import datetime as dt
import zlib

import schedule

PAPER = {"letter": (792, 612), "a4": (842, 595), "tabloid": (1224, 792), "a3": (1191, 842)}
_W = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + \
     [278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722,
      778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500,
      556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500,
      500, 500, 334, 260, 334, 584]
_SUBST = {"\u2212": "-", "\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u2192": "->", "\u200b": "", "\ufeff": "",
          "\u2264": "<=", "\u2265": ">=", "\u2009": " ", "\u202f": " ", "\t": " ", "\n": " ", "\r": " "}
BLUE, RED, GREY, DARK = "0.25 0.47 0.77", "0.80 0.25 0.22", "0.55 0.58 0.62", "0.17 0.20 0.25"
MARGIN, HEAD_H, FOOT_H = 30, 60, 16


def _width(s, size, bold=False):
    return sum(_W[ord(c) - 32] if 32 <= ord(c) <= 126 else 556 for c in s) * size / 1000 * (1.06 if bold else 1)


class _Page:
    def __init__(self, doc):
        self.doc, self.ops = doc, []

    def text(self, x, y, s, size=7.5, bold=False, color=DARK, right=None):
        if right is not None:
            x = right - _width(s, size, bold)
        out = bytearray()
        for ch in s:
            for c in _SUBST.get(ch, ch):
                try:
                    out += c.encode("cp1252")
                except UnicodeEncodeError:
                    self.doc.unprintable += 1
                    out += b"?"
        lit = "".join("\\%03o" % b if b < 32 or b > 126 or b in b"()\\" else chr(b) for b in out)
        self.ops.append("%s rg BT /F%d %s Tf %.2f %.2f Td (%s) Tj ET" % (color, 2 if bold else 1, size, x, y, lit))

    def box(self, x, y, w, h, color):
        self.ops.append("%s rg %.2f %.2f %.2f %.2f re f" % (color, x, y, w, h))

    def poly(self, pts, color):
        self.ops.append("%s rg %s h f" % (color, " ".join("%.2f %.2f %s" % (x, y, "l" if i else "m")
                                                         for i, (x, y) in enumerate(pts))))

    def line(self, x1, y1, x2, y2, color="0.86 0.88 0.90", width=0.4):
        self.ops.append("%s RG %.2f w %.2f %.2f m %.2f %.2f l S" % (color, width, x1, y1, x2, y2))


def _fit(s, size, width, bold=False):
    s = " ".join(s.split())
    if _width(s, size, bold) <= width:
        return s
    while s and _width(s + "...", size, bold) > width:
        s = s[:-max(1, len(s) // 12)]
    return s.rstrip() + "..."


def _ticks(start, end, width):
    """(minor ticks, major ticks) as (date, label), picked so labels don't run into each other."""
    days = max((end - start).days, 1)
    per_day = width / days
    d0 = start.date()

    def months(step):
        out, y, m = [], d0.year, (d0.month - 1) // step * step + 1
        while dt.date(y, m, 1) <= end.date():
            out.append(dt.date(y, m, 1))
            m += step
            if m > 12:
                y, m = y + 1, 1
        return out

    monday = d0 - dt.timedelta(days=d0.weekday())
    if per_day >= 11:
        minor = [(d0 + dt.timedelta(days=i), (d0 + dt.timedelta(days=i)).strftime("%d")) for i in range(days + 1)]
        major = [(monday + dt.timedelta(days=7 * i), (monday + dt.timedelta(days=7 * i)).strftime("%d %b %Y"))
                 for i in range(days // 7 + 2)]
    elif per_day * 7 >= 14:
        minor = [(monday + dt.timedelta(days=7 * i), (monday + dt.timedelta(days=7 * i)).strftime("%d"))
                 for i in range(days // 7 + 2)]
        major = [(d, d.strftime("%b %Y")) for d in months(1)]
    elif per_day * 30 >= 16:
        minor = [(d, d.strftime("%b")) for d in months(1)]
        major = [(d, d.strftime("%Y")) for d in months(12)]
    elif per_day * 91 >= 14:
        minor = [(d, "Q%d" % ((d.month + 2) // 3)) for d in months(3)]
        major = [(d, d.strftime("%Y")) for d in months(12)]
    else:
        minor, major = [], [(d, d.strftime("%Y")) for d in months(12)]
    return minor, major


class GanttPDF:
    def __init__(self, view, title, paper="letter"):
        self.unprintable = 0
        self.pages = []
        self.title = title
        self.pw, self.ph = PAPER[paper]
        self._draw(view)

    def _draw(self, v):
        rows = v.tasks
        size, row_h = 7.5, 13
        inner = self.pw - 2 * MARGIN
        deepest = max([t.level for t in rows] or [1])
        name_w = min(max([_width(t.name, size, t.summary) + 8 * (t.level - 1) for t in rows] or [80]) + 8, inner * 0.27)
        name_w = max(name_w, 90 + 4 * min(deepest, 6))
        cols = [("ID", 26), ("Task Name", name_w), ("Duration", 48), ("Start", 46), ("Finish", 46), ("%", 22)]
        table_w = sum(w for _h, w in cols)
        gx, gw = MARGIN + table_w + 6, inner - table_w - 6
        label_w = min(max([_width(v.who(t), 6.5) for t in rows] or [0]) + 6, gw * 0.22)
        start, finish = v.span()
        start = start or finish or dt.datetime(2000, 1, 1)
        finish = max(finish or start, start + dt.timedelta(days=5))
        start = dt.datetime.combine(start.date(), dt.time()) - dt.timedelta(days=1)
        seconds = (finish - start).total_seconds()

        def x_of(when):
            when = min(max(when, start), finish)
            return gx + (when - start).total_seconds() / seconds * (gw - label_w)

        minor, major = _ticks(start, finish, gw - label_w)
        per_page = int((self.ph - 2 * MARGIN - HEAD_H - FOOT_H) // row_h)
        chunks = [rows[i:i + per_page] for i in range(0, len(rows), per_page)] or [[]]
        s0, f0 = v.span()
        tot = v.totals()
        sub = "%s to %s   |   %d tasks   |   %d%% complete" % (
            schedule.day(s0) or "?", schedule.day(f0) or "?", tot["tasks"], tot["percent_complete"])
        for n, chunk in enumerate(chunks):
            pg = _Page(self)
            top = self.ph - MARGIN
            pg.text(MARGIN, top - 12, _fit(self.title, 13, inner * 0.6, True), 13, True)
            pg.text(0, top - 11, sub, 7.5, color=GREY, right=MARGIN + inner)
            y0 = top - HEAD_H
            pg.box(MARGIN, y0, inner, 28, "0.93 0.95 0.97")
            x = MARGIN
            for h, w in cols:
                pg.text(x + 3, y0 + 5, h, 7.5, True)
                x += w
            bottom = y0 - len(chunk) * row_h
            last = -99
            for d, label in minor:
                tx = x_of(dt.datetime.combine(d, dt.time()))
                if dt.datetime.combine(d, dt.time()) >= start:
                    pg.line(tx, bottom, tx, y0 + 13)
                    if tx - last > _width(label, 6.5) + 3 and tx + _width(label, 6.5) < MARGIN + inner:
                        pg.text(tx + 1.5, y0 + 4, label, 6.5, color=GREY)
                        last = tx
            last = -99
            for i, (d, label) in enumerate(major):
                at = dt.datetime.combine(d, dt.time())
                nxt = dt.datetime.combine(major[i + 1][0], dt.time()) if i + 1 < len(major) else finish
                if nxt <= start:
                    continue
                tx = x_of(at)
                pg.line(tx, bottom, tx, y0 + 28, "0.74 0.77 0.80")
                if tx - last > 4 and x_of(nxt) - tx > _width(label, 7, True) + 3:
                    pg.text(tx + 2, y0 + 17, label, 7, True)
                    last = tx + _width(label, 7, True)
            for i, t in enumerate(chunk):
                y = y0 - (i + 1) * row_h
                self._row(pg, v, t, y, row_h, size, cols, x_of, label_w)
                pg.line(MARGIN, y, MARGIN + inner, y)
            pg.text(MARGIN, MARGIN - 6, "Blue: task   Red: critical   Dark bar: summary   Diamond: milestone   "
                    "Grey line: baseline", 6.5, color=GREY)
            pg.text(0, MARGIN - 6, "Page %d of %d" % (n + 1, len(chunks)), 6.5, color=GREY, right=MARGIN + inner)
            self.pages.append("\n".join(pg.ops))

    def _row(self, pg, v, t, y, row_h, size, cols, x_of, label_w):
        base, x = y + 4, MARGIN
        ink = GREY if not t.active else DARK
        values = [str(t.id if t.id is not None else ""), None, schedule.duration(v.p, t.duration, t.units),
                  schedule.day(t.start), schedule.day(t.finish), str(t.percent)]
        for (_h, w), s in zip(cols, values):
            if s is None:
                ind = min(8 * (t.level - 1), w * 0.4) if t.level > 1 else 0
                s = _fit(t.name, size, w - ind - 6, t.summary)
                pg.text(x + 3 + ind, base, s, size, t.summary, ink)
            else:
                pg.text(x + 3, base, _fit(s, 7, w - 4), 7, t.summary, ink)
            x += w
        if not t.start or not t.finish:
            return
        a, b = x_of(t.start), x_of(t.finish)
        color = GREY if not t.active else RED if t.critical else BLUE
        mid = y + row_h / 2
        if t.baseline_start and t.baseline_finish:
            ba, bb = x_of(t.baseline_start), x_of(t.baseline_finish)
            pg.box(ba, y + 1, max(bb - ba, 1), 1.4, "0.70 0.73 0.77")
        if t.milestone and not t.summary:
            pg.poly([(b - 4, mid), (b, mid + 4), (b + 4, mid), (b, mid - 4)], DARK if t.active else GREY)
            b += 4
        elif t.summary:
            b = max(b, a + 2)
            pg.box(a, mid, b - a, 3, DARK)
            pg.poly([(a, mid + 3), (a, mid - 3), (min(a + 3, b), mid)], DARK)
            pg.poly([(b, mid + 3), (b, mid - 3), (max(b - 3, a), mid)], DARK)
        else:
            b = max(b, a + 1.5)
            pg.box(a, mid - 3, b - a, 6.5, color)
            if t.percent:
                pg.box(a, mid - 0.9, (b - a) * min(t.percent, 100) / 100, 1.8, "0.10 0.13 0.18")
        who = v.who(t)
        if who and not t.summary:
            room = min(label_w + x_of(dt.datetime.max) - b, self.pw - MARGIN - b) - 5
            if room > 12:
                pg.text(b + 4, base, _fit(who, 6.5, room), 6.5, color=GREY)

    def save(self, path):
        with open(path, "wb") as fh:
            fh.write(self.bytes())

    def bytes(self):
        objs = ["<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>".encode(),
                "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>".encode()]
        pages_id = 3 + 2 * len(self.pages)
        kids = []
        for ops in self.pages:
            z = zlib.compress(ops.encode("latin-1"), 6)
            objs.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(z) + z + b"\nendstream")
            objs.append(("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] /Resources << /Font << /F1 1 0 R /F2 2 0 R "
                         ">> >> /Contents %d 0 R >>" % (pages_id, self.pw, self.ph, len(objs))).encode())
            kids.append(len(objs))
        objs.append(("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % k for k in kids), len(kids))).encode())
        title = b"\xfe\xff" + self.title.encode("utf-16-be", "replace")
        objs.append(b"<< /Title <" + title.hex().encode() + b"> /Producer (Lorch Labs mpp-file-viewer) >>")
        objs.append(b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id)
        out, offs = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
        for i, b in enumerate(objs):
            offs.append(len(out))
            out += b"%d 0 obj\n" % (i + 1) + b + b"\nendobj\n"
        xref = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
        out += b"".join(b"%010d 00000 n \n" % o for o in offs)
        out += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
            len(objs) + 1, len(objs), len(objs) - 1, xref)
        return bytes(out)
