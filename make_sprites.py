#!/usr/bin/env python3
"""
Generator of upgrade stage sprites for the Tilta towers.

Main principle: the base sprites of Support Beacon and Corpse Reclaimer are NOT
touched. The player already has them in the game, and an upgrade must look like
the same building, only better, not like a different one. So the stages are drawn
ON TOP of the base sheet: a ring around the silhouette and a glow on the core.
Soul Anchor is entirely new, its base cell is drawn procedurally, and the stages
use the same overlay.

SHEET LAYOUT (from MapTilesLoader.loadObject):

    if (baseImage.getWidth() > objW * 16) hasFill = true;
    hMax = 1; vMax = 8;
    if (hasFill) { hMax = 2; vMax = 6; }

The sheet is a grid of objW*16 x objH*16 cells: either 1 column of 8 rows or 2 of 6.
A tile in the game is 16px, not 32. All our towers are 2x2, so the cell is 32x32,
the sheet 32x256, one column - exactly how the sprites already working in the game
are made; the geometry is not changed.

Meaning of the rows (from the working sprites): 0 - finished building, 1..5 - stages
of ruin from almost intact to rubble, 6 - semi-transparent ghost for the placement
preview, 7 - finished building without the glowing core.

The service layers collision/data/particle do not depend on the stage and are the
same for all our towers (shared 2x2 geometry), so they are copied from the base tower.
"""
import math
import pathlib
import re
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("нужен Pillow: pip install pillow --break-system-packages")

ROOT = pathlib.Path(__file__).parent
MAPS = ROOT / "assets/res/maps"
ICONS = ROOT / "assets/res/GUI/gameState/images"

CELL = 32
ROWS = 8
CLEAR = (0, 0, 0, 0)
# Donor layers remain only for collision/data/particle as a historical
# input; everything we ship into the game is now generated. shadow is deliberately absent:
# there is no donor for it, we create it from scratch.
LAYERS = ("collision", "data", "particle")

# Stage ring: silver on the first upgrade, gold on the second.
STAGE_RING = [None, (168, 178, 198, 255), (222, 182, 74, 255)]
# How much to brighten the core and accents per stage.
STAGE_GLOW = [0, 26, 52]


def brighten(img, amount):
    """Glow on bright pixels: the core and accents; the dark outline is left alone."""
    if amount <= 0:
        return img
    out = img.copy()
    a = out.load()
    w, h = out.size
    for y in range(h):
        for x in range(w):
            r, g, b, al = a[x, y]
            if al == 0 or max(r, g, b) < 110:
                continue
            a[x, y] = (min(255, r + amount), min(255, g + amount), min(255, b + amount), al)
    return out


def add_ring(cell, color, cx=16, cy=13, radius=13):
    """
    The ring is drawn ONLY over empty pixels so as not to eat the tower's silhouette.
    This way the upgrade reads as a frame around a familiar building.
    """
    out = cell.copy()
    d = ImageDraw.Draw(out)
    probe = Image.new("RGBA", out.size, CLEAR)
    ImageDraw.Draw(probe).ellipse([cx - radius, cy - radius, cx + radius, cy + radius], outline=color)
    src = probe.load()
    dst = out.load()
    w, h = out.size
    for y in range(h):
        for x in range(w):
            if src[x, y][3] and dst[x, y][3] == 0:
                dst[x, y] = color
    del d
    return out


def decorate(cell, stage, ring_center=(16, 13), ring_radius=13):
    out = brighten(cell, STAGE_GLOW[stage])
    if STAGE_RING[stage]:
        out = add_ring(out, STAGE_RING[stage], ring_center[0], ring_center[1], ring_radius)
    return out


# --- Soul Anchor: the base cell is drawn from scratch ----------------------------
# TOP-DOWN VIEW. The game draws buildings from above, not in profile: the vanilla
# Essence Altar is a round stone rim with gems along the edge, a purple bowl
# inside and a glyph in the centre. The first version of this sprite was drawn from the side
# (base at the bottom, bowl above it) and stood out in the game.
ANCHOR = dict(
    edge=(24, 18, 30, 255),        # dark outline
    stone=(84, 74, 96, 255),       # rim stone
    stoneLight=(126, 112, 142, 255),
    stoneDark=(56, 48, 68, 255),
    pool=(96, 44, 150, 255),       # purple bowl
    poolLight=(140, 74, 205, 255),
    gem=(196, 128, 255, 255),      # gems along the edge
    gemLight=(232, 196, 255, 255),
    hook=(198, 156, 74, 255),      # brass anchor hooks
    hookLight=(238, 206, 128, 255),
    soul=(226, 176, 255, 255),     # soul in the centre
    soulCore=(255, 246, 255, 255),
)


def _disc(d, cx, cy, r, fill, outline=None):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=outline)


def anchor_cell(with_core=True):
    """
    Top view: a stone rim with gems, a violet bowl, a soul in the center,
    four brass hooks on the diagonals. Light falls from the top left, like on
    vanilla buildings.
    """
    img = Image.new("RGBA", (CELL, CELL), CLEAR)
    d = ImageDraw.Draw(img)
    p = ANCHOR
    cx = cy = 16

    # diagonal hooks first, so the rim lies over their ends
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        hx, hy = cx + dx * 12, cy + dy * 12
        d.line([(hx, hy), (hx - dx * 3, hy - dy * 3)], fill=p["hook"])
        d.point((hx, hy), p["hookLight"])
        d.point((hx - dx, hy), p["hook"])

    # rim: dark backing, stone, top highlight
    _disc(d, cx, cy, 13, p["edge"])
    _disc(d, cx, cy, 12, p["stone"])
    d.arc([cx - 12, cy - 12, cx + 12, cy + 12], 190, 340, fill=p["stoneLight"])
    d.arc([cx - 12, cy - 12, cx + 12, cy + 12], 20, 160, fill=p["stoneDark"])

    # bowl
    _disc(d, cx, cy, 9, p["edge"])
    _disc(d, cx, cy, 8, p["pool"])
    _disc(d, cx - 1, cy - 1, 6, p["poolLight"])

    # gems along the edge: eight around the circle
    for i in range(8):
        ang = i * 45
        gx = int(round(cx + 10.5 * math.cos(math.radians(ang))))
        gy = int(round(cy + 10.5 * math.sin(math.radians(ang))))
        d.rectangle([gx - 1, gy - 1, gx + 1, gy + 1], fill=p["gem"], outline=p["edge"])
        d.point((gx, gy - 1), p["gemLight"])

    if with_core:
        # soul: a drop with a pinched top, highlight top-left
        _disc(d, cx, cy + 1, 3, p["soul"])
        d.line([(cx, cy - 4), (cx, cy - 1)], fill=p["soul"])
        d.point((cx, cy - 5), p["soulCore"])
        d.point((cx - 1, cy), p["soulCore"])
        d.point((cx, cy + 1), p["soulCore"])
    return img


# Share of opaque pixels per construction stage, taken from the VANILLA
# Crystal Motivator (res/maps/base/crystalMotivator.png): its rows contain
# 644 / 584 / 535 / 435 / 309 / 189 pixels. Our beacon and reclaimer are made
# from that sheet and inherit the proportions on their own; Soul Anchor is drawn from scratch,
# and it used to fade to zero: row 5 was EMPTY.
#
# Row 5 is CONSTRUCTION_PHASE_1 (MapTilesLoader.tempGetCurrentGID for a
# single-column sheet: 0=BASE, 1..5=PHASE_5..PHASE_1, 6=OUTLINE, 7=ABANDONED).
# So as soon as the first resource arrived at the site, the anchor vanished from the map
# completely and popped back only near the end: it looked as if the building
# had sunk into the ground.
BUILD_PHASE_FRACTIONS = [1.0, 584 / 644, 535 / 644, 435 / 644, 309 / 644, 189 / 644]


