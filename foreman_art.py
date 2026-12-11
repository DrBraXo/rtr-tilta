#!/usr/bin/env python3
"""
Foreman's Post, 7x7 - the art is drawn entirely by code, pixel by pixel.

THE PLAYER'S RULE: "do not use third-party graphics, only the game's style". So
there is not a single copied pixel here - neither from the internet nor from the
game files. Only the LANGUAGE is taken from the game, and it was lifted from
real sprites (forge, toolsmithy, wayMakerShack, lumberShack, stoneCuttery,
maintenanceBuilding) with an eyedropper and by looking at them magnified:

  * strictly top-down view, light from the top left;
  * roof - rows of shingles 4 pixels each, the upper slope light, the lower in
    shadow, between them a grey stone ridge of segments, the rows divided by
    vertical light-grey posts (forge);
  * square "eyes" in the roof - a light-grey frame and a black hole;
  * the outline is almost black and WARM (8,5,0), not grey;
  * logs - two-tone with a highlight on top and a light end (159,129,77),
    the bundle tied with a green band (7,72,44);
  * stone blocks - a grey ramp 26/45/109/142/175 and a white highlight;
  * fence - a two-pixel rail (143,90,0)/(87,55,0) on round posts, golden
    lanterns on the corner posts;
  * the yard is empty: items are scattered in groups, with grass visible
    between them.

The palette below is exactly these colors. There are two new tones: the
blueprint blue and the red flag cloth, and both are taken from ramps already in
the game (the turquoise of courierStation, the red cross of clinic), only moved
onto a new object.

SHADOWS. The shadow layer is not a picture of a shadow but a height map:
ShadowModule takes (green+blue)/5 of each pixel as the shadow length and draws
it diagonally down-right, and red/5 as the distance at which the shadow starts.
Red is needed for things that HANG: the flag cloth on the pole casts a shadow
detached from the ground. Vanilla does this for awnings (20,25,0 at
wayMakerShack). Heights are matched to vanilla: roofs 10-11, posts 4-5, small
items 2-3, the pole 20, the longest in the yard, as befits a flagpole.
"""
import random

from PIL import Image, ImageDraw

S = 112          # 7 tiles * 16
HEIGHT_SCALE = 1.25
CLEAR = (0, 0, 0, 0)

# --- palette picked from the vanilla sprites ---------------------------------
OUT = (8, 5, 0, 255)
OUT2 = (18, 13, 0, 255)
W0 = (26, 16, 0, 255)
W1 = (44, 27, 0, 255)
W2 = (64, 40, 0, 255)
W3 = (87, 55, 0, 255)
W4 = (117, 74, 0, 255)
W5 = (143, 90, 0, 255)
W6 = (176, 116, 16, 255)
END = (159, 129, 77, 255)        # log end grain
END2 = (113, 99, 77, 255)
BAND = (7, 72, 44, 255)          # green band on the log bundle
BAND2 = (12, 104, 64, 255)

# roof shingles (forge)
SH_LIT = (146, 86, 0, 255)
SH_MID = (102, 58, 0, 255)
SH_GAP = (30, 17, 0, 255)
SH_DARK = (58, 31, 0, 255)
SH_DARK_LIT = (78, 45, 2, 255)
SH_DEEP = (17, 9, 0, 255)
POST = (106, 97, 80, 255)        # light posts and ridge (forge)
POST2 = (80, 71, 54, 255)
POST_LIT = (130, 121, 104, 255)
POST_DARK = (32, 29, 24, 255)

ST0 = (26, 26, 26, 255)
ST1 = (45, 45, 45, 255)
ST2 = (109, 109, 109, 255)
ST3 = (142, 142, 142, 255)
ST4 = (175, 175, 175, 255)
ST5 = (220, 220, 220, 255)
WHITE = (255, 255, 255, 255)
HOLE = (6, 6, 6, 255)

GOLD_O = (60, 30, 0, 255)
GOLD1 = (214, 116, 8, 255)
GOLD2 = (250, 176, 48, 255)
GOLD3 = (255, 226, 150, 255)

# canvas (toolsmithy)
CV0 = (42, 27, 21, 255)
CV1 = (77, 50, 38, 255)
CV2 = (98, 63, 48, 255)
CV3 = (122, 79, 60, 255)
CV4 = (141, 91, 70, 255)
CV5 = (182, 118, 90, 255)

# blueprint blue: courierStation teal shifted toward blue
BP0 = (8, 30, 64, 255)
BP1 = (20, 62, 120, 255)
BP2 = (34, 96, 170, 255)
BP3 = (120, 186, 232, 255)
BP4 = (210, 236, 250, 255)

# red banner: the clinic cross ramp
RD0 = (46, 9, 9, 255)
RD1 = (118, 22, 22, 255)
RD2 = (140, 25, 25, 255)
RD3 = (180, 32, 32, 255)
RD4 = (192, 67, 67, 255)

# iron: grey ramp with a cold shift, like the blades in vanilla forges
FE0 = (24, 28, 34, 255)
FE1 = (61, 75, 77, 255)
FE2 = (96, 110, 118, 255)
FE3 = (150, 162, 170, 255)
FE4 = (210, 220, 226, 255)

# crystal: courierStation teal
CR0 = (6, 40, 52, 255)
CR1 = (36, 162, 179, 255)
CR2 = (41, 197, 217, 255)
CR3 = (180, 245, 250, 255)


