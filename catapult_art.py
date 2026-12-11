#!/usr/bin/env python3
"""
Water Catapult, 3x3: its own rotating head, base (5 layers x 4 stages) and a
menu icon. Everything is drawn by code; the only foreign piece is the 6x6 ball
in the bucket, which is the vanilla missile (0,3) from missiles.png, on ICE
(3,3): the bucket holds exactly what will be thrown.

HEAD: res/towers/waterCatapult.png (BASE, U1, U2) and waterCatapultIce.png
(ICE), each 256x128: 32x32 frame, 8 columns (frames 0..7) x 4 rows
(0 FACE_LOADED, 1 FACE_UNLOADED, 2 FIRE, 3 RELOAD). The vanilla TowerSpriteLoader
picks the sheet by TowerType, the stage plays no part, so the per-stage ICE
sheet is picked by TiltaHeadSheet. What the game does with a frame (decompiled
TowerSprite, TowerSpriteTemplateSlingTower, r2d Animation):
  * places it at (towerX*16 - 8, towerY*16 - 8), i.e. at (8,8) of the building,
    and rotates it around the center (16,16) = (24,24) of the building, nearest
    sampling; angle 0 means the target is north, so "forward", where the ball
    flies, is the top of the frame;
  * draws the shadow itself: the same frame in black with alpha 150, 1 px lower;
  * restart() starts at frame 1: FIRE runs 1..7 at 2 ticks each (the throw is a
    snap), RELOAD runs 1..7 at 16 ticks and holds 7 until the reload ends;
  * FACE rows loop at 3 ticks, so they hold 8 identical frames.
Joints: FIRE[0] = LOADED, FIRE[7] = UNLOADED = RELOAD[0], RELOAD[7] = LOADED.

MOTIF: the catapult from Heroes of Might and Magic III, but only its vocabulary,
not its pixels: HoMM3 draws it from the side. From above it is a box carriage
with two side walls, a tall stop in front (a crossbar on two posts with steel
caps), behind it an axle with steel washers, an arm along the axis and a steel
bucket with a water ball at the tail, and at the tail a winch with handles
outside the walls. A cocked catapult holds the arm lying back; after the shot
the arm stands upright against the stop, and from above only the empty bucket
over the crossbar is visible. Bucket height is conveyed by position, rim
brightness and draw order: a raised bucket lies on top of the stop.
Language and palette are those of the vanilla RtR heads: the box in the sling
fork tones (the arm reads against it), the stop crossbar in the warm wood of the
deck, the arm orange with a steel clamp across it, the axle over the arm, steel
in the greys of the sling and ballista, light "from the camera" symmetric about
the axis (side light would rotate with the head), load-bearing parts no thinner
than 2 px, dark outline. The ball in the bucket is multiplied by the catapult
missile's WATER_TINT (110,175,255), the way MissileCatapultShotBase tints it.
The ICE sheet is the same head frame for frame, only recolored and overlaid: an
ice ball, pale blue steel, frost on the stop and wall ends, crumbs instead of
drops.

BASE does not rotate: light from the top left, shadow to the bottom right, like
vanilla bases. A 30x32 plank deck-carriage with stepped corners (8 px grass
margins top and bottom, as on vanilla 3x3 towers), wheels on the sides (6 px to
the tile edge), a dark turntable under the head (the light head reads on it at
any angle), and along the bottom edge buckets of dirty water, as the building's
resource. There is no pump: water is brought by water carriers, hence buckets in
the color of the vanilla DIRTY_WATER_BUCKET with murky green water, no
highlights. Stages get sturdier:
    BASE - wood: wheels with hubs, wooden turntable rim with rope binding,
           2 buckets;
    U1   - steel: iron rim with rivets, iron-shod wheels, steel corner plates,
           a rain barrel with the funnel of the vanilla rainCatcher on a deck
           corner: from U1 the tower charges in the rain;
    U2   - stone: in place of the iron rim a crown of 9 dressed ballista stone
           blocks, a third bucket;
    ICE  - the same U2 with spot ice: blue veins with nodes under the head, as
           on vanilla ice towers, ice in the buckets and the barrel drain,
           frost, a crystal cluster.
Rows: 0 built, 1-5 construction, 6 outline, 7 abandoned. The game draws the head
while tower != null (from initBuilt to initDismantle), i.e. during the whole
upgrade too, on top of rows 6..1 of the next stage. So for U1/U2/ICE row 6 is
the whole previous stage, and 5..1 are the same with whole elements of the new
one (wheel, rim arc, block, barrel) laid over it bottom to top by the vanilla
construction fractions: there is always a turntable under the live head. BASE
construction is primary and has no head: the carriage grows bottom to top in
whole planks, no buckets yet, and the outline (which is also the ghost at the
cursor) has the head drawn in, as on vanilla towers.

Run from tilta-source:  python3 catapult_art.py
The human preview is a separate script next to the spec (.build/design-water/art2).
"""
import bisect
import math
import sys
from collections import namedtuple

sys.dont_write_bytecode = True  # do not leave __pycache__ in the source tree

from PIL import Image  # noqa: E402

import make_sprites as ms  # noqa: E402  (no side effects: constants and functions)

MAPS, ICONS = ms.MAPS, ms.ICONS
TOWERS = ms.ROOT / "assets/res/towers"
NAMES = ("waterCatapult", "waterCatapultUpgrade1", "waterCatapultUpgrade2",
         "waterCatapultUpgrade3Ice")
HEAD_NAME = ICON_NAME = "waterCatapult"
HEAD_ICE_NAME = HEAD_NAME + "Ice"
LAYERS = ("base", "collision", "data", "particle", "shadow")
CLEAR = ms.CLEAR
ROWS = ms.ROWS                 # 0 finished, 1..5 construction, 6 outline, 7 abandoned
TILES = 3
S = TILES * 16                 # 48: base sheet cell
CENTER = 24.0                  # centre of tile (1,1): head rotation axis

# --- head: geometry ---------------------------------------------------------------
FRAME = 32                     # head frame; the axis is the seam between pixels 15|16
COLS, ANIMS = 8, ("FACE_LOADED", "FACE_UNLOADED", "FIRE", "RELOAD")
HEAD_AT = int(CENTER) - FRAME // 2   # 8: frame position in the building (TowerSprite.render)
HEAD_LIMIT = 14.0              # every head pixel lies within this radius of the axis (sheet spec)
MAX_CENTROID_SHIFT = 3.0       # frame centroid near the axis: otherwise the head "wobbles" when it turns
SHADOW_ALPHA_HEAD = 150        # TowerSprite: new Color(0, 0, 0, 150), offset +1 in y
# Frame rows top to bottom (up = forward). k is the column index from the symmetry axis.
BOX = (4, 25)                  # outline rows of the front and back ends of the frame box
RAIL_K = 3                     # side rail: k=3 inner face, 4 top, 5 outline
BAR_Y = 7                      # stop crossbar: rows 7..9, outline 6 and 10
AXLE_Y = 11                    # axle: rows 11..12; bucket centre = 12 + reach
WINCH_Y = 20                   # winch drum: rows 20..21, handles outside the rails
HANDLE_K = 8                   # winch handle centre
BUCKET_D = 10                  # bucket with outline: 1 px steel rim around a 6x6 ball
BALL_LEAD = 5                  # the ball leaving the bucket is pushed this many rows forward
RIVET_ROWS = (15, 18, 22)      # dark rivets along the top of the rails

