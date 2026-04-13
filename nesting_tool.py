#!/usr/bin/env python3
"""Simple rectangular nesting tool.

Input format (UTF-8 text):
- First non-empty line: board_width board_height [min_gap]
- Following non-empty lines:
  part_id width height [qty]
  (separator can be spaces, comma, or tabs)

Output 1 (placement text):
- First line: utilization_ratio (0~1)
- Then one line per physical part instance:
  part_id x y width height rotated
  If unplaced: part_id -1 -1 width height 0

Output 2 (SVG image):
- Visualizes board and part locations.
- Unplaced parts are drawn below the board area.
"""

from __future__ import annotations

import argparse
import colorsys
import math
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Tuple


_SPLIT_RE = re.compile(r"[\s,;]+")


@dataclass
class Part:
    name: str
    width: float
    height: float


@dataclass
class Placement:
    name: str
    width: float
    height: float
    x: float = -1
    y: float = -1
    rotated: bool = False

    @property
    def placed(self) -> bool:
        return self.x >= 0 and self.y >= 0


@dataclass
class FreeRect:
    x: float
    y: float
    w: float
    h: float


class MaxRectsPacker:
    def __init__(self, board_w: float, board_h: float, gap: float) -> None:
        self.board_w = board_w
        self.board_h = board_h
        self.gap = gap
        self.free_rects: List[FreeRect] = [FreeRect(0, 0, board_w, board_h)]

    def place(self, placement: Placement, allow_rotate: bool = True) -> bool:
        candidate = self._find_position(placement.width, placement.height, allow_rotate)
        if candidate is None:
            return False

        fr_index, x, y, rw, rh, rotated = candidate
        placement.x = x
        placement.y = y
        placement.rotated = rotated
        placement.width = rw
        placement.height = rh

        used_w = rw + self.gap
        used_h = rh + self.gap
        self._split_free_rect(fr_index, x, y, used_w, used_h)
        self._prune_free_rects()
        return True

    def _find_position(
        self, w: float, h: float, allow_rotate: bool
    ) -> Optional[Tuple[int, float, float, float, float, bool]]:
        best_score = math.inf
        best: Optional[Tuple[int, float, float, float, float, bool]] = None

        for i, fr in enumerate(self.free_rects):
            for rw, rh, rotated in ((w, h, False), (h, w, True) if allow_rotate else (0, 0, False)):
                if rw <= 0 or rh <= 0:
                    continue
                need_w = rw + self.gap
                need_h = rh + self.gap
                if need_w <= fr.w and need_h <= fr.h:
                    leftover_area = fr.w * fr.h - need_w * need_h
                    short_side = min(fr.w - need_w, fr.h - need_h)
                    score = leftover_area * 0.001 + short_side
                    if score < best_score:
                        best_score = score
                        best = (i, fr.x, fr.y, rw, rh, rotated)
        return best

    def _split_free_rect(self, idx: int, used_x: float, used_y: float, used_w: float, used_h: float) -> None:
        fr = self.free_rects[idx]
        right = FreeRect(used_x + used_w, fr.y, fr.w - used_w, fr.h)
        bottom = FreeRect(fr.x, used_y + used_h, fr.w, fr.h - used_h)

        del self.free_rects[idx]

        if right.w > 1e-6 and right.h > 1e-6:
            self.free_rects.append(right)
        if bottom.w > 1e-6 and bottom.h > 1e-6:
            self.free_rects.append(bottom)

    def _prune_free_rects(self) -> None:
        pruned: List[FreeRect] = []
        for i, a in enumerate(self.free_rects):
            contained = False
            for j, b in enumerate(self.free_rects):
                if i == j:
                    continue
                if a.x >= b.x and a.y >= b.y and a.x + a.w <= b.x + b.w and a.y + a.h <= b.y + b.h:
                    contained = True
                    break
            if not contained:
                pruned.append(a)
        self.free_rects = pruned