class Canvas:
    """Canvas + a parallel height map for the shadow layer."""

    def __init__(self):
        self.img = Image.new("RGBA", (S, S), CLEAR)
        self.a = self.img.load()
        # per-pixel height and shadow "start"; 0 means no shadow
        self.h = [[0] * S for _ in range(S)]
        # "raw" height before HEIGHT_SCALE: walls (the data layer) are computed from it,
        # so the request for longer shadows does not change how passable the yard is
        self.raw = [[0] * S for _ in range(S)]
        self.raw_height = 2
        self.hs = [[0] * S for _ in range(S)]
        self.height = 2
        self.start = 0

    def px(self, x, y, c):
        if c is not None and c[3] == 0 and 0 <= x < S and 0 <= y < S:
            self.a[x, y] = CLEAR       # explicit erase: a hole in the canvas
            self.h[y][x] = 0
            self.hs[y][x] = 0
            self.raw[y][x] = 0
            return
        if 0 <= x < S and 0 <= y < S and c is not None:
            if c[3] == 255 or self.a[x, y][3] == 0:
                self.a[x, y] = c
            else:
                # semi-transparent over opaque: blend
                r, g, b, al = self.a[x, y]
                t = c[3] / 255
                self.a[x, y] = (int(r * (1 - t) + c[0] * t), int(g * (1 - t) + c[1] * t),
                                int(b * (1 - t) + c[2] * t), max(al, c[3]))
            if c[3] >= 128:
                self.h[y][x] = self.height
                self.hs[y][x] = self.start
                self.raw[y][x] = self.raw_height

    def rect(self, x0, y0, x1, y1, c):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.px(x, y, c)

    def hline(self, x0, x1, y, c):
        for x in range(x0, x1 + 1):
            self.px(x, y, c)

    def vline(self, x, y0, y1, c):
        for y in range(y0, y1 + 1):
            self.px(x, y, c)

    def box(self, x0, y0, x1, y1, fill, out=OUT):
        self.rect(x0, y0, x1, y1, out)
        self.rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill)

    def at(self, height, start=0):
        # HEIGHT_SCALE: the player asked for "a bit more shadow". The scale is shared so
        # the height ratios (roof above crate, pole above everything) do not drift.
        self.raw_height = height
        self.height = int(round(height * HEIGHT_SCALE))
        self.start = int(round(start * HEIGHT_SCALE))
        return self


# ------------------------------------------------------------------ props

def eye(c, x, y, size=6):
    """Square "eye" in the roof: a chimney or a dormer window (forge)."""
    c.rect(x, y, x + size - 1, y + size - 1, OUT)
    c.rect(x + 1, y + 1, x + size - 2, y + size - 2, ST4)
    c.hline(x + 1, x + size - 2, y + size - 2, ST2)
    c.vline(x + size - 2, y + 1, y + size - 2, ST2)
    c.px(x + 1, y + 1, ST5)
    c.rect(x + 2, y + 2, x + size - 3, y + size - 3, HOLE)


def shingle_rows(c, x0, y0, x1, y1, lit, rng):
    """
    Shingle rows as in forge. Each shingle is 4 pixels wide and 4 tall: a
    brightly lit top edge, darker below, an almost black gap at the bottom.
    Seams between shingles are a dark vertical, rows are offset by half a
    shingle. Contrast within a shingle is high: that is what makes the roof a
    roof and not brickwork (the first version was flat orange and read as
    brick). The shaded slope has the same layout, but the whole ramp is shifted
    toward black.
    """
    if lit:
        ramp = [((176, 116, 16, 255), SH_LIT, SH_LIT), (SH_MID, SH_MID, SH_LIT),
                (SH_DARK, W1, SH_MID), (SH_GAP, SH_DEEP, SH_GAP)]
        seam = SH_GAP
    else:
        ramp = [(W1, SH_DARK, SH_GAP), (SH_GAP, W1, SH_DEEP),
                (SH_DEEP, SH_GAP, OUT), (OUT, SH_DEEP, OUT)]
        seam = SH_DEEP
    row = 0
    y = y0
    while y <= y1:
        off = 0 if row % 2 == 0 else 2
        for x in range(x0, x1 + 1):
            is_seam = (x - x0 + off) % 5 == 0
            for dy in range(4):
                yy = y + dy
                if yy > y1:
                    break
                if is_seam and dy < 3:
                    c.px(x, yy, seam)
                    continue
                choices = ramp[dy]
                r = rng.random()
                col = choices[0] if r < 0.6 else choices[1] if r < 0.85 else choices[2]
                c.px(x, yy, col)
        y += 4
        row += 1


def stone_post_v(c, x, y0, y1, lit=True):
    """Vertical post 2 pixels wide, light stone with a dark edge."""
    a, b = (POST_LIT, POST) if lit else ((54, 50, 42, 255), POST_DARK)
    c.vline(x - 1, y0, y1, OUT)
    c.vline(x, y0, y1, a)
    c.vline(x + 1, y0, y1, b)
    c.vline(x + 2, y0, y1, OUT)
    for y in range(y0 + 3, y1, 5):
        c.px(x, y, b)


def ridge(c, x0, x1, y):
    """Stone ridge of segments (forge): 3 pixels, highlight on top."""
    c.hline(x0, x1, y - 1, OUT)
    c.hline(x0, x1, y, POST_LIT)
    c.hline(x0, x1, y + 1, POST2)
    c.hline(x0, x1, y + 2, OUT)
    for x in range(x0 + 6, x1, 7):
        c.px(x, y, POST_DARK)
        c.px(x, y + 1, POST_DARK)


def log(c, x0, y, length, band=None):
    """Lying log: outline, two bark stripes with a highlight, light end on the right."""
    x1 = x0 + length - 1
    c.hline(x0 + 1, x1 - 1, y, OUT)
    c.hline(x0 + 1, x1 - 1, y + 4, OUT)
    c.vline(x0, y + 1, y + 3, OUT)
    c.vline(x1, y + 1, y + 3, OUT)
    c.hline(x0 + 1, x1 - 2, y + 1, W5)
    c.hline(x0 + 1, x1 - 2, y + 2, W3)
    c.hline(x0 + 1, x1 - 2, y + 3, W1)
    for x in range(x0 + 3, x1 - 2, 5):
        c.px(x, y + 2, W2)
        c.px(x + 1, y + 1, W4)
    # end grain
    c.vline(x1 - 1, y + 1, y + 3, END)
    c.px(x1 - 1, y + 2, END2)
    if band is not None:
        c.vline(band, y + 1, y + 3, BAND)
        c.px(band, y + 1, BAND2)