def erode(cell, fraction, seed):
    """
    Construction stage: keep the given FRACTION of opaque pixels, starting from
    the bottom - the building grows from the base up, as in vanilla.

    There used to be a threshold on the absolute score value here, and at the
    last stages it removed everything. Now we count exactly as many pixels as
    needed, so an empty row cannot happen in principle.

    Deterministic, no random: otherwise every rebuild would give new bytes
    and the diff would lose its meaning.
    """
    out = cell.copy()
    a = out.load()
    w, h = out.size
    scored = []
    for y in range(h):
        for x in range(w):
            if a[x, y][3] == 0:
                continue
            # the higher the pixel, the larger its score and the earlier it disappears
            scored.append(((h - y) * 3 + ((x * 7 + y * 13 + seed * 31) % 11), x, y))
    keep = int(round(len(scored) * fraction))
    scored.sort()
    for _, x, y in scored[keep:]:
        a[x, y] = CLEAR
    return out


def ghost(cell):
    out = cell.copy()
    a = out.load()
    w, h = out.size
    for y in range(h):
        for x in range(w):
            r, g, b, al = a[x, y]
            if al:
                a[x, y] = (r, g, b, 110)
    return out


def anchor_sheet(stage):
    full = decorate(anchor_cell(), stage, (16, 16), 15)
    sheet = Image.new("RGBA", (CELL, CELL * ROWS), CLEAR)
    sheet.paste(full, (0, 0))
    for i in range(1, 6):
        sheet.paste(erode(full, BUILD_PHASE_FRACTIONS[i], i), (0, CELL * i))
    sheet.paste(ghost(full), (0, CELL * 6))
    sheet.paste(decorate(anchor_cell(with_core=False), stage, (16, 16), 15), (0, CELL * 7))
    return sheet


# --- FOURTH TIER: BRANCHES -------------------------------------------------------
# Vanilla third-tier branches differ precisely by colour: bowTowerUpgrade3Fire,
# ...Ice, ...Poison are the same silhouette in different colouring. We do the same:
# take the second-stage sheet (gold ring), tint the core to the element and
# add a second, inner ring in the branch colour.
BRANCH_TINT = {
    "Fire": (255, 138, 54),
    "Ice": (140, 208, 255),
    "Lightning": (255, 232, 120),
    "Poison": (150, 226, 110),
}


def tint(cell, color, strength=0.45):
    """Blend bright pixels with the branch color; the dark outline is left alone."""
    out = cell.copy()
    a = out.load()
    w, h = out.size
    for y in range(h):
        for x in range(w):
            r, g, b, al = a[x, y]
            if al == 0 or max(r, g, b) < 110:
                continue
            a[x, y] = (
                int(r + (color[0] - r) * strength),
                int(g + (color[1] - g) * strength),
                int(b + (color[2] - b) * strength),
                al,
            )
    return out


def branch_sheet(tier2_sheet, branch):
    """Branch sheet: the second stage recolored for the element, plus an inner ring."""
    color = BRANCH_TINT[branch]
    ring = (color[0], color[1], color[2], 255)
    out = Image.new("RGBA", tier2_sheet.size, CLEAR)
    for r in range(ROWS):
        cell = tier2_sheet.crop((0, r * CELL, CELL, r * CELL + CELL))
        if cell.getbbox() is None:
            continue
        if r == 6:
            out.paste(ghost(cell), (0, r * CELL))
            continue
        out.paste(add_ring(tint(cell, color), ring, 16, 13, 10), (0, r * CELL))
    return out


def upgrade_sheet(base_sheet, stage):
    """Stage of an existing tower: the same sheet, decorated row by row."""
    out = Image.new("RGBA", base_sheet.size, CLEAR)
    for r in range(ROWS):
        cell = base_sheet.crop((0, r * CELL, CELL, r * CELL + CELL))
        if cell.getbbox() is None:
            continue
        # do not brighten the ghost row, otherwise it stops being a ghost
        out.paste(decorate(cell, stage) if r != 6 else ghost(decorate(cell, 0)), (0, r * CELL))
    return out


# --- BUILD BUTTON ICON -----------------------------------------------------------
# The vanilla icon in the build panel is NOT a cut-out sprite on a transparent
# background but an opaque 170x50 tile: a small piece of map with the
# building standing on it at 1:1 scale. Our icons were 32x32 with alpha, so the panel
# showed through under the tower.
#
# We draw the ground ourselves, but in the game's tones: the palette is taken from vanilla icons
# (grass from banishTower.png, earth from essenceAltar.png). The noise is deterministic,
# no random, so a rebuild gives the same bytes.
ICON_W, ICON_H = 170, 50

# The icon ground is NOT drawn by me but cut from a game screenshot:
# artsrc/ground-grass.png, a 170x50 piece at 1:1 scale, found by searching through
# all screenshots (clean daytime grass with no buildings, labels or objects) and
# turned back into pixel art by quantizing to 10 colours: JPEG blurs
# edges, while the game draws crisp pixels.
#
# The synthetic palette noise that used to be here read like TV static among the
# vanilla icons: real grass has larger patches with a slant.
GROUND = ROOT / "artsrc/ground-grass.png"

# Each tower gets its own offset and mirroring, so the three icons do not look
# like one picture copy-pasted three times.
ICON_SHIFT = {
    "supportBeacon": (0, False),
    "corpseReclaimer": (57, True),
    "soulAnchor": (113, False),
}


# --- SUMMONING HOUSE --------------------------------------------------------------
# Same size as vanilla housing: HousingFlags declares 7x7 tiles.
#
# The sheet geometry comes from the loader, not by eye. MapTilesLoader reads
# res/maps/base/<file>.png and does
#   getSubImage(spriteX * objW * 16, spriteY * objH * 16, objW * 16, objH * 16)
# with hMax = 1 and vMax = 8, so the sheet must be EXACTLY 112 x 896. Not a pixel
# wider: the check "if (baseImage.getWidth() > objW * 16) hasFill = true"
# would switch the building into the two-column fill mode, where we already
# got an NPE in getTileLayer.
#
# TOP-DOWN VIEW. The first version was drawn as a facade (windows, door, gable
# roof), and that is simply wrong: the game looks at buildings strictly from above.
# The visual language is taken from real sprites (housing 7x7, essenceAltar 5x5, bowTower 3x3):
#
#   * a roof reads as a square with a diagonal "X" ridge from the corners to the centre;
#   * the fence is thin rails in dressed-wood colour with square posts;
#   * the composition is a YARD: several small objects scattered over a patch,
#     with empty space between them, not one monolithic slab over the whole square;
#   * the ground under the building is not drawn, the terrain shows through;
#   * light from the top-left: highlight on the top and left edges, shadow bottom-right;
#   * the dark outline is nearly black, not grey.
#
# The palette is picked with an eyedropper from the same files, not chosen by eye.
LANTERN_CELL = 112

L_OUTLINE = (18, 18, 11, 255)      # outline, housing
L_CANVAS_DARK = (47, 47, 28, 255)  # canvas shadow
L_CANVAS = (78, 78, 46, 255)       # roof canvas
L_CANVAS_LIT = (122, 122, 73, 255) # canvas highlight
L_WOOD = (143, 90, 0, 255)         # fence rails
L_WOOD_DARK = (64, 40, 0, 255)     # posts and shadow
L_STONE = (98, 98, 58, 255)        # flagstones, the same tone as housing
# The "magic" palette is taken pixel for pixel from the vanilla Essence Altar, the
# closest relative of the house by category. What matters there: the outline is PURE
# BLACK (not an undertone like housing), fills are FLAT in two or three tones, no
# gradients, and the soft shadow is separate semi-transparent black.
L_SOUL = (147, 123, 255, 255)      # top purple tone
L_SOUL_DEEP = (94, 61, 235, 255)   # main tone
L_SOUL_MID = (110, 77, 251, 255)   # intermediate, for dithering
L_SOUL_LIT = (255, 255, 255, 255)  # core, white on the altar
L_MAGIC_EDGE = (0, 0, 0, 255)      # outline of magic objects
L_MAGIC_SOFT = (0, 0, 0, 54)       # soft shadow under them
L_PLINTH = (1, 43, 61, 255)        # dark teal altar stone
L_PLINTH_LIT = (1, 75, 106, 255)
L_STEEL = (175, 175, 175, 255)     # silver setting
L_STEEL_DARK = (26, 26, 26, 255)
L_GEM = (20, 143, 194, 255)        # teal gems of the setting


