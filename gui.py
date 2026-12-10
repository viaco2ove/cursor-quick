# -*- coding: utf-8 -*-
"""cursor-quick GUI —— 鼠标样式工具箱

标签页：快速 / 常用 / 收藏 / 搜索
- 快速：① 鼠标样式设置直达 ② 快改（边框色/填充色/大小 -> 收藏）
- 收藏：卡片式列表（图标 + 名称 + 【使用】【查看】），支持自绘方案与指针集合包
"""
import ctypes
import json
import os
import struct
import sys
import time
import tkinter as tk
import winreg
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

import cursorgen

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "cursor_quick.json"
SCHEMES_DIR = ROOT / "schemes"
SPI_SETCURSORS = 0x57
BG = "#f0f0f0"

# 集合包文件名 -> Windows 注册表角色
PACK_ROLES = {
    "Pointer.cur": "Arrow", "Help.cur": "Help", "Busy.ani": "AppStarting",
    "Work.ani": "Wait", "Cross.cur": "Crosshair", "Text.cur": "IBeam",
    "Unavailable.cur": "No", "Vert.cur": "SizeNS", "Horz.cur": "SizeWE",
    "Dgn1.cur": "SizeNWSE", "Dgn2.cur": "SizeNESW", "Move.cur": "SizeAll",
    "Alternate.cur": "UpArrow", "Link.cur": "Hand",
    "Handwriting.cur": "Handwriting", "Pin.cur": "Pin", "Person.cur": "Person",
}


def load_data() -> dict:
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return {"favorites": [], "usage": {}}


def save_data(data: dict) -> None:
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- 光标文件解析（预览用） ----------

