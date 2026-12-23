"""Read Microsoft Project .mpp files with the Python standard library.

Covers files saved by Project 2000 through 2024 and Microsoft 365 (the MPP9, MPP12 and MPP14 formats). Each file
carries its own field maps (which field sits at which byte), so nothing here depends on the exact version that saved it.
Only Project 2000 files lack the maps; for those the Project 2002 layout is used.

Format notes come from the MIT-licensed pymppwriter project (see NOTICE.md) and from comparing files.
This module only reads bytes. Missing or damaged parts become warnings, never crashes.
"""
import datetime as dt
import re
import struct

from fieldids import CUSTOM, DEFAULT_MAPS
from ole import OLE_MAGIC, Ole, OleError

EPOCH = dt.datetime(1983, 12, 31)
TASK_HI, RSC_HI, ASN_HI = 0x0B40, 0x0C40, 0x0F40
MAGIC = 0xFADFADBA
UNSET = -1e-6

LINK_TYPES = {0: "FF", 1: "FS", 2: "SF", 3: "SS"}
CONSTRAINTS = {0: "As Soon As Possible", 1: "As Late As Possible", 2: "Must Start On", 3: "Must Finish On",
               4: "Start No Earlier Than", 5: "Start No Later Than", 6: "Finish No Earlier Than",
               7: "Finish No Later Than"}
# Unit codes: odd = working time, even = elapsed time.
UNITS = {3: "min", 4: "emin", 5: "h", 6: "eh", 7: "d", 8: "ed", 9: "w", 10: "ew", 11: "mo", 12: "emo", 19: "%", 20: "e%"}
ESTIMATED = 0x20


class MppError(Exception):
    """The file can't be read as a Project file; the message says why in plain words."""


def sniff_reason(data):
    """Why bytes that aren't an OLE2 file can't be an .mpp, in plain words."""
    head = data[:16]
    text = data[:2048].lstrip(b"\xef\xbb\xbf").lstrip()
    if not data:
        return "the file is empty (0 bytes); it may not have finished copying or downloading"
    if head.startswith(b"PK"):
        return "it is a zip-based file (a .zip, .xlsx or .pod), not a Project .mpp file"
    if head.startswith(b"%PDF"):
        return "it is already a PDF"
    if text.startswith(b"MPX"):
        return "it is an old MPX text file, not an .mpp"
    if text.startswith(b"<?xml") or text.startswith(b"<Project"):
        return "it is already an XML file (Project, ProjectLibre and Excel open Project XML directly)"
    if b"<html" in text.lower():
        return "it is a web page (often a sign-in or download page saved by mistake), not a Project file"
    return "it is not a Microsoft Project file, or it is damaged or cut short"


# ---------------------------------------------------------------- small values

def _u16(b, o):
    return struct.unpack_from("<H", b, o)[0] if 0 <= o and o + 2 <= len(b) else None


def _i32(b, o):
    return struct.unpack_from("<i", b, o)[0] if 0 <= o and o + 4 <= len(b) else None


def _u32(b, o):
    return struct.unpack_from("<I", b, o)[0] if 0 <= o and o + 4 <= len(b) else None


def _f64(b, o):
    if not (0 <= o and o + 8 <= len(b)):
        return None
    v = struct.unpack_from("<d", b, o)[0]
    return v if v == v and abs(v) < 1e300 and v != UNSET else None


def _when(b, o=0):
    """4-byte timestamp: tenths of a minute, then days since 1983-12-31."""
    if b is None or o + 4 > len(b):
        return None
    t, days = struct.unpack_from("<HH", b, o)
    if days <= 1 or days == 0xFFFF:
        return None
    return EPOCH + dt.timedelta(days=days, seconds=6 * (0 if t == 0xFFFF else t))


def _utf16(b):
    if not b:
        return ""
    end = len(b) - len(b) % 2
    for i in range(0, end, 2):
        if b[i] == 0 and b[i + 1] == 0:
            end = i
            break
    return b[:end].decode("utf-16-le", "replace")


