"""Minimal reader for OLE2 / Compound File Binary files (the container old Office files use). Standard library only."""
import struct

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


class OleError(Exception):
    """The container is damaged; the message says why in plain words."""


FREESECT, ENDOFCHAIN = 0xFFFFFFFF, 0xFFFFFFFE
NOSTREAM = 0xFFFFFFFF


class Ole:
    """Minimal reader for OLE2 / Compound File Binary files."""

    def __init__(self, data):
        if data[:8] != OLE_MAGIC:
            raise OleError("not an OLE2 compound file")
        if len(data) < 1536:
            raise OleError("the file is cut short (damaged or not fully downloaded)")
        self.data = data
        self.damaged = False  # set when a part turns out shorter than the file says it is
        sec_shift, mini_shift = struct.unpack_from("<HH", data, 0x1E)
        if sec_shift not in (9, 12) or mini_shift != 6:
            raise OleError("the file is damaged (its header has an impossible sector size)")
        self.sec_size = 1 << sec_shift
        self.mini_size = 64
        (n_dir, n_fat, first_dir, _sig, self.cutoff, first_minifat, n_minifat, first_difat, n_difat) = \
            struct.unpack_from("<IIIIIIIII", data, 0x28)
        self.n_sectors = (len(data) - self.sec_size) // self.sec_size + 1
        difat = list(struct.unpack_from("<109I", data, 0x4C))
        sec, guard, per = first_difat, 0, self.sec_size // 4 - 1
        while sec < 0xFFFFFFFA and guard < 10000:
            vals = struct.unpack_from("<%dI" % (per + 1), self._table(sec))
            difat.extend(vals[:per])
            sec = vals[per]
            guard += 1
        fat = []
        for s in [s for s in difat if s < 0xFFFFFFFA][:min(n_fat or self.n_sectors, self.n_sectors)]:
            fat.extend(struct.unpack("<%dI" % (self.sec_size // 4), self._table(s)))
        if all(s == FREESECT for s in fat):
            raise OleError("the file is damaged (its allocation table is missing)")
        self.fat = fat
        mf = self._chain(first_minifat) if first_minifat < 0xFFFFFFFA else b""
        self.minifat = list(struct.unpack("<%dI" % (len(mf) // 4), mf[: len(mf) // 4 * 4]))
        dir_bytes = self._chain(first_dir)
        self.entries = []
        for off in range(0, len(dir_bytes) - 127, 128):
            e = dir_bytes[off:off + 128]
            name_len = struct.unpack_from("<H", e, 64)[0]
            name = e[:max(0, min(name_len, 64) - 2)].decode("utf-16-le", "replace")
            left, right, child = struct.unpack_from("<III", e, 68)
            start = struct.unpack_from("<I", e, 116)[0]
            size = struct.unpack_from("<Q", e, 120)[0]
            if self.sec_size == 512:
                size &= 0xFFFFFFFF
            self.entries.append({"name": name, "type": e[66], "left": left, "right": right,
                                 "child": child, "start": start, "size": size})
        if not self.entries or self.entries[0]["type"] != 5:
            raise OleError("the file is damaged (its directory is missing)")
        root = self.entries[0]
        self.ministream = self._chain(root["start"], root["size"]) if root["start"] < 0xFFFFFFFA else b""
        self._kids = {}

    def _sector(self, n):
        off = (n + 1) * self.sec_size
        return self.data[off:off + self.sec_size]

    def _table(self, n):
        """A sector of the allocation table. What's missing counts as free, so the rest keeps its place."""
        return self._sector(n).ljust(self.sec_size, b"\xff")

    def _chain(self, start, size=None):
        out, sec, seen = [], start, set()
        while sec < 0xFFFFFFFA and sec not in seen and sec < len(self.fat):
            seen.add(sec)
            out.append(self._sector(sec))
            if size is not None and len(out) * self.sec_size >= size:
                break
            sec = self.fat[sec]
        data = b"".join(out)
        if len(data) < size if size is not None else sec != ENDOFCHAIN or len(data) < len(out) * self.sec_size:
            self.damaged = True
        return data if size is None else data[:size]

    def _mini(self, start, size):
        out, sec, seen = [], start, set()
        while sec < 0xFFFFFFFA and sec not in seen and sec < len(self.minifat):
            seen.add(sec)
            off = sec * 64
            out.append(self.ministream[off:off + 64])
            sec = self.minifat[sec]
        data = b"".join(out)[:size]
        if len(data) < size:
            self.damaged = True
        return data

    def children(self, idx):
        if idx in self._kids:
            return self._kids[idx]
        out, stack, seen = {}, [self.entries[idx]["child"]], set()
        while stack:
            i = stack.pop()
            if i == NOSTREAM or i >= len(self.entries) or i in seen:
                continue
            seen.add(i)
            e = self.entries[i]
            out[e["name"]] = i
            stack.extend((e["left"], e["right"]))
        self._kids[idx] = out
        return out

    def find(self, path):
        """Index of a stream or storage by path like 'Storage/Stream' (case-insensitive), or None."""
        idx = 0
        for part in path.split("/"):
            kids = {k.lower(): v for k, v in self.children(idx).items()}
            if part.lower() not in kids:
                return None
            idx = kids[part.lower()]
        return idx

    def read(self, path):
        idx = self.find(path)
        if idx is None:
            return None
        e = self.entries[idx]
        if e["type"] != 2:
            return None
        if e["size"] < self.cutoff:
            return self._mini(e["start"], e["size"])
        return self._chain(e["start"], e["size"])
