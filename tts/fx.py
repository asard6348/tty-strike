import math
import random

from .config import cfg
from . import figtext as ft
from .util import CLK, rnd, rgb, mix, px, PX, world_only
from .gen import H

# ---------------------------------------------------------------- PARTICLE KINDS
KINDS = {
    'blood': dict(chars='█', grav=0.05, life=(0.8, 2.4), solid=True, stain=True),
    'gore': dict(chars='█', grav=0.06, life=(1.0, 3.0), solid=True, stain=True),
    'spark': dict(chars='█', grav=0.03, life=(0.2, 0.6), solid=False, stain=False),
    'dust': dict(chars='█', alpha=0.3, grav=-0.004, life=(0.4, 1.1), solid=False, stain=False),
    'smoke': dict(chars='█', alpha=0.35, grav=-0.012, life=(0.7, 1.8), solid=False, stain=False),
    'fire': dict(chars='█', alpha=0.75, grav=-0.02, life=(0.2, 0.6), solid=False, stain=False),
    'debris': dict(chars='█', grav=0.06, life=(0.6, 1.6), solid=True, stain=False),
    'ember': dict(chars='█', alpha=0.85, grav=0.01, life=(0.6, 1.4), solid=False, stain=False),
    'glint': dict(chars='█', alpha=0.85, grav=-0.01, life=(0.4, 0.9), solid=False, stain=False),
    'heal': dict(chars='+', alpha=0.9, grav=-0.012, life=(0.7, 1.3), solid=False, stain=False),
    'star': dict(chars='*', alpha=0.9, grav=-0.008, life=(0.5, 1.0), solid=False, stain=False),
    'shell': dict(chars='█', alpha=0.9, grav=0.04, life=(0.4, 0.8), solid=False, stain=False),
}
CAPS = (0, 70, 160, 320)
BLOOD_ALPHA = 0.78
BLOOD_HOLD = 1.0
BLOOD_FADE = 2.4
STAMP_CAP = 60


class P:
    __slots__ = ('o', 'x', 'y', 'vx', 'vy', 'life', 'max', 'kind', 'grav', 'solid', 'stain', 'color', 'stage', 'rest')


class Stain:
    __slots__ = ('o', 'x', 'y', 'life', 'span', 'vol', 'state', 'cd', 'dir', 'col')