def rtf_text(raw):
    """Plain text of a notes field (RTF, or plain text in some files)."""
    if not raw:
        return ""
    if b"{\\rtf" not in raw[:200]:
        s = _utf16(raw) if len(raw) > 1 and raw[1] == 0 else raw.split(b"\0")[0].decode("cp1252", "replace")
        return s.strip()
    s = raw[raw.index(b"{\\rtf"):].split(b"\0")[0].decode("latin-1")
    cp = "cp1252"
    m = re.search(r"\\ansicpg(\d+)", s)
    if m:
        cp = "cp" + m.group(1)
    try:
        b"".decode(cp)
    except LookupError:
        cp = "cp1252"
    charsets = {128: "cp932", 129: "cp949", 134: "gbk", 136: "cp950", 161: "cp1253", 162: "cp1254", 163: "cp1258",
                177: "cp1255", 178: "cp1256", 186: "cp1257", 204: "cp1251", 222: "cp874", 238: "cp1250"}
    fonts = {}
    for fm in re.finditer(r"\\f(\d+)[^{}\\]*(?:\\(?!fcharset)[a-z]+-?\d* ?)*\\fcharset(\d+)", s):
        fonts[int(fm.group(1))] = charsets.get(int(fm.group(2)))
    skip_words = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "header", "footer", "generator",
                  "themedata", "colorschememapping", "listtable", "listoverridetable", "rsidtbl", "xmlnstbl"}
    out, stack, skip, uc, pend, enc = [], [], False, 1, bytearray(), cp

    def flush():
        if pend:
            out.append(bytes(pend).decode(enc, "replace"))
            pend.clear()
    i, n, drop = 0, len(s), 0
    while i < n:
        c = s[i]
        if c == "{":
            flush()
            stack.append((skip, uc, enc))
            i += 1
        elif c == "}":
            flush()
            if stack:
                skip, uc, enc = stack.pop()
            i += 1
        elif c == "\\":
            m = re.compile(r"\\([a-zA-Z]+)(-?\d+)? ?").match(s, i)
            if m:
                i = m.end()
                w, arg = m.group(1), m.group(2)
                if w in skip_words:
                    skip = True
                elif skip:
                    pass
                elif w in ("par", "line", "sect", "row"):
                    flush()
                    out.append("\n")
                elif w in ("tab", "cell"):
                    flush()
                    out.append("\t")
                elif w == "uc" and arg:
                    uc = int(arg)
                elif w == "f" and arg:
                    flush()
                    enc = fonts.get(int(arg)) or cp
                elif w == "u" and arg:
                    flush()
                    out.append(chr(int(arg) & 0xFFFF))
                    drop = uc
                elif w in ("emdash", "endash", "bullet", "lquote", "rquote", "ldblquote", "rdblquote"):
                    flush()
                    out.append({"emdash": "\u2014", "endash": "\u2013", "bullet": "\u2022", "lquote": "\u2018",
                                "rquote": "\u2019", "ldblquote": "\u201c", "rdblquote": "\u201d"}[w])
            elif s.startswith("\\'", i):
                try:
                    if drop:
                        drop -= 1
                    elif not skip:
                        pend.append(int(s[i + 2:i + 4], 16))
                except ValueError:
                    pass
                i += 4
            elif s.startswith("\\*", i):
                skip = True
                i += 2
            else:
                if not skip and i + 1 < n:
                    ch = s[i + 1]
                    flush()
                    out.append({"~": "\u00a0", "-": "", "_": "-", "\n": "\n", "\r": "\n"}.get(ch, ch))
                i += 2
        else:
            if c not in "\r\n":
                if drop:
                    drop -= 1
                elif not skip:
                    if ord(c) > 127:
                        pend.append(ord(c))
                    else:
                        flush()
                        out.append(c)
            i += 1
    flush()
    text = "".join(out)
    try:  # \u escapes give UTF-16 halves for emoji
        text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    except UnicodeError:
        pass
    return text.strip()


# ---------------------------------------------------------------- blocks

def read_props(d):
    vals = {}
    if not d or len(d) < 16:
        return vals
    pos = 16
    for _ in range(_u16(d, 12)):
        if pos + 12 > len(d):
            break
        size, key, _t = struct.unpack_from("<III", d, pos)
        pos += 12
        if size > len(d):
            break
        vals[key] = d[pos:pos + size]
        pos += size + (size & 1)
    return vals