# The construction is taken from housing under magnification, not by eye. What the pixels show:
#
#   A RAIL is not a line but a three-row bevel: top row light, middle the main tone,
#   bottom dark, with plank seams every few pixels along it.
#   A POST is a ball at the top end (a circle with an outline and a highlight notch) plus
#   a 2px upright with a dark right edge.
#   BRACKETS sit on the rail: small grey-sand blocks, not full posts.
#   The ROOF is not a square: a silhouette with cut corners, a fill of patches in four tones
#   in 2-4px clusters, ONE bright diagonal ridge (the second is barely visible),
#   a light edge top-left and a shadow offset bottom-right BEHIND the silhouette.
#   A CRATE: a sand-coloured frame with three green bundles inside.
L_RAIL_LIT = (176, 116, 16, 255)
L_RAIL = (143, 90, 0, 255)
L_RAIL_DARK = (74, 46, 0, 255)
L_BRACKET = (150, 146, 120, 255)
L_CRATE = (168, 150, 112, 255)
L_BUNDLE = (86, 138, 34, 255)
L_SHADOW = (14, 14, 8, 110)


def _rail_h(d, x1, x2, y):
    """Horizontal rail: a three-row bevel plus plank seams."""
    d.line([x1, y, x2, y], fill=L_RAIL_LIT)
    d.line([x1, y + 1, x2, y + 1], fill=L_RAIL)
    d.line([x1, y + 2, x2, y + 2], fill=L_RAIL_DARK)
    for sx in range(x1 + 5, x2 - 2, 7):
        d.point((sx, y + 1), fill=L_RAIL_DARK)


def _rail_v(d, x, y1, y2):
    d.line([x, y1, x, y2], fill=L_RAIL_LIT)
    d.line([x + 1, y1, x + 1, y2], fill=L_RAIL)
    d.line([x + 2, y1, x + 2, y2], fill=L_RAIL_DARK)
    for sy in range(y1 + 5, y2 - 2, 7):
        d.point((x + 1, sy), fill=L_RAIL_DARK)


def _post(d, x, y, height=14):
    """Post: a 2px upright and a ball on the top end."""
    d.line([x, y + 3, x, y + height], fill=L_RAIL)
    d.line([x + 1, y + 3, x + 1, y + height], fill=L_RAIL_DARK)
    d.ellipse([x - 3, y - 2, x + 4, y + 5], fill=L_RAIL, outline=L_OUTLINE)
    d.point((x - 1, y), fill=L_RAIL_LIT)
    d.point((x, y + 1), fill=L_OUTLINE)


def _bracket(d, x, y):
    d.rectangle([x, y - 1, x + 2, y + 3], fill=L_BRACKET, outline=L_OUTLINE)


def _crate(d, x, y):
    d.rectangle([x, y, x + 8, y + 10], fill=L_CRATE, outline=L_OUTLINE)
    for i in range(3):
        d.line([x + 1, y + 2 + i * 3, x + 7, y + 2 + i * 3], fill=L_BUNDLE)


def _hut(cell, d, x, y, size, seed):
    """Tent from above: a blob with cut corners, spots, one ridge, a shadow."""
    # shadow behind the silhouette, offset bottom-right
    d.polygon([(x + 4, y + 3), (x + size + 2, y + 3), (x + size + 2, y + size + 2),
               (x + 4, y + size + 2)], fill=L_SHADOW)
    # silhouette with cut corners
    poly = [(x + 3, y), (x + size - 3, y), (x + size, y + 3), (x + size, y + size - 3),
            (x + size - 3, y + size), (x + 3, y + size), (x, y + size - 3), (x, y + 3)]
    d.polygon(poly, fill=L_CANVAS)
    # patches in clusters: the tone is picked on a coarse 3x3 grid, not per pixel
    a = cell.load()
    tones = (L_CANVAS_DARK, L_CANVAS, L_CANVAS, L_CANVAS_LIT)
    for py in range(y + 1, y + size):
        for px in range(x + 1, x + size):
            if a[px, py][3] == 0 or a[px, py][:3] != L_CANVAS[:3]:
                continue
            # A bit-mixing hash, not a linear grid: (px//3)*7+(py//3)*13
            # gave a visible checkerboard, vanilla patches are irregular.
            g = (px // 2) * 73856093 ^ (py // 3) * 19349663 ^ seed * 83492791
            g ^= g >> 13
            k = (g * 2654435761) % 10
            if k < 2:
                a[px, py] = tones[0]
            elif k < 8:
                a[px, py] = tones[1]
            else:
                a[px, py] = tones[3]
    # one bright ridge and a light edge top-left
    d.line([x + 2, y + 2, x + size - 2, y + size - 2], fill=L_CANVAS_LIT)
    d.line([x + 3, y + 2, x + size - 2, y + size - 3], fill=L_CANVAS_LIT)
    d.line([x + 3, y + 1, x + size - 3, y + 1], fill=L_CANVAS_LIT)
    d.line([x + 1, y + 3, x + 1, y + size - 3], fill=L_CANVAS_LIT)
    d.polygon(poly, outline=L_OUTLINE)


def _flat_disc(cell, cx, cy, rx, ry, fill, outline):
    """Flat ellipse without antialiasing: a single-tone fill, a 1px outline."""
    d = ImageDraw.Draw(cell)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=fill, outline=outline)