def log_v(c, x, y0, length):
    """Standing log (top-down view of the end on top and the body below)."""
    y1 = y0 + length - 1
    c.vline(x, y0 + 1, y1 - 1, OUT)
    c.vline(x + 4, y0 + 1, y1 - 1, OUT)
    c.hline(x + 1, x + 3, y0, OUT)
    c.hline(x + 1, x + 3, y1, OUT)
    c.vline(x + 1, y0 + 2, y1 - 1, W5)
    c.vline(x + 2, y0 + 2, y1 - 1, W3)
    c.vline(x + 3, y0 + 2, y1 - 1, W1)
    c.hline(x + 1, x + 3, y0 + 1, END)


def stone_block(c, x, y, w=7, h=4):
    """Dressed stone (stoneCuttery): grey ramp, white highlight in the corner."""
    c.rect(x, y, x + w - 1, y + h - 1, OUT)
    c.rect(x + 1, y + 1, x + w - 2, y + h - 2, ST3)
    c.hline(x + 1, x + w - 2, y + 1, ST4)
    c.hline(x + 1, x + w - 2, y + h - 2, ST2)
    c.px(x + 1, y + 1, WHITE)
    c.px(x + w - 2, y + h - 2, ST1)


def rock(c, x, y):
    """Undressed stone: rounded, 6x5."""
    shape = [".xxxx.", "xabbcx", "xbbccx", "xbccdx", ".xxxx."]
    pal = {"x": OUT, "a": WHITE, "b": ST4, "c": ST3, "d": ST2}
    for j, row in enumerate(shape):
        for i, ch in enumerate(row):
            if ch != ".":
                c.px(x + i, y + j, pal[ch])