def _cur_to_photo_data(path: Path, max_size: int = 40) -> tuple[int, int, list[list[str]]]:
    """解析 .cur/.ani 首帧，返回 (w, h, 像素行颜色矩阵)。PNG 内嵌时走 tk.PhotoImage 通道。"""
    data = path.read_bytes()
    _, _, count = struct.unpack_from("<HHH", data, 0)
    best = None
    for i in range(count):
        w, h, _, _, hx, hy, size, off = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        real_w = w or 256
        if best is None or real_w <= max_size and real_w > best[0] or best[0] > max_size and real_w < best[0]:
            best = (real_w, size, off, hx, hy)
    _, size, off, _, _ = best
    body = data[off:off + size]
    if body[:4] == b"\x89PNG":
        return _png_to_photo_data(body)
    if len(body) < 40:
        raise ValueError("bad cursor")
    bw, bh, _, bitcount = struct.unpack_from("<IiiHH", body, 4)
    w = bw
    h = bh // 2
    xor = body[40:]
    rows = []
    if bitcount == 32:
        for y in range(h - 1, -1, -1):
            row = []
            for x in range(w):
                b, g, r, a = xor[(y * w + x) * 4:(y * w + x) * 4 + 4]
                if a < 20:
                    row.append(BG)
                else:
                    fa = a / 255
                    row.append("#%02x%02x%02x" % tuple(
                        int(c * fa + 240 * (1 - fa)) for c in (r, g, b)))
            rows.append(row)
    else:  # 调色板/低位深，粗略按非黑即白处理（预览够用）
        for y in range(h - 1, -1, -1):
            row = ["#000000" if xor[y * ((w + 31) // 32) * 4 + x // 8] >> (7 - x % 8) & 1 == 0 else BG for x in range(w)]
            rows.append(row)
    return w, h, rows


def _png_to_photo_data(png: bytes) -> tuple[int, int, list[list[str]]]:
    import base64
    import io
    import zlib

    def chunk_at(pos: int) -> tuple[bytes, bytes, int]:
        ln = struct.unpack_from(">I", png, pos)[0]
        return png[pos + 4:pos + 8], png[pos + 8:pos + 8 + ln], pos + 12 + ln

    pos = 8
    w = h = 0
    idat = b""
    palette: list[tuple[int, int, int]] = []
    trns = b""
    while pos < len(png):
        typ, body, pos = chunk_at(pos)
        if typ == b"IHDR":
            w, h, depth, ctype = struct.unpack_from(">IIBB", body, 0)
        elif typ == b"PLTE":
            palette = [(body[i], body[i + 1], body[i + 2]) for i in range(0, len(body), 3)]
        elif typ == b"tRNS":
            trns = body
        elif typ == b"IDAT":
            idat += body
        elif typ == b"IEND":
            break
    raw = zlib.decompress(idat)
    nch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    stride = w * nch
    out = bytearray(w * h * 4)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]; p += 1
        line = bytearray(raw[p:p + stride]); p += stride
        if f == 1:
            for i in range(nch, stride):
                line[i] = (line[i] + line[i - nch]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                a = line[i - nch] if i >= nch else 0
                line[i] = (line[i] + (a + prev[i]) // 2) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - nch] if i >= nch else 0
                b = prev[i]
                c = prev[i - nch] if i >= nch else 0
                pp = a + b - c
                pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        prev = line
        for x in range(w):
            i = x * nch
            if ctype == 6:
                r, g, b, a = line[i], line[i + 1], line[i + 2], line[i + 3]
            elif ctype == 2:
                r, g, b, a = line[i], line[i + 1], line[i + 2], 255
            elif ctype == 4:
                gray, a = line[i], line[i + 1]
                r = g = b = gray
            elif ctype == 3:
                idx = line[i]
                r, g, b = palette[idx]
                a = trns[idx] if idx < len(trns) else 255
            else:
                gray, a = (line[i], 255) if depth == 8 else (line[i] * 17, 255)
                r = g = b = gray
            o = (y * w + x) * 4
            out[o:o + 4] = bytes((r, g, b, a))
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            o = (y * w + x) * 4
            r, g, b, a = out[o], out[o + 1], out[o + 2], out[o + 3]
            if a < 20:
                row.append(BG)
            else:
                fa = a / 255
                row.append("#%02x%02x%02x" % tuple(int(c * fa + 240 * (1 - fa)) for c in (r, g, b)))
        rows.append(row)
    return w, h, rows


def make_icon(parent: tk.Widget, cur_path: Path, px: int = 28) -> tk.Canvas:
    """在卡片上渲染 .cur 图标"""
    c = tk.Canvas(parent, width=px, height=px, bg=BG, highlightthickness=0)
    try:
        w, h, rows = _cur_to_photo_data(cur_path, max_size=64)
        img = tk.PhotoImage(width=w, height=h)
        img.put("\n".join("{" + " ".join(r) + "}" for r in rows))
        factor = max(1, px // max(w, h, 1))
        if factor > 1:
            img = img.zoom(factor, factor)
        c.create_image(px // 2, px // 2, anchor="center", image=img)
        c._img = img  # 保引用防 GC
    except Exception:
        c.create_text(px // 2, px // 2, text="?")
    return c


# ---------- 应用方案 ----------

def apply_custom(scheme: dict) -> None:
    cur = cursorgen.generate_scheme(SCHEMES_DIR, scheme["name"],
                                    scheme["size"], tuple(scheme["outline"]), tuple(scheme["fill"]))
    _set_registry({"Arrow": str(cur.resolve())})


def apply_pack(scheme: dict) -> None:
    d = Path(scheme["dir"])
    mapping = {}
    for fname, role in PACK_ROLES.items():
        f = d / fname
        if f.exists():
            mapping[role] = str(f.resolve())
    _set_registry(mapping)


def _set_registry(mapping: dict) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Cursors", 0, winreg.KEY_SET_VALUE) as k:
        for role, path in mapping.items():
            winreg.SetValueEx(k, role, 0, winreg.REG_EXPAND_SZ, path)
        # 未覆盖的角色清空，避免残留旧指针
        for role in PACK_ROLES.values():
            if role not in mapping:
                try:
                    winreg.DeleteValue(k, role)
                except FileNotFoundError:
                    pass
    ctypes.windll.user32.SystemParametersInfoW(SPI_SETCURSORS, 0, None, 0x03)


def record_usage(data: dict, name: str) -> None:
    u = data["usage"].setdefault(name, {"count": 0, "last": 0})
    u["count"] += 1
    u["last"] = time.time()
    save_data(data)


def apply_item(item: dict) -> None:
    if item.get("type") == "pack":
        apply_pack(item)
    else:
        apply_custom(item)
    record_usage(APP_DATA, item["name"])


APP_DATA = load_data()


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("cursor-quick 鼠标样式工具箱")
        self.geometry("560x560")
        self.data = load_data()
        self.outline = (30, 30, 30)
        self.fill = (255, 255, 255)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.tab_quick = ttk.Frame(nb)
        self.tab_common = ttk.Frame(nb)
        self.tab_fav = ttk.Frame(nb)
        self.tab_search = ttk.Frame(nb)
        nb.add(self.tab_quick, text=" 快速 ")
        nb.add(self.tab_common, text=" 常用 ")
        nb.add(self.tab_fav, text=" 收藏 ")
        nb.add(self.tab_search, text=" 搜索 ")

        self._build_quick()
        self._build_common()
        self._build_fav()
        self._build_search()

    # ---- 快速 ----
    def _build_quick(self) -> None:
        f = self.tab_quick
        ttk.Button(f, text="鼠标样式设置直达",
                   command=lambda: os.startfile("ms-settings:accessibility\\mouse-pointer")).pack(fill="x", padx=12, pady=8)

        ttk.Separator(f).pack(fill="x", padx=12, pady=4)
        ttk.Label(f, text="快改（边框色 / 填充色 / 大小）", font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", padx=12, pady=(6, 4))

        row = ttk.Frame(f); row.pack(fill="x", padx=12, pady=4)
        ttk.Button(row, text="边框色", command=lambda: self._pick("outline")).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ttk.Button(row, text="填充色", command=lambda: self._pick("fill")).pack(side="left", expand=True, fill="x", padx=(4, 0))

        srow = ttk.Frame(f); srow.pack(fill="x", padx=12, pady=4)
        ttk.Label(srow, text="大小").pack(side="left")
        self.size_var = tk.IntVar(value=32)
        ttk.Scale(srow, from_=16, to=96, variable=self.size_var, command=lambda _v: self._preview()).pack(side="left", fill="x", expand=True, padx=8)
        self.size_lbl = ttk.Label(srow, text="32", width=3)
        self.size_lbl.pack(side="left")

        self.preview = tk.Canvas(f, height=90, bg=BG, highlightthickness=0)
        self.preview.pack(fill="x", padx=12, pady=6)
        self._preview()

        ttk.Button(f, text="收藏（保存方案并加入收藏页）", command=self._save_favorite).pack(fill="x", padx=12, pady=6)

    def _pick(self, which: str) -> None:
        rgb = colorchooser.askcolor(color="#%02x%02x%02x" % getattr(self, which), parent=self)
        if rgb and rgb[0]:
            setattr(self, which, tuple(int(c) for c in rgb[0]))
            self._preview()

    def _preview(self) -> None:
        self.size_lbl.config(text=str(self.size_var.get()))
        c = self.preview
        c.delete("all")
        scale = min(72, self.size_var.get()) / 17.0
        pts = [(x * scale + 16, y * scale + 6) for x, y in cursorgen.ARROW_POLY]
        c.create_polygon(pts, fill="#%02x%02x%02x" % self.fill, outline="#%02x%02x%02x" % self.outline, width=3)

    def _save_favorite(self) -> None:
        o, fl, s = self.outline, self.fill, self.size_var.get()
        name = "边框#%02x%02x%02x-填充#%02x%02x%02x-%d" % (*o, *fl, s)
        self.data["favorites"] = [x for x in self.data["favorites"] if x.get("name") != name]
        self.data["favorites"].insert(0, {"type": "custom", "name": name,
                                          "outline": list(o), "fill": list(fl), "size": s})
        save_data(self.data)
        self._refresh_fav()
        apply_item(self.data["favorites"][0])

    # ---- 常用 ----
    def _build_common(self) -> None:
        f = self.tab_common
        ttk.Label(f, text="常用方案（按使用频率排序）", font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", padx=12, pady=12)
        self.common_list = tk.Listbox(f)
        self.common_list.pack(fill="both", expand=True, padx=12, pady=4)
        ttk.Button(f, text="应用选中", command=self._apply_common).pack(fill="x", padx=12, pady=6)
        self._refresh_common()

    def _refresh_common(self) -> None:
        self.common_list.delete(0, tk.END)
        ranked = sorted(self.data["usage"].items(), key=lambda kv: (-kv[1]["count"], -kv[1]["last"]))
        for name, u in ranked:
            self.common_list.insert(tk.END, f"{name}（用过 {u['count']} 次）")

    def _apply_common(self) -> None:
        sel = self.common_list.curselection()
        if not sel:
            return
        name = self.common_list.get(sel[0]).split("（")[0]
        item = next((x for x in self.data["favorites"] if x.get("name") == name), None)
        if item:
            apply_item(item)
            self._refresh_common()

    # ---- 收藏（卡片式：图标 + 名称 + 【使用】【查看】） ----
    def _build_fav(self) -> None:
        f = self.tab_fav
        top = ttk.Frame(f); top.pack(fill="x", padx=12, pady=(12, 4))
        ttk.Label(top, text="收藏", font=("Microsoft YaHei UI", 11, "bold")).pack(side="left")
        ttk.Button(top, text="导入集合文件夹", command=self._import_pack).pack(side="right")

        wrap = ttk.Frame(f); wrap.pack(fill="both", expand=True, padx=12, pady=4)
        self.fav_canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.fav_canvas.yview)
        self.fav_inner = ttk.Frame(self.fav_canvas)
        self.fav_inner.bind("<Configure>", lambda e: self.fav_canvas.configure(scrollregion=self.fav_canvas.bbox("all")))
        self.fav_canvas.create_window((0, 0), window=self.fav_inner, anchor="nw", width=520)
        self.fav_canvas.configure(yscrollcommand=sb.set)
        self.fav_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._refresh_fav()

    def _import_pack(self) -> None:
        d = filedialog.askdirectory(parent=self, title="选择指针集合文件夹（含 .cur/.ani）")
        if not d:
            return
        d = Path(d)
        has = any(d.glob("*.cur")) or any(d.glob("*.ani"))
        if not has:
            messagebox.showwarning("导入失败", "该文件夹里没有 .cur/.ani 文件")
            return
        item = {"type": "pack", "name": d.name, "dir": str(d)}
        self.data["favorites"] = [x for x in self.data["favorites"] if x.get("name") != item["name"]]
        self.data["favorites"].insert(0, item)
        save_data(self.data)
        self._refresh_fav()

    def _refresh_fav(self) -> None:
        for w in self.fav_inner.winfo_children():
            w.destroy()
        for item in self.data["favorites"]:
            self._fav_card(item)

    def _fav_icon_path(self, item: dict) -> Path | None:
        if item.get("type") == "pack":
            p = Path(item["dir"]) / "Pointer.cur"
        else:
            p = SCHEMES_DIR / item["name"] / "arrow.cur"
        return p if p.exists() else None

    def _fav_card(self, item: dict) -> None:
        card = ttk.Frame(self.fav_inner, relief="solid", borderwidth=1)
        card.pack(fill="x", padx=4, pady=4)
        icon_path = self._fav_icon_path(item)
        if icon_path:
            make_icon(card, icon_path).pack(side="left", padx=8, pady=6)
        else:
            self._custom_preview_icon(card, item).pack(side="left", padx=8, pady=6)
        ttk.Label(card, text=item["name"], font=("Microsoft YaHei UI", 10)).pack(side="left", padx=6, fill="x", expand=True)
        ttk.Button(card, text="使用", width=6, command=lambda it=item: apply_item(it)).pack(side="left", padx=4, pady=6)
        ttk.Button(card, text="查看", width=6, command=lambda it=item: self._view_item(it)).pack(side="left", padx=(4, 8), pady=6)

    def _custom_preview_icon(self, parent: tk.Widget, item: dict) -> tk.Canvas:
        c = tk.Canvas(parent, width=28, height=28, bg=BG, highlightthickness=0)
        scale = 24 / 17.0
        pts = [(x * scale + 3, y * scale + 2) for x, y in cursorgen.ARROW_POLY]
        c.create_polygon(pts, fill="#%02x%02x%02x" % tuple(item["fill"]),
                         outline="#%02x%02x%02x" % tuple(item["outline"]), width=2)
        return c

    def _view_item(self, item: dict) -> None:
        win = tk.Toplevel(self)
        win.title(f"查看 - {item['name']}")
        frame = ttk.Frame(win); frame.pack(fill="both", expand=True, padx=10, pady=10)
        if item.get("type") == "pack":
            d = Path(item["dir"])
            roles = [("Pointer.cur", "箭头"), ("Link.cur", "链接/手型"), ("Text.cur", "文本"),
                     ("Busy.ani", "后台忙碌"), ("Work.ani", "等待"), ("Unavailable.cur", "不可用")]
            for fname, label in roles:
                p = d / fname
                if not p.exists():
                    continue
                cell = ttk.Frame(frame); cell.grid(sticky="n", padx=10, pady=6)
                make_icon(cell, p, px=48).pack()
                ttk.Label(cell, text=label).pack()
        else:
            c = tk.Canvas(frame, width=96, height=96, bg=BG, highlightthickness=0)
            c.pack()
            scale = 84 / 17.0
            pts = [(x * scale + 6, y * scale + 6) for x, y in cursorgen.ARROW_POLY]
            c.create_polygon(pts, fill="#%02x%02x%02x" % tuple(item["fill"]),
                             outline="#%02x%02x%02x" % tuple(item["outline"]), width=3)

    # ---- 搜索 ----
    def _build_search(self) -> None:
        f = self.tab_search
        row = ttk.Frame(f); row.pack(fill="x", padx=12, pady=12)
        self.search_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.search_var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="搜索", command=self._do_search).pack(side="left", padx=6)
        self.search_result = tk.Listbox(f)
        self.search_result.pack(fill="both", expand=True, padx=12, pady=6)

    def _do_search(self) -> None:
        kw = self.search_var.get().lower().strip()
        self.search_result.delete(0, tk.END)
        if not kw:
            return
        pool = [x["name"] for x in self.data["favorites"]] + list(self.data["usage"])
        if SCHEMES_DIR.exists():
            pool += [p.stem for p in SCHEMES_DIR.rglob("*.cur")]
        for name in dict.fromkeys(pool):
            if kw in name.lower():
                self.search_result.insert(tk.END, name)


def main() -> int:
    if "--cli" in sys.argv:
        import main as cli
        return cli.main([a for a in sys.argv[1:] if a != "--cli"])
    App().mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
