#!/usr/bin/env python3
"""Render a Christmas tree for a 2x2 wall of 32x32 panels (64x64, looping GIF).

The panels of a wall drift apart over time (about 0.5 s per 20 minutes). This
animation is made so that the drift does not show:

- Everything that crosses a panel edge stands still: the tree, the trunk, the
  star and the snow on the ground.
- Everything that moves stays inside one 32x32 panel: each light is one pixel
  with its own random rhythm, and each snowflake appears, sinks a few pixels and
  fades out again inside the panel where it started.

So no movement runs from one panel into the next one, and a panel that is ahead
or behind only twinkles at other moments, which looks random anyway.

    python tools/generate_christmas_gif.py /path/to/kerst.gif [SEED]
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from PIL import Image

SIZE = 64
PANEL = 32
FRAMES = 24
DURATION_MS = 120

BG = (0, 0, 0)
GREENS = [(0, 70, 20), (0, 95, 30), (10, 120, 40)]
TRUNK = (90, 45, 10)
SNOW_GROUND = (150, 160, 175)
STAR = (255, 210, 40)
STAR_GLOW = (120, 90, 10)
GARLAND = (170, 130, 30)
LIGHT_COLOURS = [(255, 0, 0), (255, 170, 0), (0, 90, 255), (255, 0, 200), (255, 255, 255)]
CX = 40.5  # the middle of the tree: right of centre, Santa stands on the left
# Santa, standing in the bottom left panel. R red, W white, S skin, K dark (black is off on
# an LED), Y gold buckle. WAVE is his right arm (on the right of the picture) raised.
SANTA = [
    "....RRRR..W.",
    "...RRRRRRWW.",
    "..WWWWWWWW..",
    "..SSSSSSSS..",
    "..SKSSSSKS..",
    "..WSSRRSSW..",
    ".WWWWWWWWWW.",
    ".WWWWWWWWWW.",
    "..WWWWWWWW..",
    ".RRRWWWWRRR.",
    "RRRRRWWRRRRR",
    "RRRRRWWRRRRR",
    "WRKKKYYKKKRW",
    ".RRRRWWRRRR.",
    ".RRRRWWRRRR.",
    ".RRR....RRR.",
    ".KKK....KKK.",
    "KKKK....KKKK",
]
SANTA_WAVE = {(11, 10): None, (11, 11): None, (11, 12): None, (12, 9): "R", (12, 8): "R", (12, 7): "W", (11, 12): "K"}
SANTA_AT = (2, 44)
SANTA_COLOURS = {"R": (210, 10, 10), "W": (235, 235, 235), "S": (255, 160, 110), "K": (45, 45, 45), "Y": (255, 200, 0)}


def tree_mask() -> dict[tuple[int, int], tuple[int, int, int]]:
    """The static tree: three tiers of green, darker at the edges."""
    px: dict[tuple[int, int], tuple[int, int, int]] = {}
    cx = CX
    tiers = [(9, 25, 10), (20, 40, 15), (32, 54, 21)]  # (top y, bottom y, half width at bottom)
    for top, bottom, half in tiers:
        for y in range(top, bottom + 1):
            w = half * (y - top + 2) / (bottom - top + 2)
            for x in range(SIZE):
                d = abs(x + 0.5 - cx)
                if d <= w:
                    edge = d / max(w, 1)
                    shade = 0 if edge > 0.75 else (1 if edge > 0.4 else 2)
                    px[(x, y)] = GREENS[shade]
    for y in range(55, 60):
        for x in range(int(CX) - 2, int(CX) + 4):
            px[(x, y)] = TRUNK
    return px


def garland(tree: dict) -> dict[tuple[int, int], tuple[int, int, int]]:
    """Static gold garlands: gentle diagonal lines over each tier."""
    px = {}
    for y0, slope in [(17, 0.35), (31, 0.3), (46, 0.25)]:
        for x in range(SIZE):
            y = int(round(y0 + slope * (x - CX)))  # from top left to bottom right
            if (x, y) in tree and x % 2 == 0:
                px[(x, y)] = GARLAND
    return px


def star() -> dict[tuple[int, int], tuple[int, int, int]]:
    px = {}
    d = int(CX) - 31  # the star was drawn for a tree in the middle (31.5)
    for x, y in [(31, 4), (32, 4), (30, 5), (31, 5), (32, 5), (33, 5), (31, 6), (32, 6), (31, 3), (32, 3), (29, 5), (34, 5), (30, 7), (33, 7)]:
        px[(x + d, y)] = STAR
    for x, y in [(31, 2), (32, 2), (28, 5), (35, 5), (29, 7), (34, 7)]:
        px[(x + d, y)] = STAR_GLOW
    return px


def santa(wave: bool) -> dict[tuple[int, int], tuple[int, int, int]]:
    grid = {(x, y): ch for y, row in enumerate(SANTA) for x, ch in enumerate(row) if ch != "."}
    if wave:
        for p, ch in SANTA_WAVE.items():
            if ch is None:
                grid.pop(p, None)
            else:
                grid[p] = ch
    ox, oy = SANTA_AT
    return {(ox + x, oy + y): SANTA_COLOURS[ch] for (x, y), ch in grid.items()}


def ground() -> dict[tuple[int, int], tuple[int, int, int]]:
    px = {}
    for y in range(60, 64):
        for x in range(SIZE):
            if y > 60 or (x * 7 % 5) != 0:
                px[(x, y)] = SNOW_GROUND
    return px


def scale(c: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    return tuple(int(v * f) for v in c)  # type: ignore[return-value]


def blend(a, b, f):
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("kerst.gif")
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 2026)
    tree = tree_mask()
    base = {**tree, **garland(tree), **ground(), **star()}
    # Santa and his waving arm stay inside the bottom left panel
    santa_still, santa_wave = santa(False), santa(True)
    assert all(x < PANEL and y >= PANEL for x, y in {**santa_still, **santa_wave})
    base_all = {**base, **santa_still, **santa_wave}  # where snow must not fall

    # lights: a bright pixel with a glow around it, on the tree, apart from each other; the
    # glow stays inside the panel of the light
    def glow(p):
        return [(p[0] + dx, p[1] + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if (p[0] + dx) // PANEL == p[0] // PANEL and (p[1] + dy) // PANEL == p[1] // PANEL]
    spots = [p for p, c in tree.items() if c in GREENS and base.get(p) in GREENS and p[1] > 11
             and all(base.get(g) in GREENS for g in glow(p))]
    lights = []
    taken: set[tuple[int, int]] = set()
    rng.shuffle(spots)
    for p in spots:
        if len(lights) >= 22:
            break
        if any((p[0] + dx, p[1] + dy) in taken for dx in range(-3, 4) for dy in range(-3, 4)):
            continue
        taken.add(p)
        period = rng.choice([6, 8, 12, 24])  # divides FRAMES: the loop has no seam
        lights.append((p, rng.choice(LIGHT_COLOURS), period, rng.randrange(period)))

    # snowflakes: each lives inside one panel, in the black around the tree
    flakes = []
    for qx in (0, 1):
        for qy in (0, 1):
            for _ in range(5):
                for _try in range(50):
                    x = qx * PANEL + rng.randrange(1, PANEL - 1)
                    y = qy * PANEL + rng.randrange(0, PANEL - 8)
                    life = rng.choice([12, 24])
                    fall = life // 4  # one pixel per four frames
                    path = [(x, y + k) for k in range(fall + 1)]
                    if all((px, py) not in base_all and py // PANEL == qy for px, py in path):
                        flakes.append((x, y, life, rng.randrange(FRAMES), fall))
                        break

    frames = []
    for f in range(FRAMES):
        img = Image.new("RGB", (SIZE, SIZE), BG)
        pix = img.load()
        for (x, y), c in base.items():
            pix[x, y] = c
        # Santa waves for half of the loop, in steps of three frames
        for (x, y), c in (santa_wave if (f // 3) % 2 and f < FRAMES // 2 else santa_still).items():
            pix[x, y] = c
        for (x, y), c, period, phase in lights:
            t = ((f + phase) % period) / period
            # mostly fully on, with a short dip: clear lights that still twinkle
            k = 1.0 if t < 0.6 else (0.25 if t < 0.85 else 0.6)
            pix[x, y] = blend(GREENS[0], c, k)
            for g in glow((x, y)):
                pix[g[0], g[1]] = blend(base[g], c, 0.35 * k)
        for x, y, life, start, fall in flakes:
            age = (f - start) % FRAMES
            if age >= life:
                continue
            a = math.sin(math.pi * (age + 0.5) / life)  # fade in and out
            yy = y + age * fall // life
            pix[x, yy] = scale((230, 235, 255), a)
        frames.append(img)

    # one palette for all frames keeps the GIF small and stable
    big = Image.new("RGB", (SIZE * FRAMES, SIZE))
    for i, fr in enumerate(frames):
        big.paste(fr, (i * SIZE, 0))
    pal = big.quantize(colors=64, method=Image.Quantize.MEDIANCUT)
    q = [fr.quantize(palette=pal, dither=Image.Dither.NONE) for fr in frames]
    q[0].save(out, save_all=True, append_images=q[1:], duration=DURATION_MS, loop=0, optimize=False, disposal=1)
    print(f"{out}: {out.stat().st_size} bytes, {FRAMES} frames, {len(lights)} lights, {len(flakes)} flakes")


if __name__ == "__main__":
    main()