def _dither(cell, cx, cy, rx, ry, base, other, step):
    """
    Checkerboard dithering instead of a gradient.

    Vanilla does not use smooth transitions at all: the Essence Altar has two or
    three FLAT tones inside the bowl, and the transition between them is a
    checker pattern. A gradient gives away art drawn in the wrong style more than
    any mistake in shape.
    """
    a = cell.load()
    for py in range(cy - ry, cy + ry + 1):
        for px in range(cx - rx, cx + rx + 1):
            if px < 0 or py < 0 or px >= cell.size[0] or py >= cell.size[1]:
                continue
            if a[px, py][:3] != base[:3]:
                continue
            if ((px // 1) + (py // 1)) % step == 0 and (px * px + py * py) % 3 != 0:
                a[px, py] = other


def _ring_segments(d, cx, cy, rx, ry):
    """Silver rim in segments with gems - the Essence Altar technique."""
    for i in range(8):
        ang = math.radians(i * 45)
        gx = int(round(cx + rx * math.cos(ang)))
        gy = int(round(cy + ry * math.sin(ang)))
        d.rectangle([gx - 2, gy - 2, gx + 2, gy + 2], fill=L_STEEL, outline=L_MAGIC_EDGE)
        d.rectangle([gx - 1, gy - 1, gx + 1, gy + 1], fill=L_GEM)


def _soft_shadow(cell, cx, cy, rx, ry):
    """Soft shadow under a magic object: on the altar it is black with alpha 54."""
    sh = Image.new("RGBA", cell.size, CLEAR)
    ImageDraw.Draw(sh).ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=L_MAGIC_SOFT)
    cell.alpha_composite(sh)


VANILLA = ROOT / "artsrc/vanilla"


def _van(name):
    return Image.open(VANILLA / name).convert("RGBA")


def lantern_cell(stage, with_flame=True):
    """
    The summoning house is ASSEMBLED FROM VANILLA PIECES, not drawn anew.

    The fourth attempt at the style, and the first that does not try to
    REPRODUCE the vanilla style. The three previous ones failed in turn: first a
    side view, then "too detailed and sterile", then "a crooked fence", then a
    bowl that read as a blurry blob next to the flat vanilla fills.
    The cause is the same for all: drawing from scratch inevitably diverges from
    the original in palette, outline thickness and shading method, and the eye
    catches it instantly. Our towers were made the same way back then - from the
    crystalMotivator sheet.
    There are two donors here:
      housing      - fence with posts, tents, crates (the living part of the yard);
      essenceAltar - gem rim and purple bowl (the magic part).
    Both live in artsrc/vanilla and are part of the mod's sources.
    """
    s = LANTERN_CELL
    cell = Image.new("RGBA", (s, s), CLEAR)
    house = _van("housing.png").crop((0, 0, 112, 112))
    altar = _van("essenceAltar.png").crop((0, 0, 80, 80))

    def put(src, box, at):
        cell.alpha_composite(src.crop(box), at)

    # Fence: the top run with balls and the left run exactly as in housing,
    # using its own pixels, so the bevel, plank seams and brackets are in place.
    put(house, (15, 15, 82, 24), (14, 14))       # top rail with posts
    put(house, (15, 24, 24, 58), (14, 23))       # left rail
    put(house, (15, 56, 26, 68), (14, 55))       # bottom corner of the left run

    # The living part of the yard grows with the stage: the building must READ as
    # grown, not just get a different name in the panel.
    put(house, (16, 24, 48, 62), (16, 26))       # the first tent is always there
    if stage >= 1:
        put(house, (52, 16, 80, 34), (54, 20))   # supply crates
    if stage >= 2:
        put(house, (48, 36, 80, 74), (16, 62))   # second tent

    # Altar part: the setting with gems and the soul bowl. Crop ONLY by the ring:
    # the altar also has four runes floating at the corners, and with them the bowl stuck out of
    # the building footprint and covered the keepers' spots.
    bowl_at = (62, 50)
    ring = altar.crop((24, 24, 56, 56))
    if not with_flame:
        # "Extinguished" variant for row 7 of the sheet. We dim by desaturating, not by
        # a fill on top: a fill would give a tone that does not exist in the vanilla palette.
        px = ring.load()
        for y in range(ring.size[1]):
            for x in range(ring.size[0]):
                r, g, b, al = px[x, y]
                if al and b > r + 30:
                    v = (r + g + b) // 5
                    px[x, y] = (v, v, v + 6, al)
    cell.alpha_composite(ring, bowl_at)
    return cell


def lantern_construction(stage, fraction, seed):
    """
    Construction stage after the vanilla model: not a "nibbled house" but
    SCAFFOLDING - posts and diagonal braces. This is exactly what the construction
    column of housing looks like: first only posts and rails stand, then the
    covering appears.
    """
    s = LANTERN_CELL
    cell = Image.new("RGBA", (s, s), CLEAR)
    d = ImageDraw.Draw(cell)
    for px, py in ((16, 15), (92, 15), (16, 63)):
        _post(d, px, py)
    if fraction > 0.25:
        _rail_h(d, 16, 92, 18)
    if fraction > 0.45:
        _rail_v(d, 15, 21, 66)
    if fraction > 0.6:
        # braces where the future tent will stand
        d.line([22, 28, 48, 54], fill=L_RAIL)
        d.line([48, 28, 22, 54], fill=L_RAIL)
    if fraction > 0.8:
        _hut(cell, d, 22, 28, 26, 1)
        d.ellipse([45, 45, 91, 79], outline=L_RAIL_DARK)
    return cell


def lantern_sheet(stage):
    """Eight rows: BASE, five construction phases, outline, abandoned."""
    s = LANTERN_CELL
    full = lantern_cell(stage)
    sheet = Image.new("RGBA", (s, s * ROWS), CLEAR)
    sheet.paste(full, (0, 0))
    for i in range(1, 6):
        sheet.paste(lantern_construction(stage, BUILD_PHASE_FRACTIONS[i], i), (0, s * i))
    sheet.paste(ghost(full), (0, s * 6))
    sheet.paste(lantern_cell(stage, with_flame=False), (0, s * 7))
    return sheet


# Effect emitters. This is NOT a picture but a map: MapTilesLoader.getParticleInt()
# turns the EXACT colour of each opaque pixel into an effect type, and the pixel
# position sets where the effect comes from. The game knows 73 markers in total.
#
# What vanilla has (taken from the real files):
#   housing      28px fireRedHigh + 72px blueSparklesVeryLow  : campfire and lantern
#   ancillary   166px fireRedHigh + 45px smokeHigh            : fire and smoke
#   essenceAltar     redSparkles Low/Medium/High + magicFireRed Low/Medium
#   firePit      12px fireRedHigh
#
# And ours emitted NOTHING: I scaled the beacon layer, which had 0,250,0 and
# 250,0,0; those miss the markers 50,250,50 and 250,50,50, and getParticleInt
# returns 0 for them. The layer formally exists, the effect does not.
#
# The summoning house borrows the altar's vocabulary, but in blue: souls are blue fire.
# And intensity is exactly how vanilla tells stages apart, so upgrades
# differ not only in the building but also in glow strength.
P_MASK = (250, 0, 250, 255)          # what vanilla fills "nothing here" with
P_SPARK = ((0, 0, 100, 255), (0, 0, 150, 255), (0, 0, 200, 255))       # blueSparkles VeryLow/Low/Medium
P_MAGIC = ((100, 100, 240, 255), (150, 150, 240, 255), (200, 200, 240, 255))  # magicFireBlue Low/Med/High
P_SMOKE = (150, 150, 150, 255)       # smokeLow


def lantern_particle_layer(stage):
    """
    Blue fire in the bowl and smoke over the tents, by stage - with growing strength.

    Emitters are placed exactly where the bowl and the tents are on the base sheet,
    otherwise the effect would fly out of empty space. The construction rows are
    left empty: an unfinished house must not glow.
    """
    s = LANTERN_CELL
    layer = Image.new("RGBA", (s, s * ROWS), CLEAR)
    d = ImageDraw.Draw(layer)
    cx, cy = 68, 62

    # row 0: the finished building
    d.ellipse([cx - 5, cy - 4, cx + 5, cy + 4], fill=P_MAGIC[stage])
    for i, (ox, oy) in enumerate(((-8, -6), (8, -6), (-8, 6), (8, 6), (0, -9))):
        if i <= stage + 1:
            d.point((cx + ox, cy + oy), fill=P_SPARK[stage])
    # smoke over the tents; as the stage grows, the second tent smokes too
    d.point((30, 30), fill=P_SMOKE)
    if stage >= 1:
        d.point((34, 66), fill=P_SMOKE)

    # row 7: abandoned: no fire, no smoke, only a smouldering spark
    d.point((cx, cy), fill=P_SPARK[0])
    row7 = layer.crop((0, 0, s, s))
    layer.paste(CLEAR, (0, 0, s, s))
    # move the finished set to row 0 and the smouldering spark to row 7
    full = Image.new("RGBA", (s, s), CLEAR)
    fd = ImageDraw.Draw(full)
    fd.ellipse([cx - 5, cy - 4, cx + 5, cy + 4], fill=P_MAGIC[stage])
    for i, (ox, oy) in enumerate(((-8, -6), (8, -6), (-8, 6), (8, 6), (0, -9))):
        if i <= stage + 1:
            fd.point((cx + ox, cy + oy), fill=P_SPARK[stage])
    fd.point((30, 30), fill=P_SMOKE)
    if stage >= 1:
        fd.point((34, 66), fill=P_SMOKE)
    layer.paste(full, (0, 0))

    dead = Image.new("RGBA", (s, s), CLEAR)
    ImageDraw.Draw(dead).point((cx, cy), fill=P_SPARK[0])
    layer.paste(dead, (0, s * 7))
    return layer


def lantern_service_layer(donor):
    """
    Collision and data for 112x896.

    The donor is scaled with NEAREST: in these layers the EXACT colors carry the
    meaning, and NEAREST does not interpolate, so the markers stay byte for byte
    the same. This MUST NOT be done for particle, and it was a mistake - there the
    pixel position means where the effect comes out, not an abstract mask, so
    particle is drawn separately.
    """
    return donor.resize((LANTERN_CELL, LANTERN_CELL * ROWS), Image.NEAREST)


# --- EFFECT EMITTERS FOR ALL OUR BUILDINGS ---------------------------------------
# Markers are read FROM THE GAME, from the MapTilesLoader table, not typed in by hand.
# The reason is simple: our buildings' particle layers had 0,250,0 and 250,0,0,
# off from 50,250,50 and 250,50,50 by a few units, and getParticleInt returns 0
# for them. The layer formally exists, the effect does not. Referring to a marker BY NAME
# makes a colour typo impossible, and a typo in the name fails at generation time.
def load_particle_markers():
    src = (ROOT / "src/rtr/map/MapTilesLoader.java").read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"static final Color (\w+) = new Color\((\d+), (\d+), (\d+)\)", src):
        out[m.group(1)] = (int(m.group(2)), int(m.group(3)), int(m.group(4)), 255)
    if "fireRedHigh" not in out:
        sys.exit("не нашёл таблицу маркеров частиц в MapTilesLoader.java")
    return out