# --- head: palette (vanilla sling and ballista heads) -----------------------------
H_OUT = (26, 23, 9, 255)
H_DARK = (45, 39, 15, 255)
H_FLOOR = (61, 53, 20, 255)
H_W1 = (81, 70, 27, 255)
H_W2 = (122, 106, 41, 255)
H_W3 = (149, 133, 68, 255)
H_W4 = (187, 167, 85, 255)
H_ARM = (241, 153, 4, 255)     # ballista bolt
H_BAR = ((193, 124, 0, 255), (154, 98, 0, 255), (97, 61, 0, 255))   # stop crossbar: warm deck wood
S1 = (109, 109, 109, 255)
S2 = (161, 161, 161, 255)
S3 = (196, 196, 196, 255)
S4 = (222, 222, 222, 255)
WET = (61, 82, 83, 255)        # wet steel of the empty bucket (ballista tone)
ROPE = (H_W3, H_W2)            # winch rope: coils on every other row, not a steel rod
WATER_TINT = (110, 175, 255)   # MissileCatapultShotBase.WATER_TINT
BALL_ROWS = ("..aa..", ".abba.", "abccba", "adeeda", ".adda.", "..aa..")
BALL_GRAY = {"a": 75, "b": 245, "c": 222, "d": 161, "e": 196}
BALL = {ch: tuple(v * t // 255 for t in WATER_TINT) + (255,) for ch, v in BALL_GRAY.items()}
DROP = (((0, 0), BALL["b"]), ((0, 1), BALL["d"]))   # drop from a splash anchor: ((dk, dy), colour)

# Frame pose: reach is the bucket centre from the axis along the frame (+ back), lift 0..1
# is bucket height (rim brightness and draw order), ball: full | leaving |
# half | none, drops are splash anchors (k, row): drops, crumbs on ICE,
# winch: + | x, rope means the winch pulls the rope taut. A slack rope is not drawn:
# from above it read as a frying pan handle.
Pose = namedtuple("Pose", "reach lift ball drops winch rope")


def pose(reach, lift, ball="none", drops=(), winch="+", rope=False):
    return Pose(reach, lift, ball, drops, winch, rope)


LOADED = pose(11, 0.0, "full")
UNLOADED = pose(-3, 1.0)
# The game launches the projectile from the tower centre on the tick of frame 1 and draws it
# under the head, so the ball leaves the bucket already in frame 2: never two balls on screen.
FIRE = (LOADED,
        pose(10, 0.25, "full"),                        # ~25°: arm moving, ball still in the bucket
        pose(7, 0.5, "leaving"),                       # ~50°: ball lifting off
        pose(3, 0.75, drops=((2, 6),)),                # ~75°: bucket empty, drops
        pose(-3, 1.0, drops=((1, 2),)),                # upright against the stop, splash
        pose(-5, 1.0, drops=((4, 3), (6, 5))),         # overshoot 2 px forward
        pose(-2, 1.0),                                 # bounce back
        UNLOADED)
RELOAD = (UNLOADED,
          pose(0, 0.9, rope=True, winch="x"),           # winch pulling: handles "+"/"x"
          pose(3, 0.7, rope=True),
          pose(6, 0.5, rope=True, winch="x"),
          pose(8, 0.3, rope=True),
          pose(10, 0.1, rope=True, winch="x"),
          pose(11, 0.0, "half"),                       # water carrier topped up half a bucket
          LOADED)
SHEET_POSES = ((LOADED,) * COLS, (UNLOADED,) * COLS, FIRE, RELOAD)


class Half:
    """
    A head frame symmetric about the axis: k is the column index from the axis
    (0 = columns 15 and 16).
    recolor - color substitution while drawing: this is how the ICE sheet
    recolors the same head.
    """

    def __init__(self, recolor=None):
        self.img = Image.new("RGBA", (FRAME, FRAME), CLEAR)
        self.a = self.img.load()
        self.recolor = recolor or {}

    def put(self, k, y, c):
        c = self.recolor.get(c, c)
        if 0 <= k < FRAME // 2 and 0 <= y < FRAME:
            self.a[FRAME // 2 + k, y] = c
            self.a[FRAME // 2 - 1 - k, y] = c

    def fill(self, k0, k1, y0, y1, c):
        for y in range(y0, y1 + 1):
            for k in range(k0, k1 + 1):
                self.put(k, y, c)


def disc_rows(cy, d):
    """Circle of even diameter d on the axis, center on the row boundary cy: {row: outermost k}."""
    r = d / 2
    rows = {}
    for y in range(cy - d // 2, cy + d // 2):
        dy = y + 0.5 - cy
        ks = [k for k in range(FRAME // 2) if (k + 0.5) ** 2 + dy * dy <= r * r - r * 0.3]
        if ks:
            rows[y] = ks[-1]
    return rows


def head_box(h, ice=False):
    """Box carriage: bottom with cross planks, side walls, ends, rivets along the walls."""
    top, bot = BOX
    h.fill(0, RAIL_K - 1, top, bot, H_FLOOR)
    for y in range(top + 3, bot, 3):
        h.fill(0, RAIL_K - 1, y, y, H_DARK)
    h.fill(RAIL_K + 2, RAIL_K + 2, top, bot, H_OUT)
    h.fill(RAIL_K + 1, RAIL_K + 1, top, bot, H_W4)
    h.fill(RAIL_K, RAIL_K, top, bot, H_W2)
    h.fill(0, RAIL_K + 2, top, top, H_OUT)
    h.fill(0, RAIL_K + 2, bot, bot, H_OUT)
    h.fill(0, RAIL_K - 1, top + 1, top + 1, S2)        # steel plate on the front end
    h.fill(0, RAIL_K - 1, bot - 1, bot - 1, H_W2)
    for y in RIVET_ROWS:
        h.put(RAIL_K + 1, y, H_W1)
    if ice:
        frost_rails(h)


def head_winch(h, handles):
    """Winch across the tail and handles outside the walls: "+" at rest, "x" at half a turn."""
    h.fill(0, RAIL_K - 1, WINCH_Y, WINCH_Y + 1, H_W2)
    h.fill(0, RAIL_K - 1, WINCH_Y, WINCH_Y, H_W3)
    k, y = HANDLE_K, WINCH_Y
    h.put(k - 2, y, S1)
    if handles == "+":
        cross = ((k, y - 1), (k - 1, y), (k + 1, y), (k, y + 1))
    else:
        cross = ((k - 1, y - 1), (k + 1, y - 1), (k - 1, y + 1), (k + 1, y + 1))
    for (kk, yy) in cross:
        h.put(kk, yy, S2)
    h.put(k, y, S3)


def head_axle(h):
    """Axle behind the stop (visible inside the box) and steel washers outside the walls."""
    k_out = RAIL_K + 2
    h.fill(0, RAIL_K - 1, AXLE_Y, AXLE_Y + 1, S1)
    h.fill(0, RAIL_K - 1, AXLE_Y, AXLE_Y, S2)
    h.fill(k_out + 1, k_out + 2, AXLE_Y, AXLE_Y + 1, S2)
    h.fill(k_out + 1, k_out + 2, AXLE_Y, AXLE_Y, S3)
    h.fill(k_out + 3, k_out + 3, AXLE_Y, AXLE_Y + 1, H_OUT)


def head_upright(h, ice=False):
    """Stop: a 14x3 crossbar in warm wood (highest means lightest), steel post caps at the ends."""
    y0, k_cap = BAR_Y, RAIL_K + 1
    h.fill(0, k_cap + 3, y0 - 1, y0 + 3, H_OUT)
    for i, col in enumerate(H_BAR):
        h.fill(0, k_cap - 1, y0 + i, y0 + i, col)
    h.fill(k_cap, k_cap + 2, y0, y0, S4)
    h.fill(k_cap, k_cap + 2, y0 + 1, y0 + 2, S2)
    h.put(k_cap + 1, y0 + 1, H_DARK)
    if ice:
        frost_upright(h)


def head_arm(h, p):
    """
    Arm: from the axle to the bucket, 2 px of orange plus outline, a steel clamp
    across it at the bucket (a lengthwise light binding made the arm look like a
    ballista bolt). The taut rope from the winch to the bucket is drawn in coils.
    """
    cy = AXLE_Y + 1 + p.reach
    if p.rope:
        for y in range(cy + BUCKET_D // 2, WINCH_Y):
            h.put(0, y, ROPE[y % 2])
    y0, y1 = sorted((AXLE_Y, cy))
    for y in range(y0, y1 + 1):
        h.put(0, y, H_ARM)
        h.put(1, y, H_OUT)
    band = cy - BUCKET_D // 2 - 2
    if band > AXLE_Y + 2:          # clamp, only if the arm is visible
        h.fill(0, 1, band, band, S2)
        h.put(2, band, H_OUT)
        h.fill(0, 1, band + 1, band + 1, H_OUT)


def ball_cells(p):
    """Ball in the pose's bucket - whole, lifting off or half a bucket: [(k, row, BALL_ROWS symbol)]."""
    cy = AXLE_Y + 1 + p.reach
    if p.ball in ("full", "leaving"):
        rows, cols, y0 = BALL_ROWS, slice(3, None), cy - 3 - (BALL_LEAD if p.ball == "leaving" else 0)
    elif p.ball == "half":
        rows, cols, y0 = BALL_ROWS[1:5], slice(3, 5), cy - 2
    else:
        return []
    return [(i, y0 + j, ch) for j, row in enumerate(rows) for i, ch in enumerate(row[cols]) if ch != "."]


def head_bucket(h, p):
    """Steel spoon bucket: outline, rim (slightly lighter when raised), ball or wet bottom."""
    cy = AXLE_Y + 1 + p.reach
    rim = S3 if p.lift >= 0.3 else S2
    for d, col in ((BUCKET_D, H_OUT), (BUCKET_D - 2, rim), (BUCKET_D - 4, WET)):
        for y, k in disc_rows(cy, d).items():
            h.fill(0, k, y, y, col)
    for y, k in disc_rows(cy, BUCKET_D - 2).items():
        if y < cy - 2:
            h.put(k, y, S4)        # upper arc of the rim: highlight
    for (k, y, ch) in ball_cells(p):
        h.put(k, y, BALL[ch])


def draw_head(p, ice=False):
    """One head frame for a pose; ice - the same frame in ice (the ICE stage sheet)."""
    h = Half(ICE_RECOLOR if ice else None)
    head_box(h, ice)
    head_winch(h, p.winch)
    raised = p.lift >= 0.5         # bucket raised above the stop
    if raised:
        head_upright(h, ice)
    head_arm(h, p)
    head_axle(h)                   # axle over the arm: otherwise arm and crossbar merge into a "T"
    head_bucket(h, p)
    if not raised:
        head_upright(h, ice)
    for (k, y) in p.drops:
        for (dk, dy), col in (CRUMB if ice else DROP):
            h.put(k + dk, y + dy, col)
    return h.img


def head_sheet(ice=False):
    """256x128 sheet: rows are animations, columns are frames; ice - the ICE stage sheet."""
    sheet = Image.new("RGBA", (FRAME * COLS, FRAME * len(ANIMS)), CLEAR)
    for row, poses in enumerate(SHEET_POSES):
        for col, p in enumerate(poses):
            sheet.alpha_composite(draw_head(p, ice), (col * FRAME, row * FRAME))
    return sheet


def head_cell(sheet, row, col):
    return sheet.crop((col * FRAME, row * FRAME, (col + 1) * FRAME, (row + 1) * FRAME))


def rotate_head(frame, angle):
    """
    Like Image.drawEmbedded(x, y, w, h, angle): clockwise rotation around the
    frame center, nearest by pixel centers. Returns the frame with pad margins.
    """
    pad = int(math.ceil(FRAME * (math.sqrt(2) - 1) / 2)) + 2
    out = Image.new("RGBA", (FRAME + 2 * pad, FRAME + 2 * pad), CLEAR)
    c = FRAME / 2
    cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    src, dst = frame.load(), out.load()
    for oy in range(out.height):
        for ox in range(out.width):
            qx, qy = ox + 0.5 - pad - c, oy + 0.5 - pad - c
            ix = math.floor(cos * qx + sin * qy + c)
            iy = math.floor(-sin * qx + cos * qy + c)
            if 0 <= ix < FRAME and 0 <= iy < FRAME:
                dst[ox, oy] = src[ix, iy]
    return out, pad


def put_head(cell, frame, angle=0.0, at=HEAD_AT):
    """Head over the tile the way TowerSprite.render places it: shadow +1 px, then the frame."""
    rot, pad = rotate_head(frame, angle)
    shadow = Image.new("RGBA", rot.size, CLEAR)
    sa, ra = shadow.load(), rot.load()
    for y in range(rot.height):
        for x in range(rot.width):
            if ra[x, y][3]:
                sa[x, y] = (0, 0, 0, ra[x, y][3] * SHADOW_ALPHA_HEAD // 255)
    layer = Image.new("RGBA", (cell.width + 2 * pad, cell.height + 2 * pad + 1), CLEAR)
    layer.alpha_composite(shadow, (at, at + 1))
    layer.alpha_composite(rot, (at, at))
    out = cell.copy()
    out.alpha_composite(layer.crop((pad, pad, pad + cell.width, pad + cell.height)))
    return out


def head_reach(sheet):
    """Farthest opaque pixel of the sheet from the axis (16,16) of its frame."""
    a = sheet.load()
    far = 0.0
    for y in range(sheet.height):
        for x in range(sheet.width):
            if a[x, y][3]:
                far = max(far, math.hypot(x % FRAME + 0.5 - FRAME / 2, y % FRAME + 0.5 - FRAME / 2))
    return far


# --- base: palette (vanilla sling deck, rainCatcher, dirty water bucket) ---
W_OUT = (8, 5, 0, 255)         # outline on the shadow side
W_EDGE = (26, 16, 0, 255)      # outline on the lit side
W_GAP = (44, 27, 0, 255)       # seam between planks
W_LOW = (73, 46, 0, 255)
W_MID = (97, 61, 0, 255)
W_TOP = (154, 98, 0, 255)      # lit plank row
W_LIT = (193, 124, 0, 255)     # highlight on the plank end
W_SIDE = (22, 14, 0, 255)      # side face in shadow
W_SIDE2 = (29, 18, 0, 255)
T_GAP = (26, 16, 0, 255)       # turntable: the same planks, two tones darker
T_LIT = (73, 46, 0, 255)
T_MID = (56, 35, 0, 255)
ROPE_TAN = (149, 133, 68, 255)
# rain catcher funnel: vanilla rainCatcher tones
RC_RIM = (221, 143, 109, 255)
RC_SEAM = (141, 91, 70, 255)
RC_LIT = (98, 63, 48, 255)     # far funnel walls face the light
RC_MID = (73, 47, 36, 255)     # seams between walls
RC_LOW = (62, 40, 30, 255)
RC_DARK = (49, 31, 24, 255)
RC_DRAIN = (11, 7, 5, 255)
FE0 = (26, 26, 26, 255)
FE1 = (45, 45, 45, 255)
FE2 = (109, 109, 109, 255)
FE3 = (152, 152, 152, 255)
FE4 = (174, 174, 174, 255)
ST5 = (220, 220, 220, 255)
SN_HI = (232, 222, 216, 255)   # crown stone: dressed blocks of the vanilla ballista
SN_LIT = (187, 157, 139, 255)
SN_MID = (158, 115, 90, 255)
SN_JOINT = (51, 33, 22, 255)
WHITE = (255, 255, 255, 255)
# bucket: vanilla DIRTY_WATER_BUCKET tones (resourceSheet, row 106)
BK_OUT = (14, 19, 16, 255)
BK_RIM = (23, 33, 27, 255)
BK_DARK = (62, 89, 73, 255)
BK_MID = (110, 139, 121, 255)
BK_LIT = (127, 156, 138, 255)
# dirty water: vanilla water pulled 60% toward the iconDirtyWater green, no highlights
DW_DEEP = (22, 72, 75, 255)
DW_DARK = (30, 112, 102, 255)
DW = (39, 161, 148, 255)
# ice (slingTowerUpgrade3Ice)
ICE0 = (0, 70, 77, 255)
ICE1 = (0, 140, 153, 255)
ICE2 = (82, 194, 204, 255)
ICE3 = (179, 249, 255, 255)
ICE_GLOW = (ICE1, ICE2, ICE3, WHITE)
SOFT = (0, 0, 0, 54)           # soft ring around the silhouette, like vanilla towers
GHOST_ALPHA = 179              # BASE outline, like vanilla slingTower/bowTower
FROST_FIRE = "fireBlueVeryLow"  # this is how the veins of the vanilla ice sling glow

# --- base: geometry ---------------------------------------------------------------
DECK = (9, 8, 38, 39)          # 30x32 deck/carriage: 8 px of grass above/below, wheels on the sides
DECK_STEPS = (6, 3, 2, 1, 1)   # corner steps per row: rounded, but not a 45° chamfer
TURN_R = 13.0                  # Ø26 turntable around the head axis
COLLAR_R = 14.6                # U2 stone crown: up to the deck edge, no further
COLLAR_IN = TURN_R - 2.2       # ...and inward to the turntable plank, where the iron rim was
COLLAR_BLOCKS = 9
RING_SECTORS = 12              # the turntable rim is laid and removed in arcs
WHEELS = ((6, 11), (6, 28), (38, 11), (38, 28))   # top-left corner of a 4xWHEEL_H wheel
WHEEL_H = 9                    # the wheel's inner column goes under the deck
# Buckets sit at the bottom deck edge, half on the grass, like a resource by a building:
# the wheels stay visible, the head (r 13.6) does not reach them.
BUCKET_SPOTS = ((12, 37), (18, 38), (28, 37))      # top-left corner of a 6x7 bucket
BARREL = (31, 2)               # 9x12 rain barrel (U1+) on the cut deck corner
DRUSE = (9, 9)                 # ice cluster (ICE)
STAGE_BUCKETS = (2, 2, 3, 3)
# shadow layer heights: deck as in vanilla towers (5), the rest relative to it
H_DECK, H_TURN, H_WHEEL, H_BUCKET, H_BARREL, H_CRYSTAL = 5, 6, 5, 8, 9, 10


class Canvas:
    """
    48x48 canvas with a height map for the shadow layer (like foreman_art.Canvas):
    a pixel remembers its height and its shadow "start", and also the element
    (plank, wheel, bucket) by which construction places and removes it as a
    whole; marks are particle emitter points.
    """

    def __init__(self):
        self.img = Image.new("RGBA", (S, S), CLEAR)
        self.a = self.img.load()
        self.h = [[0] * S for _ in range(S)]
        self.hs = [[0] * S for _ in range(S)]
        self.part = [[None] * S for _ in range(S)]
        self.height, self.start, self.part_id = 2, 0, None
        self.marks = {}

    def copy(self):
        out = Canvas()
        out.img = self.img.copy()
        out.a = out.img.load()
        out.h = [row[:] for row in self.h]
        out.hs = [row[:] for row in self.hs]
        out.part = [row[:] for row in self.part]
        out.marks = {k: set(v) for k, v in self.marks.items()}
        return out

    def at(self, height, start=0):
        self.height, self.start = height, start
        return self

    def tag(self, part):
        self.part_id = part
        return self

    def px(self, x, y, c):
        if not (0 <= x < S and 0 <= y < S):
            return
        self.a[x, y] = c
        self.h[y][x] = self.height if c[3] else 0
        self.hs[y][x] = self.start if c[3] else 0
        self.part[y][x] = self.part_id if c[3] else None

    def get(self, x, y):
        return self.a[x, y] if 0 <= x < S and 0 <= y < S else CLEAR

    def recolor(self, x, y, c):
        if self.get(x, y)[3]:
            self.a[x, y] = c

    def take(self, other, x, y):
        """A pixel with height and element from another canvas."""
        self.a[x, y] = other.a[x, y]
        self.h[y][x], self.hs[y][x] = other.h[y][x], other.hs[y][x]
        self.part[y][x] = other.part[y][x]

    def mark(self, marker, x, y):
        self.marks.setdefault(marker, set()).add((x, y))


def stamp(c, x0, y0, rows, pal):
    """Pixel art as rows: symbol -> color, dot means empty."""
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != ".":
                c.px(x0 + i, y0 + j, pal[ch])


def edge(mask):
    """Mask pixels that have a side neighbor outside the mask."""
    return {(x, y) for (x, y) in mask
            if any((x + dx, y + dy) not in mask for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))}


def lit_side(x, y, cx, cy):
    """Light from the top left: an edge facing up or left is lit."""
    return (x + 0.5 - cx) + (y + 0.5 - cy) < 0


def ring(r_out, r_in):
    """Ring pixels around the head axis: r_in < pixel center distance <= r_out."""
    return {(x, y) for y in range(S) for x in range(S)
            if r_in < math.hypot(x + 0.5 - CENTER, y + 0.5 - CENTER) <= r_out}


# --- deck, wheels, turntable --------------------------------------------------------
def deck_mask():
    x0, y0, x1, y1 = DECK
    inset = {y0 + i: s for i, s in enumerate(DECK_STEPS)}
    inset.update({y1 - i: s for i, s in enumerate(DECK_STEPS)})
    return {(x, y) for y in range(y0, y1 + 1)
            for x in range(x0 + inset.get(y, 0), x1 - inset.get(y, 0) + 1)}


PLANK_LENGTHS = (9, 5, 13, 7, 4, 11, 8, 16, 6, 10, 12, 5, 8, 14, 7)


def planks(c, mask, x0, y0, tones, seed):
    """
    Planks three rows each, like the vanilla sling: seam, lit row with a
    highlight at the end, shaded row; plank lengths 4..16 px staggered, not
    in a brick pattern.
    """
    gap, lit, top, mid, low = tones
    cuts = {}
    for band in range(S // 3 + 1):
        i, x = (band * 7 + seed) % len(PLANK_LENGTHS), x0 - (band * 5 + seed) % 9
        marks = []
        while x < S:
            marks.append(x)
            x += PLANK_LENGTHS[i]
            i = (i + 1) % len(PLANK_LENGTHS)
        cuts[band] = marks
    for (x, y) in mask:
        band, row = (y - y0) // 3, (y - y0) % 3
        c.tag(("plank", seed, band, bisect.bisect_right(cuts[band], x)))
        if row == 0:
            col = gap
        elif x in cuts[band]:
            col = gap
        elif row == 1:
            col = lit if x - 1 in cuts[band] else top
        else:
            col = low if (x * 7 + y * 3 + seed) % 6 == 0 else mid
        c.px(x, y, col)


def deck(c):
    """Deck carriage: planks, a thick dark side at the bottom and right, outline."""
    mask = deck_mask()
    c.at(H_DECK)
    planks(c, mask, DECK[0], DECK[1], (W_GAP, W_LIT, W_TOP, W_MID, W_LOW), 0)
    for (x, y) in mask:            # recolor: outline and side face stay part of their plank
        below = sum(1 for k in (1, 2, 3) if (x, y + k) not in mask)
        right = (x + 1, y) not in mask or (x + 2, y) not in mask
        if (x, y + 1) not in mask or (x + 1, y) not in mask:
            c.recolor(x, y, W_OUT)
        elif below or right:
            c.recolor(x, y, W_SIDE if (x + y) % 2 else W_SIDE2)
    for (x, y) in edge(mask):
        if (x, y - 1) not in mask or (x - 1, y) not in mask:
            c.recolor(x, y, W_EDGE)
    return mask


def wheel_cols(x0):
    """Visible wheel columns from outside in: outline, light and dark tread (the 4th is under the deck)."""
    return (x0, x0 + 1, x0 + 2) if x0 < CENTER else (x0 + 3, x0 + 2, x0 + 1)


def wheels(c, stage):
    """
    Carriage wheels from above: dark rim (lighter along the top of the tread),
    a 2x2 hub sticking out - the light axle end, from U1 a steel cap and an
    iron-shod rim.
    """
    iron = stage >= 1
    tread, tread_lit, hub, hub_lit = (FE0, FE2, FE3, ST5) if iron else (W_GAP, W_LOW, W_TOP, W_LIT)
    c.at(H_WHEEL)
    for i, (x0, y0) in enumerate(WHEELS):
        c.tag(("wheel", i))
        out, lit, dark = wheel_cols(x0)
        for y in range(y0, y0 + WHEEL_H):
            end = y in (y0, y0 + WHEEL_H - 1)
            c.px(out, y, W_OUT)
            c.px(lit, y, W_OUT if end else tread_lit)
            c.px(dark, y, W_OUT if end else tread)
        mid = y0 + WHEEL_H // 2
        for x in (out, out - 1 if x0 < CENTER else out + 1):
            c.px(x, mid - 1, hub_lit)
            c.px(x, mid, hub)


def sector(x, y, n):
    """Arc index 0..n-1 around the head axis."""
    return int((math.atan2(y + 0.5 - CENTER, x + 0.5 - CENTER) + math.pi) / (2 * math.pi) * n) % n


def turntable(c, stage):
    """
    Turntable under the head: dark planks (the light head shows on them at any
    angle), outline and rim. BASE - wooden rim with rope binding, from U1 - an
    iron one with rivets every 4 px.
    """
    inner = ring(TURN_R - 2.2, -1)
    rim = ring(TURN_R - 0.9, TURN_R - 2.2)
    outline = ring(TURN_R, TURN_R - 0.9)
    c.at(H_TURN)
    planks(c, inner, 0, int(CENTER) - 13, (T_GAP, T_LIT, T_LIT, T_MID, T_GAP), 4)
    for (x, y) in outline:
        c.tag(("ring", sector(x, y, RING_SECTORS)))
        c.px(x, y, W_EDGE if lit_side(x, y, CENTER, CENTER) else W_OUT)
    order = sorted(rim, key=lambda p: math.atan2(p[1] + 0.5 - CENTER, p[0] + 0.5 - CENTER))
    for i, (x, y) in enumerate(order):
        c.tag(("ring", sector(x, y, RING_SECTORS)))
        lit = lit_side(x, y, CENTER, CENTER)
        if stage == 0:
            col = W_LIT if lit else W_TOP
            if i % 18 in (0, 1, 2):
                col = ROPE_TAN
        else:
            col = FE3 if lit else FE2
            if i % 4 == 0:
                col = FE0
        c.px(x, y, col)


# --- buckets, barrel, stone, iron -------------------------------------------------
BUCKET_ROWS = (                # 3/4 view, like a resource on the ground: rim, water, front rim, sides
    ".oooo.",
    "oabbco",
    "orrrro",
    "olmmno",
    "olmmno",
    "olmnno",
    ".oooo.",
)
BUCKET_WATER = {"water": (DW, DW, DW_DARK), "ice": (ICE3, ICE2, ICE1), "empty": (DW_DEEP, BK_OUT, BK_OUT)}


def bucket(c, x0, y0, content):
    """Bucket of dirty water in the color of the vanilla DIRTY_WATER_BUCKET: murky water, no highlights."""
    a, b, d = BUCKET_WATER[content]
    pal = {"o": BK_OUT, "r": BK_RIM, "a": a, "b": b, "c": d, "l": BK_LIT, "m": BK_MID, "n": BK_DARK}
    c.at(H_BUCKET).tag(("bucket", x0, y0))
    stamp(c, x0, y0, BUCKET_ROWS, pal)
    if content == "ice":
        c.px(x0 + 1, y0, ICE3)          # frost on the rim


def tipped_bucket(c, x0, y0):
    """Tipped-over empty bucket at the abandoned building: lying on its side, bottom to the left."""
    c.at(4).tag(("bucket", x0, y0))
    stamp(c, x0, y0, (".oooooo", "olmmmdo", "olmmddr", ".oooooo"),
          {"o": BK_OUT, "l": BK_LIT, "m": BK_MID, "d": BK_DARK, "r": BK_RIM})


# Rain barrel in 3/4 view, like the bucket: on top the square pyramid funnel of the
# vanilla rainCatcher: light edge, near walls in shadow, far walls in the
# light, seams diagonal to the dark drain; below it the barrel side made of deck
# planks with a dark hoop.
BARREL_ROWS = (
    ".eeeeeee.",
    "ehhhhhhhd",
    "ehpooomrd",
    "ehopomlrd",
    "ehooKllrd",
    "ehomlqlrd",
    "ehmlllqrd",
    "ejjjjjjjd",
    ".eTTMMLd.",
    ".eiiiiid.",
    ".eTTMMLd.",
    "..ddddd..",
)


def barrel(c, content):
    """Barrel with a funnel (U1+): from U1 the tower charges itself in the rain."""
    pal = {"e": W_EDGE, "d": W_OUT, "h": RC_RIM, "r": RC_SEAM, "j": RC_SEAM, "o": RC_DARK, "l": RC_LIT,
           "p": RC_MID, "m": RC_MID, "q": RC_LOW, "K": ICE2 if content == "ice" else RC_DRAIN, "i": FE1,
           "T": W_TOP, "M": W_MID, "L": W_LOW}
    c.at(H_BARREL).tag(("barrel",))
    stamp(c, *BARREL, BARREL_ROWS, pal)
    x0, y0 = BARREL
    if content == "ice":                # ice on the funnel edge, an icicle above the plug in the drain
        for (x, y) in ((x0 + 2, y0 + 1), (x0 + 5, y0 + 1), (x0 + 1, y0 + 4), (x0 + 4, y0 + 3)):
            c.px(x, y, ICE3)


def collar(c):
    """
    U2: a stone crown in place of the iron rim - 9 large dressed ballista stone
    blocks, a 4 px ring: each block has a light edge at the top left and a dark
    seam at the bottom right. A narrow crown outside the turntable read as a
    second rim.
    """
    stones = ring(COLLAR_R, COLLAR_IN)

    def block(x, y):
        inside = (x, y) in stones and math.hypot(x + 0.5 - CENTER, y + 0.5 - CENTER) <= COLLAR_R - 0.9
        return sector(x, y, COLLAR_BLOCKS) if inside else None

    c.at(H_TURN)
    for (x, y) in stones:
        b = block(x, y)
        c.tag(("stone", sector(x, y, COLLAR_BLOCKS)))
        if b is None:
            col = W_EDGE if lit_side(x, y, CENTER, CENTER) else W_OUT
        elif any(block(x + dx, y + dy) not in (None, b) for dx, dy in ((1, 0), (0, 1))):
            col = SN_JOINT
        elif any(block(x + dx, y + dy) != b for dx, dy in ((-1, 0), (0, -1))):
            col = SN_HI
        else:
            col = SN_LIT if lit_side(x, y, CENTER, CENTER) else SN_MID
        c.px(x, y, col)


def corner_plates(c):
    """U1: steel corner plates on the deck corners, two rivets each; the top right corner is taken by the barrel."""
    x0, y0, x1, y1 = DECK
    c.at(H_DECK)
    for i, (sx, sy, dx, dy) in enumerate(((x0 + 1, y0 + 4, 1, 1), (x0 + 1, y1 - 4, 1, -1),
                                          (x1 - 1, y1 - 4, -1, -1))):
        c.tag(("plate", i))
        for k in range(3):
            c.px(sx + dx * k, sy, FE3)
            c.px(sx, sy + dy * k, FE3)
        c.px(sx, sy, FE4)
        c.px(sx + dx * 2, sy, FE1)
        c.px(sx, sy + dy * 2, FE1)


# --- ice ---------------------------------------------------------------------------
DRUSE_ROWS = (
    "..x...",
    ".xWx.x",
    ".xLDxW",
    "xxLDxL",
    "xWxMDx",
    "xLDxx.",
    ".xxx..",
)
DRUSE_PAL = {"x": ICE0, "W": WHITE, "L": ICE3, "M": ICE2, "D": ICE1}


def ice_veins(c):
    """
    The ice mark of vanilla ICE towers: veins along the diagonals from the axis
    to 3x3 nodes at the rim. Under the head they run beneath it; when it turns
    they show between its arms.
    """
    c.at(H_TURN)
    for sx in (-1, 1):
        for sy in (-1, 1):
            c.tag(("vein", sx, sy))
            for k in range(3, 9):
                x = int(CENTER) + (k if sx > 0 else -k - 1)
                y = int(CENTER) + (k if sy > 0 else -k - 1)
                c.px(x, y, ICE2)
                c.mark(FROST_FIRE, x, y)
            nx = int(CENTER) + (8 if sx > 0 else -9)
            ny = int(CENTER) + (8 if sy > 0 else -9)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    c.px(nx + dx, ny + dy, ICE1 if dx and dy else ICE2)
                    c.mark(FROST_FIRE, nx + dx, ny + dy)
            c.px(nx, ny, WHITE)


def druse(c):
    c.at(H_CRYSTAL).tag(("druse",))
    stamp(c, DRUSE[0], DRUSE[1], DRUSE_ROWS, DRUSE_PAL)
    for j, row in enumerate(DRUSE_ROWS):
        for i, ch in enumerate(row):
            if ch in "WLMD":
                c.mark(FROST_FIRE, DRUSE[0] + i, DRUSE[1] + j)


def frost_rims(c):
    """Spot frost: one or two grains on the wheel rims and on the top edge of the deck."""
    for (x0, y0) in WHEELS:
        c.recolor(x0 + 1, y0 + 1, ICE3)
    x0, y0, x1, _ = DECK
    for x in range(x0 + 6, x1 - 5, 7):
        c.recolor(x, y0, ICE3)


# --- ICE head: the same head in ice ---------------------------------------------------
# On ICE the tower shoots ice, so ICE has its own sheet: the same 32 frames and mask
# (except splashes), with a recolor and frost on top. The ball is a flying ICE_CATAPULT_SHOT:
# cell (3,3) of missiles.png (MissileModule.initModule), same BALL_ROWS shape;
# MissileCatapultShotBase.render draws the ice with Color.white, i.e. untinted.
BALL_ICE = {"a": (1, 107, 107, 255), "b": (222, 255, 255, 255), "c": (145, 255, 255, 255),
            "d": (1, 229, 229, 255), "e": (58, 255, 255, 255)}
ICE_SHIFT = (-23, 7, 21)       # steel to blue of the same lightness: 0.299dR + 0.587dG + 0.114dB ~ 0


def icy(col):
    return tuple(v + d for v, d in zip(col[:3], ICE_SHIFT)) + (col[3],)


ICE_RECOLOR = {col: icy(col) for col in (S1, S2, S3, S4, WET)}
ICE_RECOLOR.update({BALL[ch]: BALL_ICE[ch] for ch in BALL})
# Frost only on the highest parts (the stop and the rail ends at its posts) and in patches
# no thinner than 2 px: along the whole rail it would be a 1-px line breaking up on rotation.
FROST_RAIL_ROWS = range(AXLE_Y, AXLE_Y + 3)
CRUMB = (((1, 0), WHITE), ((0, 1), ICE1))   # a slanted ice chip instead of a drop


def frost_upright(h):
    """Frost on the stop: the two top rows of the crossbar, post caps white with frost on the edges."""
    y0, k_cap = BAR_Y, RAIL_K + 1
    h.fill(0, k_cap - 1, y0, y0, ICE3)
    h.fill(0, k_cap - 1, y0 + 1, y0 + 1, ICE2)
    h.fill(k_cap, k_cap + 2, y0, y0, WHITE)
    h.put(k_cap, y0 + 1, ICE3)
    h.put(k_cap + 2, y0 + 1, ICE3)


def frost_rails(h):
    """Frost on the walls by the posts: the top is light, the inner face in shadow."""
    for y in FROST_RAIL_ROWS:
        h.put(RAIL_K + 1, y, ICE3)
        h.put(RAIL_K, y, ICE2)


# --- stages ---------------------------------------------------------------------------
def compose(stage, variant="built"):
    """
    Building of stage 0..3 (3 = ICE). variant: built - finished; frame - no
    buckets or water (the primary construction grows from it); ruin - abandoned.
    """
    c = Canvas()
    ice = stage == 3
    wheels(c, stage)
    deck(c)
    if stage >= 1:
        corner_plates(c)
    turntable(c, stage)
    if stage >= 2:
        collar(c)
    if ice:
        ice_veins(c)
    if variant == "frame":
        return c
    content = "empty" if variant == "ruin" else "ice" if ice else "water"
    if stage >= 1:
        barrel(c, content)
    for (x, y) in BUCKET_SPOTS[:STAGE_BUCKETS[stage]]:
        bucket(c, x, y, content)
    if ice:
        druse(c)
        frost_rims(c)
    if variant == "ruin":
        ruin(c)
    return c


def weathered(col, amount):
    """Faded by rain: the color moves by the fraction amount toward a grey-brown of the same lightness."""
    r, g, b, a = col
    lum = (r * 299 + g * 587 + b * 114) // 1000
    keep = 1 - amount
    return (int(r * keep + lum * amount), int(g * keep + lum * amount), min(255, int(b * keep + lum * amount + 6)), a)


RUIN_HOLES = ((10, 15, 4), (33, 30, 5), (28, 8, 5), (23, 37, 5))   # (x, y, length) of a broken-off plank
RUIN_HEAD_ANGLE = 28           # head knocked off the turntable lies askew
TIPPED_BUCKET = (34, 39)       # overturned bucket by the fallen-off wheel
RUIN_LOST_WHEEL = 3            # bottom-right wheel came off together with its hub


def ruin(c):
    """Abandoned: planks torn out, a wheel come off, a broken rim, a smashed head."""
    for (hx, hy, w) in RUIN_HOLES:
        for x in range(hx, hx + w):
            for y in (hy, hy + 1):
                if c.part[y][x] and c.part[y][x][:2] == ("plank", 0) and \
                        math.hypot(x + 0.5 - CENTER, y + 0.5 - CENTER) > TURN_R:
                    c.px(x, y, CLEAR)
    for y in range(S):
        for x in range(S):
            if c.part[y][x] == ("wheel", RUIN_LOST_WHEEL):
                c.px(x, y, CLEAR)
    tipped_bucket(c, *TIPPED_BUCKET)
    for (x, y) in ring(TURN_R - 0.9, TURN_R - 2.2):
        if 0.3 < math.atan2(y + 0.5 - CENTER, x + 0.5 - CENTER) < 1.2:
            c.px(x, y, T_GAP)
    for y in range(S):
        for x in range(S):
            c.recolor(x, y, weathered(c.get(x, y), 0.45))
    rot, pad = rotate_head(broken_head(), RUIN_HEAD_ANGLE)
    ra = rot.load()
    c.at(H_TURN + 2).tag(("head",))
    for y in range(rot.height):
        for x in range(rot.width):
            if ra[x, y][3]:
                c.px(HEAD_AT - pad + x + 1, HEAD_AT - pad + y + 1, weathered(ra[x, y], 0.3))


def broken_head():
    """
    Wrecked head from the cocked pose without a ball: the right post with the
    end of the crossbar torn off, the left wall broken through, the bucket
    empty, the arm snapped with a slanted step and darkened - a straight orange
    fragment turned into a "+" after rotation.
    """
    img = draw_head(pose(11, 0.0))
    a = img.load()
    for y in range(BAR_Y - 2, AXLE_Y + 2):
        for x in range(FRAME // 2 + 3, FRAME // 2 + 9):
            a[x, y] = CLEAR
    for y in range(FRAME):
        for x in range(FRAME):
            if a[x, y] == H_ARM:
                a[x, y] = H_W2
    for (x, y) in BROKEN_ARM_STEP:
        a[x, y] = H_FLOOR
    for y in (AXLE_Y + 7, AXLE_Y + 8):
        for x in range(FRAME // 2 - 6, FRAME // 2 - 3):
            a[x, y] = CLEAR
    return img


BROKEN_ARM_STEP = ((15, 14), (16, 14), (16, 15), (17, 15))   # arm snapped at a slant


# --- sheet rows ---------------------------------------------------------------------
def by_part(canvas, pixels):
    """Pixels grouped by canvas element."""
    groups = {}
    for (x, y) in pixels:
        groups.setdefault(canvas.part[y][x], []).append((x, y))
    return list(groups.values())


def whole_parts(groups, fraction, seed):
    """
    Construction in whole elements bottom to top: plank, wheel, rim arc, bucket
    are placed or removed whole, as many as fit into the fraction; within one
    row they are staggered, the way planks are laid. Pixel noise produced a
    comb of spikes.
    """
    def order(group):
        mean_y = sum(y for _, y in group) / len(group)
        x0 = min(x for x, _ in group)
        return -round(mean_y), (x0 * 7 + seed * 5) % 13, min(group)

    target = sum(len(g) for g in groups) * fraction
    kept, out = 0, []
    for group in sorted(groups, key=order):
        if kept + len(group) / 2 > target:
            break
        out.append(group)
        kept += len(group)
    return out


def erode(canvas, fraction, seed):
    """Primary construction: the fraction of the building in whole elements, together with heights for the shadow."""
    pixels = [(x, y) for y in range(S) for x in range(S) if canvas.a[x, y][3]]
    out = Canvas()
    for group in whole_parts(by_part(canvas, pixels), fraction, seed):
        for (x, y) in group:
            out.take(canvas, x, y)
    return out


def reveal(prev, new, fraction, seed):
    """Upgrade: the whole previous stage, with elements of the new one laid over it bottom to top up to the fraction."""
    diff = [(x, y) for y in range(S) for x in range(S)
            if prev.a[x, y] != new.a[x, y] or prev.h[y][x] != new.h[y][x]]
    out = prev.copy()
    for group in whole_parts(by_part(new, diff), fraction, seed):
        for (x, y) in group:
            out.take(new, x, y)
    out.marks = {}
    return out


GHOST_HEAD_ANGLE = -45         # head in the outline and on the icon is diagonal, like vanilla:
ICON_HEAD_ANGLE = -45          # at 45° a nearest-neighbour rotation gives even steps


def ghost(built, head):
    """BASE outline: the finished building with the head, at a single translucency, as in vanilla."""
    flat = put_head(built.img, head, GHOST_HEAD_ANGLE)
    c = built.copy()
    a, fa = c.a, flat.load()
    for y in range(S):
        for x in range(S):
            if fa[x, y][3]:
                r, g, b, _ = fa[x, y]
                a[x, y] = (r, g, b, GHOST_ALPHA)
    return c


def build_rows(stage, head):
    """Eight canvases for the stage sheet rows (without the soft ring) and the canvas of the finished building."""
    built = compose(stage)
    if stage == 0:
        frame = compose(0, "frame")
        rows = [built] + [erode(frame, ms.BUILD_PHASE_FRACTIONS[i], i) for i in range(1, 6)]
        rows += [ghost(built, head), compose(0, "ruin")]
    else:
        prev = compose(stage - 1)
        rows = [built] + [reveal(prev, built, ms.BUILD_PHASE_FRACTIONS[i], i + stage * 7)
                          for i in range(1, 6)]
        rows += [prev, compose(stage, "ruin")]
    return rows, built


def contact_ring(img, alpha_from=255):
    """Soft SOFT ring along the sides of the silhouette, as on vanilla towers."""
    out = img.copy()
    a, src = out.load(), img.load()
    for y in range(S):
        for x in range(S):
            if src[x, y][3]:
                continue
            if any(0 <= x + dx < S and 0 <= y + dy < S and src[x + dx, y + dy][3] >= alpha_from
                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                a[x, y] = SOFT
    return out


def base_sheet(rows):
    out = Image.new("RGBA", (S, S * ROWS), CLEAR)
    for r, c in enumerate(rows):
        out.alpha_composite(contact_ring(c.img, GHOST_ALPHA if r == 6 else 255), (0, S * r))
    return out


# --- service layers -----------------------------------------------------------------
D_SMALL = (0, 192, 194, 255)   # data, column +0 row 1: block (like the centre of a vanilla sling)
D_ROAD = (0, 0, 255, 255)      # row 2: no road can be laid through the tower
D_INTERACT = (255, 255, 255, 255)
D_LIGHT_ICE = (160, 160, 160, 255)   # light 16, like vanilla ice towers
INTERACT = ((1, 0), (0, 1), (2, 1), (1, 2))   # edge midpoints, like vanilla 3x3 towers


def is_ghost(stage, row):
    return stage == 0 and row == 6


def data_layer(stage):
    """
    As on vanilla 3x3 towers: a block only in the center (S+R, no L),
    interaction points at the edge midpoints. BASE: construction and outline
    without a block (same in vanilla), abandoned - a block; U1+: the center is
    occupied through the whole upgrade - the working tower stands there.
    """
    img = Image.new("RGBA", (S, S * ROWS), CLEAR)
    a = img.load()
    for row in range(ROWS):
        oy = row * S
        if row in (0, ROWS - 1) or stage > 0:
            a[16, oy + 16 + 1] = D_SMALL
            a[16, oy + 16 + 2] = D_ROAD
        if row == 0:
            for (tx, ty) in INTERACT:
                a[tx * 16 + 9, oy + ty * 16] = D_INTERACT
            if stage == 3:
                a[16 + 1, oy + 16] = D_LIGHT_ICE
    return img


def collision_layer(stage, rows):
    """Collision ms.C_SOLID along the opaque silhouette of each row (except the BASE ghost)."""
    img = Image.new("RGBA", (S, S * ROWS), CLEAR)
    a = img.load()
    for r, c in enumerate(rows):
        if is_ghost(stage, r):
            continue
        for y in range(S):
            for x in range(S):
                if c.a[x, y][3] == 255:
                    a[x, r * S + y] = ms.C_SOLID
    return img


def shadow_layer(stage, rows):
    """
    Height map for ShadowModule: green = height*5, red = start*5
    (MapTilesLoader.generateShadowData divides the channels by 5). Each row uses
    its own canvas, except the BASE ghost: in vanilla the outline has no shadow.
    """
    img = Image.new("RGBA", (S, S * ROWS), CLEAR)
    a = img.load()
    for r, c in enumerate(rows):
        if is_ghost(stage, r):
            continue
        for y in range(S):
            for x in range(S):
                if c.a[x, y][3] == 255 and c.h[y][x] > 0:
                    a[x, r * S + y] = (c.hs[y][x] * 5, c.h[y][x] * 5, 0, 255)
    return img


def particle_layer(built, markers):
    """
    Emitters only in row 0. Water in the buckets does not sparkle: vanilla
    sparkles only for full water, and the tower's storage can be empty. On ICE
    blue fire burns on the veins, nodes and crystal cluster, as on the vanilla
    ice sling.
    """
    img = Image.new("RGBA", (S, S * ROWS), CLEAR)
    a = img.load()
    for marker, points in sorted(built.marks.items()):
        if marker not in markers:
            sys.exit(f"маркера {marker} нет в таблице игры")
        for (x, y) in points:
            if built.a[x, y] in ICE_GLOW:      # nothing drawn on top covered the point
                a[x, y] = markers[marker]
    return img


# --- icon ---------------------------------------------------------------------------
ICON_GROUND = (85, True)       # own offset and grass mirroring, like ICON_SHIFT in the mod's towers


def ground():
    """ms.GROUND grass with its own offset and mirroring - repeats ms.ground_tile."""
    g = Image.open(ms.GROUND).convert("RGBA")
    if g.size != (ms.ICON_W, ms.ICON_H):
        sys.exit(f"{ms.GROUND} должен быть {ms.ICON_W}x{ms.ICON_H}, а он {g.size}")
    shift, flip = ICON_GROUND
    if flip:
        g = g.transpose(Image.FLIP_LEFT_RIGHT)
    out = Image.new("RGBA", g.size)
    out.paste(g.crop((shift, 0, g.width, g.height)), (0, 0))
    out.paste(g.crop((0, 0, shift, g.height)), (g.width - shift, 0))
    return out


def menu_icon(built_cell, head):
    """170x50 menu tile: the finished BASE at 1:1 with the head on top, as seen on the map."""
    icon = ground()
    icon.alpha_composite(put_head(built_cell, head, ICON_HEAD_ANGLE),
                         ((ms.ICON_W - S) // 2, (ms.ICON_H - S) // 2))
    return icon


# --- assembly -------------------------------------------------------------------------
def generate():
    """Writes two head sheets (normal and ICE), 20 base sheets and the icon."""
    markers = ms.load_particle_markers()
    TOWERS.mkdir(parents=True, exist_ok=True)
    sheet = head_sheet()
    sheet.save(TOWERS / (HEAD_NAME + ".png"))
    head_sheet(ice=True).save(TOWERS / (HEAD_ICE_NAME + ".png"))
    head = head_cell(sheet, 0, 0)
    for stage, name in enumerate(NAMES):
        rows, built = build_rows(stage, head)
        layers = {
            "base": base_sheet(rows),
            "collision": collision_layer(stage, rows),
            "data": data_layer(stage),
            "particle": particle_layer(built, markers),
            "shadow": shadow_layer(stage, rows),
        }
        for layer, img in layers.items():
            img.save(MAPS / layer / (name + ".png"))
        if stage == 0:
            icon = menu_icon(layers["base"].crop((0, 0, S, S)), head)
            icon.save(ICONS / (ICON_NAME + ".png"))


# --- self-check (from the files on disk) ---------------------------------------------------
def _pixels(img):
    return img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata()


def _alphas(img):
    return {p[3] for p in _pixels(img)}


def _dirty_clear(img):
    """Transparent pixels with garbage RGB: vanilla keeps those, we do not."""
    return any(p[3] == 0 and p != CLEAR for p in _pixels(img))


def _centroid(img):
    a = img.load()
    pts = [(x + 0.5, y + 0.5) for y in range(img.height) for x in range(img.width) if a[x, y][3]]
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def check_head(path):
    """Head sheet: size, mode, grid, animation joints, circle r, symmetry, center of mass, alpha."""
    raw = Image.open(path)
    sheet = raw.convert("RGBA")
    size = (FRAME * COLS, FRAME * len(ANIMS))
    if raw.mode != "RGBA" or sheet.size != size:
        return [f"{raw.size} {raw.mode}, нужен RGBA {size}"], ""
    cells = {(r, c): head_cell(sheet, r, c) for r in range(len(ANIMS)) for c in range(COLS)}
    bad = [f"{ANIMS[r]}[{c}] пустой" for (r, c), img in cells.items() if img.getbbox() is None]
    if bad:
        return bad, ""
    for r in (0, 1):
        bad += [f"{ANIMS[r]}[{c}] != [0] (петля FACE замигает)" for c in range(1, COLS)
                if cells[(r, c)].tobytes() != cells[(r, 0)].tobytes()]
    for (r1, c1), (r2, c2) in (((2, 0), (0, 0)), ((2, 7), (1, 0)), ((3, 0), (1, 0)), ((3, 7), (0, 0))):
        if cells[(r1, c1)].tobytes() != cells[(r2, c2)].tobytes():
            bad.append(f"стык {ANIMS[r1]}[{c1}] != {ANIMS[r2]}[{c2}]")
    alpha = _alphas(sheet) - {0, 255}
    if alpha or _dirty_clear(sheet):
        bad.append(f"альфа не чистая: {sorted(alpha)}")
    far = head_reach(sheet)
    if far > HEAD_LIMIT:
        bad.append(f"пиксель в {far:.1f} px от оси, предел {HEAD_LIMIT}")
    mirror = sheet.transpose(Image.FLIP_LEFT_RIGHT)
    if any(head_cell(mirror, r, COLS - 1 - c).tobytes() != img.tobytes() for (r, c), img in cells.items()):
        bad.append("кадр несимметричен оси")
    shift = max(math.hypot(cx - FRAME / 2, cy - FRAME / 2) for cx, cy in map(_centroid, cells.values()))
    if shift > MAX_CENTROID_SHIFT:
        bad.append(f"центр масс кадра в {shift:.1f} px от оси")
    return bad, (f"сетка 8x4, 32 кадра непусты, FACE по 8 одинаковых, стыки FIRE/RELOAD ok, "
                 f"r<={far:.1f}, центр масс <={shift:.1f} px от оси, симметрия, альфа 0/255")


def splash_pixels(p):
    """Frame pixels (x, y) under the pose's splashes: DROP drop and CRUMB crumb from each anchor, on both sides of the axis."""
    out = set()
    for (k, y) in p.drops:
        for (dk, dy), _ in DROP + CRUMB:
            out |= {(FRAME // 2 + k + dk, y + dy), (FRAME // 2 - 1 - k - dk, y + dy)}
    return out


def check_ice_head(path, ice_path):
    """
    ICE sheet against the normal one, frame for frame. The alpha mask tolerance
    is exact: it must match everywhere except the splash_pixels of the frame's
    pose (drops of the normal sheet and ICE crumbs from the same Pose.drops
    anchors; for frames without splashes the tolerance is empty). Ball pixels
    (ball_cells) are BALL on the normal sheet and BALL_ICE on ICE: every single
    one differs.
    """
    base, ice = (Image.open(p).convert("RGBA") for p in (path, ice_path))
    if base.size != ice.size:
        return [f"размеры {base.size} и {ice.size}"], ""
    bad, moved_px, ball_px, ball_frames, same = [], 0, 0, 0, []
    for r, poses in enumerate(SHEET_POSES):
        for c, p in enumerate(poses):
            b, i = head_cell(base, r, c), head_cell(ice, r, c)
            if b.tobytes() == i.tobytes():
                same.append(f"{ANIMS[r]}[{c}]")
            ba, ia = b.load(), i.load()
            moved = {(x, y) for y in range(FRAME) for x in range(FRAME) if bool(ba[x, y][3]) != bool(ia[x, y][3])}
            if moved - splash_pixels(p):
                bad.append(f"{ANIMS[r]}[{c}]: маска разошлась в {len(moved - splash_pixels(p))} px вне брызг")
            moved_px += len(moved)
            cells = ball_cells(p)
            ball_frames += bool(cells)
            for (k, y, ch) in cells:
                for x in (FRAME // 2 + k, FRAME // 2 - 1 - k):
                    ball_px += 1
                    if ba[x, y] != BALL[ch] or ia[x, y] != BALL_ICE[ch]:
                        bad.append(f"{ANIMS[r]}[{c}]: шар ({x},{y}) не вода/лёд")
    if same:
        bad.append("кадры без перекраски: " + ", ".join(same))
    return bad, (f"маска та же во всех 32 кадрах, кроме брызг ({moved_px} px, все в допуске), "
                 f"шар льда во всех {ball_frames} кадрах с шаром ({ball_px} px)")


def check_sheet(stage, name, markers):
    """Stage sheets: sizes, 8 base rows, alpha, layers within the silhouette, data flags."""
    bad, imgs = [], {}
    for layer in LAYERS:
        raw = Image.open(MAPS / layer / (name + ".png"))
        if raw.mode != "RGBA" or raw.size != (S, S * ROWS):
            bad.append(f"{layer}: {raw.size} {raw.mode}")
        imgs[layer] = raw.convert("RGBA")
        if _dirty_clear(imgs[layer]):
            bad.append(f"{layer}: прозрачные пиксели с RGB")
    if bad:
        return bad, ""
    cells = {layer: [img.crop((0, r * S, S, (r + 1) * S)) for r in range(ROWS)] for layer, img in imgs.items()}
    sil = [{(x, y) for y in range(S) for x in range(S) if cell.getpixel((x, y))[3] >= 128}
           for cell in cells["base"]]
    bad += [f"base: пустая строка {r}" for r in range(ROWS) if not sil[r]]
    for r, cell in enumerate(cells["base"]):
        alpha = _alphas(cell) - ({0, SOFT[3], GHOST_ALPHA} if is_ghost(stage, r) else {0, SOFT[3], 255})
        if alpha:
            bad.append(f"base строка {r}: альфа {sorted(alpha)}")
    for layer in ("collision", "shadow", "particle"):
        for r, cell in enumerate(cells[layer]):
            px = {(x, y) for y in range(S) for x in range(S) if cell.getpixel((x, y))[3]}
            if px - sil[r]:
                bad.append(f"{layer} строка {r}: {len(px - sil[r])} px вне силуэта")
            if layer == "shadow" and not {cell.getpixel(q)[1] // 5 for q in px} <= set(range(1, 50)):
                bad.append(f"shadow строка {r}: длины вне 1..49")
            if layer == "particle" and px and (r != 0 or {cell.getpixel(q) for q in px} - set(markers.values())):
                bad.append(f"particle строка {r}: не маркер или не строка 0")
    if not any(imgs["shadow"].getpixel((x, y))[3] for y in range(32) for x in range(32)):
        bad.append("shadow: пуст угол 2x2, который смотрит verify.py")
    data = imgs["data"]
    for r in range(ROWS):
        flags = {(tx, ty, dx, dy) for ty in range(TILES) for tx in range(TILES) for dx in range(16)
                 for dy in range(16) if data.getpixel((tx * 16 + dx, r * S + ty * 16 + dy))[3]}
        if any(dx == 4 and dy == 0 for (_, _, dx, dy) in flags):
            bad.append(f"data строка {r}: флаг посева (+4)")
        blocked = {(1, 1, 0, 1), (1, 1, 0, 2)} <= flags
        if blocked != (r in (0, ROWS - 1) or stage > 0):
            bad.append(f"data строка {r}: блок центра {'есть' if blocked else 'нет'}")
    shadow_rows = sum(1 for cell in cells["shadow"] if cell.getbbox())
    emitters = sum(1 for q in _pixels(imgs["particle"]) if q[3])
    return bad, (f"{sum(1 for x in sil if x)}/8 строк непусты, альфа 0/54/255"
                 + (f"+{GHOST_ALPHA} контур" if stage == 0 else "") + f", тень в {shadow_rows} строках, "
                 f"эмиттеров {emitters}, слои в силуэте, data: центр S+R")


def check_layout():
    """
    Layout of the finished stages (by canvases, not by files): wheels are fully
    visible - buckets were moved off the wheels; the head never covers the
    buckets or the barrel at any angle.
    """
    bare = Canvas()
    wheels(bare, 0)
    wheel_px = sum(1 for row in bare.part for p in row if p)
    bad = []
    for stage in range(len(NAMES)):
        c = compose(stage)
        parts = [(x, y, c.part[y][x]) for y in range(S) for x in range(S) if c.part[y][x]]
        seen = sum(1 for _, _, p in parts if p[0] == "wheel")
        if seen != wheel_px:
            bad.append(f"{NAMES[stage]}: колёса закрыты на {wheel_px - seen} px")
        under = {p[0] for x, y, p in parts if p[0] in ("bucket", "barrel")
                 and math.hypot(x + 0.5 - CENTER, y + 0.5 - CENTER) <= HEAD_LIMIT}
        if under:
            bad.append(f"{NAMES[stage]}: {', '.join(sorted(under))} в круге головы r{HEAD_LIMIT:g}")
    return bad, f"4 колеса по {wheel_px // len(WHEELS)} px открыты, вёдра и бочка вне круга головы r{HEAD_LIMIT:g}"


def self_check():
    """Table of checks over the written files (and the stage layout); True if there are no violations."""
    markers = ms.load_particle_markers()
    heads = [TOWERS / (name + ".png") for name in (HEAD_NAME, HEAD_ICE_NAME)]
    rows = [("towers/" + path.stem, "256x128", *check_head(path)) for path in heads]
    rows.append(("towers/ ICE против обычного", "32 кадра", *check_ice_head(*heads)))
    for stage, name in enumerate(NAMES):
        rows.append(("maps/<5 слоёв>/" + name, "5x 48x384", *check_sheet(stage, name, markers)))
    icon = Image.open(ICONS / (ICON_NAME + ".png"))
    icon_bad = [] if icon.size == (ms.ICON_W, ms.ICON_H) and icon.mode == "RGBA" and _alphas(icon) == {255} \
        else [f"{icon.size} {icon.mode} альфа {sorted(_alphas(icon))}"]
    rows.append(("GUI/gameState/images/" + ICON_NAME, "170x50", icon_bad, "RGBA, непрозрачная"))
    rows.append(("раскладка стадий", "4 стадии", *check_layout()))
    print(f"{'файл':<42} {'размер':<10} результат")
    for name, size, bad, info in rows:
        print(f"{name:<42} {size:<10} " + ("ok: " + info if not bad else "ОШИБКА: " + "; ".join(bad[:4])))
    return not any(bad for _, _, bad, _ in rows)


def main():
    generate()
    if not self_check():
        sys.exit("самопроверка не прошла")


if __name__ == "__main__":
    main()
