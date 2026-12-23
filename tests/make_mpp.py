"""Builds small Project files in the old Project 2000-2003 and 2007 layouts, for versions we have no freely licensed
sample of. Only the parts the reader uses are written; Microsoft Project won't open these files."""
import datetime as dt
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "mpp-file-viewer", "scripts"))
from fieldids import DEFAULT_MAPS  # noqa: E402

MAGIC = 0xFADFADBA
END, FREE = 0xFFFFFFFE, 0xFFFFFFFF


def when(d):
    if d is None:
        return b"\xff\xff\xff\xff"
    delta = d - dt.datetime(1983, 12, 31)
    return struct.pack("<HH", delta.seconds // 6, delta.days)


def ole(streams):
    """An OLE2 file from {"Storage/Sub/Stream": bytes}. The mini stream is switched off (cutoff 0)."""
    tree = {}
    for path, data in streams.items():
        node = tree
        parts = path.split("/")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = data
    entries, body, fat = [], [], []

    def add(name, node):
        i = len(entries)
        entries.append(None)
        if isinstance(node, bytes):
            start = len(fat) if node else END
            n = (len(node) + 511) // 512
            for k in range(n):
                body.append(node[512 * k:512 * k + 512].ljust(512, b"\0"))
                fat.append(len(fat) + 1 if k < n - 1 else END)
            entries[i] = [name, 2, FREE, FREE, start, len(node)]
        else:
            kids = [add(k, v) for k, v in node.items()]
            for a, b in zip(kids, kids[1:]):
                entries[a][2] = b  # a plain chain of siblings is enough for a reader
            entries[i] = [name, 5 if i == 0 else 1, FREE, kids[0] if kids else FREE, 0 if i else END, 0]
        return i
    add("Root Entry", tree)
    first_dir = len(fat)
    raw = b"".join(n.encode("utf-16-le").ljust(64, b"\0") + struct.pack(
        "<HBBIII", 2 * len(n) + 2, t, 1, FREE, right, child) + b"\0" * 36 + struct.pack("<IQ", start, size)
        for n, t, right, child, start, size in entries)
    raw += b"\0" * (-len(raw) % 512)
    for k in range(len(raw) // 512):
        body.append(raw[512 * k:512 * k + 512])
        fat.append(len(fat) + 1 if k < len(raw) // 512 - 1 else END)
    n_fat = 1
    while (len(fat) + n_fat) > 128 * n_fat:
        n_fat += 1
    first_fat = len(fat)
    fat += [0xFFFFFFFD] * n_fat
    fat += [FREE] * (128 * n_fat - len(fat))
    difat = [first_fat + i for i in range(n_fat)] + [FREE] * (109 - n_fat)
    head = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16 + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 10
    head += struct.pack("<IIIIIIII", n_fat, first_dir, 0, 0, END, 0, END, 0) + struct.pack("<109I", *difat)
    return head + b"".join(body) + struct.pack("<%dI" % len(fat), *fat)


def props(items):
    out = b""
    for key, v in items.items():
        out += struct.pack("<III", len(v), key, 0) + v + b"\0" * (len(v) & 1)
    return struct.pack("<IIIHH", MAGIC, 0, 0, len(items), 0) + out


def table(kind, map_key, meta_size, rows, old, meta2=0):
    """rows: [(flag byte, {field id: bytes}, uid, {field id: text}, [bit field ids], [second meta bits])]"""
    fields = DEFAULT_MAPS[map_key]
    fixed = {r[0]: r[2] for r in fields if r[2] != 0xFFFF}
    keys = {r[0]: r[3] for r in fields}
    order = [r[0] for r in fields]
    size = max(fixed.values()) + 16
    meta, data, vmeta, vdata, m2 = b"", b"", b"", b"", b""
    for n, (flag, values, uid, texts, bits, bits2) in enumerate(rows):
        item = bytearray(meta_size)
        item[0] = flag
        struct.pack_into("<I", item, 4, len(data))
        for fid in bits:
            at = order.index(fid)
            item[8 + at // 8] |= 1 << at % 8
        meta += bytes(item)
        rec = bytearray(size)
        for fid, raw in values.items():
            rec[fixed[fid]:fixed[fid] + len(raw)] = raw
        data += bytes(rec) if values else b"\0" * 8
        for fid, s in texts.items():
            raw = s.encode("utf-16-le") + b"\0\0"
            vmeta += struct.pack("<II", uid | keys[fid] << 24, len(vdata)) if old else \
                struct.pack("<IIHH", uid, len(vdata), fid, 0)
            vdata += struct.pack("<I", len(raw)) + raw
        if meta2:
            item = bytearray(meta2)
            struct.pack_into("<I", item, 4, 16 * n)
            for b in bits2:
                item[b // 8] |= 1 << b % 8
            m2 += bytes(item)
    out = {kind + "/FixedMeta": struct.pack("<IIII", MAGIC, 0, len(rows), 0) + meta, kind + "/FixedData": data,
           kind + "/VarMeta": struct.pack("<IIIIII", MAGIC, 0, len(vmeta) // 8, 0, 0, 0) + vmeta, kind + "/Var2Data": vdata}
    if meta2:
        out[kind + "/Fixed2Meta"] = struct.pack("<IIII", MAGIC, 0, len(rows), 0) + m2
        out[kind + "/Fixed2Data"] = b"\0" * (16 * len(rows))
    return out


def plan(version, tasks, resources=(), assignments=(), links=(), password=False, extra_props=None):
    """version: "9" (Project 2000-2003) or "12" (Project 2007).
    tasks: dicts with uid, id, name, level, start, finish, days, pct, deleted; resources: dicts with uid, id, name, kind;
    assignments: (task uid, resource uid, units %, hours); links: (from uid, to uid, type code, lag days)."""
    old = version == "9"
    storage = "   1" + version
    i4, i2, f8 = (lambda v: struct.pack("<i", v)), (lambda v: struct.pack("<H", v)), (lambda v: struct.pack("<d", v))
    trows = []
    for t in tasks:
        v = {86: i4(t["uid"]), 23: i4(t["id"]), 249: i2(t["level"]), 29: i4(int(t.get("days", 1) * 4800)), 181: i2(7),
             35: when(t["start"]), 36: when(t["finish"]), 32: i2(t.get("pct", 0)), 25: i2(500)}
        trows.append((2 if t.get("deleted") else 0, v, t["uid"], {14: t["name"], **t.get("texts", {})}, t.get("bits", []), []))
    work = DEFAULT_MAPS[131093][9][0]  # the bit in this place says "this resource is a person or machine"
    rrows = [(0, {27: i4(r["uid"]), 0: i4(r["id"]), 4: f8(10000)}, r["uid"], {1: r["name"]},
              [] if r.get("kind") == "Material" else [work],
              [68] if r.get("kind") == "Cost" else []) for r in resources]
    arows = [(0, {0: i4(n + 1), 1: i4(a[0]), 2: i4(a[1]), 7: f8(a[2] * 100), 8: f8(a[3] * 60000)}, n + 1, {}, [], [])
             for n, a in enumerate(assignments)]
    lrows = [(0, {0: i4(n + 1), 2: i4(ln[0]), 5: i4(ln[1]), 7: i2(ln[2]), 9: i4(int(ln[3] * 4800)), 10: i2(7)}, n + 1, {}, [], [])
             for n, ln in enumerate(links)]
    s = {}
    for kind, key, size, rows, m2 in (("TBkndTask", 131092, 47, trows, 20), ("TBkndRsc", 131093, 37, rrows, 20),
                                      ("TBkndAssn", 131095, 34, arows, 20), ("TBkndCons", 131096, 10, lrows, 0)):
        for path, raw in table(kind, key, size, rows, old, 0 if old else m2).items():
            s[storage + "/" + path] = raw
    s[storage + "/Props"] = props({0x240001D: i4(480), 0x240001E: i4(2400), 37748752: "$\0".encode("utf-16-le"),
                                   **(extra_props or {})})
    s["Props" + version] = props({0x35400000: b"\x01" if password else b"\0"})
    return ole(s)