class FieldMap:
    """Where each field of one record type lives. rows: (field id, class, offset, var key, category)."""

    def __init__(self, rows):
        self.fixed, self.var, self.bit = {}, {}, {}
        last = block = 0
        for i, (fid, _hi, off, key, cat) in enumerate(rows):
            if cat in (0x0B, 0x64):
                self.bit.setdefault(fid, i)
                continue
            self.bit.setdefault(fid, i)
            if off != 0xFFFF:
                if off < last:
                    block += 1
                last = off
                self.fixed.setdefault(fid, (block, off))
            else:
                self.var.setdefault(fid, key)

    @staticmethod
    def rows(raw):
        return [(_u16(raw, i + 12), _u16(raw, i + 14), _u16(raw, i + 4), raw[i + 6], _u16(raw, i + 20))
                for i in range(0, len(raw) - 27, 28)]


META_SIZE = {"TBkndTask": 47, "TBkndRsc": 37, "TBkndAssn": 34, "TBkndCons": 10, "TBkndCal": 10}


def _meta(d, size=None, data_len=0):
    """Items of a FixedMeta stream (fixed size) or a Fixed2Meta stream (size varies by version: found from the rising
    record offsets inside). Bytes after the counted items are leftovers from earlier saves."""
    if not d or len(d) < 16 or _u32(d, 0) != MAGIC:
        return []
    count = _u32(d, 8)
    if size is None:
        def fits(n):
            off = [_u32(d, 20 + i * n) for i in range(min(count, 8))]
            return None not in off and off[0] == 0 and off[-1] < data_len and all(
                x > y and off[1] > 0 and (x - y) % off[1] == 0 for x, y in zip(off[1:], off))
        body = len(d) - 16
        size = next((n for n in range(9, 200) if n * count <= body and fits(n)), None) if count > 2 else None
        size = size or (body // count if count else 0)
    if size < 8:
        return []
    return [d[16 + i * size:16 + (i + 1) * size] for i in range(min((len(d) - 16) // size, count))]


def _split(data, metas):
    data = data or b""
    offs = [_u32(m, 4) for m in metas]
    out = []
    for i, o in enumerate(offs):
        nxt = offs[i + 1] if i + 1 < len(offs) and offs[i + 1] >= o else len(data)
        out.append(data[o:nxt])
    return out


class Table:
    """All records of one kind (tasks, resources, assignments, links or calendars)."""

    def __init__(self, reader, storage, fmap):
        self.fm, self.fmt = fmap, reader.fmt
        get = lambda s: reader.stream(storage + "/" + s)  # noqa: E731
        self.meta = _meta(get("FixedMeta"), META_SIZE[storage])
        self.rec = _split(get("FixedData"), self.meta)
        self.meta2 = _meta(get("Fixed2Meta"), None, len(get("Fixed2Data") or b""))
        self.rec2 = _split(get("Fixed2Data"), self.meta2)
        self.vdata = get("Var2Data") or b""
        self.vars = {}
        vm = get("VarMeta")
        self.short_keys = reader.fmt == "19"  # older files: 3-byte record id and 1-byte key; newer: 4 and 2
        if vm and len(vm) >= 24:
            size = 8 if self.short_keys else 12
            for p in range(24, len(vm) - size + 1, size):
                if self.short_keys:
                    w, off = _u32(vm, p), _u32(vm, p + 4)
                    uid, key = w & 0xFFFFFF, w >> 24
                else:
                    uid, off, key = _u32(vm, p), _u32(vm, p + 4), _u16(vm, p + 8)
                self.vars[(uid, key)] = off

    def live(self, i, size):
        """False for deleted records and for the short stubs that blank rows leave behind."""
        return not self.meta[i][0] & 2 and len(self.rec[i]) >= size

    def meta_bit(self, i, bit, second=False):
        rows = self.meta2 if second else self.meta
        return bool(rows[i][bit // 8] >> (bit % 8) & 1) if i < len(rows) and bit // 8 < len(rows[i]) else None

    def __len__(self):
        return len(self.rec)

    def _at(self, i, fid):
        hit = self.fm.fixed.get(fid)
        if not hit:
            return None, 0
        rows = self.rec if hit[0] == 0 else self.rec2 if hit[0] == 1 else ()
        return (rows[i], hit[1]) if i < len(rows) else (None, 0)

    def _val(self, fn, i, fid, uid):
        b, o = self._at(i, fid)
        if b is not None:
            return fn(b, o)
        raw = self.raw(uid, fid) if uid is not None else None
        return fn(raw, 0) if raw else None

    def u16(self, i, fid, uid=None):
        return self._val(_u16, i, fid, uid)

    def i32(self, i, fid, uid=None):
        return self._val(_i32, i, fid, uid)

    def f64(self, i, fid, uid=None):
        return self._val(_f64, i, fid, uid)

    def when(self, i, fid, uid=None):
        return self._val(_when, i, fid, uid)

    def flag(self, i, fid):
        """A yes/no field: its bit sits in the record's meta item, at the field's position in the map."""
        idx = self.fm.bit.get(fid)
        if idx is None or i >= len(self.meta):
            return None
        m, first = self.meta[i], (len(self.meta[i]) - 8) * 8
        if idx >= first:
            if i >= len(self.meta2):
                return None
            m, idx = self.meta2[i], idx - first
        byte = 8 + idx // 8
        return bool(m[byte] >> (idx % 8) & 1) if byte < len(m) else None

    def raw(self, uid, fid):
        key = fid
        if self.short_keys:
            key = self.fm.var.get(fid)
            if key is None:
                return None
        return self.blob(uid, key)

    def blob(self, uid, key):
        off = self.vars.get((uid, key))
        size = _u32(self.vdata, off) if off is not None else None
        if size is None or off + 4 + size > len(self.vdata):
            return None
        return self.vdata[off + 4:off + 4 + size]

    def text(self, uid, fid):
        return _utf16(self.raw(uid, fid))


# ---------------------------------------------------------------- model

class Row:
    """A simple bag of values with attribute access."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


class Project:
    def __init__(self):
        self.tasks, self.resources, self.assignments, self.links, self.calendars = [], [], [], [], []
        self.warnings = []
        self.title = self.author = self.manager = self.company = self.app = self.fmt = ""
        self.start = self.finish = self.status_date = self.saved = self.created = None
        self.currency, self.calendar = "$", ""
        self.min_per_day, self.min_per_week, self.days_per_month = 480, 2400, 20
        self.names = {"task": {}, "resource": {}}   # field label -> the name the user gave it


def _summary_info(raw):
    """Text and date properties of an OLE SummaryInformation stream: {property id: value}."""
    out = {}
    try:
        off = _u32(raw, 44)
        n = _u32(raw, off + 4)
        props = [struct.unpack_from("<II", raw, off + 8 + 8 * i) for i in range(min(n, 200))]
        cp = "cp1252"
        for pid, po in props:
            if pid == 1:
                code = _u16(raw, off + po + 4)
                cp = {65001: "utf-8", 1200: "utf-16-le", 10000: "mac-roman"}.get(code, "cp%d" % code)
        for pid, po in props:
            vt, p = _u32(raw, off + po), off + po + 4
            if vt == 30:
                try:
                    out[pid] = raw[p + 4:p + 4 + _u32(raw, p)].split(b"\0")[0].decode(cp, "replace").strip()
                except LookupError:
                    out[pid] = raw[p + 4:p + 4 + _u32(raw, p)].split(b"\0")[0].decode("cp1252", "replace").strip()
            elif vt == 31:
                out[pid] = _utf16(raw[p + 4:p + 4 + 2 * _u32(raw, p)]).strip()
            elif vt == 64:
                ft = struct.unpack_from("<Q", raw, p)[0]
                if 0 < ft < 2650467743990000000:
                    out[pid] = dt.datetime(1601, 1, 1) + dt.timedelta(microseconds=ft // 10)
    except (struct.error, TypeError, IndexError):
        pass
    return out


class Reader:
    def __init__(self, data):
        if data[:8] != OLE_MAGIC:
            raise MppError(sniff_reason(data))
        try:
            self.ole = Ole(data)
        except (OleError, struct.error) as e:
            raise MppError(str(e) if isinstance(e, OleError) else "the file is damaged")
        kids = {n.strip(): n for n in self.ole.children(0)}
        self.fmt = next((f for f in ("114", "112", "19") if f in kids), None)
        if self.fmt is None:
            if "1" in kids and "Props" in kids or "TBkndTask" in kids:
                raise MppError("it was saved by Project 98 or in the Project 98 format, which this reader doesn't "
                               "support (open it in Project 2007-2010 or ProjectLibre and save it again)")
            if "WordDocument" in kids or "Workbook" in kids or "Book" in kids or "PowerPoint Document" in kids:
                raise MppError("it is a Word, Excel or PowerPoint file, not a Project file")
            if "EncryptedPackage" in kids:
                raise MppError("it is encrypted with a password; open it in Project and save it without one")
            raise MppError("it is an Office-style file but has no project in it (maybe another program's file "
                           "renamed to .mpp)")
        self.prj = kids[self.fmt]
        self.props = read_props(self.stream("Props"))
        self.head = read_props(self.ole.read({"114": "Props14", "112": "Props12", "19": "Props9"}[self.fmt]) or b"")

        if self.fmt == "19" and (self.head.get(0x35400000) or b"\0")[0] & 1:
            raise MppError("it is protected with a password to open; open it in Project and save it without one")

    def stream(self, path):
        return self.ole.read(self.prj + "/" + path)

    def fmap(self, key):
        raw = self.props.get(key)
        return FieldMap(FieldMap.rows(raw) if raw else DEFAULT_MAPS[key])


def _summaries(tasks):
    """Outline numbers, parents and summary flags from the order and outline levels, the way Project shows them."""
    counters, stack = [], []
    for k, t in enumerate(tasks):
        while stack and stack[-1].level >= t.level:
            stack.pop()
        t.parent_uid = stack[-1].uid if stack else None
        if stack:
            stack[-1].summary = True
        stack.append(t)
        if t.level == 0:
            t.outline = "0"
            continue
        del counters[t.level:]
        while len(counters) < t.level:
            counters.append(0)
        counters[t.level - 1] += 1
        t.outline = ".".join(str(c or 1) for c in counters)


def load(data):
    r = Reader(data)
    p = Project()
    p.fmt = {"19": "MPP9", "112": "MPP12", "114": "MPP14"}[r.fmt]
    _properties(r, p)
    tk = Table(r, "TBkndTask", r.fmap(131092))
    rk = Table(r, "TBkndRsc", r.fmap(131093))
    ak = Table(r, "TBkndAssn", r.fmap(131095))
    if not tk.meta:
        raise MppError("the file has no task list in it (it is damaged or cut short)")
    _tasks(tk, p)
    _resources(rk, p, 98 if _modern(tk) else 73)
    _assignments(ak, p)
    _links(Table(r, "TBkndCons", r.fmap(131096)), p)
    _calendars(r, rk, p)
    _aliases(r, p)
    if r.ole.damaged:
        if not any(t.name for t in p.tasks):
            raise MppError("it is damaged or cut short, and no task in it can be read; get a fresh copy")
        p.warnings.append("part of the file is missing (often an unfinished download), so tasks, links, dates or "
                          "holidays may be missing here; get a fresh copy")
    return p


def _properties(r, p):
    si = _summary_info(r.ole.read("\x05SummaryInformation") or b"")
    ds = _summary_info(r.ole.read("\x05DocumentSummaryInformation") or b"")
    P = r.props
    p.title = _utf16(P.get(37748744)) or si.get(2) or ""
    p.author, p.saved, p.created = si.get(4) or "", si.get(13), si.get(12)
    p.manager, p.company = ds.get(14) or "", ds.get(15) or ""
    p.start, p.finish, p.status_date = _when(P.get(37748738)), _when(P.get(37748739)), _when(P.get(37748805))
    p.currency = _utf16(P.get(37748752)) or "$"
    p.calendar = _utf16(P.get(37748750))
    for key, attr, lo, hi in ((0x240001D, "min_per_day", 1, 1440), (0x240001E, "min_per_week", 1, 10080),
                              (0x400005, "days_per_month", 1, 31)):
        v = _i32(P.get(key) or b"", 0)
        if v and lo <= v <= hi:
            setattr(p, attr, v)


def _modern(k):
    """Project 2013 and later moved a few yes/no bits; their second meta items are longer than Project 2010's 92."""
    return bool(k.meta2) and len(k.meta2[0]) > 92


def _tasks(k, p):
    seen = {}
    new = k.fmt == "114"
    active_bit, manual_bit = (70, 71) if _modern(k) else (66, 67)
    for i in range(len(k)):
        if not k.live(i, 40):
            continue
        uid = k.i32(i, 86)
        if uid is None or uid < 0 or uid > 0x7FFFFFF:
            continue
        tid, level = k.i32(i, 23), k.u16(i, 249)
        if level is None:
            level = k.u16(i, 85)
        name = k.text(uid, 14).strip()
        manual = bool(new and k.meta_bit(i, manual_bit, True))
        start, finish = k.when(i, 35), k.when(i, 36)
        if manual:  # the dates the person typed; 35/36 hold what the scheduler would have picked
            start, finish = k.when(i, 1283) or start, k.when(i, 1284) or finish
        length = manual and k.i32(i, 1288)
        t = Row(uid=uid, id=tid, name=name, start=start, finish=finish, level=level or 0, summary=False,
                duration=length or k.i32(i, 29), units=k.u16(i, 181), percent=k.u16(i, 32) or 0,
                percent_work=k.u16(i, 33) or 0, wbs=k.text(uid, 16),
                notes=rtf_text(k.raw(uid, 15)), work=k.f64(i, 0, uid), cost=k.f64(i, 5, uid),
                fixed_cost=k.f64(i, 8, uid), actual_cost=k.f64(i, 7, uid), actual_work=k.f64(i, 2, uid),
                milestone=bool(k.flag(i, 24)), estimated=bool((k.u16(i, 181) or 0) & ESTIMATED),
                constraint=k.u16(i, 17) or 0, constraint_date=k.when(i, 18, uid), deadline=k.when(i, 437, uid),
                actual_start=k.when(i, 41, uid), actual_finish=k.when(i, 42, uid),
                baseline_start=k.when(i, 43, uid), baseline_finish=k.when(i, 44, uid),
                baseline_duration=k.i32(i, 27, uid), baseline_cost=k.f64(i, 6, uid), baseline_work=k.f64(i, 1, uid),
                priority=k.u16(i, 25), parent=k.i32(i, 160), early_finish=k.when(i, 38), late_finish=k.when(i, 40),
                calendar_uid=k.i32(i, 401), active=not new or k.meta_bit(i, active_bit, True) is not False,
                manual=manual,
                critical=bool(k.flag(i, 19)), external=bool(k.flag(i, 232)), link=_hyperlink(k.raw(uid, 215)), custom={}, parent_uid=None,
                outline="", resources=[], predecessors=[], successors=[], blank=False)
        t.custom = _custom(k, i, uid, "task")
        old = seen.get(uid)
        if old is None or t.name:
            seen[uid] = t
    tasks = sorted(seen.values(), key=lambda t: (t.id if t.id is not None else 1 << 30, t.uid))
    p.tasks = tasks
    _summaries(tasks)


def _custom(k, i, uid, kind):
    """The custom columns people fill in themselves (Text1, Number3, Flag5...)."""
    out = {}
    ids = CUSTOM[kind]
    for n, fid in enumerate(ids["Text"], 1):
        s = k.text(uid, fid)
        if s:
            out["Text%d" % n] = s
    for n, fid in enumerate(ids["Number"], 1):
        v = k.f64(i, fid, uid)
        if v:
            out["Number%d" % n] = round(v, 6)
    for label in ("Date", "Start", "Finish"):
        for n, fid in enumerate(ids[label], 1):
            v = k.when(i, fid, uid)
            if v:
                out["%s%d" % (label, n)] = v
    for n, fid in enumerate(ids["Cost"], 1):
        v = k.f64(i, fid, uid)
        if v:
            out["Cost%d" % n] = round(v / 100, 2)
    for n, fid in enumerate(ids["Flag"], 1):
        if k.flag(i, fid):
            out["Flag%d" % n] = True
    return out


def _hyperlink(raw):
    if not raw:
        return ""
    s = raw.decode("utf-16-le", "replace")
    m = re.search(r"(https?://|mailto:|file://|ftp://)[^\0-\x1f]+", s)
    return m.group(0) if m else ""


def _resources(k, p, work_bit):
    for i in range(len(k)):
        if not k.live(i, 40):
            continue
        uid = k.i32(i, 27)
        if uid is None or uid < 0 or uid > 0x7FFFFFF:
            continue
        name = k.text(uid, 1).strip()
        if uid == 0 and not name:
            continue  # the "Unassigned" placeholder
        kind = ("Cost" if k.fmt != "19" and k.meta_bit(i, 68, True) else
                "Material" if k.meta_bit(i, work_bit) is False else "Work")
        p.resources.append(Row(
            uid=uid, id=k.i32(i, 0), name=name, initials=k.text(uid, 2), group=k.text(uid, 3), code=k.text(uid, 10),
            email=k.text(uid, 35), max_units=k.f64(i, 4, uid), rate=k.f64(i, 6, uid), rate_units=k.u16(i, 70),
            overtime_rate=k.f64(i, 7, uid), overtime_units=k.u16(i, 71), cost_per_use=k.f64(i, 18, uid),
            work=k.f64(i, 13, uid), cost=k.f64(i, 12, uid), actual_work=k.f64(i, 14, uid),
            notes=rtf_text(k.raw(uid, 20)), type=kind, material_label=k.text(uid, 299),
            calendar_uid=k.i32(i, 56), custom=_custom(k, i, uid, "resource")))
    p.resources.sort(key=lambda t: (t.id if t.id is not None else 1 << 30, t.uid))


def _assignments(k, p):
    tasks = {t.uid: t for t in p.tasks}
    res = {r.uid: r for r in p.resources}
    seen = set()
    for i in range(len(k)):
        if not k.live(i, 40):
            continue
        uid, tu, ru = k.i32(i, 0), k.i32(i, 1), k.i32(i, 2)
        if uid is None or uid in seen or tu not in tasks or ru not in res or ru <= 0:
            continue
        seen.add(uid)
        a = Row(uid=uid, task_uid=tu, resource_uid=ru, units=k.f64(i, 7, uid), work=k.f64(i, 8, uid),
                cost=k.f64(i, 26, uid), start=k.when(i, 20), finish=k.when(i, 21), actual_work=k.f64(i, 10, uid))
        p.assignments.append(a)
        tasks[tu].resources.append(a)


def _links(k, p):
    tasks = {t.uid: t for t in p.tasks}
    seen = set()
    for i in range(len(k)):
        if not k.live(i, 20):
            continue
        uid, pred, succ = k.i32(i, 0), k.i32(i, 2), k.i32(i, 5)
        if pred not in tasks or succ not in tasks or pred == succ or (pred, succ) in seen:
            continue
        seen.add((pred, succ))
        ln = Row(uid=uid, pred=pred, succ=succ, type=LINK_TYPES.get(k.u16(i, 7), "FS"), lag=k.i32(i, 9) or 0,
                 lag_units=k.u16(i, 10) or 7)
        p.links.append(ln)
        tasks[succ].predecessors.append(ln)
        tasks[pred].successors.append(ln)


DEFAULT_WEEK = [[]] + [[(480, 720), (780, 1020)] for _ in range(5)] + [[]]  # Sunday first, minutes after midnight


def _ranges(b, count, starts, lengths):
    """Working-time ranges as (start, end) minutes after midnight."""
    out = []
    for i in range(min(count or 0, 5)):
        a, n = _u16(b, starts + 2 * i), _u32(b, lengths + 4 * i)
        if a is None or n is None or not 0 < n <= 14400:
            break
        out.append((a // 10, (a + n) // 10))
    return out


def _week(b, at):
    """Seven days, Sunday first: working ranges, or None for a day that isn't set here."""
    return [None if _u16(b, o) == 1 else _ranges(b, _u16(b, o + 2), o + 8, o + 20) for o in range(at, at + 420, 60)]


def _calendars(r, rk, p):
    k = Table(r, "TBkndCal", r.fmap(131094))
    old = r.fmt == "19"
    name_key, data_key = (1, 3) if old else (1, 8)
    owners = {x.calendar_uid: x for x in p.resources if x.calendar_uid and x.calendar_uid > 0}
    known = {x.uid for x in p.resources}
    week = r.props.get(0x2401388) or b""
    usual = _week(week, 4 if old else 0) if len(week) >= 424 - 4 * (not old) else DEFAULT_WEEK
    usual = [DEFAULT_WEEK[i] if d is None else d for i, d in enumerate(usual)]
    for i in range(len(k)):
        if not k.live(i, 12):
            continue
        uid, base, owner = k.i32(i, 9), k.i32(i, 6), k.i32(i, 7)
        if uid is None or uid <= 0:
            continue
        own = owners.get(uid)
        if not own and owner is not None and owner >= 0 and (owner == 0 or owner not in known) and base and base > 0:
            continue  # belongs to the "Unassigned" placeholder or a deleted resource
        c = Row(uid=uid, name=own.name if own else _utf16(k.blob(uid, name_key)), base_uid=base if own else None,
                resource_uid=own.uid if own else None, days=[None] * 7 if own else [list(d) for d in usual],
                exceptions=[])
        b = k.blob(uid, data_key)
        if b and len(b) >= 420:
            c.days = [d if x is None else x for d, x in zip(c.days, _week(b, 4 if old else 0))]
            c.exceptions = _exceptions(b, old)
        p.calendars.append(c)


def _exceptions(b, old):
    """Days off and special working days: Row(start, finish, ranges, name, times, kind, rule).
    kind: 1 every day from start to finish, 2-7 a repeating pattern described by the four rule bytes (see
    exception_rule). Project 2000-2003 files only have kind 1."""
    out = []
    pos = 424
    for _ in range((_u16(b, 0) if old else _u32(b, 420)) or 0):
        if pos + (64 if old else 92) > len(b):
            break
        first, last = _u16(b, pos), _u16(b, pos + 2)
        name, times, kind, rule = "", 0, 1, b"\0" * 4
        if old:
            ranges = _ranges(b, _u16(b, pos + 6), pos + 12, pos + 24)
            pos += 64
        else:
            ranges = _ranges(b, _u16(b, pos + 14), pos + 20, pos + 32)
            times, kind, rule = _u32(b, pos + 4), _u32(b, pos + 72), b[pos + 76:pos + 80]
            n = _u32(b, pos + 88)
            name = _utf16(b[pos + 92:pos + 92 + n]) if n < 2000 else ""
            pos += 92 + n + (-n % 4)
        if 0 < first <= last:
            out.append(Row(start=(EPOCH + dt.timedelta(days=first)).date(), finish=(EPOCH + dt.timedelta(days=last)).date(),
                           ranges=ranges, name=name, times=times, kind=kind, rule=rule))
    return out


def _aliases(r, p):
    """Names people gave the custom columns: {"Text1": "Site", ...}."""
    for kind, storage, hi in (("task", "TBkndTask", TASK_HI), ("resource", "TBkndRsc", RSC_HI)):
        b = read_props(r.stream(storage + "/Props") or b"").get(0x4400001) or b""
        labels = {fid: "%s%d" % (label, n) for label, fids in CUSTOM[kind].items() for n, fid in enumerate(fids, 1)}
        for i in range(min(_u32(b, 8) or 0, 2000)):
            fid, off = _u32(b, 12 + 8 * i), _u32(b, 16 + 8 * i)
            if off is None:
                break
            label = labels.get(fid & 0xFFFF) if fid >> 16 == hi else None
            name = _utf16(b[off + 4:off + 4 + 600]).strip()
            if label and name:
                p.names[kind][label] = name


_POS = ("first", "second", "third", "fourth", "last")
_DAY = ("day", "weekday", "weekend day", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
_MONTH = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")


def exception_rule(e):
    """A repeating exception in words ("last Monday of May"), or "" when it simply runs from start to finish."""
    a, b, c, _ = e.rule
    try:
        if e.kind == 2:
            return "%s %d every year" % (_MONTH[a], b)
        if e.kind == 3:
            return "%s %s of %s" % (_POS[b], _DAY[c], _MONTH[a])
        if e.kind == 4:
            return "day %d of every %s" % (a, "month" if c == 1 else "%d months" % c)
        if e.kind == 5:
            return "%s %s of every %s" % (_POS[a], _DAY[b], "month" if c == 1 else "%d months" % c)
        if e.kind == 6:
            days = ", ".join(_DAY[3 + i] for i in range(7) if a >> i & 1)
            return "%s every %s" % (days, "week" if c == 1 else "%d weeks" % c)
        if e.kind == 7:
            return "every %d days" % (a | b << 8)
    except IndexError:
        pass
    return ""