# The effect matches the tower's meaning, not "so it sparkles".
#   beacon    : a resonance field, hence sparks; Forge adds fire, Metronome
#               frequent blue sparks, Conductor channels essence, hence magic;
#   reclaimer : the base one smokes from decay; Pyre actually burns corpses,
#               hence real fire; Barrow performs a rite, hence green magic;
#   anchor    : tears souls, hence purple magic; Sanctuary heals, hence green;
#               Toll is about essence, hence yellow.
# Coordinates in the 32x32 cell: the building centre is roughly (16, 14).
TOWER_FX = {
    "supportBeacon":                  [("blueSparklesLow", (16, 8), (12, 12), (20, 12))],
    "supportBeaconUpgrade1":          [("blueSparklesMedium", (16, 7), (11, 12), (21, 12))],
    "supportBeaconUpgrade2":          [("blueSparklesHigh", (16, 6), (11, 12), (21, 12), (16, 16))],
    "supportBeaconUpgrade3Fire":      [("fireYellowMedium", (16, 6), (16, 8)),
                                       ("blueSparklesLow", (11, 12), (21, 12))],
    "supportBeaconUpgrade3Ice":       [("blueSparklesHigh", (16, 5), (16, 7), (11, 12), (21, 12), (16, 16))],
    "supportBeaconUpgrade3Lightning": [("magicBlueMedium", (16, 6), (16, 9)),
                                       ("blueSparklesMedium", (11, 12), (21, 12))],

    "corpseReclaimer":                [("smokeLow", (16, 9))],
    "corpseReclaimerUpgrade1":        [("smokeLow", (16, 8), (13, 11))],
    "corpseReclaimerUpgrade2":        [("smokeMedium", (16, 8), (13, 11))],
    "corpseReclaimerUpgrade3Fire":    [("fireRedHigh", (16, 8), (14, 11), (18, 11)),
                                       ("smokeMedium", (16, 5))],
    "corpseReclaimerUpgrade3Ice":     [("smokeMedium", (16, 8), (13, 11), (19, 11))],
    "corpseReclaimerUpgrade3Poison":  [("magicFireGreenMedium", (16, 8)),
                                       ("greenSparklesMedium", (12, 12), (20, 12))],

    "soulAnchor":                     [("magicFirePurpleLow", (16, 13)),
                                       ("purpleSparklesLow", (11, 10), (21, 10))],
    "soulAnchorUpgrade1":             [("magicFirePurpleMedium", (16, 13)),
                                       ("purpleSparklesMedium", (11, 10), (21, 10))],
    "soulAnchorUpgrade2":             [("magicFirePurpleHigh", (16, 13)),
                                       ("purpleSparklesHigh", (11, 10), (21, 10), (16, 7))],
    "soulAnchorUpgrade3Fire":         [("magicFirePurpleHigh", (16, 13), (16, 10)),
                                       ("fireRedHigh", (11, 10), (21, 10))],
    "soulAnchorUpgrade3Ice":          [("magicFireGreenHigh", (16, 13)),
                                       ("greenSparklesHigh", (11, 10), (21, 10))],
    "soulAnchorUpgrade3Lightning":    [("magicFireYellowHigh", (16, 13)),
                                       ("yellowSparklesHigh", (11, 10), (21, 10))],
}


def tower_particle_layer(name, markers):
    """
    Emitter sheet 32x256 for our single-column layout.

    The effect is placed ONLY in row 0 (finished building) and, weakened, in
    row 7 (abandoned). Construction rows are empty: an unfinished tower must not
    smoke and glow - vanilla has no emitters in these rows either.
    """
    layer = Image.new("RGBA", (CELL, CELL * ROWS), CLEAR)
    a = layer.load()
    spec = TOWER_FX.get(name)
    if spec is None:
        return layer
    for entry in spec:
        marker, points = entry[0], entry[1:]
        if marker not in markers:
            sys.exit(f"{name}: маркера {marker} нет в таблице игры")
        for px, py in points:
            a[px, py] = markers[marker]
    return layer


# --- SERVICE LAYERS: data, collision, shadow --------------------------------------
# I used to scale them from the beacon donor, and that was fundamentally wrong.
#
# data is NOT a picture but a bit field by COORDINATES inside each 16x16 tile:
#   column +0, rows 0..7: blocking flags: large, small, road, gate, light,
#                             water, corruption, ghost;
#   along row 0: +1 light, +2 invulnerable, +3 demolishable, +4 CROP,
#                +5 movement cost, +6 frozen, +7 water, +8 courier parking,
#                +9 interaction point, +10 functional, +11 prayer, +12 urn.
# Scaling by 3.5 smeared the donor markers onto other offsets, and some
# landed on +4: the house declared its tiles as crops, hence the "poorly watered" status.
#
# We did not ship shadow AT ALL, so the buildings had no vertical volume.
# The loader reads res/maps/shadow/<file>.png only if the file exists, and
# generateShadowData divides the channels by 5: green is the shadow length per pixel.
# Vanilla bowTower has exactly 5 everywhere, housing 3 to 8: taller parts cast
# a longer shadow.
D_BLOCK = (255, 0, 0, 255)        # as in housing at offset +0
D_LIGHT = (100, 100, 100, 255)    # as in housing at +1
D_INTERACT = (255, 255, 255, 255) # as in housing at +9
C_SOLID = (0, 50, 0, 255)         # collision


def _tile_data_sheet(tiles, solid, light, interact, pray=()):
    """
    data layer: set exactly the flags that are needed, at exact offsets.

    solid/light/interact/pray - sets of tile coordinates (tx, ty).
    pray is offset +11, the prayer point: without it AIPray discards the building
    (getPrayPoints().size() <= 0), and a worker will never come to it.
    """
    side = tiles * 16
    img = Image.new("RGBA", (side, side * ROWS), CLEAR)
    a = img.load()
    for row in (0, ROWS - 1):
        for (tx, ty) in solid:
            # Vanilla housing and the reliquary set THREE flags on every occupied
            # tile: row 0 large, row 1 small, row 2 road. Checked against
            # data/housing.png and data/reliquary.png. One row is formally
            # enough (in MapData it is an OR chain), but without row 2 a road
            # can be laid through the building, and that is not what you expect from a building.
            for flag_row in (0, 1, 2):
                a[tx * 16, row * side + ty * 16 + flag_row] = D_BLOCK
        for (tx, ty) in light:
            a[tx * 16 + 1, row * side + ty * 16] = D_LIGHT
        for (tx, ty) in interact:
            a[tx * 16 + 9, row * side + ty * 16] = D_INTERACT
        for (tx, ty) in pray:
            a[tx * 16 + 11, row * side + ty * 16] = D_INTERACT
    return img


