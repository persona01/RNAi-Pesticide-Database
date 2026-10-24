# -*- coding: utf-8 -*-
"""Poster figure style reference: F1 isotype grid (top) + F4 proportion forest plot (bottom).

Final canvas 237 x 170 mm @ 300 dpi, 2x supersampling.
Data: frozen snapshot v1.0.0 (2026-07-16) + reader suite evaluation (10 papers, 324 facts).
"""
import os
from PIL import Image, ImageDraw, ImageFont

DPI = 300
MM = DPI / 25.4
SS = 2
W_MM, H_MM = 237, 170
W, H = int(W_MM * MM), int(H_MM * MM)

INK = (17, 17, 17)
MUTED = (105, 105, 105)
RULE = (205, 205, 205)
C = {
    "Others": (117, 117, 117), "SIGS": (46, 125, 50), "MIGS": (230, 81, 0),
    "HIGS": (21, 101, 192), "VIGS": (106, 27, 154),
    "v16": (13, 71, 161), "faint": (190, 190, 190),
}
FB = "C:/Windows/Fonts/msyhbd.ttc"
FR = "C:/Windows/Fonts/msyh.ttc"

img = Image.new("RGB", (W * SS, H * SS), "white")
d = ImageDraw.Draw(img)


def mm(v):
    return v * MM * SS


def lw(pt):
    return max(1, int(pt * DPI / 72 * SS))


def fnt(pt, bold=False):
    return ImageFont.truetype(FB if bold else FR, max(6, int(pt * DPI / 72 * SS)))


def text(x, y, s, pt, bold=False, fill=INK, anchor="la"):
    d.text((mm(x), mm(y)), s, font=fnt(pt, bold), fill=fill, anchor=anchor)


def line(x1, y1, x2, y2, fill=RULE, pt=0.5):
    d.line([(mm(x1), mm(y1)), (mm(x2), mm(y2))], fill=fill, width=lw(pt))


def rect(x, y, w, h, fill, outline=None, pt=0.5):
    d.rectangle([mm(x), mm(y), mm(x + w), mm(y + h)], fill=fill,
                outline=outline, width=lw(pt))


def dot(x, y, r, fill):
    d.ellipse([mm(x - r), mm(y - r), mm(x + r), mm(y + r)], fill=fill)


# ============================================================ panel A
text(10, 3.0, "A   记录构成（等值图）", 20, bold=True)
text(10, 12.6, "1 个方块 = 100 条记录；四舍五入合计 7,500（+0.3%）", 9.2, fill=MUTED)

RECORDS = [("Others", 4974), ("SIGS", 1648), ("MIGS", 369), ("HIGS", 359), ("VIGS", 127)]
TOTAL = sum(n for _, n in RECORDS)
cells = []
for name, n in RECORDS:
    cells.extend([name] * int(round(n / 100.0)))     # 75 cells total

COLS, SQ, GAP = 15, 4.3, 0.75
GX, GY = 10, 18.5
for i, name in enumerate(cells[:75]):
    r, c = divmod(i, COLS)
    rect(GX + c * (SQ + GAP), GY + r * (SQ + GAP), SQ, SQ, C[name])

# headline numbers (top right)
HX = 143
text(HX, 12.4, "7,477", 26, bold=True)
text(HX, 23.4, "records  ·  1.0 版冻结快照", 8.6, fill=MUTED)
text(HX, 27.2, "267 pest species  ·  18 orders", 8.6, fill=MUTED)
text(HX, 31.0, "4,729 target genes  ·  2,357 refs", 8.6, fill=MUTED)
text(HX, 34.8, "2,313 DOI  ·  99.3% 可追溯", 8.6, fill=MUTED)

# legend (right of grid)
LX, LY = 92, 18.5
for i, (name, n) in enumerate(RECORDS):
    y = LY + i * 5.4
    rect(LX, y, 3.2, 3.2, C[name])
    text(LX + 4.2, y - 0.4, name, 9.0, bold=True)
    text(LX + 18, y - 0.4, "%s  (%4.1f%%)" % (format(n, ","), 100.0 * n / TOTAL), 8.6, fill=MUTED)

# Others split (below grid)
SY = 47.0
text(10, SY, "Others 内部分解（4,974）", 9.2, bold=True)
segs = [("注射", 3251, (80, 80, 80)), ("饲喂", 1473, (135, 135, 135)),
        ("浸泡", 90, (185, 185, 185)), ("其他", 160, (215, 215, 215))]