def parse_input(path: Path) -> Tuple[float, float, float, List[Part]]:
    text = path.read_text(encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not lines:
        raise ValueError("输入文件为空。")

    first = [t for t in _SPLIT_RE.split(lines[0]) if t]
    if len(first) < 2:
        raise ValueError("首行格式应为: board_width board_height [min_gap]")

    board_w = float(first[0])
    board_h = float(first[1])
    gap = float(first[2]) if len(first) >= 3 else 15.0

    parts: List[Part] = []
    for row in lines[1:]:
        toks = [t for t in _SPLIT_RE.split(row) if t]
        if len(toks) < 3:
            raise ValueError(f"零件行格式错误: {row}")

        name = toks[0]
        width = float(toks[1])
        height = float(toks[2])
        qty = int(toks[3]) if len(toks) >= 4 else 1

        for i in range(qty):
            if qty == 1:
                pname = name
            else:
                pname = f"{name}_{i+1}"
            parts.append(Part(pname, width, height))

    return board_w, board_h, gap, parts


def run_nesting(board_w: float, board_h: float, gap: float, parts: Iterable[Part]) -> List[Placement]:
    part_list = [Placement(p.name, p.width, p.height) for p in parts]
    # Large-first ordering tends to improve utilization.
    part_list.sort(key=lambda p: max(p.width, p.height) * min(p.width, p.height), reverse=True)

    packer = MaxRectsPacker(board_w, board_h, gap)
    for p in part_list:
        packer.place(p, allow_rotate=True)
    return part_list


def utilization(board_w: float, board_h: float, placements: Iterable[Placement]) -> float:
    used = sum(p.width * p.height for p in placements if p.placed)
    return used / (board_w * board_h)


def write_result_txt(path: Path, board_w: float, board_h: float, placements: List[Placement]) -> None:
    ratio = utilization(board_w, board_h, placements)
    lines = [f"{ratio:.6f}"]
    for p in placements:
        if p.placed:
            lines.append(f"{p.name} {p.x:.2f} {p.y:.2f} {p.width:.2f} {p.height:.2f} {int(p.rotated)}")
        else:
            lines.append(f"{p.name} -1 -1 {p.width:.2f} {p.height:.2f} 0")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def color_for(name: str) -> str:
    v = sum(ord(c) for c in name) % 360
    return f"hsl({v},75%,70%)"


def write_svg(path: Path, board_w: float, board_h: float, placements: List[Placement], gap: float) -> None:
    margin = 20
    unplaced = [p for p in placements if not p.placed]
    unplaced_height = 0.0
    if unplaced:
        row_w = 0.0
        row_h = 0.0
        for p in unplaced:
            pw, ph = p.width, p.height
            if row_w + pw > board_w:
                unplaced_height += row_h + gap
                row_w, row_h = 0.0, 0.0
            row_w += pw + gap
            row_h = max(row_h, ph)
        unplaced_height += row_h + gap

    svg_w = board_w + margin * 2
    svg_h = board_h + unplaced_height + margin * 3 + 60

    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w:.0f}" height="{svg_h:.0f}" viewBox="0 0 {svg_w:.0f} {svg_h:.0f}">',
        '<style>text{font-family:Arial,sans-serif;font-size:16px;}</style>',
        f'<rect x="0" y="0" width="{svg_w:.0f}" height="{svg_h:.0f}" fill="#ffffff"/>',
        f'<text x="{margin}" y="16">Board: {board_w:.0f} x {board_h:.0f} mm, gap={gap:.0f} mm</text>',
        f'<rect x="{margin}" y="{margin+10}" width="{board_w:.2f}" height="{board_h:.2f}" fill="#f8f8f8" stroke="#222" stroke-width="2"/>',
    ]

    for p in placements:
        if p.placed:
            x = margin + p.x
            y = margin + 10 + p.y
            parts.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{p.width:.2f}" height="{p.height:.2f}" '
                f'fill="{color_for(p.name)}" stroke="#333" stroke-width="1"/>'
            )
            if p.width > 120 and p.height > 50:
                parts.append(f'<text x="{x+4:.2f}" y="{y+18:.2f}">{p.name}</text>')

    if unplaced:
        uy = margin + 30 + board_h
        parts.append(f'<text x="{margin}" y="{uy-8:.2f}" fill="#b00020">Unplaced parts:</text>')
        cx = margin
        row_h = 0.0
        for p in unplaced:
            if cx + p.width > margin + board_w:
                uy += row_h + gap
                cx = margin
                row_h = 0.0
            parts.append(
                f'<rect x="{cx:.2f}" y="{uy:.2f}" width="{p.width:.2f}" height="{p.height:.2f}" '
                f'fill="{color_for(p.name)}" stroke="#b00020" stroke-width="1"/>'
            )
            parts.append(f'<text x="{cx+3:.2f}" y="{uy+16:.2f}" fill="#b00020">{p.name}</text>')
            cx += p.width + gap
            row_h = max(row_h, p.height)

    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def _hsl_to_rgb(name: str) -> Tuple[int, int, int]:
    hue = (sum(ord(c) for c in name) % 360) / 360.0
    r, g, b = colorsys.hls_to_rgb(hue, 0.75, 0.75)
    return int(r * 255), int(g * 255), int(b * 255)


def _fill_rect_rgb(
    buf: bytearray, canvas_w: int, canvas_h: int, x: int, y: int, w: int, h: int, color: Tuple[int, int, int]
) -> None:
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(canvas_w, x + w)
    y1 = min(canvas_h, y + h)
    if x0 >= x1 or y0 >= y1:
        return
    r, g, b = color
    for yy in range(y0, y1):
        row_start = (yy * canvas_w + x0) * 3
        for xx in range(x0, x1):
            idx = row_start + (xx - x0) * 3
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b