def pray_points():
    """
    Four keeper spots around the bowl, all on walkable tiles.

    This is exactly how the prayer points of the vanilla Essence Altar are placed:
    (1,1), (3,1), (1,3), (3,3) - four corners around the center, none occupied by
    the altar itself.
    """
    return {(3, 3), (6, 3), (4, 5), (5, 5)}


def _solid_from_cell(cell, tiles, keep_free=()):
    """
    Occupied tiles are the ones where something is actually drawn.

    The list of blocking tiles used to be written by hand separately from the
    drawing, and they diverged: the fence, the crates and the second tent were
    drawn but walkable, and the player saw people walking through the house "as if
    it had no borders". Vanilla housing does not do that - there every drawn
    element has a block under it, and the empty yard stays walkable (checked
    against data/housing.png: 12 occupied tiles out of 49, exactly along the
    silhouette of the fence, tents and well).

    Now the only source of truth is the drawing itself, so they can no longer
    diverge. keep_free are the service points (prayer, interaction) that must
    stay walkable, otherwise a worker will not stand there.
    """
    a = cell.load()
    solid = set()
    for ty in range(tiles):
        for tx in range(tiles):
            if (tx, ty) in keep_free:
                continue
            # alpha > 128, not > 0: vanilla buildings have a soft shadow under the
            # silhouette with alpha around 54, and a tile is not counted as a wall by it;
            # otherwise a shadow from a neighbouring tile would turn an empty yard into a wall.
            n = sum(1 for dx in range(16) for dy in range(16)
                    if a[tx * 16 + dx, ty * 16 + dy][3] > 128)
            # threshold of a quarter tile: a rail tip reaching into a neighbouring tile
            # must not turn it into a wall. For vanilla housing this rule
            # yields exactly its own 12 occupied tiles out of 49.
            if n >= 64:
                solid.add((tx, ty))
    return solid


def _collision_from_art(sheet, tiles):
    """Collision by the finished building's silhouette: a tile is occupied if it has art."""
    side = tiles * 16
    img = Image.new("RGBA", (side, side * ROWS), CLEAR)
    a = img.load()
    art = sheet.load()
    for ty in range(tiles):
        for tx in range(tiles):
            filled = any(art[tx * 16 + dx, ty * 16 + dy][3] > 0
                         for dx in range(16) for dy in range(16))
            if not filled:
                continue
            for row in (0, ROWS - 1):
                for dx in range(16):
                    for dy in range(16):
                        if art[tx * 16 + dx, ty * 16 + dy][3] > 0:
                            a[tx * 16 + dx, row * side + ty * 16 + dy] = C_SOLID
    return img


def _shadow_from_art(sheet, tiles, height_of):
    """
    shadow layer: green channel = shadow length * 5, by element height.

    height_of(x, y) returns the height in the same units as vanilla (2..8).
    The shadow is written only in row 0: vanilla gives one to an abandoned
    building too, but we leave a single row so as not to invent things for the game.
    """
    side = tiles * 16
    img = Image.new("RGBA", (side, side * ROWS), CLEAR)
    a = img.load()
    art = sheet.load()
    for y in range(side):
        for x in range(side):
            if art[x, y][3] == 0:
                continue
            h = height_of(x, y)
            if h <= 0:
                continue
            a[x, y] = (0, min(255, h * 5), 0, 255)
    return img



def _lantern_height(x, y):
    """Heights of the house elements for the shadow map, in vanilla units 2..8."""
    # tents
    if 18 <= x <= 50 and 26 <= y <= 56:
        return 7
    if 24 <= x <= 48 and 62 <= y <= 86:
        return 6
    # bowl with flagstones
    if 44 <= x <= 92 and 44 <= y <= 80:
        return 4
    # fence posts noticeably taller than the rail
    if y <= 34 and (13 <= x <= 20 or 89 <= x <= 96):
        return 5
    # rails and small items
    return 2


def _tower_height(x, y):
    """2x2 towers: the center is higher than the edges, so the volume reads."""
    dx, dy = abs(x - 16), abs(y - 15)
    if dx <= 5 and dy <= 6:
        return 6
    if dx <= 9 and dy <= 10:
        return 4
    return 2


def ground_tile(name):
    if not GROUND.is_file():
        sys.exit(f"нет {GROUND} — из него берётся земля для иконок")
    g = Image.open(GROUND).convert("RGBA")
    if g.size != (ICON_W, ICON_H):
        sys.exit(f"{GROUND} должен быть {ICON_W}x{ICON_H}, а он {g.size}")
    shift, flip = ICON_SHIFT.get(name, (0, False))
    if flip:
        g = g.transpose(Image.FLIP_LEFT_RIGHT)
    if shift:
        left = g.crop((shift, 0, ICON_W, ICON_H))
        right = g.crop((0, 0, shift, ICON_H))
        out = Image.new("RGBA", (ICON_W, ICON_H))
        out.paste(left, (0, 0))
        out.paste(right, (ICON_W - shift, 0))
        g = out
    return g


# --- Road Camp: 5x5, assembled from vanilla pieces -------------------------------
ROADCAMP_CELL = 80
# What we remove from the ballista platform (x0, y0, x1, y1), half-open. Filled
# by mirroring in x, see roadcamp_cell. verify.py checks it: not a single transparent
# hole inside the platform silhouette.
ROADCAMP_MIRROR_PATCHES = ((43, 36, 58, 44), (29, 24, 38, 31))

# Orange ramp for the crystal. Not made up: these are the vanilla tones of the
# AMBER lights along the ballista rim plus its own dark outline, so the crystal
# reads as part of the same building, not as a sticker on top.
RC_CRYSTAL = [(46, 22, 0, 255), (140, 68, 0, 255), (214, 116, 8, 255),
              (250, 176, 48, 255), (255, 226, 150, 255)]


def _orange_crystal(src):
    """
    Recolors the beacon crystal to orange by LIGHTNESS, not by channels.

    A channel-for-channel swap would give mud: the vanilla crystal has an outline,
    two body tones and a highlight, and they differ precisely in lightness. We
    split by lightness into five steps of our ramp - the outline stays an outline,
    the highlight a highlight, and the pixel art does not fall apart.
    """
    out = src.copy()
    a = out.load()
    for y in range(out.size[1]):
        for x in range(out.size[0]):
            r, g, b, al = a[x, y]
            if al == 0:
                continue
            lum = (r * 299 + g * 587 + b * 114) // 1000
            step = 0 if lum < 40 else 1 if lum < 90 else 2 if lum < 150 else 3 if lum < 210 else 4
            cr, cg, cb, _ = RC_CRYSTAL[step]
            a[x, y] = (cr, cg, cb, al)
    return out