x, BARW = 10, 118
for label, n, col in segs:
    w = BARW * n / 4974.0
    rect(x, SY + 3.9, w, 4.4, col)
    if w > 16:
        text(x + w / 2, SY + 6.1, "%s %.1f%%" % (label, 100.0 * n / 4974.0), 7.8,
             fill="white" if col[0] < 170 else INK, anchor="mm")
    x += w
text(10, SY + 10.2, "注射占全库 43.5%：主流证据来自实验室递送，而非田间喷施", 9.0, fill=MUTED)
text(10, SY + 14.2, "——一个只有把 Others 拆开才看得见的事实", 9.0, fill=MUTED)

# ============================================================ divider
line(8, 64.5, 229, 64.5, fill=RULE, pt=0.5)

# ============================================================ panel B
text(10, 67.0, "B   逐列召回率（点估计 + Wilson 95% CI）", 20, bold=True)
text(10, 76.6, "GPT-5.6 链路 · 10 篇 · 324 条 gold 事实 · 横轴 0–100%", 9.2, fill=MUTED)

ROWS = [
    ("Target Pest", 16, 100.0, 80.6, 100.0),
    ("RNA Type", 10, 100.0, 72.2, 100.0),
    ("Feeding Material", 11, 100.0, 74.1, 100.0),
    ("Target Gene", 46, 95.7, 85.5, 98.8),
    ("Delivery Material", 16, 93.8, 71.7, 98.9),
    ("Dosage", 30, 93.3, 78.7, 98.2),
    ("RNA Length", 14, 92.9, 68.5, 98.7),
    ("Relative mRNA Level", 48, 87.5, 75.3, 94.1),
    ("Duration", 16, 87.5, 64.0, 96.5),
    ("Phenotypic Result", 52, 86.5, 74.7, 93.3),
    ("Gene Function", 21, 81.0, 60.0, 92.3),
    ("Application Method", 4, 75.0, 30.1, 95.4),
]
AX0, AX1 = 100, 197
TOPY, RH = 83.0, 5.0


def sx(p):
    return AX0 + (AX1 - AX0) * p / 100.0


line(sx(90.7), TOPY - 1.4, sx(90.7), TOPY + RH * len(ROWS), fill=(230, 81, 0), pt=0.5)
text(sx(90.7) + 1.2, TOPY - 3.0, "整体 90.7%", 7.8, fill=(230, 81, 0))

for i, (name, n, p, lo, hi) in enumerate(ROWS):
    y = TOPY + i * RH + RH / 2
    thin = n < 10
    col = C["faint"] if thin else C["v16"]
    text(96, y, name, 9.0, fill=MUTED if thin else INK, anchor="rm")
    line(sx(lo), y, sx(hi), y, fill=col, pt=1.0)
    for xx in (sx(lo), sx(hi)):
        line(xx, y - 0.85, xx, y + 0.85, fill=col, pt=1.0)
    dot(sx(p), y, 0.72, col)
    text(200, y, "%4.1f%%" % p, 8.8, fill=MUTED if thin else INK, anchor="lm")
    text(213, y, "n=%d" % n, 8.4, fill=MUTED, anchor="lm")

ay = TOPY + RH * len(ROWS) + 0.4
line(AX0, ay, AX1, ay, fill=(150, 150, 150), pt=0.5)
for t in (0, 25, 50, 75, 100):
    line(sx(t), ay, sx(t), ay + 0.9, fill=(150, 150, 150), pt=0.5)
    text(sx(t), ay + 1.4, "%d%%" % t, 8.2, fill=MUTED, anchor="ma")

text(10, ay + 5.6, "灰显行 n=4，区间宽 65 个百分点：不构成可引用排序，也不应与其他行比较", 8.8, fill=MUTED)
text(10, ay + 10.0, "CI = Wilson score interval；单轮单次运行，未画 SD。用条形图会把重叠的区间画成确定排序。", 8.8, fill=MUTED)

# ============================================================ footer
line(8, 159, 229, 159, fill=RULE, pt=0.5)
text(10, 160.4, "Data: frozen snapshot v1.0.0 (2026-07-16) · PostgreSQL 16.14 · 示例仅作风格参考，非最终版面", 8.0, fill=MUTED)
text(10, 164.2, "等值图回答“有多大”（不被 39 倍差异压平），森林图回答“多可信”（区间重叠即不可排序）。", 8.0, fill=MUTED)

out = os.path.dirname(os.path.abspath(__file__))
png = os.path.join(out, "sample_F1_F4.png")
img.resize((W, H), Image.LANCZOS).save(png, dpi=(DPI, DPI))
print("saved", png, (W, H))
