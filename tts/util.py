import importlib
import math
import random
import re

try:
    ENGINE_CALLBACKS = importlib.import_module('ttyengine.components.physics')._CB
except (ImportError, AttributeError):
    ENGINE_CALLBACKS = [0]


def quiet_ghost(fn):
    def ghost(partner):
        ENGINE_CALLBACKS[0] -= 1
        return fn(partner)
    return ghost


def quiet_joints(objs):
    for o in objs:
        joint = getattr(o, 'joint', None)
        cb = getattr(joint, '_ghostcb', None)
        if cb is None:
            continue
        wrapped = quiet_ghost(cb)
        o._ghosts[:] = [wrapped if g is cb else g for g in o._ghosts]
        joint._ghostcb = wrapped

# ---------------------------------------------------------------- CLOCK
class Clock:
    base = 30.0

    def __init__(self, fps=30):
        self.set(fps)

    def set(self, fps):
        self.fps = float(fps)
        self.k = self.base / self.fps
        self.g = self.k * self.k

    def sec(self, s):
        return max(1, int(round(s * self.fps)))

    def v(self, v):
        return v * self.k

    def grav(self, g):
        return g * self.g


CLK = Clock(30)

# ---------------------------------------------------------------- MATH
ASPECT = 0.5


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def vdist(ax, ay, bx, by):
    return math.hypot(bx - ax, (by - ay) * 2.0)


def aim_angle(dx, dy):
    return math.atan2(2.0 * dy, dx)


def arm_angle(dx, dy):
    return math.degrees(math.atan2(-dx, -2.0 * dy))


def unit(phi, speed=1.0):
    return math.cos(phi) * speed, math.sin(phi) * speed * ASPECT


def rnd(a, b):
    return random.uniform(a, b)


def chance(p):
    return random.random() < p


def rgb(c, k=1.0):
    return tuple(int(clamp(v * k, 0, 255)) for v in c)


def mix(a, b, t):
    return tuple(int(lerp(x, y, t)) for x, y in zip(a, b))


def ansi_fg(c):
    return '\x1b[38;2;%d;%d;%dm' % tuple(c)


RESET = '\x1b[0m'


def paint(text, c):
    return ansi_fg(c) + text + RESET


def fmt_time(sec):
    sec = int(sec)
    return '%d:%02d:%02d' % (sec // 3600, sec // 60 % 60, sec % 60)


def bresenham(x0, y0, x1, y1):
    x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    pts = []
    while True:
        pts.append((x0, y0))
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy
    return pts


def disc(r, aspect=ASPECT):
    pts = []
    ry = max(1, int(math.ceil(r * aspect)))
    rx = int(math.ceil(r))
    for dy in range(-ry, ry + 1):
        for dx in range(-rx, rx + 1):
            if (dx / max(r, 0.5)) ** 2 + (dy / max(r * aspect, 0.5)) ** 2 <= 1.05:
                pts.append((dx, dy))
    return pts


# ---------------------------------------------------------------- PIXELS
# A terminal cell is about twice as tall as it is wide, so the game draws on a grid of
# square "pixels" that are PX cells wide and one cell tall. Everything is authored in pixel
# space (one glyph = one pixel) and expanded with px() right before it reaches the engine,
# so every texture (humanoids, props, terrain, items, particles) is built from "██" pairs.
PX = 2
_ANSI = re.compile(r'(\x1b\[[0-9;]*m)')
_HALF = {'\u258c': '\u2588 ', '\u2590': ' \u2588'}   # left / right half block -> half a pixel


def px(text):
    """Widen every glyph of a pixel-art string to one pixel (PX cells); ANSI colour codes are kept."""
    out = []
    for chunk in _ANSI.split(text):
        if not chunk:
            continue
        if chunk[0] == '\x1b':
            out.append(chunk)
            continue
        for ch in chunk:
            if ch == '\n':
                out.append(ch)
            elif ch in _HALF:
                out.append(_HALF[ch])
            else:
                out.append(ch * PX)
    return ''.join(out)


def px_rows(rows):
    return px('\n'.join(rows))


def pxw(n):
    """pixels -> cells (horizontal)"""
    return n * PX


def iround(v):
    return int(math.floor(v + 0.5))


def sector_test(ox, oy, mid, half, rin, rout):
    """hit/visual region: cells whose screen-space (x, 2*y) offset from the origin lies between rin and rout cells away
    and within half radians of the direction mid"""
    def test(cx, cy):
        dx = cx - ox
        dy = (cy - oy) * 2.0
        r = math.hypot(dx, dy)
        if r < rin or r > rout:
            return False
        d = (math.atan2(dy, dx) - mid + math.pi) % (2 * math.pi) - math.pi
        return abs(d) <= half
    return test


GLASS_ALPHA = 0.999


def glass_scene(scene, alpha=GLASS_ALPHA):
    make = scene.obj

    def obj():
        o = make()
        create = o.create

        def wrapped(*a, **k):
            if 'alpha' not in k and 'bg' not in k:
                k['alpha'] = alpha
            return create(*a, **k)

        object.__setattr__(o, 'create', wrapped)
        return o

    scene.obj = obj
