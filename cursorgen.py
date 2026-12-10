# -*- coding: utf-8 -*-
"""cursorgen —— 生成自定义箭头光标 .cur 文件（纯 Python，无第三方依赖）

模仿 Win11 指针样式页的逻辑：白箭头 + 自定义边框色/填充色 + 大小可调。
生成原理：超采样栅格化箭头多边形 -> 写入带热点的 CUR（ICO 变体）文件。
"""
import struct
from pathlib import Path

# 经典 Windows 箭头多边形（单位坐标，约 17 单位高）
ARROW_POLY = [
    (0.0, 0.0), (0.0, 15.2), (3.0, 12.2), (5.4, 17.0),
    (7.4, 16.0), (5.0, 11.4), (10.6, 11.4),
]

SS = 4  # 超采样倍数


def _point_in_poly(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    """射线法 even-odd 判定"""
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _render(size: int, outline: tuple[int, int, int], fill: tuple[int, int, int]) -> tuple[bytes, bytes, int]:
    """渲染 BGRA 像素与 AND 掩码，返回 (xor_data, and_data, hotspot_y)"""
    scale = size / 17.0
    poly = [(x * scale, y * scale) for x, y in ARROW_POLY]
    big = size * SS
    bpoly = [(x * SS, y * SS) for x, y in poly]
    border_px = scale * 1.1 * SS  # 边框宽度约 1.1 单位

    # 超采样栅格化
    alpha = [[0.0] * size for _ in range(size)]
    xs = [(i + 0.5) / SS for i in range(big)]
    for by in range(big):
        cy = by / SS
        row_hits = []
        for bx in xs:
            row_hits.append(1.0 if _point_in_poly(bx, cy, bpoly) else 0.0)
        ty = by // SS
        for bx, hit in enumerate(row_hits):
            tx = bx // SS
            alpha[ty][tx] += hit / (SS * SS)

    # 边框距离判定：像素中心在多边形内且靠近边缘
    def edge_dist(tx: int, ty: int) -> float:
        d = 1e9
        n = len(poly)
        j = n - 1
        cx, cy = tx + 0.5, ty + 0.5
        for i in range(n):
            ax, ay = poly[i]
            bx, by = poly[j]
            vx, vy = bx - ax, by - ay
            wx, wy = cx - ax, cy - ay
            t = max(0.0, min(1.0, (wx * vx + wy * vy) / (vx * vx + vy * vy or 1.0)))
            px, py = ax + t * vx - cx, ay + t * vy - cy
            d = min(d, (px * px + py * py) ** 0.5)
            j = i
        return d

    border_w = scale * 1.15

    # XOR 数据（BGRA，自底向上）
    xor = bytearray()
    for ty in range(size - 1, -1, -1):
        for tx in range(size):
            a = alpha[ty][tx]
            if a <= 0.02:
                xor += b"\x00\x00\x00\x00"
                continue
            if edge_dist(tx, ty) < border_w:
                r, g, b = outline
            else:
                r, g, b = fill
            xor += bytes((b, g, r, int(a * 255)))

    # AND 掩码（1bpp，行按 4 字节对齐；alpha 已有，全 0 即可，但 alpha<2% 处置 1 使边缘干净）
    stride = ((size + 31) // 32) * 4
    and_rows = []
    for ty in range(size - 1, -1, -1):
        row = bytearray(stride)
        for tx in range(size):
            if alpha[ty][tx] <= 0.02:
                row[tx // 8] |= 0x80 >> (tx % 8)
        and_rows.append(bytes(row))
    and_data = b"".join(and_rows)
    hotspot = max(1, int(round(2 * scale)))
    return bytes(xor), and_data, hotspot


def write_cur(path: str | Path, size: int, outline: tuple[int, int, int],
              fill: tuple[int, int, int], hotspot: tuple[int, int] | None = None) -> Path:
    """写出一个 .cur 文件（单尺寸、32bpp BGRA）"""
    xor, and_data, hy = _render(size, outline, fill)
    hx = hotspot[0] if hotspot else max(1, int(round(2 * size / 17.0)))
    bmp_size = 40 + len(xor) + len(and_data)
    # ICONDIR
    out = struct.pack("<HHH", 0, 2, 1)  # type 2 = cursor
    # ICONDIRENTRY（cursor: w/h 各占 1 字节，热点 2 字节）
    out += struct.pack("<BBBBHHII", size & 0xFF, size & 0xFF, 0, 0,
                       hx & 0xFFFF, hy & 0xFFFF, bmp_size, 22)
    # BITMAPINFOHEADER（biHeight = 2*size）
    out += struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                       len(xor) + len(and_data), 0, 0, 0, 0)
    out += xor + and_data
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(out)
    return p


def generate_scheme(dir_path: str | Path, name: str, size: int,
                    outline: tuple[int, int, int], fill: tuple[int, int, int]) -> Path:
    """生成一套方案（当前仅替换标准箭头角色 Arrow），返回 .cur 路径"""
    d = Path(dir_path) / name
    return write_cur(d / "arrow.cur", size, outline, fill)


if __name__ == "__main__":
    import sys
    out = generate_scheme(".", "test", 32, (30, 30, 30), (255, 255, 255))
    print(f"generated: {out} size={out.stat().st_size}")
    if len(sys.argv) > 1 and sys.argv[1] == "apply":
        import gui
        gui.apply_scheme({"Arrow": str(out.resolve())})
        print("applied")