def roadcamp_cell(with_flame=True):
    """
    The camp is assembled from vanilla BALLISTA pixels, at the player's direct
    request: "remove the house so it looks like a tower, look at the ballista".

    The first version took the wayMakerShack canopy, and the player was right - it
    read as a house with a shed, while the building has and will have no workers,
    so a house lies about its purpose. The ballista is exactly 5x5, so the size
    matches exactly: its round stone platform with a block rim and amber lights is
    taken, and the throwing part is removed - in its place the central socket gets
    the crystal recolored to orange.
    """
    s = ROADCAMP_CELL
    cell = Image.new("RGBA", (s, s), CLEAR)
    ball = _van("ballistaTower.png").crop((0, 0, s, s)).copy()
    a = ball.load()
    pristine = ball.copy().load()
    # Remove the weapon mount and the winch box: the camp does not shoot.
    #
    # 2.17.4: these spots used to be CUT OUT to transparency, and the player saw grass
    # through the platform at the top and on the right. The boxes missed: the "winch" was taken as
    # the strip (27..41, 19..24), which is the bottom of the north rim block and the stone under it,
    # while the box itself (29..37, 24..30) stayed; the weapon box (45..62, 34..46) wiped out
    # the whole east rim block.
    #
    # Now instead of a void there is a mirrored copy of an intact side of the same platform.
    # The ballista platform is symmetric about x = 39.5 and y = 39.5 (silhouette
    # 15..64 on both axes, rim of 8 blocks), so pixel x is taken from
    # 79 - x. The weapon mount (43..57, 36..43) from the left side, where the stone and the
    # west rim block are; the box (29..37, 24..30) from the right, where there is plain stone.
    # The mirror sources overlap none of the edits.
    for (x0, y0, x1, y1) in ROADCAMP_MIRROR_PATCHES:
        for y in range(y0, y1):
            for x in range(x0, x1):
                a[x, y] = pristine[s - 1 - x, y]
    cell.alpha_composite(ball)

    # Crystal into the central socket of the platform.
    beacon = Image.open(MAPS / "base" / "supportBeacon.png").convert("RGBA").crop((0, 0, CELL, CELL))
    crystal = _orange_crystal(beacon)
    if not with_flame:
        px = crystal.load()
        for y in range(crystal.size[1]):
            for x in range(crystal.size[0]):
                r, g, b, al = px[x, y]
                if al:
                    v = (r + g + b) // 4
                    px[x, y] = (v, v, v, al)
    cell.alpha_composite(crystal, (24, 24))
    return cell


def roadcamp_sheet():
    """One stage: row 0 finished, 1..5 construction, 6 outline, 7 without the crystal."""
    s = ROADCAMP_CELL
    sheet = Image.new("RGBA", (s, s * ROWS), CLEAR)
    base = roadcamp_cell(True)
    sheet.alpha_composite(base, (0, 0))
    for row in range(1, 6):
        sheet.alpha_composite(erode(base, BUILD_PHASE_FRACTIONS[row], row * 31), (0, s * row))
    sheet.paste(ghost(base), (0, s * 6))
    sheet.alpha_composite(roadcamp_cell(False), (0, s * 7))
    return sheet


def _roadcamp_height(x, y):
    """
    Shadow length. The numbers are matched against vanilla TOWERS, not housing:
    the ballista of the same size has 40..43, banishTower 4/20/28, attractTower
    5/24. So a vanilla tower casts a shadow many times longer than a house, and
    our 2/4/6 would look flat next to that. The crystal in the center is the
    tallest part, the rim is low.
    """
    return 20 if 26 <= x <= 54 and 26 <= y <= 54 else 4