def plank_stack(c, x, y, n=4, length=18):
    """Stack of planks: flat, with ends and a shadow under each."""
    for k in range(n):
        yy = y + k * 3
        xx = x + (k % 2)
        c.hline(xx, xx + length, yy, OUT)
        c.hline(xx + 1, xx + length - 1, yy + 1, W5 if k == 0 else W4)
        c.hline(xx + 1, xx + length - 1, yy + 2, W3)
        c.px(xx, yy + 1, OUT)
        c.px(xx, yy + 2, OUT)
        c.px(xx + length, yy + 1, END)
        c.px(xx + length, yy + 2, END2)
    c.hline(x, x + length + 1, y + n * 3, OUT)
    # staple nail in the middle
    c.vline(x + length // 2, y + 1, y + n * 3 - 1, W1)


def ingot(c, x, y, vertical=False):
    """
    Iron ingot: a 9x4 bar with a beveled face. From above the top is visible
    (light, with a highlight) and the bevel toward the viewer (dark) - this is
    how vanilla draws blocks.
    """
    if vertical:
        c.rect(x, y, x + 3, y + 8, OUT)
        c.vline(x + 1, y + 1, y + 7, FE4)
        c.vline(x + 2, y + 1, y + 7, FE2)
        c.px(x + 1, y + 1, WHITE)
        c.px(x + 2, y + 7, FE1)
        return
    c.rect(x, y, x + 8, y + 3, OUT)
    c.hline(x + 1, x + 7, y + 1, FE4)
    c.hline(x + 1, x + 7, y + 2, FE2)
    c.px(x + 1, y + 1, WHITE)
    c.px(x + 7, y + 2, FE1)


def crate(c, x, y, w=12, h=11):
    """Crate: planks, dark border, diagonal brace."""
    c.box(x, y, x + w - 1, y + h - 1, W3)
    for yy in range(y + 1, y + h - 1):
        c.px(x + 1, yy, W4)
    c.hline(x + 1, x + w - 2, y + 1, W5)
    for k in range(1, 3):
        c.hline(x + 1, x + w - 2, y + k * (h // 3), W1)
    c.vline(x + 1, y + 1, y + h - 2, W5)
    c.vline(x + w - 2, y + 1, y + h - 2, W2)


def crystal(c, x, y, tall=7):
    """Crystal column: outline, lit face, highlight."""
    c.vline(x, y + 1, y + tall, OUT)
    c.vline(x + 3, y + 1, y + tall, OUT)
    c.hline(x + 1, x + 2, y, OUT)
    c.hline(x + 1, x + 2, y + tall + 1, OUT)
    c.vline(x + 1, y + 1, y + tall, CR3)
    c.vline(x + 2, y + 1, y + tall, CR1)
    c.px(x + 1, y + 2, WHITE)
    c.px(x + 2, y + 1, CR2)


def lamp(c, x, y):
    """Golden lantern on a fence post (wayMakerShack): 2x2 with an outline."""
    c.rect(x - 1, y - 1, x + 2, y + 2, OUT)
    c.px(x, y, GOLD3)
    c.px(x + 1, y, GOLD2)
    c.px(x, y + 1, GOLD2)
    c.px(x + 1, y + 1, GOLD1)


def fence_post(c, x, y, big=False):
    """Round fence post: a ring with a dark core."""
    if big:
        shape = [".xxxx.", "xabbcx", "xbddcx", "xbddcx", "xcccex", ".xxxx."]
    else:
        shape = [".xx.", "xabx", "xbcx", ".xx."]
    pal = {"x": OUT, "a": END, "b": W5, "c": W3, "d": W1, "e": W2}
    off = len(shape) // 2
    for j, row in enumerate(shape):
        for i, ch in enumerate(row):
            if ch != ".":
                c.px(x - off + i, y - off + j, pal[ch])


def rail_h(c, x0, x1, y):
    """Fence rail as at wayMakerShack: two tones and a dark edge at the bottom."""
    c.hline(x0, x1, y, W5)
    c.hline(x0, x1, y + 1, W3)
    c.hline(x0, x1, y + 2, OUT2)


def rail_v(c, x, y0, y1):
    c.vline(x, y0, y1, W5)
    c.vline(x + 1, y0, y1, W3)
    c.vline(x + 2, y0, y1, OUT2)


def tool_rack(c, x, y):
    """
    Tool rack: two pedestals and a beam, three hammers lie across the beam
    handle down. The heads are steel and large - they read from a distance.
    """
    c.at(5)
    c.rect(x, y + 3, x + 15, y + 5, OUT)
    c.hline(x + 1, x + 14, y + 4, W5)
    for px_ in (x, x + 13):
        c.rect(px_, y + 1, px_ + 2, y + 7, OUT)
        c.vline(px_ + 1, y + 2, y + 6, W3)
    c.at(6)
    for k, hx in enumerate((x + 3, x + 7, x + 11)):
        # handle
        c.vline(hx - 1, y + 1, y + 11, OUT)
        c.vline(hx, y + 1, y + 11, W5 if k != 1 else W4)
        c.vline(hx + 1, y + 1, y + 11, OUT)
        c.px(hx, y + 11, W2)
        # head
        c.rect(hx - 2, y - 2, hx + 2, y + 1, OUT)
        c.hline(hx - 1, hx + 1, y - 1, FE4)
        c.hline(hx - 1, hx + 1, y, FE2)
        c.px(hx - 1, y - 1, WHITE)


def wheelbarrow(c, x, y):
    """Wheelbarrow: a body with stone, a wheel in front, two handles at the back."""
    c.at(4)
    # handles
    for hy in (y + 2, y + 7):
        c.hline(x, x + 5, hy, OUT)
        c.hline(x + 1, x + 5, hy, W4)
    # bed
    c.rect(x + 5, y, x + 16, y + 9, OUT)
    c.rect(x + 6, y + 1, x + 15, y + 8, W2)
    c.hline(x + 6, x + 15, y + 1, W4)
    c.vline(x + 6, y + 1, y + 8, W3)
    c.at(5)
    rock(c, x + 7, y + 2)
    rock(c, x + 11, y + 3)
    # wheel
    c.at(3)
    c.rect(x + 17, y + 2, x + 19, y + 7, OUT)
    c.vline(x + 18, y + 3, y + 6, ST2)
    c.px(x + 18, y + 3, ST4)


def bell(c, x, y):
    """
    The foreman's bell on a crossbar: two posts, a beam, a golden bell between
    them. It hangs, so the bell's shadow is detached from the ground.
    """
    c.at(7)
    for px_ in (x, x + 9):
        c.rect(px_, y, px_ + 2, y + 2, OUT)
        c.px(px_ + 1, y + 1, END)
    c.at(7)
    c.hline(x + 2, x + 9, y, OUT)
    c.hline(x + 2, x + 9, y + 1, W5)
    c.hline(x + 2, x + 9, y + 2, OUT)
    c.at(6, 3)
    c.rect(x + 3, y + 3, x + 8, y + 8, OUT)
    c.rect(x + 4, y + 4, x + 7, y + 7, GOLD1)
    c.hline(x + 4, x + 6, y + 4, GOLD3)
    c.px(x + 4, y + 5, GOLD2)
    c.px(x + 7, y + 7, GOLD_O)
    c.px(x + 5, y + 8, OUT)


def hammer(c, x, y, flip=False):
    """Lying hammer: handle and steel head - a builder's tool."""
    d = -1 if flip else 1
    for k in range(9):
        c.px(x + k * d, y + k // 3, W4 if k % 2 else W5)
        c.px(x + k * d, y + k // 3 + 1, OUT)
    hx = x + 9 * d
    c.rect(min(hx, hx + 3 * d) - 1, y + 1, max(hx, hx + 3 * d) + 1, y + 6, OUT)
    c.rect(min(hx, hx + 3 * d), y + 2, max(hx, hx + 3 * d), y + 5, FE3)
    c.px(min(hx, hx + 3 * d), y + 2, FE4)


# ------------------------------------------------------------------ building

def office(c, rng, damaged=False):
    """
    Main log house of the post: a long house in two sections under shingles,
    like forge. Upper slope in light, lower in shadow, stone ridge, light posts.
    """
    x0, y0, x1, y1 = 10, 10, 57, 50
    c.at(10)
    c.rect(x0, y0, x1, y1, OUT)
    shingle_rows(c, x0 + 1, y0 + 1, x1 - 1, 28, True, rng)
    shingle_rows(c, x0 + 1, 32, x1 - 1, y1 - 1, False, rng)
    c.at(11)
    ridge(c, x0, x1, 29)
    c.at(11)
    for x in range(x0 + 2, x1 - 1, 11):
        stone_post_v(c, x, y0 + 1, 27, True)
        stone_post_v(c, x, 32, y1 - 1, False)
    # ridge ends: dark caps stick out past the wall
    c.rect(x0 - 2, 28, x0, 31, OUT)
    c.rect(x1, 28, x1 + 2, 31, OUT)
    c.px(x0 - 1, 29, POST)
    c.px(x1 + 1, 29, POST)
    # chimney on the light slope and a dormer window on the dark one
    c.at(13)
    eye(c, 41, 15)
    c.at(10)
    eye(c, 18, 37, 6)
    if damaged:
        # holes in the roof: rafters show through the gap
        for (hx, hy, w, h) in ((22, 16, 8, 6), (44, 38, 7, 5)):
            c.rect(hx, hy, hx + w, hy + h, OUT)
            c.rect(hx + 1, hy + 1, hx + w - 1, hy + h - 1, (12, 8, 0, 255))
            for k in range(hx + 2, hx + w, 3):
                c.vline(k, hy + 1, hy + h - 1, W2)
    # log step under the door, centred on the bottom wall, like forge
    c.at(3)
    c.rect(28, 51, 39, 55, OUT)
    c.hline(29, 38, 52, W5)
    c.hline(29, 38, 53, W3)
    c.hline(29, 38, 54, W1)
    c.vline(38, 52, 54, END)


def awning(c, rng, damaged=False):
    """
    Awning over the drafting table, attached to the log house on the right:
    cloth on four stakes (toolsmithy). Diagonal seams and rivets at the corners.
    """
    x0, y0, x1, y1 = 60, 16, 87, 37
    c.at(8, 2)        # the canvas hangs: its shadow is lifted off the ground
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            edge = x in (x0, x1) or y in (y0, y1)
            if edge:
                # torn edge: every third edge pixel is sunk
                if (x + y) % 5 == 0 and not (x in (x0, x1) and y in (y0, y1)):
                    c.px(x, y, CV1)
                else:
                    c.px(x, y, CV0)
                continue
            u = (x - x0) / (x1 - x0)
            v = (y - y0) / (y1 - y0)
            col = CV3
            # canvas sag between stakes: the middle is lower, so darker,
            # the edges are taut and catch the light
            sag = (u - 0.5) ** 2 + (v - 0.5) ** 2
            if sag < 0.05:
                col = CV2
            if v < 0.18 or u < 0.1:
                col = CV4
            if v > 0.82 or u > 0.9:
                col = CV2
            # folds from guy lines: a dark stripe with a light one above it
            if (y - y0) % 7 == 0 and 0.15 < u < 0.85:
                col = CV2
            if (y - y0) % 7 == 6 and 0.15 < u < 0.85:
                col = CV4
            if rng.random() < 0.12:
                col = CV2 if col != CV2 else CV1
            c.px(x, y, col)
    # criss-cross seams, every other pixel, the way the toolsmithy awning is drawn
    for t in range(0, 100):
        u = t / 99
        xa = round(x0 + 2 + u * (x1 - x0 - 4))
        ya = round(y0 + 2 + u * (y1 - y0 - 4))
        yb = round(y1 - 2 - u * (y1 - y0 - 4))
        if t % 2 == 0:
            c.px(xa, ya, CV5)
            c.px(xa, yb, CV5)
    c.hline(x0 + 2, x1 - 2, y0 + 1, CV5)
    if damaged:
        c.rect(70, 23, 79, 30, CLEAR_HOLE)
    # guy lines from the canvas corners to pegs in the ground, so the tent stands, not lies flat
    c.at(1)
    for (ax, ay, bx, by) in ((x0, y1, x0 - 3, y1 + 4), (x1, y1, x1 + 3, y1 + 4)):
        for k in range(1, 5):
            c.px(ax + (bx - ax) * k // 4, ay + (by - ay) * k // 4, W1)
        c.px(bx, by, OUT)
    # stake rivets
    c.at(9)
    for (x, y) in ((x0 + 1, y0 + 1), (x1 - 2, y0 + 1), (x0 + 1, y1 - 2), (x1 - 2, y1 - 2)):
        c.rect(x, y, x + 1, y + 1, OUT)
        c.px(x, y, END)


CLEAR_HOLE = (0, 0, 0, 0)


def barrel(c, x, y):
    """Barrel from above: a circle with two hoops and a dark lid (as in vanilla)."""
    shape = ["..xxxx..", ".xaaaax.", "xabbbbax", "xbcccchx", "xbcccchx",
             "xabbbbax", ".xhhhhx.", "..xxxx.."]
    pal = {"x": OUT, "a": FE3, "b": W4, "c": W2, "h": W1}
    for j, row in enumerate(shape):
        for i, ch in enumerate(row):
            if ch != ".":
                c.px(x + i, y + j, pal[ch])
    c.px(x + 3, y + 2, W5)


def bucket(c, x, y):
    """Bucket: grey rim, dark water with a highlight, handle."""
    c.rect(x, y, x + 4, y + 4, OUT)
    c.rect(x + 1, y + 1, x + 3, y + 3, ST2)
    c.px(x + 2, y + 2, (30, 60, 90, 255))
    c.px(x + 1, y + 1, ST4)
    c.hline(x + 1, x + 3, y - 1, ST1)


def sawhorse(c, x, y):
    """
    Sawhorse with a log and a saw: two cross legs at the ends, a log across,
    a toothed saw lying on top, sawdust beneath them.
    """
    c.at(4)
    for lx in (x, x + 14):
        c.rect(lx, y, lx + 3, y + 7, OUT)
        c.vline(lx + 1, y + 1, y + 6, W4)
        c.vline(lx + 2, y + 1, y + 6, W2)
    c.at(6)
    log(c, x - 2, y + 2, 22)
    # saw: blade with a light edge and teeth, handle
    c.at(7)
    c.hline(x + 5, x + 12, y + 1, OUT)
    c.hline(x + 5, x + 12, y + 2, FE4)
    for k in range(x + 5, x + 13, 2):
        c.px(k, y + 3, FE2)
    c.rect(x + 13, y, x + 15, y + 3, OUT)
    c.px(x + 14, y + 1, W5)
    c.px(x + 14, y + 2, W3)


def chips(c, rng, x0, y0, x1, y1, n):
    """Sawdust and chips: light dots in the end-grain tone, no height."""
    c.at(0)
    for _ in range(n):
        x = rng.randint(x0, x1)
        y = rng.randint(y0, y1)
        if c.a[x, y][3] == 0:
            c.px(x, y, END if rng.random() < 0.6 else W5)


def door_lamp(c, x, y):
    """Lantern on a post by the door: the same golden lantern as on the fence."""
    c.at(4)
    c.rect(x, y + 2, x + 1, y + 5, OUT)
    lamp(c, x, y)


def contact_shadow(c):
    """
    Soft shadow at the base, baked into the sprite itself: a translucent black
    pixel to the bottom right of each edge. Vanilla does the same - under its
    silhouettes lies a shadow with alpha around 54, and it is what "sets" an
    object on the ground. The game's shadow layer does not replace it: that one
    gives a long shadow from height, while this one gives tight ground contact
    even for low items.
    """
    a = c.a
    soft = []
    for y in range(1, S):
        for x in range(1, S):
            if a[x, y][3] != 0:
                continue
            for dx, dy in ((-1, -1), (-1, 0), (0, -1)):
                nx, ny = x + dx, y + dy
                if a[nx, ny][3] >= 200 and c.h[ny][nx] >= 3:
                    soft.append((x, y))
                    break
    for (x, y) in soft:
        a[x, y] = (0, 0, 0, 58)


def blueprint_table(c, rng):
    """
    Drafting table - the main detail, the reason the building is a foreman's
    post. A plank tabletop with a blueprint on it with white plan lines, stone
    weights at the corners, a rolled-up scroll and an inkwell next to it.
    """
    x0, y0, x1, y1 = 62, 56, 89, 73
    c.at(5)
    c.rect(x0, y0, x1, y1, OUT)
    for y in range(y0 + 1, y1):
        col = W5 if (y - y0) % 4 == 1 else W4 if (y - y0) % 4 == 2 else W3
        c.hline(x0 + 1, x1 - 1, y, col)
        if (y - y0) % 4 == 0:
            c.hline(x0 + 1, x1 - 1, y, W1)
    # legs barely visible under the edge
    c.at(2)
    for (x, y) in ((x0 + 1, y1 + 1), (x1 - 2, y1 + 1)):
        c.rect(x, y, x + 1, y + 1, OUT)
    # blueprint
    c.at(5)
    bx0, by0, bx1, by1 = x0 + 3, y0 + 2, x1 - 5, y1 - 2
    c.rect(bx0, by0, bx1, by1, BP0)
    c.rect(bx0 + 1, by0 + 1, bx1 - 1, by1 - 1, BP1)
    for y in range(by0 + 1, by1):
        for x in range(bx0 + 1, bx1):
            if (x + y) % 4 == 0:
                c.px(x, y, BP2)
    # plan: outline of the future house, a partition, a door, a dimension line
    c.hline(bx0 + 3, bx1 - 4, by0 + 3, BP4)
    c.hline(bx0 + 3, bx1 - 4, by1 - 3, BP4)
    c.vline(bx0 + 3, by0 + 3, by1 - 3, BP4)
    c.vline(bx1 - 4, by0 + 3, by1 - 3, BP4)
    c.vline((bx0 + bx1) // 2, by0 + 3, by1 - 6, BP3)
    c.px((bx0 + bx1) // 2 + 2, by1 - 3, BP1)
    c.px((bx0 + bx1) // 2 + 3, by1 - 3, BP1)
    c.hline(bx0 + 3, bx1 - 4, by0 + 1, BP3)
    c.px(bx0 + 3, by0 + 1, BP4)
    c.px(bx1 - 4, by0 + 1, BP4)
    # weight stones on the blueprint corners
    for (x, y) in ((bx0 - 1, by0 - 1), (bx1 - 1, by1 - 1)):
        c.rect(x, y, x + 2, y + 2, OUT)
        c.px(x + 1, y + 1, ST4)
    # rolled-up scroll on the right of the table
    c.at(6)
    c.vline(x1 - 3, y0 + 2, y1 - 2, OUT)
    c.vline(x1 - 2, y0 + 2, y1 - 2, BP4)
    c.vline(x1 - 1, y0 + 2, y1 - 2, BP3)
    c.px(x1 - 2, y0 + 2, WHITE)
    # inkwell and quill
    c.at(6)
    c.rect(x0 + 1, y1 - 4, x0 + 3, y1 - 2, OUT)
    c.px(x0 + 2, y1 - 3, HOLE)
    c.px(x0 + 4, y1 - 5, WHITE)
    c.px(x0 + 5, y1 - 6, ST4)
    # stools on both sides of the table
    c.at(3)
    for (x, y) in ((x0 - 6, y0 + 6), (x1 + 3, y0 + 4)):
        c.rect(x, y, x + 3, y + 3, OUT)
        c.rect(x + 1, y + 1, x + 2, y + 2, W4)
        c.px(x + 1, y + 1, W5)


def flagpole(c, damaged=False):
    """
    The post's flagpole: the tallest thing in the yard, the longest shadow. The
    cloth is red with a yellow hammer - the sign for "construction is directed
    from here". The cloth hangs, so its shadow does not start at the ground
    (the red channel of the shadow layer).
    """
    px_, py_ = 100, 11
    # base: a stone pedestal
    c.at(4)
    c.rect(px_ - 3, py_ - 3, px_ + 3, py_ + 3, OUT)
    c.rect(px_ - 2, py_ - 2, px_ + 2, py_ + 2, ST2)
    c.hline(px_ - 2, px_ + 2, py_ - 2, ST4)
    c.vline(px_ - 2, py_ - 2, py_ + 2, ST3)
    # pole: from above it is the round finial
    c.at(22)
    c.rect(px_ - 1, py_ - 1, px_ + 1, py_ + 1, OUT)
    c.px(px_, py_, GOLD3)
    c.px(px_ - 1 + 1, py_ - 1 + 1, GOLD2)
    if damaged:
        # torn banner: a stub at the pole
        c.at(18, 12)
        c.rect(px_ - 9, py_ - 1, px_ - 2, py_ + 3, RD0)
        c.rect(px_ - 8, py_, px_ - 3, py_ + 2, RD1)
        return
    # The banner flutters to the left of the pole: a wave with two bends, a swallowtail
    # at the end, the top edge lit, the bottom edge in shadow.
    c.at(20, 11)
    fx1 = px_ - 2
    fx0 = fx1 - 21
    for x in range(fx0, fx1 + 1):
        k = fx1 - x
        wave = (0, 0, 1, 1, 1, 0, 0, -1, -1, -1)[(k // 2) % 10]
        top = py_ - 5 + wave
        bot = py_ + 6 + wave
        notch = x - fx0
        mid = (top + bot) // 2
        for y in range(top, bot + 1):
            if notch < 5 and abs(y - mid) < 5 - notch:
                continue          # swallowtail notch
            edge = y in (top, bot) or x in (fx0, fx1) or (notch < 5 and abs(y - mid) == 5 - notch)
            if edge:
                c.px(x, y, RD0)
                continue
            shade = RD3
            if wave > 0:
                shade = RD2
            if wave < 0:
                shade = RD4 if y < mid else RD3
            if y == top + 1:
                shade = RD4
            if y >= bot - 1:
                shade = RD1
            c.px(x, y, shade)
    # yellow hammer on the banner: head across, handle down
    hx, hy = fx0 + 10, py_ - 2
    c.rect(hx - 1, hy - 1, hx + 5, hy + 2, GOLD_O)
    c.hline(hx, hx + 4, hy, GOLD3)
    c.hline(hx, hx + 4, hy + 1, GOLD2)
    c.rect(hx + 1, hy + 2, hx + 3, hy + 7, GOLD_O)
    c.vline(hx + 2, hy + 2, hy + 6, GOLD1)


def material_yard(c, rng, abundance=1.0):
    """
    Materials yard - exactly what the post is built from: wood, planks, dressed
    and rough stone, iron, crystals. In groups, with grass between them.
    """
    # log bundle with a green band
    c.at(4)
    for k in range(4 if abundance > 0.5 else 2):
        log(c, 12 + (k % 2) * 2, 64 + k * 4, 22, band=12 + (k % 2) * 2 + 7)
    # stack of planks
    c.at(4)
    plank_stack(c, 38, 66, n=4 if abundance > 0.5 else 2, length=17)
    # dressed stone in a pyramid
    c.at(3)
    blocks = [(13, 88), (21, 88), (29, 88), (17, 84), (25, 84), (21, 80)]
    for (x, y) in blocks[: (6 if abundance > 0.5 else 3)]:
        stone_block(c, x, y, 8, 5)
    # rubble scattered by the block pile
    c.at(3)
    for (x, y) in ((40, 92), (46, 96)):
        rock(c, x, y)
    # ingots on a pallet
    c.at(3)
    c.rect(56, 90, 77, 101, OUT)
    for y in range(91, 101):
        c.hline(57, 76, y, W3 if y % 3 else W1)
    # stacked ingots: three below, two on top offset by half an ingot
    c.at(4)
    for (x, y) in ((58, 93), (67, 93), (62, 96)):
        ingot(c, x, y)
    c.at(5)
    for (x, y) in ((62, 88), (67, 90)):
        ingot(c, x, y)
    # crate of crystals
    c.at(6)
    crate(c, 84, 79, 14, 12)
    c.at(8)
    for (x, y, t) in ((86, 74, 8), (90, 72, 9), (94, 75, 7)):
        crystal(c, x, y, t)
    # hammer rack: builders' tools, this is what identifies the foreman's post
    tool_rack(c, 88, 40)
    # wheelbarrow with stone by the gate
    wheelbarrow(c, 78, 94)
    # bell by the door: the foreman uses it to call the crew
    bell(c, 44, 56)


def fence(c):
    """
    Yard fence: the right and bottom sides and a short left run, the gate at
    the bottom. Lanterns on the corner posts, as at wayMakerShack.
    """
    c.at(2)
    rail_v(c, 104, 50, 104)
    rail_h(c, 6, 36, 106)
    rail_h(c, 56, 104, 106)
    rail_v(c, 5, 58, 106)
    c.at(4)
    for (x, y) in ((105, 64), (105, 84), (21, 107), (71, 107), (88, 107), (6, 82)):
        fence_post(c, x, y)
    c.at(5)
    for (x, y) in ((105, 50), (105, 106), (6, 106), (36, 106), (56, 106), (6, 58)):
        fence_post(c, x, y, big=True)
    c.at(6)
    for (x, y) in ((104, 47), (5, 55), (35, 103), (56, 103)):
        lamp(c, x, y)


LAMPS = ((104, 47), (5, 55), (35, 103), (56, 103), (24, 53))


def build(state="built", seed=7):
    """state: built | abandoned."""
    rng = random.Random(seed)
    c = Canvas()
    damaged = state == "abandoned"
    fence(c)
    chips(c, rng, 10, 62, 58, 92, 26 if not damaged else 8)
    material_yard(c, rng, 0.3 if damaged else 1.0)
    if not damaged:
        blueprint_table(c, rng)
        sawhorse(c, 37, 82)
        bucket(c, 3, 51)
    c.at(5)
    barrel(c, 1, 41)
    office(c, rng, damaged)
    awning(c, rng, damaged)
    flagpole(c, damaged)
    if not damaged:
        door_lamp(c, 24, 53)
    contact_shadow(c)
    return c


def construction(fraction, seed):
    """
    Construction phase following the vanilla pattern (wayMakerShack, housing):
    first the fence posts and rails, then the log house frame - posts and beams
    in an H shape, then half of the roof, finally the awning stakes. Materials
    are not lying around: they are still being carried.
    """
    rng = random.Random(seed)
    c = Canvas()
    c.at(4)
    for (x, y) in ((105, 50), (105, 106), (6, 106), (36, 106), (56, 106), (6, 58)):
        fence_post(c, x, y, big=True)
    if fraction > 0.3:
        c.at(2)
        rail_v(c, 104, 50, 104)
        rail_h(c, 56, 104, 106)
    if fraction > 0.45:
        # log frame skeleton: corner posts and beams
        c.at(9)
        for (x, y) in ((10, 10), (55, 10), (10, 48), (55, 48), (33, 10), (33, 48)):
            c.rect(x, y, x + 2, y + 2, OUT)
            c.px(x + 1, y + 1, POST_LIT)
        c.at(8)
        for y in (11, 49):
            c.hline(12, 54, y, W5)
            c.hline(12, 54, y + 1, OUT)
        for x in (11, 34, 56):
            c.vline(x, 13, 47, W3)
    if fraction > 0.6:
        c.at(10)
        # lathing: cross slats over the frame, the ground shows through them
        for y in range(14, 48, 4):
            c.hline(12, 55, y, W4)
            c.hline(12, 55, y + 1, OUT2)
        c.at(10)
        shingle_rows(c, 11, 13, 56, 28, True, rng)
        c.at(11)
        ridge(c, 10, 57, 29)
        for x in range(12, 56, 11):
            stone_post_v(c, x, 11, 27, True)
    if fraction > 0.75:
        rail_h(c, 6, 36, 106)
        rail_v(c, 5, 58, 106)
        c.at(9)
        for (x, y) in ((61, 17), (85, 17), (61, 35), (85, 35)):
            c.rect(x, y, x + 1, y + 1, OUT)
            c.px(x, y, END)
    if fraction > 0.85:
        c.at(10)
        shingle_rows(c, 11, 32, 56, 49, False, rng)
        c.at(11)
        for x in range(12, 56, 11):
            stone_post_v(c, x, 32, 49, False)
        eye(c, 41, 15)
    return c


def solid_tiles(c, min_height=5, min_pixels=64):
    """
    Impassable tiles: at least a quarter of the pixels in the tile are above
    knee height (raw height from 5) - log house, awning, table, crates, rack,
    flag pedestal. Logs, planks and stones are lower - they are walked over,
    like vanilla stacks.
    """
    out = set()
    for ty in range(7):
        for tx in range(7):
            n = sum(1 for dx in range(16) for dy in range(16)
                    if c.raw[ty * 16 + dy][tx * 16 + dx] >= min_height
                    and c.a[tx * 16 + dx, ty * 16 + dy][3] > 128)
            if n >= min_pixels:
                out.add((tx, ty))
    return out


def ghost(img):
    out = img.copy()
    a = out.load()
    for y in range(out.size[1]):
        for x in range(out.size[0]):
            r, g, b, al = a[x, y]
            if al:
                a[x, y] = (r, g, b, al // 2)
    return out


PHASES = [1.0, 0.9, 0.83, 0.68, 0.48, 0.29]


def sheet():
    """Eight rows: built, five construction phases, placement outline, abandoned."""
    rows = [build("built")]
    for i in range(1, 6):
        rows.append(construction(PHASES[i], i))
    out = Image.new("RGBA", (S, S * 8), CLEAR)
    for i, c in enumerate(rows):
        out.alpha_composite(c.img, (0, S * i))
    out.alpha_composite(ghost(rows[0].img), (0, S * 6))
    out.alpha_composite(build("abandoned").img, (0, S * 7))
    return out, rows


def shadow_layer():
    """
    Height map for ShadowModule: green = height*5, red = start*5.
    Written into row 0 (built), the construction phases and row 7, each from
    its own canvas.
    """
    out = Image.new("RGBA", (S, S * 8), CLEAR)
    a = out.load()
    canvases = [build("built")] + [construction(PHASES[i], i) for i in range(1, 6)]
    canvases += [None, build("abandoned")]
    for row, c in enumerate(canvases):
        if c is None:
            continue
        for y in range(S):
            for x in range(S):
                h = c.h[y][x]
                if h > 0 and c.a[x, y][3] >= 128:
                    a[x, row * S + y] = (min(255, c.hs[y][x] * 5), min(255, h * 5), 0, 255)
    return out


def preview(path, scale=4, ground=None):
    """
    In-game style preview: grass, shadows by the ShadowModule algorithm, the
    building. The shadow algorithm is repeated verbatim: from each pixel
    diagonally down-right for (green+blue)/5 steps, starting at red/5, black
    with alpha 0.4.
    """
    c = build("built")
    W = S + 40
    bg = Image.new("RGBA", (W, W), (90, 140, 60, 255))
    if ground is not None:
        g = Image.open(ground).convert("RGBA")
        for x in range(0, W, g.width):
            for y in range(0, W, g.height):
                bg.paste(g, (x, y))
    sh = Image.new("L", (W, W), 0)
    sa = sh.load()
    for y in range(S):
        for x in range(S):
            stop = c.h[y][x]
            if stop <= 0 or c.a[x, y][3] < 128:
                continue
            start = c.hs[y][x]
            for L in range(stop):
                cx, cy = x + L, y + L
                if cx >= S or cy >= S or c.a[cx, cy][3] < 128:
                    if L >= start and cx < W and cy < W:
                        sa[cx + 8, cy + 8] = 102
                else:
                    other = c.h[cy][cx]
                    if stop > L + other and start <= L + other:
                        sa[cx + 8, cy + 8] = 102
    bg.alpha_composite(c.img, (8, 8))
    black = Image.new("RGBA", (W, W), (0, 0, 0, 255))
    bg.paste(black, (0, 0), sh)
    bg.resize((W * scale, W * scale), Image.NEAREST).save(path)


if __name__ == "__main__":
    import sys
    preview(sys.argv[1] if len(sys.argv) > 1 else "/tmp/foreman.png",
            ground="artsrc/ground-grass.png")
