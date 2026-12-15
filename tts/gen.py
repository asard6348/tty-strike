import math
import random

from .config import THEME_ORDER
from .data import ENEMY_TIERS, LOOT_COMMON, LOOT_RARE, LOOT_EPIC

# ---------------------------------------------------------------- GRID
DH = 92
SCALE = 2
H = DH * SCALE
GAP = 7
START_GAP = GAP * SCALE
TERRAIN = ('turf', 'dirt', 'rock')
SIZES = (420, 680, 960)
LEFT = 260
SAFE = 70


class Grid:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.c = [[None] * w for _ in range(h)]

    def get(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.c[y][x]
        return 'bed'

    def set(self, x, y, m):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.c[y][x] = m

    def rect(self, x0, y0, x1, y1, m):
        for y in range(max(0, y0), min(self.h - 1, y1) + 1):
            row = self.c[y]
            for x in range(max(0, x0), min(self.w - 1, x1) + 1):
                row[x] = m

    def disc(self, cx, cy, r, m, only=None):
        ry = r * 0.55
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            for x in range(int(cx - r) - 1, int(cx + r) + 2):
                if ((x - cx) / r) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                    if only is None or self.get(x, y) in only:
                        if self.get(x, y) != 'bed' or m == 'bed':
                            self.set(x, y, m)

    def solid(self, x, y):
        return self.get(x, y) is not None


class Level:
    def __init__(self, seed, w, theme):
        self.seed, self.w, self.h, self.theme = seed, w, DH, theme
        self.grid = Grid(w, DH)
        self.surface = [50] * w
        self.ladders = []
        self.props = []
        self.signs = []
        self.doors = []
        self.spawns = []
        self.zones = []
        self.start = (10, 40)
        self.exit = (w - 24, 40)
        self.name = ''


# ---------------------------------------------------------------- TERRAIN
def heightmap(rng, w, base, amp):
    pts = []
    x = 0
    while x < w + 100:
        pts.append((x, rng.uniform(-1, 1) * amp))
        x += rng.randint(34, 64)
    hm = []
    for x in range(w):
        i = 0
        while pts[i + 1][0] <= x:
            i += 1
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        t = (x - x0) / float(x1 - x0)
        t = (1 - math.cos(t * math.pi)) / 2
        hm.append(base + y0 + (y1 - y0) * t)
    for _ in range(4):
        hm = [sum(hm[max(0, i - 3):i + 4]) / len(hm[max(0, i - 3):i + 4]) for i in range(w)]
    out = [int(round(v)) for v in hm]
    for _ in range(4):
        for i in range(1, w):
            if out[i] - out[i - 1] > 1:
                out[i] = out[i - 1] + 1
            elif out[i - 1] - out[i] > 1:
                out[i] = out[i - 1] - 1
        for i in range(w - 2, -1, -1):
            if out[i] - out[i + 1] > 1:
                out[i] = out[i + 1] + 1
            elif out[i + 1] - out[i] > 1:
                out[i] = out[i + 1] - 1
    return out


def flatten(hm, x0, x1, row=None):
    x0, x1 = max(0, x0), min(len(hm) - 1, x1)
    if row is None:
        seg = sorted(hm[x0:x1 + 1])
        row = seg[len(seg) // 2]
    for x in range(x0, x1 + 1):
        hm[x] = row
    for step in range(1, 40):
        for x in (x0 - step, x1 + step):
            if 0 <= x < len(hm):
                if abs(hm[x] - row) > step:
                    hm[x] = row + (step if hm[x] > row else -step)
    return row


def fill_terrain(lvl, rng, hm):
    g = lvl.grid
    for x in range(lvl.w):
        s = hm[x]
        for y in range(s, DH):
            depth = y - s
            if y >= DH - 3:
                m = 'bed'
            elif depth == 0:
                m = 'turf'
            elif depth < 5 + (x * 7 % 3):
                m = 'dirt'
            else:
                m = 'rock' if rng.random() > 0.04 else 'dirt'
            g.c[y][x] = m
    for _ in range(lvl.w // 14):
        cx, cy = rng.randint(0, lvl.w), rng.randint(60, DH - 8)
        g.disc(cx, cy, rng.uniform(3, 8), 'dirt', only=('rock',))


def carve_caves(lvl, rng, hm, avoid):
    g = lvl.grid
    caves = []
    for _ in range(max(2, lvl.w // 120)):
        x = rng.randint(70, lvl.w - 70)
        while avoid[0] - 30 <= x <= avoid[1] + 30:
            x = rng.randint(70, lvl.w - 70)
        y = hm[x] + rng.randint(14, 24)
        ang = rng.choice((0, math.pi))
        pts = []
        for _ in range(rng.randint(14, 26)):
            r = rng.uniform(3.2, 5.5)
            g.disc(x, y, r * 1.5, None)
            pts.append((int(x), int(y)))
            ang += rng.uniform(-0.5, 0.5)
            x += math.cos(ang) * 5
            y = min(DH - 10, max(hm[int(max(0, min(lvl.w - 1, x)))] + 8, y + math.sin(ang) * 2.2))
            x = max(8, min(lvl.w - 8, x))
            if avoid[0] - 12 <= x <= avoid[1] + 12:
                break
        caves.append(pts)
        if rng.random() < 0.8:
            sx = pts[0][0]
            for yy in range(hm[sx] - 1, pts[0][1]):
                g.disc(sx, yy, 3.4, None)
    lvl.caves = caves


# ---------------------------------------------------------------- STRUCTURES
def prop(lvl, kind, x, row, **kw):
    lvl.props.append(dict(kind=kind, x=int(x), row=int(row), **kw))


def sign(lvl, x, row, title, lines):
    """background wall board: x is its centre, row its bottom edge (design units); {action} in lines becomes the bound key"""
    lvl.signs.append(dict(x=int(x), row=int(row), title=title, lines=lines))


def spawn(lvl, kind, x, row, **kw):
    lvl.spawns.append(dict(kind=kind, x=int(x), row=int(row), **kw))


def ladder(lvl, x, y0, y1):
    lvl.ladders.append((int(x), int(min(y0, y1)), int(max(y0, y1))))


def pick_enemy(rng, depth, extra=0):
    tier = ENEMY_TIERS[min(len(ENEMY_TIERS) - 1, (depth - 1 + extra) // 2)]
    return rng.choice(tier)


def loot_weapon(rng, depth):
    r = rng.random() + depth * 0.04
    pool = LOOT_EPIC if r > 1.05 else LOOT_RARE if r > 0.62 else LOOT_COMMON
    return rng.choice(pool)


def loot_crate(lvl, rng, x, row, depth, kind='crate'):
    prop(lvl, kind, x, row, loot=rng.choice(('ammo', 'medkit', 'weapon', 'ammo', 'grenade', 'armor', None)))


def build_bunker(lvl, rng, x0, ground, depth, pop):
    g = lvl.grid
    wd = rng.randint(26, 36)
    ht = rng.randint(10, 13)
    x1 = x0 + wd
    top = ground - ht
    g.rect(x0, top, x1, ground - 1, 'metal')
    g.rect(x0 + 2, top + 2, x1 - 2, ground - 1, None)
    g.rect(x0, top + 1, x1, top + 1, 'hazard')
    for dx in (0, wd - 1):
        g.rect(x0 + dx, ground - 7, x0 + dx + 1, ground - 1, None)
    mid = (x0 + x1) // 2
    for wx in range(x0 + 7, x1 - 6, 7):
        if abs(wx + 1 - mid) > 5:
            g.rect(wx, top + 2, wx + 2, top + 3, 'glass')
    g.rect(x0 - 1, ground - 1, x0 - 1, ground - 1, 'metal')
    g.rect(mid - 2, top, mid + 2, top + 1, None)
    ladder(lvl, mid, top - 2, ground - 1)
    g.rect(x0 - 2, top - 3, x1 + 2, top - 1, None)
    for rx in range(x0 + 2, x1 - 1, 3):
        if abs(rx - mid) > 3:
            g.set(rx, top - 1, 'metal')
    loot_crate(lvl, rng, x0 + 5, ground, depth)
    loot_crate(lvl, rng, x1 - 7, ground, depth, 'bigcrate')
    prop(lvl, 'barrel', x0 + 9, ground)
    prop(lvl, 'lamp', mid + 8, top + 3)
    prop(lvl, 'terminal', mid - 8, ground)
    if pop:
        for i in range(rng.randint(2, 3 + depth // 3)):
            spawn(lvl, pick_enemy(rng, depth), x0 + rng.randint(5, wd - 5), ground, mode='guard', zone=(x0, x1))
        spawn(lvl, 'turret', mid + rng.randint(-8, 8), top - 0, mode='guard', zone=(x0, x1))
    lvl.zones.append((x0, x1, 'bunker'))


def build_tower(lvl, rng, x0, ground, depth, pop):
    g = lvl.grid
    wd = 10
    ht = rng.randint(24, 34)
    top = ground - ht
    g.rect(x0, top + 2, x0 + wd, ground - 1, 'strut')
    g.rect(x0 + 2, top + 3, x0 + wd - 2, ground - 1, None)
    g.rect(x0 - 5, top, x0 + wd + 5, top + 1, 'metal')
    g.rect(x0 + 3, top, x0 + 6, top + 2, None)
    for y in range(top - 3, top):
        for x in (x0 - 5, x0 + wd + 5):
            g.set(x, y, 'metal')
    g.rect(x0 - 4, top - 2, x0 + wd + 4, top - 1, None)
    cx = x0 + 4
    ladder(lvl, cx, top - 2, ground - 1)
    ladder(lvl, cx + 1, top - 2, ground - 1)
    prop(lvl, 'lamp', x0 + wd + 1, top - 4)
    prop(lvl, 'antenna', x0 + 2, top - 1)
    if pop:
        spawn(lvl, 'sniper', x0 + wd + 2, top - 2, mode='sniper', zone=(x0 - 30, x0 + 40))
        if depth > 2 and rng.random() < 0.6:
            spawn(lvl, 'turret', x0 - 3, top - 2, mode='guard', zone=(x0 - 30, x0 + 40))
    prop(lvl, 'crate', x0 + 7, top - 2)
    lvl.zones.append((x0 - 5, x0 + wd + 5, 'tower'))


def build_ship(lvl, rng, x0, ground, depth, pop):
    g = lvl.grid
    wd = rng.randint(56, 72)
    ht = rng.randint(17, 21)
    top = ground - ht + 4
    x1 = x0 + wd
    for r in range(ht):
        y = top + r
        t = r / float(ht - 1)
        inset = int((1 - math.sin(t * math.pi * 0.5 + 0.25)) * 14) if t < 0.45 else int((t - 0.45) * 8)
        lx, rx = x0 + inset + (6 if t < 0.35 else 0), x1 - inset - (2 if t > 0.6 else 0)
        if rx - lx < 12:
            continue
        g.rect(lx, y, rx, y, 'hull')
        if 2 <= r < ht - 2:
            g.rect(lx + 2, y, rx - 2, y, None)
    g.rect(x0, top + ht - 2, x1, top + ht - 1, 'hull')
    for yy in (top + ht // 3 + 1, top + 2 * ht // 3 + 1):
        g.rect(x0 + 22, yy, x1 - 24, yy, 'metal')
        gap = rng.randint(x0 + 26, x1 - 30)
        g.rect(gap, yy, gap + 4, yy, None)
        ladder(lvl, gap + 2, yy - 6, yy + ht // 3)
    for wx in range(x0 + 20, x1 - 14, 6):
        g.rect(wx, top + 2, wx + 2, top + 3, 'glass')
    for hx in (x0 + wd // 2,):
        g.disc(hx + rng.randint(-3, 3), top + ht - 4 + rng.randint(-1, 1), rng.uniform(3, 5), None, only=('hull', 'metal'))
    g.rect(x0 + 14, top + ht - 2, x0 + 18, top + ht - 1, None)
    gnd = top + ht - 4
    dh = 7
    g.rect(x0 - 2, gnd - dh, x0 + 12, gnd - 1, None)
    g.rect(x0 - 2, gnd - dh - 2, x0 + 12, gnd - dh - 1, 'hull')
    g.rect(x1 - 12, gnd - dh, x1 + 4, gnd - 1, None)
    g.rect(x1 - 12, gnd - dh - 2, x1 + 4, gnd - dh - 1, 'hull')
    lvl.doors.append(dict(x=x1 - 1, row=gnd - dh, w=3, h=dh, lever=[x1 + 8, gnd, x1 - 16, gnd]))
    floor_y = top + ht - 3
    slots = list(range(x0 + 26, x1 - 28, 8))
    rng.shuffle(slots)
    for px in slots[:rng.randint(3, 5)]:
        prop(lvl, rng.choice(('crate', 'bigcrate', 'barrel', 'barrel_fuel')), px, floor_y + 1)
    prop(lvl, 'terminal', x0 + 20, floor_y + 1)
    prop(lvl, 'lamp', x0 + 24, top + 4)
    prop(lvl, 'lamp', x1 - 20, top + 4)
    if pop:
        for yy in (floor_y, top + 2 * ht // 3, top + ht // 3):
            for i in range(rng.randint(1, 2 + depth // 3)):
                spawn(lvl, pick_enemy(rng, depth, 1), rng.randint(x0 + 14, x1 - 14), yy + 1, mode='guard', zone=(x0, x1))
        if depth >= 3 and rng.random() < 0.5:
            spawn(lvl, 'brute', x0 + wd // 2, floor_y + 1, mode='guard', zone=(x0, x1))
    lvl.zones.append((x0, x1 + 6, 'ship'))
    return top


def build_platform(lvl, rng, x0, row, length, struts=True, ground=None):
    g = lvl.grid
    g.rect(x0, row, x0 + length, row + 1, 'metal')
    g.rect(x0, row, x0 + length, row, 'hazard')
    if struts and ground:
        for sx in (x0 + 2, x0 + length - 3):
            g.rect(sx, row + 2, sx + 1, ground - 1, 'strut')
    return row


def build_bridge(lvl, rng, x0, x1, row):
    g = lvl.grid
    g.rect(x0, row, x1, row, 'metal')
    for x in range(x0 + 4, x1 - 3, 8):
        g.rect(x, row - 3, x, row - 1, 'metal')
        g.rect(x - 1, row - 3, x, row - 3, 'metal')


def build_barricade(lvl, rng, x0, ground, depth, pop):
    g = lvl.grid
    ht = rng.randint(4, 6)
    wd = rng.randint(6, 10)
    g.rect(x0, ground - ht, x0 + wd, ground - 1, 'rock')
    g.rect(x0 + 1, ground - ht - 1, x0 + wd - 1, ground - ht - 1, 'rock')
    prop(lvl, 'barrel', x0 + wd + 2, ground)
    loot_crate(lvl, rng, x0 - 4, ground, depth)
    if pop:
        for i in range(rng.randint(1, 2 + depth // 4)):
            spawn(lvl, pick_enemy(rng, depth), x0 + wd + rng.randint(3, 12), ground, mode='guard', zone=(x0 - 10, x0 + 40))
    lvl.zones.append((x0, x0 + wd, 'barricade'))


def build_camp(lvl, rng, x0, ground, depth, pop):
    for i in range(rng.randint(3, 6)):
        prop(lvl, rng.choice(('crate', 'crate', 'bigcrate', 'barrel', 'barrel_fuel')), x0 + i * rng.randint(3, 6), ground)
    prop(lvl, 'lamp', x0 + 14, ground - 7)
    prop(lvl, 'sign', x0 + 2, ground)
    if pop:
        for i in range(rng.randint(2, 4 + depth // 2)):
            spawn(lvl, pick_enemy(rng, depth), x0 + rng.randint(2, 28), ground, mode='patrol', zone=(x0 - 20, x0 + 50))
    lvl.zones.append((x0, x0 + 30, 'camp'))


def build_ruins(lvl, rng, x0, ground, depth, pop):
    g = lvl.grid
    x = x0
    for i in range(rng.randint(3, 5)):
        ht = rng.randint(5, 14)
        g.rect(x, ground - ht, x + rng.randint(1, 2), ground - 1, 'rock')
        for k in range(rng.randint(0, 3)):
            g.set(x + rng.randint(-2, 3), ground - ht - 1 - k, 'rock')
        x += rng.randint(5, 9)
    prop(lvl, 'crate', x0 + 3, ground)
    if pop and rng.random() < 0.7:
        spawn(lvl, pick_enemy(rng, depth), x0 + 8, ground, mode='patrol', zone=(x0 - 10, x0 + 40))
    lvl.zones.append((x0, x, 'ruins'))


def build_exit(lvl, rng, x0, ground):
    g = lvl.grid
    g.rect(x0 - 6, ground - 2, x0 + 22, ground - 1, 'metal')
    g.rect(x0 - 6, ground - 2, x0 + 22, ground - 2, 'hazard')
    g.rect(x0 + 2, ground - 12, x0 + 3, ground - 3, 'metal')
    g.rect(x0 + 15, ground - 12, x0 + 16, ground - 3, 'metal')
    g.rect(x0 + 2, ground - 13, x0 + 16, ground - 13, 'hazard')
    lvl.exit = (x0 + 9, ground - 3)
    prop(lvl, 'exit', x0 + 7, ground - 2)
    prop(lvl, 'lamp', x0 + 1, ground - 9)
    prop(lvl, 'lamp', x0 + 18, ground - 9)


def build_start(lvl, rng, cx, ground, allies=0):
    g = lvl.grid
    g.rect(cx - 46, ground - 1, cx + 46, ground - 1, 'metal')
    g.rect(cx - 42, ground - 2, cx + 42, ground - 2, 'metal')
    g.rect(cx - 42, ground - 2, cx - 31, ground - 2, 'hazard')
    g.rect(cx + 31, ground - 2, cx + 42, ground - 2, 'hazard')
    top = ground - 17
    g.rect(cx - 30, top, cx + 30, top + 1, 'hull')
    g.rect(cx - 30, top + 2, cx - 29, top + 5, 'hull')
    g.rect(cx + 29, top + 2, cx + 30, top + 5, 'hull')
    for wx in range(cx - 24, cx + 25, 12):
        g.rect(wx, top, wx + 2, top, 'glass')
    for px_ in (cx - 40, cx + 40):
        g.rect(px_ - 1, ground - 11, px_ + 1, ground - 3, 'metal')
        prop(lvl, 'lamp', px_, ground - 11)
    for sx in (cx - 30, cx + 29):
        g.rect(sx, top + 6, sx + 1, ground - 3, 'strut')
    floor = ground - 2
    prop(lvl, 'lamp', cx - 18, top + 4)
    prop(lvl, 'lamp', cx + 18, top + 4)
    prop(lvl, 'terminal', cx + 14, floor)
    prop(lvl, 'crate', cx + 22, floor)
    prop(lvl, 'bigcrate', cx + 27, floor, loot='ammo')
    prop(lvl, 'barrel', cx + 34, floor)
    prop(lvl, 'sign', cx - 36, floor)
    prop(lvl, 'crate', cx - 34, floor)
    # control boards on the back wall of the station
    wall = floor - 7
    sign(lvl, cx - 24, wall, 'MOVE', ['WALK    {left} / {right}', 'JUMP    {jump}', 'CROUCH  {crouch}'])
    sign(lvl, cx - 7, wall, 'COMBAT', ['AIM     MOUSE / ARROWS', 'FIRE    LMB / {attack}', 'RELOAD  {reload}', 'KICK    {kick}'])
    sign(lvl, cx + 10, wall, 'ACTIONS', ['USE     {use}', 'SWAP    {swap}', 'GRENADE {grenade}', 'PARRY   {parry}'])
    sign(lvl, cx + 25, wall, 'GOAL', ['REACH THE FLAG', 'FAR TO THE RIGHT', '>>>>>>>>>>>>>>', 'PRESS {use} THERE'])
    lvl.zones.append((cx - 48, cx + 48, 'start'))
    lvl.start = (cx, ground - 10)
    lvl.start_row = ground - 4
    lvl.start_floor = floor


def build_edges(lvl):
    g = lvl.grid
    g.rect(0, 0, 3, DH - 1, 'bed')
    g.rect(lvl.w - 4, 0, lvl.w - 1, DH - 1, 'bed')


# ---------------------------------------------------------------- DECOR
def decorate(lvl, rng, hm, theme):
    g = lvl.grid
    for x in range(14, lvl.w - 14):
        if any(a <= x <= b for a, b, _ in lvl.zones):
            continue
        if rng.random() < 0.035 and g.get(x, hm[x]) in ('turf', 'dirt'):
            kind = rng.choice(('spike', 'spike', 'rubble', 'pipe'))
            ht = rng.randint(3, 8) if kind == 'spike' else rng.randint(1, 2)
            for k in range(ht):
                w = max(0, (ht - k) // 3)
                g.rect(x - w, hm[x] - 1 - k, x + w, hm[x] - 1 - k, 'glass' if (kind == 'spike' and theme in ('neon', 'ice')) else 'rock')
        elif rng.random() < 0.02:
            prop(lvl, rng.choice(('lamp', 'sign', 'antenna')), x, hm[x])


# ---------------------------------------------------------------- GENERATOR
def generate_design(seed, size=1, depth=1, biome='random', enemies=1, allies=2, neutrals=1, populate=True, arena=None, creative=False):
    rng = random.Random(seed)
    theme = rng.choice(THEME_ORDER) if biome == 'random' else biome
    w = SIZES[max(0, min(2, size))] + LEFT
    lvl = Level(seed, w, theme)
    lvl.caves = []
    pop = populate and enemies > 0
    density = (0.0, 1.0, 1.6, 2.4)[max(0, min(3, enemies))]
    if arena == 'flat':
        w = lvl.w = 360 + LEFT
        lvl.grid = Grid(w, DH)
        hm = [56] * w
        fill_terrain(lvl, rng, hm)
        lvl.surface = hm
        build_start(lvl, rng, LEFT + 60, 56)
        for lx in range(60, w - 40, 100):
            if abs(lx - (LEFT + 60)) > 60:
                prop(lvl, 'lamp', lx, 56)
        lvl.exit = (w - 24, 50)
        build_edges(lvl)
        lvl.name = 'Proving Grounds'
        return lvl
    if arena == 'void':
        lvl.grid = Grid(w, DH)
        lvl.grid.rect(0, DH - 3, w - 1, DH - 1, 'bed')
        lvl.surface = [DH - 3] * w
        build_start(lvl, rng, LEFT + 60, DH - 3)
        build_edges(lvl)
        lvl.name = 'The Void'
        return lvl
    hm = heightmap(rng, w, 48, 9 if size < 2 else 12)
    scx = LEFT + 60
    zone = (scx - SAFE, scx + SAFE)
    ground0 = flatten(hm, zone[0] - 10, zone[1] + 10)
    flatten(hm, w - 50, w - 1)
    taken = [(zone[0] - 10, zone[1] + 10)]
    plan = []
    x = 70
    kinds = ['bunker', 'tower', 'ship', 'barricade', 'camp', 'ruins', 'platform', 'bridge']
    weights = [3, 2, 2 if w > 500 else 1, 3, 3, 2, 3, 1]
    while x < w - 120:
        if zone[0] - 10 < x < zone[1] + 10:
            x = zone[1] + 10
            continue
        kind = rng.choices(kinds, weights)[0]
        span = {'bunker': 36, 'tower': 20, 'ship': 78, 'barricade': 14, 'camp': 32, 'ruins': 34, 'platform': 40, 'bridge': 30}[kind]
        if x < zone[0] and x + span + 16 > zone[0]:
            x = zone[1] + 10
            continue
        if kind in ('bunker', 'ship', 'tower', 'camp'):
            flatten(hm, x - 4, x + span + 4)
        plan.append((kind, x, span))
        taken.append((x - 6, x + span + 6))
        x += span + rng.randint(30, 70)
    fill_terrain(lvl, rng, hm)
    carve_caves(lvl, rng, hm, zone)
    lvl.surface = hm
    build_start(lvl, rng, scx, ground0)
    build_edges(lvl)
    build_exit(lvl, rng, w - 40, hm[w - 40])
    d = depth
    for kind, x, span in plan:
        ground = hm[min(w - 1, x + span // 2)]
        if kind == 'bunker':
            build_bunker(lvl, rng, x, ground, d, pop)
        elif kind == 'tower':
            build_tower(lvl, rng, x, ground, d, pop)
        elif kind == 'ship':
            build_ship(lvl, rng, x, ground, d, pop)
        elif kind == 'barricade':
            build_barricade(lvl, rng, x, ground, d, pop)
        elif kind == 'camp':
            build_camp(lvl, rng, x, ground, d, pop)
        elif kind == 'ruins':
            build_ruins(lvl, rng, x, ground, d, pop)
        elif kind == 'platform':
            g_ = lvl.grid
            built = []
            for i in range(rng.randint(2, 4)):
                px = x + i * rng.randint(10, 14)
                row = ground - rng.randint(9, 24)
                ln = rng.randint(10, 18)
                build_platform(lvl, rng, px, row, ln, struts=rng.random() < 0.5, ground=ground)
                prop(lvl, 'crate', px + 3, row)
                if pop and rng.random() < 0.6:
                    spawn(lvl, pick_enemy(rng, d), px + ln // 2, row, mode='guard', zone=(px - 6, px + ln + 6))
                built.append((px, row, ln))
            for px, row, ln in built:
                for lx in (px + ln + 2, px - 3, px + ln + 5, px - 6):
                    bot = max(hm[lx], hm[lx + 1]) - 1 if 0 <= lx < len(hm) - 1 else ground - 1
                    if bot - row > 3 and not any(g_.solid(lx + k, yy) for k in (0, 1) for yy in range(row - 2, bot + 1)):
                        ladder(lvl, lx, row - 2, bot)
                        break
        elif kind == 'bridge':
            build_bridge(lvl, rng, x, x + span, ground - rng.randint(10, 14))
    decorate(lvl, rng, hm, theme)
    if pop:
        for i in range(int(w / 70 * density)):
            sx = rng.randint(80, w - 90)
            spawn(lvl, pick_enemy(rng, d), sx, hm[sx], mode='patrol', zone=(sx - 40, sx + 40))
        for cave in lvl.caves:
            for k in range(int(rng.randint(1, 3) * density)):
                cx, cy = rng.choice(cave)
                spawn(lvl, pick_enemy(rng, d, 1), cx, cy + 2, mode='guard', zone=(cx - 25, cx + 25))
        if d % 4 == 0 or d >= 6 and rng.random() < 0.5:
            spawn(lvl, 'warden', w - 90, hm[w - 90], mode='guard', zone=(w - 130, w - 50))
    for cave in lvl.caves:
        for k in range(rng.randint(1, 3)):
            cx, cy = rng.choice(cave)
            prop(lvl, 'bigcrate', cx, cy + 2, loot='weapon')
    if populate:
        for i in range(allies):
            spawn(lvl, 'marine', scx - GAP * (i + 1), lvl.start_row, mode='follow', team=0)
        civs = int(neutrals * (w / 140))
        for i in range(civs):
            sx = rng.randint(100, w - 100)
            if abs(sx - scx) < 60:
                continue
            spawn(lvl, rng.choice(('civilian', 'scientist')), sx, hm[sx], mode='wander', zone=(sx - 25, sx + 25))
    for i in range(int(w / 45)):
        px = rng.randint(30, w - 30)
        if not any(a <= px <= b for a, b, _ in lvl.zones):
            loot_crate(lvl, rng, px, hm[px], d, rng.choice(('crate', 'bigcrate')))
    lvl.spawns = [sp for sp in lvl.spawns if sp['kind'] in ('marine', 'civilian', 'scientist') or abs(sp['x'] - scx) > SAFE + 40]
    lvl.name = '%s %s %d' % (rng.choice(('Sector', 'Zone', 'Outpost', 'Rift', 'Gridline')), rng.choice(('Alpha', 'Vex', 'Nox', 'Kilo', 'Rho', 'Zeta', 'Omega', 'Helix')), depth)
    return lvl


def smooth_terrain(g, radius, passes=2):
    w, h = g.w, g.h
    for _ in range(passes):
        cells = g.c
        mask = [[1 if m in TERRAIN else 0 for m in row] for row in cells]
        solid = [[1 if (m is not None and m not in TERRAIN) else 0 for m in row] for row in cells]
        integ = [[0] * (w + 1) for _ in range(h + 1)]
        for y in range(h):
            run = 0
            mrow, irow, prev = mask[y], integ[y + 1], integ[y]
            for x in range(w):
                run += mrow[x]
                irow[x + 1] = prev[x + 1] + run
        edits = []
        for y in range(h):
            row, mrow, srow = cells[y], mask[y], solid[y]
            for x in range(w):
                v = mrow[x]
                near_edge = (x + 1 < w and mrow[x + 1] != v) or (x > 0 and mrow[x - 1] != v) or (y + 1 < h and mask[y + 1][x] != v) or (y > 0 and mask[y - 1][x] != v)
                if not near_edge:
                    continue
                x0, x1 = max(0, x - radius), min(w, x + radius + 1)
                y0, y1 = max(0, y - radius), min(h, y + radius + 1)
                area = (x1 - x0) * (y1 - y0)
                cnt = integ[y1][x1] - integ[y0][x1] - integ[y1][x0] + integ[y0][x0]
                frac = cnt / float(area)
                if v and frac < 0.42:
                    new = None
                elif not v and row[x] is None and frac > 0.58:
                    new = True
                else:
                    continue
                blocked = False
                for dy in (-1, 0, 1):
                    yy = y + dy
                    if 0 <= yy < h:
                        for dx in (-1, 0, 1):
                            xx = x + dx
                            if 0 <= xx < w and solid[yy][xx]:
                                blocked = True
                                break
                    if blocked:
                        break
                if blocked:
                    continue
                if new is True:
                    tally = {}
                    for dy in (-2, -1, 0, 1, 2):
                        for dx in (-2, -1, 0, 1, 2):
                            yy, xx = y + dy, x + dx
                            if 0 <= yy < h and 0 <= xx < w and cells[yy][xx] in TERRAIN:
                                tally[cells[yy][xx]] = tally.get(cells[yy][xx], 0) + 1
                    if not tally:
                        continue
                    new = max(tally, key=tally.get)
                edits.append((x, y, new))
        for x, y, m in edits:
            cells[y][x] = m


def retexture(g, rng):
    w, h = g.w, g.h
    cells = g.c
    for x in range(w):
        limit = (5 + (x // SCALE * 7 % 3)) * SCALE
        exposed = True
        depth = 0
        for y in range(h):
            m = cells[y][x]
            if m is None:
                if exposed is False and depth:
                    depth = 0
                    exposed = True
                continue
            if m not in TERRAIN:
                exposed = False
                depth = 0
                continue
            if exposed:
                cells[y][x] = 'turf' if depth == 0 else ('dirt' if depth < limit else m if m == 'rock' else 'dirt')
                depth += 1
            elif m == 'turf':
                cells[y][x] = 'dirt'


def scale_level(lvl, S, rng):
    old = lvl.grid
    g = Grid(lvl.w * S, old.h * S)
    for y in range(old.h):
        src = old.c[y]
        for k in range(S):
            dst = g.c[y * S + k]
            for x in range(old.w):
                m = src[x]
                if m is not None:
                    b = x * S
                    for j in range(S):
                        dst[b + j] = m
    smooth_terrain(g, S + 1)
    retexture(g, rng)
    lvl.grid = g
    lvl.w, lvl.h = g.w, g.h
    surf = []
    for x in range(g.w):
        top = g.h - 1
        for y in range(g.h):
            if g.c[y][x] in TERRAIN:
                top = y
                break
        surf.append(top)
    lvl.surface = surf
    lvl.doors = [dict(x=d['x'] * S, row=d['row'] * S, w=d['w'] * S, h=d['h'] * S,
                      lever=[d['lever'][0] * S, d['lever'][1] * S, d['lever'][2] * S, d['lever'][3] * S]) for d in lvl.doors]
    lvl.ladders = [(x * S + S // 2, y0 * S, (y1 + 1) * S - 1) for x, y0, y1 in lvl.ladders]
    for p in lvl.props:
        p['x'], p['row'] = p['x'] * S, p['row'] * S
    for sg in lvl.signs:
        sg['x'], sg['row'] = sg['x'] * S, sg['row'] * S
    for sp in lvl.spawns:
        sp['x'], sp['row'] = sp['x'] * S, sp['row'] * S
        if 'zone' in sp:
            sp['zone'] = (sp['zone'][0] * S, sp['zone'][1] * S)
    lvl.zones = [(a * S, b * S, k) for a, b, k in lvl.zones]
    lvl.caves = [[(x * S, y * S) for x, y in c] for c in lvl.caves]
    sx, sy = lvl.start
    lvl.start = (sx * S, (sy + 10) * S - 10)
    lvl.start_row = (lvl.start_row + 4) * S - 4
    lvl.start_floor = lvl.start_floor * S
    ex, ey = lvl.exit
    lvl.exit = (ex * S, ey * S)
    return lvl


def generate(seed, size=1, depth=1, biome='random', enemies=1, allies=2, neutrals=1, populate=True, arena=None, creative=False):
    lvl = generate_design(seed, size, depth, biome, enemies, allies, neutrals, populate, arena, creative)
    return scale_level(lvl, SCALE, random.Random('%s:scale' % (seed,)))