def foreman_post(markers):
    """
    Foreman's post. The art is in foreman_art.py - it also explains why there is
    not a single borrowed pixel. Here is only the layout by layers.

    The borders are not "everything drawn" as in the summoning house: the foreman's
    yard is densely packed with materials, and the "a quarter of a tile of art"
    rule would make a wall of 39 tiles out of 49. A wall is only what is above knee
    height (shadow height from 5): the log cabin, the canopy, the table, the crates,
    the rack. Logs, planks and stones lie on the ground and are walked over - like
    the vanilla stacks at lumberShack.
    """
    import foreman_art as fa
    out = "foremanPost"
    sheet, _ = fa.sheet()
    if sheet.size != (fa.S, fa.S * ROWS):
        sys.exit(f"{out}: лист {sheet.size}, а загрузчик ждёт ровно {(fa.S, fa.S * ROWS)}")
    sheet.save(MAPS / "base" / (out + ".png"))
    built = fa.build("built")
    solid = fa.solid_tiles(built)
    interact = {(1, 3)}            # in front of the log cabin door
    if interact & solid:
        sys.exit(f"{out}: точка взаимодействия {sorted(interact & solid)} под стеной")
    lights = {(x // 16, y // 16) for (x, y) in fa.LAMPS}
    _tile_data_sheet(7, solid, lights, interact).save(MAPS / "data" / (out + ".png"))
    _collision_from_art(sheet, 7).save(MAPS / "collision" / (out + ".png"))
    fa.shadow_layer().save(MAPS / "shadow" / (out + ".png"))
    # smoke from the cabin chimney, only on the finished building
    layer = Image.new("RGBA", (fa.S, fa.S * ROWS), CLEAR)
    a = layer.load()
    a[43, 17] = markers["smokeLow"]
    a[44, 18] = markers["smokeLow"]
    layer.save(MAPS / "particle" / (out + ".png"))
    menu_icon_wide(built.img).save(ICONS / (out + ".png"))
    print(f"  {out}: 7x7 лист {sheet.size[0]}x{sheet.size[1]} + служебные слои + иконка")
    return 6


def menu_icon_wide(img):
    """
    Icon for a 7x7 building. The menu tile is 170x50, and the building is 112x112:
    shrinking it to 32 pixels like the summoning house gives a brown blob, and any
    downscaling of pixel art either blurs or eats the outline. So the icon is a
    1:1 crop of the building itself: the log cabin under shingles, the canopy and
    the flag with a hammer, i.e. exactly what the foreman's post is recognized by
    on the map.
    """
    icon = ground_tile("foremanPost")
    frame = img.crop((6, 4, 108, 54))
    icon.alpha_composite(frame, ((ICON_W - frame.width) // 2, (ICON_H - frame.height) // 2))
    return icon


def menu_icon(cell, name):
    """Finished tower cell 1:1 in the center of the tile, like in vanilla icons."""
    icon = ground_tile(name)
    icon.alpha_composite(cell, ((ICON_W - CELL) // 2, (ICON_H - CELL) // 2))
    return icon


def main():
    for layer in LAYERS:
        if not (MAPS / layer / "supportBeacon.png").is_file():
            sys.exit(f"нет служебного слоя {layer}/supportBeacon.png — он нужен как донор")

    donor = {l: Image.open(MAPS / l / "supportBeacon.png").convert("RGBA") for l in LAYERS}
    markers = load_particle_markers()
    for l, img in donor.items():
        if img.size != (CELL, CELL * ROWS):
            sys.exit(f"{l}/supportBeacon.png имеет размер {img.size}, ожидался {(CELL, CELL * ROWS)}")

    made = 0

    # Soul Anchor: three stages from scratch
    for stage, suffix in enumerate(["", "Upgrade1", "Upgrade2"]):
        name = "soulAnchor" + suffix
        anchor_sheet(stage).save(MAPS / "base" / (name + ".png"))
        sheet_now = Image.open(MAPS / "base" / (name + ".png")).convert("RGBA")
        tower_particle_layer(name, markers).save(MAPS / "particle" / (name + ".png"))
        _tile_data_sheet(2, {(0, 0), (1, 0), (0, 1), (1, 1)}, {(0, 0)}, {(1, 1)}).save(
            MAPS / "data" / (name + ".png"))
        _collision_from_art(sheet_now, 2).save(MAPS / "collision" / (name + ".png"))
        _shadow_from_art(sheet_now, 2, _tower_height).save(MAPS / "shadow" / (name + ".png"))
        made += 4
        print(f"  {name}: base + служебные слои")
    menu_icon(decorate(anchor_cell(), 0, (16, 16), 15), "soulAnchor").save(ICONS / "soulAnchor.png")
    made += 1
    print("  soulAnchor: иконка меню 170x50")

    # upgrades of existing towers: the base sheet is left alone
    for name in ("supportBeacon", "corpseReclaimer"):
        base = Image.open(MAPS / "base" / (name + ".png")).convert("RGBA")
        if base.size != (CELL, CELL * ROWS):
            sys.exit(f"{name}.png имеет размер {base.size}, ожидался {(CELL, CELL * ROWS)}")
        # menu icon: the same finished cell, but on an opaque ground tile
        menu_icon(base.crop((0, 0, CELL, CELL)), name).save(ICONS / (name + ".png"))
        made += 1
        print(f"  {name}: иконка меню 170x50")
        # The base stage particle layer is ALWAYS rewritten, even though the art is untouched:
        # in the donor layer the emitters sat in ALL eight rows, including the construction
        # phases, i.e. an unfinished tower sparkled, and it was someone else's set of
        # effects, accidentally inherited from the donor file.
        tower_particle_layer(name, markers).save(MAPS / "particle" / (name + ".png"))
        # and the other service layers of the base stage too: data was written by
        # scaling and declared tiles as crops, shadow did not exist at all
        _tile_data_sheet(2, {(0, 0), (1, 0), (0, 1), (1, 1)}, {(0, 0)}, {(1, 1)}).save(
            MAPS / "data" / (name + ".png"))
        _collision_from_art(base, 2).save(MAPS / "collision" / (name + ".png"))
        _shadow_from_art(base, 2, _tower_height).save(MAPS / "shadow" / (name + ".png"))
        made += 4
        print(f"  {name}: служебные слои базовой стадии переписаны")
        for stage, suffix in enumerate(["", "Upgrade1", "Upgrade2"]):
            if stage == 0:
                continue
            out = name + suffix
            upgrade_sheet(base, stage).save(MAPS / "base" / (out + ".png"))
            sheet_now = Image.open(MAPS / "base" / (out + ".png")).convert("RGBA")
            tower_particle_layer(out, markers).save(MAPS / "particle" / (out + ".png"))
            _tile_data_sheet(2, {(0, 0), (1, 0), (0, 1), (1, 1)}, {(0, 0)}, {(1, 1)}).save(
                MAPS / "data" / (out + ".png"))
            _collision_from_art(sheet_now, 2).save(MAPS / "collision" / (out + ".png"))
            _shadow_from_art(sheet_now, 2, _tower_height).save(MAPS / "shadow" / (out + ".png"))
            made += 4
            print(f"  {out}: base на основе {name} + служебные слои")

    # --- fourth tier: three branches per tower
    BRANCHES = {
        "supportBeacon": ("Fire", "Ice", "Lightning"),
        "corpseReclaimer": ("Fire", "Ice", "Poison"),
        "soulAnchor": ("Fire", "Ice", "Lightning"),
    }
    for name, branches in BRANCHES.items():
        tier2 = Image.open(MAPS / "base" / (name + "Upgrade2.png")).convert("RGBA")
        for branch in branches:
            out = name + "Upgrade3" + branch
            branch_sheet(tier2, branch).save(MAPS / "base" / (out + ".png"))
            sheet_now = Image.open(MAPS / "base" / (out + ".png")).convert("RGBA")
            tower_particle_layer(out, markers).save(MAPS / "particle" / (out + ".png"))
            _tile_data_sheet(2, {(0, 0), (1, 0), (0, 1), (1, 1)}, {(0, 0)}, {(1, 1)}).save(
                MAPS / "data" / (out + ".png"))
            _collision_from_art(sheet_now, 2).save(MAPS / "collision" / (out + ".png"))
            _shadow_from_art(sheet_now, 2, _tower_height).save(MAPS / "shadow" / (out + ".png"))
            made += 4
            print(f"  {out}: ветка на основе {name}Upgrade2 + служебные слои")

    # --- Summoning House: 7x7, like vanilla housing
    for stage, suffix in enumerate(["", "Upgrade1", "Upgrade2"]):
        out = "soulLantern" + suffix
        sheet = lantern_sheet(stage)
        if sheet.size != (LANTERN_CELL, LANTERN_CELL * ROWS):
            sys.exit(f"{out}: лист {sheet.size}, а загрузчик ждёт ровно "
                     f"{(LANTERN_CELL, LANTERN_CELL * ROWS)}")
        sheet.save(MAPS / "base" / (out + ".png"))
        lantern_particle_layer(stage).save(MAPS / "particle" / (out + ".png"))
        # Bounds = the DRAWN silhouette, not a separate list.
        #
        # The list used to be written by hand and diverged from the drawing: the fence, crates and
        # second tent were drawn but walkable, and the player reported that people walk through
        # the house "as if it had no bounds". Vanilla housing puts a block under
        # every drawn element (12 tiles of 49 for housing) and leaves only
        # the empty yard walkable; now we do the same, and they can no longer diverge,
        # because there is a single source.
        service = {(4, 3), (3, 4)} | pray_points()
        solid = _solid_from_cell(sheet.crop((0, 0, LANTERN_CELL, LANTERN_CELL)), 7, service)
        # Prayer points AROUND the bowl, and always on WALKABLE tiles.
        #
        # The first version put them at (3,3), (4,4), (5,3), but (4,4) and (5,3) are
        # in solid above, i.e. they lie under the bowl itself, where a villager physically
        # cannot stand. The game crashed because of it, and not right away: while the only
        # free point (3,3) was unoccupied, the first keeper got it and everything
        # worked. The second was left with a list of two unwalkable points, pathFinder
        # returned null, and vanilla AIPray dereferences the result BEFORE the null
        # check: NullPointerException a few seconds after entering the game.
        #
        # There are exactly four points, one per keeper at the third stage (2 + 1*2 = 4):
        # with fewer, the last worker has nowhere to stand. All four
        # touch the bowl block (4,3)-(5,4) and coincide neither with the interaction
        # point (3,4) nor with the light point (4,3).
        pray = pray_points()
        bad = pray & solid
        if bad:
            sys.exit(f"{out}: точки молитвы на непроходимых тайлах: {sorted(bad)} — "
                     "житель туда не встанет, а игра упадёт в AIPray")
        _tile_data_sheet(7, solid, {(4, 3)}, {(3, 4)},
                         pray=pray).save(MAPS / "data" / (out + ".png"))
        _collision_from_art(sheet, 7).save(MAPS / "collision" / (out + ".png"))
        _shadow_from_art(sheet, 7, _lantern_height).save(MAPS / "shadow" / (out + ".png"))
        made += 4
        print(f"  {out}: 7x7 лист {sheet.size[0]}x{sheet.size[1]} + служебные слои")
    menu_icon(lantern_cell(2).resize((CELL, CELL), Image.LANCZOS), "soulLantern").save(
        ICONS / "soulLantern.png")
    made += 1

    # --- Road Camp: 5x5, one stage
    out = "roadCamp"
    sheet = roadcamp_sheet()
    if sheet.size != (ROADCAMP_CELL, ROADCAMP_CELL * ROWS):
        sys.exit(f"{out}: лист {sheet.size}, а загрузчик ждёт ровно "
                 f"{(ROADCAMP_CELL, ROADCAMP_CELL * ROWS)}")
    sheet.save(MAPS / "base" / (out + ".png"))
    lantern_particle_layer(0).resize((ROADCAMP_CELL, ROADCAMP_CELL * ROWS),
                                     Image.NEAREST).save(MAPS / "particle" / (out + ".png"))
    # Bounds follow the drawn silhouette, by the same rule verified on
    # vanilla housing. One service point: interaction, so carriers
    # can deliver materials to the construction site.
    interact = {(2, 4)}
    solid = _solid_from_cell(sheet.crop((0, 0, ROADCAMP_CELL, ROADCAMP_CELL)), 5, interact)
    _tile_data_sheet(5, solid, set(), interact).save(MAPS / "data" / (out + ".png"))
    _collision_from_art(sheet, 5).save(MAPS / "collision" / (out + ".png"))
    _shadow_from_art(sheet, 5, _roadcamp_height).save(MAPS / "shadow" / (out + ".png"))
    made += 4
    print(f"  {out}: 5x5 лист {sheet.size[0]}x{sheet.size[1]} + служебные слои")
    menu_icon(roadcamp_cell(True).resize((CELL, CELL), Image.LANCZOS), "roadCamp").save(
        ICONS / "roadCamp.png")
    made += 1
    print("  soulLantern: иконка меню 170x50")

    # --- Foreman's Post: 7x7, drawn entirely in code (foreman_art.py)
    made += foreman_post(markers)

    print(f"готово, файлов: {made}")


if __name__ == "__main__":
    main()