def _stroke_rect_rgb(
    buf: bytearray, canvas_w: int, canvas_h: int, x: int, y: int, w: int, h: int, stroke: int = 1
) -> None:
    black = (34, 34, 34)
    _fill_rect_rgb(buf, canvas_w, canvas_h, x, y, w, stroke, black)
    _fill_rect_rgb(buf, canvas_w, canvas_h, x, y + h - stroke, w, stroke, black)
    _fill_rect_rgb(buf, canvas_w, canvas_h, x, y, stroke, h, black)
    _fill_rect_rgb(buf, canvas_w, canvas_h, x + w - stroke, y, stroke, h, black)


def _write_png_rgb(path: Path, canvas_w: int, canvas_h: int, rgb: bytes) -> None:
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + kind + data + struct.pack("!I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", canvas_w, canvas_h, 8, 2, 0, 0, 0)
    rows = []
    stride = canvas_w * 3
    for y in range(canvas_h):
        rows.append(b"\x00" + rgb[y * stride : (y + 1) * stride])
    idat = zlib.compress(b"".join(rows), level=9)
    data = sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    path.write_bytes(data)


def write_png(path: Path, board_w: float, board_h: float, placements: List[Placement], gap: float) -> None:
    margin = 20.0
    max_render_w = 2200.0
    unplaced = [p for p in placements if not p.placed]
    unplaced_height = 0.0
    if unplaced:
        row_w = 0.0
        row_h = 0.0
        for p in unplaced:
            if row_w + p.width > board_w:
                unplaced_height += row_h + gap
                row_w, row_h = 0.0, 0.0
            row_w += p.width + gap
            row_h = max(row_h, p.height)
        unplaced_height += row_h + gap

    logical_w = board_w + margin * 2
    logical_h = board_h + unplaced_height + margin * 3 + 60
    scale = min(1.0, max_render_w / logical_w)
    canvas_w = max(1, int(math.ceil(logical_w * scale)))
    canvas_h = max(1, int(math.ceil(logical_h * scale)))

    image = bytearray(canvas_w * canvas_h * 3)
    _fill_rect_rgb(image, canvas_w, canvas_h, 0, 0, canvas_w, canvas_h, (255, 255, 255))

    bx = int(round(margin * scale))
    by = int(round((margin + 10) * scale))
    bw = int(round(board_w * scale))
    bh = int(round(board_h * scale))

    _fill_rect_rgb(image, canvas_w, canvas_h, bx, by, bw, bh, (248, 248, 248))
    _stroke_rect_rgb(image, canvas_w, canvas_h, bx, by, bw, bh, stroke=max(1, int(round(scale))))

    for p in placements:
        if not p.placed:
            continue
        px = int(round((margin + p.x) * scale))
        py = int(round((margin + 10 + p.y) * scale))
        pw = max(1, int(round(p.width * scale)))
        ph = max(1, int(round(p.height * scale)))
        _fill_rect_rgb(image, canvas_w, canvas_h, px, py, pw, ph, _hsl_to_rgb(p.name))
        _stroke_rect_rgb(image, canvas_w, canvas_h, px, py, pw, ph, stroke=1)

    if unplaced:
        uy = margin + 30 + board_h
        cx = margin
        row_h = 0.0
        for p in unplaced:
            if cx + p.width > margin + board_w:
                uy += row_h + gap
                cx = margin
                row_h = 0.0
            px = int(round(cx * scale))
            py = int(round(uy * scale))
            pw = max(1, int(round(p.width * scale)))
            ph = max(1, int(round(p.height * scale)))
            _fill_rect_rgb(image, canvas_w, canvas_h, px, py, pw, ph, _hsl_to_rgb(p.name))
            _stroke_rect_rgb(image, canvas_w, canvas_h, px, py, pw, ph, stroke=1)
            cx += p.width + gap
            row_h = max(row_h, p.height)

    _write_png_rgb(path, canvas_w, canvas_h, bytes(image))


def main() -> None:
    parser = argparse.ArgumentParser(description="Rectangular nesting tool")
    parser.add_argument("input", type=Path, help="Input text file")
    parser.add_argument("--output-txt", type=Path, default=Path("placement.txt"), help="Output placement text")
    parser.add_argument("--output-image", type=Path, default=Path("layout.svg"), help="Output SVG image")
    parser.add_argument("--output-png", type=Path, default=Path("layout.png"), help="Output PNG image")
    args = parser.parse_args()

    board_w, board_h, gap, parts = parse_input(args.input)
    placements = run_nesting(board_w, board_h, gap, parts)
    write_result_txt(args.output_txt, board_w, board_h, placements)
    write_svg(args.output_image, board_w, board_h, placements, gap)
    write_png(args.output_png, board_w, board_h, placements, gap)

    ratio = utilization(board_w, board_h, placements)
    placed = sum(1 for p in placements if p.placed)
    print(f"Done. utilization={ratio:.4f}, placed={placed}/{len(placements)}")
    print(f"Text result: {args.output_txt}")
    print(f"Image result: {args.output_image}")
    print(f"PNG result: {args.output_png}")


if __name__ == "__main__":
    main()