class Fx:
    def __init__(self, game):
        self.game = game
        self.scene = game.scene
        self.parts = []
        self.stains = []
        self.occ = {}
        self.stamps = 0
        self.texts = []
        self.lights = []
        self.rings = []
        self.shake_amt = 0.0
        self.apply_cfg()
        self.lighting = cfg['graphics']['lighting']

    def apply_cfg(self):
        self.cap = CAPS[cfg['graphics']['particles']]
        self.blood_k = (0, 0.4, 1.0, 1.8)[cfg['graphics']['blood']]
        self.max_stains = (0, 40, 120, 260)[cfg['graphics']['blood']]

    def emit(self, kind, x, y, vx=0.0, vy=0.0, color=(255, 255, 255), n=1, spread=0.5, speed=1.0, z=30, life=None):
        spec = KINDS[kind]
        if kind in ('blood', 'gore'):
            n = int(round(n * self.blood_k + random.random() * 0.5))
        for _ in range(n):
            if len(self.parts) >= self.cap:
                return
            p = P()
            ch = px(random.choice(spec['chars']))
            p.x = x + rnd(-0.5, 0.5)
            p.y = y + rnd(-0.3, 0.3)
            p.vx = CLK.v(vx + rnd(-spread, spread) * speed)
            p.vy = CLK.v(vy + rnd(-spread, spread) * speed * 0.6)
            lo, hi = life or spec['life']
            p.max = p.life = CLK.sec(rnd(lo, hi))
            p.kind = kind
            p.grav = CLK.grav(spec['grav'])
            p.solid = spec['solid']
            p.stain = spec['stain']
            p.color = color
            p.stage = 0
            p.rest = False
            alpha = BLOOD_ALPHA if kind in ('blood', 'gore') else spec.get('alpha')
            p.o = self.scene.obj().create(ch, p.x, p.y, fg=color, z=z, alpha=alpha) if alpha else self.scene.obj().create(ch, p.x, p.y, fg=color, z=z)
            self.parts.append(p)

    def blood(self, x, y, dx, dy, n, color):
        self.emit('blood', x, y, dx * 0.5, dy * 0.4 + 0.3, color, n, 0.5, 1.0)

    def gore(self, x, y, color, n=6, vx=0.0, vy=0.0):
        self.emit('gore', x, y, vx, vy + 0.4, color, n, 0.8, 1.2)

    def sparks(self, x, y, color=(255, 220, 120), n=6, vx=0.0, vy=0.0):
        self.emit('spark', x, y, vx, vy, color, n, 0.9, 1.4, z=32)

    def dust(self, x, y, color=(150, 140, 160), n=6, vx=0.0, vy=0.0):
        self.emit('dust', x, y, vx, vy + 0.1, color, n, 0.4, 1.0, z=28)

    def smoke(self, x, y, n=3, color=(110, 110, 120)):
        self.emit('smoke', x, y, 0, 0.1, color, n, 0.2, 0.8, z=29)

    def fire(self, x, y, n=3, vx=0.0, vy=0.0):
        self.emit('fire', x, y, vx, vy + 0.1, random.choice(((255, 200, 60), (255, 120, 30), (255, 70, 20))), n, 0.3, 0.8, z=31)

    def item_glow(self, kind, x, y, color, hw=1.0):
        if kind == 'medkit':
            self.emit('heal', x, y + 1, 0, 0.12, color, 1, 0.12, 0.5, z=31)
        elif kind == 'ammo':
            self.emit('shell', x, y + 1, 0, 0.22, color, 1, 0.1, 0.6, z=31, life=(0.35, 0.6))
        elif kind == 'armor':
            self.emit('glint', x + rnd(-1.5, 1.5), y, 0, 0.1, mix(color, (255, 255, 255), 0.5), 1, 0.05, 0.4, z=31)
        elif kind == 'grenade':
            self.emit('spark', x, y + 1, 0, 0.12, color, 1, 0.3, 0.6, z=31, life=(0.2, 0.45))
        else:
            bright = mix(color, (255, 255, 255), 0.5)
            self.emit('star', x + rnd(-hw, hw), y + 1, 0, 0.1, bright, 1, 0.06, 0.4, z=31)
            self.emit('glint', x + rnd(-hw, hw), y, 0, 0.08, color, 1, 0.05, 0.4, z=31)

    def item_burst(self, kind, x, y, color):
        if kind == 'medkit':
            self.emit('heal', x, y + 1, 0, 0.2, color, 7, 0.45, 1.0, z=31, life=(0.8, 1.5))
        elif kind == 'ammo':
            self.emit('shell', x, y + 1, 0, 0.35, color, 7, 0.5, 1.0, z=31)
        elif kind == 'grenade':
            self.emit('spark', x, y, 0, 0.2, color, 8, 0.7, 1.0, z=32)
        else:
            self.emit('star', x, y, 0, 0.2, mix(color, (255, 255, 255), 0.5), 5, 0.7, 1.0, z=31, life=(0.5, 1.1))
            self.emit('glint', x, y, 0, 0.2, color, 6, 0.7, 1.0, z=31, life=(0.5, 1.1))

    def boom(self, x, y, radius):
        n = int(radius * 12)
        for _ in range(n):
            ang = rnd(0, math.tau)
            sp = rnd(0.3, 1.6) * radius * 0.16
            self.emit('fire', x, y, math.cos(ang) * sp * 1.6, math.sin(ang) * sp * 0.8, random.choice(((255, 240, 150), (255, 160, 40), (255, 80, 20))), 1, 0.1, 1.0, life=(0.3, 1.1))
        for _ in range(int(radius * 3)):
            ang = rnd(0, math.tau)
            sp = rnd(0.6, 2.0) * radius * 0.2
            self.emit('spark', x, y, math.cos(ang) * sp * 1.4, math.sin(ang) * sp * 0.9, (255, 225, 140), 1, 0.1, 1.0, life=(0.3, 0.9))
        self.emit('smoke', x, y, 0, 0.25, (90, 90, 100), int(radius * 2.5), radius * 0.14, 1.0, life=(1.0, 2.6))
        self.emit('debris', x, y, 0, 0.7, (200, 180, 160), int(radius * 4), radius * 0.2, 1.6)
        self.emit('dust', x, y - 1, 0, 0.1, (170, 160, 160), int(radius * 2), radius * 0.25, 1.4)
        self.emit('ember', x, y, 0, 0.5, (255, 150, 40), int(radius * 2), radius * 0.16, 1.2)
        for scale, color, alpha, life in ((0.9, (255, 90, 20), 0.45, 0.3), (0.6, (255, 200, 40), 0.65, 0.22), (0.3, (255, 255, 230), 0.9, 0.14)):
            r = radius * scale
            cells = [(int(round(x)) + dx, int(round(y)) + dy) for dy in range(-int(r / 2) - 1, int(r / 2) + 2)
                     for dx in range(-int(r) - 1, int(r) + 2) if math.hypot(dx, dy * 2) <= r]
            self.stamp(cells, color, alpha, life, z=37)
        self.ring(x, y, radius * 1.9)

    def ring(self, x, y, radius):
        if len(self.rings) < 5:
            self.rings.append([x, y, radius, 0, CLK.sec(0.45), None])

    def update_rings(self):
        keep = []
        for r in self.rings:
            if r[5] is not None:
                r[5].discard()
                r[5] = None
            r[3] += 1
            if r[3] >= r[4]:
                continue
            t = r[3] / float(r[4])
            rad = r[2] * (1 - (1 - t) ** 2.2)
            ry = int(rad / 2) + 1
            rx = int(rad) + 2
            thick = 1.4 + (1 - t) * 1.2
            rows = []
            for yy in range(-ry, ry + 1):
                row = ''
                for xx in range(-rx, rx + 1):
                    d = math.hypot(xx, yy * 2)
                    row += '\u2588' if abs(d - rad) < thick else ' '
                rows.append(row)
            o = self.scene.obj().create('\n'.join(rows), r[0] - rx, r[1] + ry, fg=mix((255, 240, 210), (170, 190, 230), t), z=36, alpha=0.32 * (1 - t) + 0.04)
            r[5] = o
            keep.append(r)
        self.rings = keep

    def text(self, x, y, s, color=(255, 255, 255), life=0.9):
        if not cfg['graphics']['damage_numbers']:
            return
        o = self.scene.obj().create(ft.block(s, ft.COMPACT), x - ft.width(s, ft.COMPACT) // 2, y + 1, fg=color, z=60)
        o.unlit = True
        self.texts.append([o, CLK.sec(life), y + 1])

    def flash(self, x, y, color=(255, 200, 120), radius=14, life=0.15):
        if not self.lighting or len(self.lights) > 6:
            return
        o = self.scene.obj().create(px('█'), x, y, z=40, fg=color, light={'color': color, 'radius': radius, 'shadows': False, 'alpha': 1.0, 'affect': world_only})
        self.lights.append([o, CLK.sec(life), CLK.sec(life)])

    def shake(self, amount):
        if cfg['graphics']['shake']:
            self.shake_amt = min(3.5, max(self.shake_amt, amount))

    def update(self):
        terrain_at = self.game.world.terrain_at
        keep = []
        for p in self.parts:
            p.life -= 1
            if p.life <= 0:
                p.o.discard()
                continue
            p.vy -= p.grav
            nx, ny = p.x + p.vx, p.y + p.vy
            if p.solid and (p.life & 1) and terrain_at(int(round(nx)), int(round(ny))):
                if p.stain:
                    self.land(p)
                    p.o.discard()
                    continue
                p.vy *= -0.3
                p.vx *= 0.5
                nx, ny = p.x, p.y
            p.x, p.y = nx, ny
            t = p.o.transform
            t.x, t.y = nx, ny
            ratio = p.life / p.max
            if p.kind in ('smoke', 'dust', 'fire', 'spark', 'glint', 'heal', 'shell', 'star') and ratio < 0.4 and p.stage == 0:
                p.stage = 1
                t.fg = mix(p.color, (20, 20, 30), 0.6)
            keep.append(p)
        self.parts = keep
        self.update_stains()
        self.update_rings()
        k2 = []
        for item in self.texts:
            item[1] -= 1
            o = item[0]
            if item[1] <= 0:
                o.discard()
                continue
            o.transform.y += CLK.v(0.12)
            k2.append(item)
        self.texts = k2
        k3 = []
        for item in self.lights:
            item[1] -= 1
            if item[1] <= 0:
                item[0].discard()
                continue
            item[0].light.alpha = item[1] / float(item[2])
            k3.append(item)
        self.lights = k3
        self.shake_amt *= 0.82
        if self.shake_amt < 0.05:
            self.shake_amt = 0.0

    # ------------------------------------------------------------ BLOOD ON SURFACES
    def blocked(self, cx, cy):
        world = self.game.world
        if cx < 0 or cx + PX > world.w:
            return True
        return world.terrain_at(cx, cy) or world.terrain_at(cx + 1, cy)

    def has_floor(self, cx, cy):
        return self.blocked(cx, cy - 1)

    def has_wall(self, cx, cy):
        t = self.game.world.terrain_at
        return t(cx - 1, cy) or t(cx + PX, cy)

    def has_ceiling(self, cx, cy):
        return self.blocked(cx, cy + 1)

    def new_stain(self, cx, cy, vol, col, state='still', direction=0, life=None):
        if not self.max_stains:
            return None
        st = Stain()
        st.x, st.y, st.vol, st.col, st.state, st.dir = cx, cy, vol, col, state, direction
        st.span = st.life = life if life is not None else CLK.sec(BLOOD_HOLD + BLOOD_FADE) + 2
        st.cd = 1
        left = st.life / float(CLK.fps)
        st.o = self.scene.obj().create(px('█'), cx, cy, fg=col, z=5, alpha=BLOOD_ALPHA)
        st.o.transform.fade(0, time=max(0.05, min(BLOOD_FADE, left)), delay=max(0.0, left - BLOOD_FADE))
        self.stains.append(st)
        self.occ[(cx, cy)] = st
        while len(self.stains) > self.max_stains:
            self.kill(self.stains.pop(0))
        return st

    def kill(self, st):
        if st.o is None:
            return
        st.o.discard()
        st.o = None
        if self.occ.get((st.x, st.y)) is st:
            del self.occ[(st.x, st.y)]

    def merge(self, st, target):
        target.vol = min(8.0, target.vol + st.vol)
        if target.state == 'still' and target.vol >= 1:
            target.dir = st.dir or random.choice((-1, 1))
            self.settle(target)
        self.kill(st)

    def land(self, p):
        world = self.game.world
        cx = int(math.floor(p.x / PX)) * PX
        cy = int(round(p.y))
        vol = random.randint(3, 7) if p.kind == 'gore' else random.randint(2, 5)
        cell = None
        for r in range(3):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) != r:
                        continue
                    x, y = cx + dx * PX, cy + dy
                    if (x, y) in self.occ:
                        if r == 0:
                            self.merge_volume(self.occ[(x, y)], vol)
                            return
                        continue
                    if not self.blocked(x, y):
                        cell = (x, y)
                        break
                if cell:
                    break
            if cell:
                break
        if cell is None:
            return
        st = self.new_stain(cell[0], cell[1], vol, p.color, direction=1 if p.vx >= 0 else -1)
        if st is not None:
            self.settle(st)

    def merge_volume(self, target, vol):
        target.vol = min(8.0, target.vol + vol)
        if target.state == 'still':
            target.dir = target.dir or random.choice((-1, 1))
            self.settle(target)

    def settle(self, st):
        st.cd = 1
        if self.has_floor(st.x, st.y):
            if st.vol >= 1:
                st.state = 'pool'
                if st.dir == 0:
                    st.dir = random.choice((-1, 1))
                self.split_pool(st)
            else:
                st.state = 'still'
        elif self.has_wall(st.x, st.y):
            st.state = 'run' if st.vol >= 1 else 'still'
            st.cd = CLK.sec(0.12)
        elif self.has_ceiling(st.x, st.y) and st.state != 'drop':
            st.state = 'hang'
            st.cd = CLK.sec(random.uniform(0.3, 1.4))
        else:
            st.state = 'drop'
            st.vol = max(st.vol, 2)
        if st.state == 'still':
            st.cd = CLK.sec(0.5)

    def split_pool(self, st):
        if st.vol < 2 or getattr(st, 'dir', 0) == 0:
            return
        ox = st.x - st.dir * PX
        if self.blocked(ox, st.y) or (ox, st.y) in self.occ or not self.has_floor(ox, st.y):
            return
        half = int(st.vol) // 2
        st.vol -= half
        other = self.new_stain(ox, st.y, half, st.col, 'pool', -st.dir, st.life)
        if other is not None:
            other.cd = 1

    def update_stains(self):
        for st in list(self.stains):
            if st.o is None:
                continue
            st.life -= 1
            if st.life <= 0:
                self.kill(st)
                continue
            st.cd -= 1
            if st.cd > 0:
                continue
            getattr(self, 'step_' + st.state)(st)
        self.stains = [st for st in self.stains if st.o is not None]

    def step_still(self, st):
        st.cd = CLK.sec(0.5)
        if not (self.has_floor(st.x, st.y) or self.has_wall(st.x, st.y) or self.has_ceiling(st.x, st.y)):
            st.state = 'drop'
            st.vol = max(st.vol, 2)
            st.cd = 1

    def step_hang(self, st):
        if not self.has_ceiling(st.x, st.y):
            self.settle(st)
            return
        st.state = 'drop'
        st.vol = max(st.vol, 2)
        st.cd = 1

    def step_drop(self, st):
        ny = st.y - 1
        if ny < -H - 2:
            self.kill(st)
            return
        if self.blocked(st.x, ny):
            self.settle(st)
            return
        target = self.occ.get((st.x, ny))
        if target is not None:
            self.merge(st, target)
            return
        if self.occ.get((st.x, st.y)) is st:
            del self.occ[(st.x, st.y)]
        st.y = ny
        self.occ[(st.x, st.y)] = st
        st.o.transform.y = ny
        st.cd = 1
        if self.has_floor(st.x, st.y):
            self.settle(st)

    def step_run(self, st):
        ny = st.y - 1
        if self.blocked(st.x, ny):
            self.settle(st)
            return
        if st.vol < 1:
            st.state = 'still'
            st.vol = 0
            st.cd = CLK.sec(0.5)
            return
        target = self.occ.get((st.x, ny))
        if target is not None:
            self.merge(st, target)
            return
        st.o.transform.fg = mix(st.col, (40, 4, 10), 0.3)
        child = self.new_stain(st.x, ny, st.vol - 1, st.col, 'run', 0, st.life)
        st.state = 'still'
        st.vol = 0
        st.cd = CLK.sec(0.5)
        if child is not None:
            self.settle(child)
            if child.state == 'run':
                child.cd = CLK.sec(0.12)

    def step_pool(self, st):
        tx = st.x + st.dir * PX
        if st.vol < 1 or self.blocked(tx, st.y):
            st.state = 'still'
            st.vol = 0
            st.cd = CLK.sec(0.5)
            return
        target = self.occ.get((tx, st.y))
        if target is not None:
            self.merge(st, target)
            return
        child = self.new_stain(tx, st.y, st.vol - 1, st.col, 'pool', st.dir, st.life)
        st.state = 'still'
        st.vol = 0
        st.cd = CLK.sec(0.5)
        if child is not None:
            child.state = 'pool'
            if not self.has_floor(tx, st.y):
                child.state = 'drop'
                child.vol = max(child.vol, 2)
            child.cd = CLK.sec(0.09)

    # ------------------------------------------------------------ MOTION EFFECTS
    def stamp(self, cells, color, alpha=0.35, life=0.2, z=33, char='\u2588'):
        """a translucent one-shot shape that fades away; cells are world (x, y) integer cells"""
        if not cells or self.stamps >= STAMP_CAP:
            return None
        xs = [c[0] for c in cells]
        ys = [c[1] for c in cells]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        if (x1 - x0) > 80 or (y1 - y0) > 50:
            return None
        cells = set(cells)
        rows = [''.join(char if (x, y) in cells else ' ' for x in range(x0, x1 + 1)) for y in range(y1, y0 - 1, -1)]
        o = self.scene.obj().create('\n'.join(rows), x0, y1, fg=color, z=z, alpha=alpha)
        self.stamps += 1
        o.transform.fade(0, time=life, discard=True, callback=self.stamp_done)
        return o

    def stamp_done(self):
        self.stamps = max(0, self.stamps - 1)

    @staticmethod
    def line(x0, y0, x1, y1):
        n = max(1, int(max(abs(x1 - x0), abs(y1 - y0))))
        return [(int(round(x0 + (x1 - x0) * i / n)), int(round(y0 + (y1 - y0) * i / n))) for i in range(n + 1)]

    @staticmethod
    def streak(x0, y0, x1, y1):
        """tail (x0, y0) to head (x1, y1) as one text sprite: a bright head fading into a dim tail; returns (text, x, y)"""
        pts = Fx.line(x0, y0, x1, y1)
        n = len(pts)
        grid = {}
        for i, c in enumerate(pts):
            f = i / float(max(1, n - 1))
            grid[c] = '\u2588' if f > 0.72 else '\u2593' if f > 0.45 else '\u2592' if f > 0.2 else '\u2591'
        xs = [c[0] for c in grid]
        ys = [c[1] for c in grid]
        xa, xb, ya, yb = min(xs), max(xs), min(ys), max(ys)
        rows = [''.join(grid.get((x, y), ' ') for x in range(xa, xb + 1)) for y in range(yb, ya - 1, -1)]
        return '\n'.join(rows), xa, yb

    def region_cells(self, test, x0, x1, y0, y1):
        return [(x, y) for y in range(int(y0), int(y1) + 1) for x in range(int(x0), int(x1) + 1) if test(x, y)]

    def slash(self, test, box, color=(255, 255, 255), alpha=0.42, life=0.16, sight=None):
        x0, x1, y0, y1 = box
        if sight is not None:
            clear, wall = sight
            inner = test

            def test(cx, cy):
                return inner(cx, cy) and not wall(cx, cy) and clear(cx, cy)
        return self.stamp(self.region_cells(test, x0, x1, y0, y1), color, alpha, life, z=34)

    def swoosh(self, a0, b0, a1, b1, color, alpha=0.4, life=0.22, origin=None):
        """the area swept by a weapon (segment a0-b0 moved to a1-b1) as a translucent trail"""
        quad = [a0, b0, b1, a1]
        xs = [p[0] for p in quad]
        ys = [p[1] for p in quad]

        def inside(cx, cy):
            sign = 0
            for i in range(4):
                (px_, py_), (qx, qy) = quad[i], quad[(i + 1) % 4]
                cr = (qx - px_) * (cy - py_) - (qy - py_) * (cx - px_)
                if abs(cr) < 1e-9:
                    continue
                s = 1 if cr > 0 else -1
                if sign and s != sign:
                    return False
                sign = s
            return True
        cells = [c for c in self.region_cells(inside, min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1)]
        cells += self.line(a1[0], a1[1], b1[0], b1[1])
        if origin is not None:
            clear, wall = self.game.world.sight(origin[0], origin[1], (min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1))
            cells = [c for c in cells if not wall(c[0], c[1]) and clear(c[0], c[1])]
        return self.stamp(cells, color, alpha, life, z=34)

    def trail(self, a, b, color, alpha=0.4, life=0.1):
        cells = set()
        for dy in (-3, 0, 3):
            cells.update(self.line(a[0], a[1] + dy, b[0], b[1] + dy))
        return self.stamp(cells, color, alpha, life, z=8)

    def offset(self):
        if not self.shake_amt:
            return 0.0, 0.0
        return rnd(-1, 1) * self.shake_amt * 3.2, rnd(-1, 1) * self.shake_amt * 1.2

    def clear(self):
        for p in self.parts:
            p.o.discard()
        for st in self.stains:
            if st.o is not None:
                st.o.discard()
        self.occ = {}
        for item in self.texts + self.lights:
            item[0].discard()
        for r in self.rings:
            if r[5] is not None:
                r[5].discard()
        self.rings = []
        self.parts, self.stains, self.texts, self.lights = [], [], [], []
