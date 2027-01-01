import math
import random
import re

from .config import cfg, THEMES
from .data import MATERIALS, WEAPONS, LOOT_COMMON
from .gen import H, Level, Grid, SCALE
from . import term
from .util import CLK, rnd, rgb, mix, ASPECT, px, PX, ansi_fg, RESET, bresenham, world_only, screen_only

# ---------------------------------------------------------------- CONSTANTS
CW = 36
MAX_DEBRIS = (20, 45, 90)
MAX_CULL_CELLS = 24
SOFT_PROPS = ('lamp', 'antenna', 'sign')
GHOST_RANGE = 40
MAX_SPEED = 4.0
HARD_HIT = 1.2
MAX_SPIN = 4.0
ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')
FLAT = {'default': 0.75, 'turf': 0.8, 'bed': 0.92, 'glass': 0.9, 'strut': 0.9}
SHADES = {'default': (0.95, 0.72, 0.84, 0.62, 0.78, 0.9), 'turf': (0.8, 0.66, 0.72, 0.58), 'bed': (1.0, 0.85, 0.92), 'glass': (0.9,), 'strut': (0.9,)}
BED_ROW = H - 3 * SCALE - 1
LIGHT = (SCALE + 1) / 2.0

# prop textures are authored in PIXELS (one glyph = one 2-cell-wide pixel) and widened with px() when spawned
PROPS = {
    'crate': dict(text='██\n██', color='wood', hp=24, mat='wood', loot=True),
    'bigcrate': dict(text='███\n███\n███', color='wood', hp=48, mat='wood', loot=True),
    'barrel': dict(text='██\n██', rgb=(235, 70, 55), hp=16, mat='metal', explode=(6.5, 85)),
    'barrel_fuel': dict(text='██\n██\n██', rgb=(255, 210, 60), hp=22, mat='metal', explode=(9.0, 120)),
    'lamp': dict(text='█', rgb=(255, 240, 180), hp=3, mat='glass', light=(255, 235, 170)),
    'terminal': dict(text='██\n██', rgb=(60, 255, 200), hp=14, mat='metal', sparks=True),
    'antenna': dict(text='█\n█\n█\n█', color='metal', hp=6, mat='metal', sparks=True),
    'sign': dict(text='██\n█ ', color='hazard', hp=6, mat='metal', sparks=True),
    'exit': dict(text='██\n██\n██\n██\n██\n██', rgb=(80, 255, 140), hp=9999, mat='bed', light=(100, 255, 160)),
    'mine': dict(text='█', rgb=(255, 60, 60), hp=4, mat='metal', explode=(5.0, 85)),
}


ITEM_ART = {
    'medkit': (((255, 250, 250), (255, 80, 105)), ((255, 80, 105), (255, 250, 250))),
    'ammo': (((255, 150, 70), (255, 210, 90)), ((205, 150, 50), (255, 225, 110))),
    'armor': (((190, 235, 255), (130, 205, 255)), ((70, 140, 225), (95, 170, 240))),
    'grenade': (((175, 180, 195), (170, 255, 130)), ((80, 175, 75), (105, 205, 95))),
}
BOMB_INK = {
    'w': (255, 255, 255), 's': (190, 198, 215), 'k': (38, 38, 48), 'y': (255, 225, 40),
    'g': (110, 235, 70), 'd': (40, 130, 45), 'r': (255, 40, 40), 'o': (255, 150, 20), 'x': (115, 25, 30),
}


def bomb_sprite(rows):
    out = []
    for row in rows:
        out.append(''.join(ansi_fg(BOMB_INK[c]) + '\u2588' if c in BOMB_INK else ' ' for c in row) + RESET)
    return px('\n'.join(out))


def grenade_sprite(light):
    return bomb_sprite((' %sy' % light, 'gwd', 'kyk'))


def mine_sprite(light):
    return bomb_sprite((' %s ' % light, 'ykyk'))


ITEM_COLORS = {'medkit': (255, 90, 120), 'ammo': (255, 225, 90), 'armor': (140, 210, 255), 'grenade': (160, 255, 120)}


def item_sprite(kind):
    rows = []
    for row in ITEM_ART[kind]:
        rows.append(''.join(ansi_fg(c) + '\u2588' for c in row) + RESET)
    return px('\n'.join(rows))


def scaled(text):
    out = []
    for row in text.split('\n'):
        line = ''.join(ch * SCALE for ch in row)
        out.extend([line] * SCALE)
    return '\n'.join(out)


def even(x):
    """snap a world column to the pixel grid (pixels start on even columns)"""
    return int(math.floor(x / float(PX))) * PX


class World:
    def __init__(self, game):
        self.game = game
        self.scene = game.scene
        self.terrain = []
        self.props = []
        self.items = []
        self.pcells = {}
        self.pbounds = {}
        self.debris = []
        self.ghost_end = {}
        self.awake = {}
        self.ladders = []
        self.cutq = {}
        self.dirty = {}
        self.support_q = []
        self.disturbed = []
        self.ladder_chk = 0
        self.ladder_zone = None
        self.back = []
        self.theme = THEMES['neon']
        self.theme_name = 'neon'
        self.w = 0
        self.exit_x = 0
        self.exit_y = 0
        self.level = None
        self.tick = 0
        self.back_dims = (0, 0)
        self.fill = None

    # ------------------------------------------------------------ BUILD
    def clear(self):
        for o in list(self.scene.objs):
            o.discard()
        self.terrain, self.props, self.items, self.debris = [], [], [], []
        self.doors = []
        self.awake, self.ladders, self.cutq, self.dirty, self.support_q, self.back = {}, [], {}, {}, [], []
        self.disturbed = []
        self.ghost_end = {}
        self.ladder_chk, self.ladder_zone = 0, None

    def set_theme(self, name):
        self.theme_name = name if name in THEMES else 'neon'
        self.theme = THEMES[self.theme_name]
        self.art = term.ascii_art()

    def color(self, key):
        return self.theme.get(key, (200, 200, 200))

    def merge_row(self, row):
        out, cur = [], None
        for c in row:
            if c == ' ':
                if cur:
                    out.append(RESET)
                    cur = None
                out.append(c)
                continue
            if c[0] != cur:
                out.append(c[0])
                cur = c[0]
            out.append(c[1])
        if cur:
            out.append(RESET)
        return ''.join(out)

    def shade_text(self, mat, text, x, y, mode):
        base = self.color(MATERIALS[mat]['color'])
        shades = SHADES.get(mat, SHADES['default'])
        if mode == 1:
            shades = shades[:3]
        bx, by_ = (SCALE * 4, SCALE * 2) if mode == 1 else (SCALE, SCALE)
        codes = {}
        art = term.ascii_art()
        rows = []
        for ri, row in enumerate(text.split('\n')):
            cells = []
            for ci, ch in enumerate(row):
                if ch == ' ':
                    cells.append(ch)
                    continue
                bp, by = (int(x + ci) // PX) // bx, int(y + ri) // by_
                f = shades[(bp * 7 + by * 13 + (bp * by) % 5) % len(shades)]
                code = codes.get(f)
                if code is None:
                    code = codes[f] = ansi_fg(rgb(base, f))
                cells.append((code, (term.ART.get(mat) or term.ramp(f)) if art else ch))
            rows.append(self.merge_row(cells))
        return '\n'.join(rows)

    def reskin(self):
        self.art = term.ascii_art()
        mode = cfg['graphics']['ground']
        if mode == 0:
            return
        for o in self.terrain + self.debris:
            t = getattr(o, 'transform', None)
            mat = getattr(o, 'mat', None)
            if t is None or mat not in MATERIALS:
                continue
            plain = ''.join(c if c in ' \n' else '█' for c in ANSI_RE.sub('', t.vtext))
            t.text = self.shade_text(mat, plain, int(round(t.x)), int(round(t.y)), mode)

    def add_solid(self, mat, x, y, text, anchored=True):
        mode = cfg['graphics']['ground']
        fg = None
        if mode == 0:
            text = ANSI_RE.sub('', text)
            fg = rgb(self.color(MATERIALS[mat]['color']), FLAT.get(mat, FLAT['default']))
        elif '\x1b' not in text:
            text = self.shade_text(mat, text, x, y, mode)
        kw = dict(dynamic=False, z=0, friction=0.15)
        if fg is not None:
            kw['fg'] = fg
        if MATERIALS[mat].get('alpha'):
            kw['alpha'] = MATERIALS[mat]['alpha']
        o = self.scene.obj().create(text, x, y, **kw)
        o.tk, o.mat, o.anchored = 'solid', mat, anchored
        if mat == 'strut':
            o.physics.solid = False
        self.terrain.append(o)
        return o

    def build_grid(self, grid):
        # the generator works in cell columns; the world is built from pixels (PX columns each), so every
        # pair of columns becomes one "██" pixel and terrain is always a whole number of pixels wide
        def cellat(p, y):
            m = grid.get(p * PX, y)
            if m is None:
                for k in range(1, PX):
                    m = grid.get(p * PX + k, y)
                    if m is not None:
                        break
            return m

        mode = cfg['graphics']['ground']
        wp = (grid.w + PX - 1) // PX
        step = CW // PX
        for p0 in range(0, wp, step):
            p1 = min(wp, p0 + step)
            mats = {}
            for y in range(grid.h):
                for p in range(p0, p1):
                    m = cellat(p, y)
                    if m is not None:
                        mats.setdefault(m, []).append((p, y))
            parts = [(m, part) for m, found in mats.items() for part in self.pieces(found)]
            for m, cells in parts:
                chars = MATERIALS[m]['chars']
                xs = [c[0] for c in cells]
                ys = [c[1] for c in cells]
                mx, Mx, my, My = min(xs), max(xs), min(ys), max(ys)
                if mode == 0:
                    rows = [[' '] * (Mx - mx + 1) for _ in range(My - my + 1)]
                    for p, y in cells:
                        rows[y - my][p - mx] = chars[(p // SCALE * 7 + y // SCALE * 13) % len(chars)]
                    text = px('\n'.join(''.join(r) for r in rows))
                else:
                    base = self.color(MATERIALS[m]['color'])
                    shades = SHADES.get(m, SHADES['default'])
                    if mode == 1:
                        shades = shades[:3]
                    bx, by_ = (SCALE * 4, SCALE * 2) if mode == 1 else (SCALE, SCALE)
                    codes = {}
                    art = term.ascii_art()
                    rows = [[' '] * (Mx - mx + 1) for _ in range(My - my + 1)]
                    for p, y in cells:
                        bp, by = p // bx, y // by_
                        h = bp * 7 + by * 13 + (bp * by) % 5
                        if m == 'turf' and cellat(p, y - 1) is None:
                            f = 1.0
                        else:
                            f = shades[h % len(shades)]
                        code = codes.get(f)
                        if code is None:
                            code = codes[f] = ansi_fg(rgb(base, f))
                        rows[y - my][p - mx] = (code, (term.ART.get(m) or term.ramp(f)) if art else chars[h % len(chars)])
                    text = px('\n'.join(self.merge_row(r) for r in rows))
                self.add_solid(m, mx * PX, -my, text, True)

    @staticmethod
    def pieces(cells):
        left = set(cells)
        out = []
        while left:
            stack = [left.pop()]
            part = []
            while stack:
                x, y = stack.pop()
                part.append((x, y))
                for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if n in left:
                        left.remove(n)
                        stack.append(n)
            out.append(sorted(part, key=lambda c: (c[1], c[0])))
        return out

    def build_level(self, lvl):
        self.level = lvl
        self.w = (lvl.w + PX - 1) // PX * PX
        self.set_theme(lvl.theme)
        self.build_grid(lvl.grid)
        self.build_edge_walls()
        for lx, y0, y1 in lvl.ladders:
            self.add_ladder(lx - PX * 3 // 2, y0, y1)
        for p in lvl.props:
            self.add_prop_row(p['kind'], p['x'], p['row'], loot=p.get('loot'))
        for sg in getattr(lvl, 'signs', []):
            self.add_sign(sg['x'], sg['row'], sg['title'], sg['lines'])
        for d in getattr(lvl, 'doors', []):
            self.add_door(d['x'], -d['row'], d['w'], d['h'], d['lever'])
        self.exit_x, self.exit_y = lvl.exit[0], -lvl.exit[1]
        self.build_backdrop()
        self.apply_lighting()

    def build_edge_walls(self):
        right = max((o.physics.bounds()[1] for o in self.terrain if getattr(o, 'mat', None) == 'bed' and o.physics.bounds()), default=self.w - 1)
        text = px('\n'.join(['█' * 4] * 600))
        self.add_solid('bed', 0, 600, text, True)
        self.add_solid('bed', right - 2 * 4 + 1, 600, text, True)

    def apply_lighting(self):
        self.scene.ambient = 0.62 if cfg['graphics']['lighting'] else 1.0
        self.scene.bgcolor = self.theme['sky']
        alive = getattr(self.fill, 'transform', None) is not None
        if cfg['graphics']['lighting'] and not alive:
            self.fill = self.scene.obj().create(' ', 0, 0, light={'radius': 10 ** 7, 'mix': 0, 'shadows': False, 'affect': screen_only})
            self.fill.noshare = True
        elif not cfg['graphics']['lighting'] and alive:
            self.fill.discard()

    def build_backdrop(self):
        for o in self.back:
            o.discard()
        self.back = []
        sc = self.scene
        self.back_dims = (sc.view.width, sc.view.height)
        if not cfg['graphics']['parallax']:
            return
        rng = random.Random(self.level.seed if self.level else 1)
        far = self.theme['far']
        layers = ((0.04, 0, 'stars'), (0.22, 0.55, 'sky'), (0.45, 0.8, 'sky'))
        for f, br, kind in layers:
            width = max(210, sc.view.width // PX + 40)
            if kind == 'stars':
                rows = []
                for _ in range(max(26, sc.view.height + 4)):
                    rows.append(''.join('█' if rng.random() < 0.02 else ' ' for _ in range(width)))
                art, col, z = px('\n'.join(rows)), rgb(self.theme['accent'], 0.8), -50
            else:
                heights = []
                x = 0
                while x < width:
                    bw = rng.randint(3, 7) * SCALE
                    bh = rng.randint(3, 14 if f < 0.4 else 9) * SCALE
                    heights += [bh] * bw
                    x += bw
                for i in range(1, 9):
                    heights[width - i] = heights[0]
                top = max(heights)
                rows = []
                for r in range(top):
                    rows.append(''.join(('█' if r >= top - h else ' ') for h in heights[:width]))
                rows += ['█' * width] * max(60, sc.view.height * 2)
                art, col, z = px('\n'.join(rows)), rgb(far, 0.55 + br * 0.45), -40 + int(f * 10)
            if cfg['graphics']['lighting']:
                col = mix(self.theme['sky'], col, 0.62)
            tile = width * PX
            for k in range(2):
                o = self.scene.obj().create(art, 0, 0, fg=col, z=z, alpha=0.45) if kind == 'stars' else self.scene.obj().create(art, 0, 0, fg=col, z=z)
                o.par = (f, 0 if kind == 'stars' else 1, tile, k)
                o.noshare = o.unlit = True
                self.back.append(o)

    def update_backdrop(self):
        sc = self.scene
        if self.back and (sc.view.width, sc.view.height) != self.back_dims and (sc.view.width > self.back_dims[0] or sc.view.height > self.back_dims[1]):
            self.build_backdrop()
        camx, camy = sc.camera.transform.x, sc.camera.transform.y
        for o in self.back:
            f, ground, tile, k = o.par
            t = o.transform
            t.x = camx - sc.iround((f * camx) % tile) + k * tile - 10
            if ground:
                t.y = sc.iround(max(camy - sc.view.height * 0.55 - 6, -(H - 8)))
            else:
                t.y = camy

    def add_door(self, x, y, w, h, lever, opened=False):
        d = dict(x=even(x), y=y, w=w, h=h, lever=list(lever), open=opened, cur=0 if opened else h, obj=None, lv=[], tick=0)
        self.doors.append(d)
        self.draw_door(d)
        for i in (0, 2):
            d['lv'].append(None)
        self.draw_levers(d)
        return d

    def draw_door(self, d):
        if d['obj'] is not None:
            if d['obj'] in self.terrain:
                self.terrain.remove(d['obj'])
            if getattr(d['obj'], 'transform', None) is not None:
                d['obj'].discard()
            d['obj'] = None
        if d['cur'] > 0:
            text = '\n'.join(['█' * d['w']] * d['cur'])
            d['obj'] = self.add_solid('door', d['x'], d['y'], text, True)

    def draw_levers(self, d):
        for i in (0, 2):
            old = d['lv'][i // 2]
            if old is not None and getattr(old, 'transform', None) is not None:
                old.discard()
            lx, ly = d['lever'][i], d['lever'][i + 1]
            col = (90, 255, 130) if d['open'] else (255, 90, 80)
            o = self.scene.obj().create(px(scaled('╱\n█' if d['open'] else '╲\n█')), even(lx), -ly + 4, fg=col, z=4)
            o.tk = 'lever'
            d['lv'][i // 2] = o

    def lever_near(self, cx, cy):
        for d in self.doors:
            for i in (0, 2):
                if abs(d['lever'][i] - cx) < 8 and abs(2 - d['lever'][i + 1] - cy) < 8:
                    return d
        return None

    def toggle_door(self, d):
        d['open'] = not d['open']
        self.draw_levers(d)
        self.game.sfx.play('door', 0.8, at=(d['x'], d['y']))

    def update_doors(self):
        for d in self.doors:
            goal = 0 if d['open'] else d['h']
            if d['cur'] == goal:
                continue
            d['tick'] += 1
            if d['tick'] % 2:
                continue
            if goal > d['cur']:
                top, bot = d['x'] - 2, d['x'] + d['w'] + 2
                low, high = d['y'] - d['h'] - 1, d['y'] + 1
                if any(not f.dead and top <= f.center()[0] <= bot and low <= f.center()[1] <= high for f in self.game.fighters):
                    continue
            d['cur'] += 1 if goal > d['cur'] else -1
            self.draw_door(d)

    def add_ladder(self, x, y0, y1):
        ht = y1 - y0 + 1
        x = even(x)
        rows = ['█ █' if (i // SCALE) % 2 == 0 else '███' for i in range(ht)]
        o = self.scene.obj().create(px('\n'.join(rows)), x, -y0, fg=self.color('metal'), z=2)
        self.ladders.append((x + PX * 3 // 2, -y1, -y0, o))

    def mark_ladders(self, x0, x1, y0, y1):
        z = self.ladder_zone
        self.ladder_zone = (x0, x1, y0, y1) if z is None else (min(z[0], x0), max(z[1], x1), min(z[2], y0), max(z[3], y1))
        self.ladder_chk = self.tick + 40

    def check_ladders(self):
        z, self.ladder_zone, self.ladder_chk = self.ladder_zone, None, 0
        if z is None:
            return
        pad = PX * 7
        for rec in list(self.ladders):
            lx, ylo, yhi, o = rec
            if getattr(o, 'transform', None) is None:
                self.ladders.remove(rec)
                continue
            if lx < z[0] - 80 or lx > z[1] + 80 or yhi < z[2] - 80 or ylo > z[3] + 80:
                continue
            lo = ylo + SCALE * 3
            held = False
            for t in self.objs_in(lx - pad, lx + pad, lo, yhi + 2):
                if getattr(t, 'tk', None) != 'solid' or t.physics.dynamic or t.mat == 'bed':
                    continue
                for cx, cy in t.physics.getpixels():
                    if abs(cx - lx) <= pad and lo <= cy <= yhi + 2:
                        held = True
                        break
                if held:
                    break
            if held:
                continue
            self.ladders.remove(rec)
            col = self.color('metal')
            for k in range(4):
                self.game.fx.dust(lx, ylo + (yhi - ylo) * k / 3.0, col, 3)
            self.game.sfx.play('collapse', 0.4, at=(lx, (ylo + yhi) / 2))
            o.discard()

    def ladder_at(self, x, y, pad=9):
        for lx, y0, y1, _ in self.ladders:
            if abs(lx - x) <= pad and y0 - 1 <= y <= y1 + 1:
                return (lx, y0, y1)
        return None

    # ------------------------------------------------------------ PROPS AND ITEMS
    def add_sign(self, cx, row, title, lines):
        """a framed board painted on the back wall: no physics, behind props and fighters"""
        names = {a: cfg.label(a) for a in cfg['controls']}
        body = []
        for ln in lines:
            try:
                body.append(ln.format(**names))
            except (KeyError, IndexError):
                body.append(ln)
        w = max([len(l) for l in body] + [len(title) + 2]) + 4
        top = '\u250c\u2500 %s %s\u2510' % (title, '\u2500' * (w - len(title) - 5))
        rows = [top] + ['\u2502 %s \u2502' % l.ljust(w - 4) for l in body] + ['\u2514' + '\u2500' * (w - 2) + '\u2518']
        o = self.scene.obj().create('\n'.join(rows), int(cx) - w // 2, len(rows) - row, fg=(215, 190, 110), z=1)
        return o

    def add_prop_row(self, kind, x, row, **kw):
        spec = PROPS[kind]
        h = (spec['text'].count('\n') + 1) * SCALE
        return self.add_prop(kind, x, h - row, **kw)

    def add_prop(self, kind, x, y, hp=None, loot=None, dynamic=False):
        spec = PROPS[kind]
        col = spec['rgb'] if 'rgb' in spec else self.color(spec['color'])
        text = mine_sprite('r') if kind == 'mine' else px(scaled(spec['text']))
        o = self.scene.obj().create(text, even(x), y, dynamic=dynamic, fg=col, z=3, friction=0.4, bounciness=0.1)
        o.tk, o.pk, o.hp, o.loot, o.mat = 'prop', kind, hp if hp is not None else spec['hp'] * SCALE, loot, spec['mat']
        if 'light' in spec and cfg['graphics']['lighting'] and kind != 'exit':
            o.set('light', light={'color': spec['light'], 'radius': 13 * LIGHT, 'shadows': False, 'alpha': 0.8, 'affect': world_only})
        if kind == 'exit' and cfg['graphics']['lighting']:
            o.set('light', light={'color': spec['light'], 'radius': 22 * LIGHT, 'shadows': False, 'alpha': 0.9, 'affect': world_only})
        if kind != 'exit':
            o.physics.solid = kind not in SOFT_PROPS or dynamic
        self.props.append(o)
        return o

    def add_item(self, kind, x, y, wid=None, ammo=None, vx=0.0, vy=0.0, reserve=None):
        if kind == 'weapon':
            text, col = (WEAPONS[wid].get('sprite') or px('██')) if wid in WEAPONS else px('██'), (255, 255, 255)
            col = WEAPONS[wid].get('color', (255, 240, 160)) if wid in WEAPONS else col
            text = text.replace('\n', '')
        else:
            text, col = item_sprite(kind), ITEM_COLORS[kind]
        kw = dict(fg=col) if kind == 'weapon' else {}
        o = self.scene.obj().create(text, x, y, dynamic=True, z=8, friction=0.3, bounciness=0.35, **kw)
        o.tk, o.ik, o.wid, o.ammo, o.reserve = 'item', kind, wid, ammo, reserve
        o.physics.xvel, o.physics.yvel = vx * o.physics.mass, vy * o.physics.mass
        self.items.append(o)
        self.awake[o] = 0
        return o

    def spawn_loot(self, kind, x, y):
        if kind == 'weapon':
            self.add_item('weapon', x, y, wid=random.choice(LOOT_COMMON + ['revolver', 'plasma']))
        elif kind:
            self.add_item(kind, x, y)

    def nearest_item(self, x, y, reach=5, skip=None):
        best, bd = None, 1e9
        for o in self.items:
            if getattr(o, 'transform', None) is None:
                continue
            ox, oy = o.transform.center()
            d = math.hypot(max(0.0, abs(ox - x) - 2.0), max(0.0, abs(oy - y) - 6.0) * 1.5)
            if d < reach and d < bd and (skip is None or not skip(o)):
                best, bd = o, d
        return best

    def walled_off(self, x0, y0, x1, y1):
        pts = bresenham(int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1)))
        for px, py in pts[1:-1]:
            for o in self.scene._broad.near(px, px, py, py):
                if getattr(o, 'tk', None) == 'solid' and o.physics.solid and not o.physics.phantom and (px, py) in o.physics.getpixels():
                    return True
        return False

    def item_color(self, o):
        if o.ik == 'weapon':
            return WEAPONS[o.wid].get('color', (255, 240, 160)) if o.wid in WEAPONS else (255, 240, 160)
        return ITEM_COLORS.get(o.ik, (255, 255, 255))

    def item_fx(self):
        cx = self.game.camera_center()[0]
        reach = self.scene.view.width * 0.7
        fx = self.game.fx
        for o in self.items:
            t = getattr(o, 'transform', None)
            if t is None or abs(t.x - cx) > reach or random.random() > (0.75 if o.ik == 'weapon' else 0.4):
                continue
            x, y, hw, hh = t.extent()
            fx.item_glow(o.ik, x, y + 1, self.item_color(o), hw)

    def remove_item(self, o):
        if o in self.items:
            self.items.remove(o)
        self.awake.pop(o, None)
        if getattr(o, 'transform', None) is not None:
            o.discard()

    # ------------------------------------------------------------ QUERY
    def cell_obj(self, cx, cy, skip=None):
        for o in self.scene._broad.near(cx, cx, cy, cy, skip):
            if getattr(o, 'tk', None) == 'hitbox':
                continue                      # the invisible collision box of a humanoid is not something to hit
            ph = getattr(o, 'physics', None)
            if ph is not None and not ph.phantom and (cx, cy) in ph.getpixels():
                return o
        o = self.pcells.get((cx, cy))
        if o is not None and o is not skip and getattr(o, 'physics', None) is not None and o.physics.phantom:
            return o                          # a limb of a standing humanoid (weightless, so not in the broadphase)
        return None

    def build_part_cache(self, fighters):
        cells, bounds = {}, {}
        for f in fighters:
            if f.dead or f.fig is None or not f.box_on:
                continue
            for n, o in f.fig.parts.items():
                if n in f.severed or getattr(o, 'physics', None) is None:
                    continue
                pix = o.physics.getpixels()
                if not pix:
                    continue
                xs = [x for x, y in pix]
                ys = [y for x, y in pix]
                bounds[o] = (min(xs), max(xs), min(ys), max(ys))
                for c in pix:
                    cells[c] = o
        self.pcells, self.pbounds = cells, bounds

    def loose_pile(self, o):
        tk = getattr(o, 'tk', None)
        if tk == 'gib' or tk in ('item', 'prop') and getattr(o, 'stood', False):
            return [o]
        info = self.game.part_map.get(o)
        if info is not None and info[0].dead:
            return info[0].body_objs()
        return None

    def supported(self, objs, seen=None):
        """is any of these objects (taken as one body) resting on something that is not moving itself?"""
        own = set(objs)
        seen = set() if seen is None else seen
        seen.update(own)
        cells = set()
        for o in own:
            cells.update(o.physics.getpixels())
        for cx, cy in cells:
            if (cx, cy - 1) in cells:
                continue
            for o in self.scene._broad.near(cx, cx, cy - 1, cy - 1):
                ph = getattr(o, 'physics', None)
                if o in seen or ph is None or getattr(o, 'tk', None) == 'hitbox' or ph.phantom or ph.dynamic or not ph.solid:
                    continue
                if (cx, cy - 1) in ph.getpixels():
                    pile = self.loose_pile(o)
                    if pile is None or self.supported(pile, seen):
                        return True
        return False

    @staticmethod
    def clusters(objs):
        groups = []
        for o in objs:
            cells = set(o.physics.getpixels())
            reach = {(x + dx, y + dy) for x, y in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
            members = [o]
            for g in [g for g in groups if g[1] & reach]:
                groups.remove(g)
                members += g[0]
                cells |= g[1]
            groups.append((members, cells))
        return [g[0] for g in groups]

    def body_supported(self, objs):
        return all(self.supported(group) for group in self.clusters(objs))

    def drop_unsupported(self):
        """wake sleeping props and items whose support has gone. Only those that have rested on something before:
        level decorations that were placed hanging in the air stay where they are."""
        for o in self.props + self.items:
            if getattr(o, 'physics', None) is None or o.physics.dynamic or getattr(o, 'pk', None) == 'exit':
                continue
            if self.supported([o]):
                o.stood = True
            elif getattr(o, 'stood', False):
                self.wake_prop(o)

    def terrain_at(self, cx, cy):
        for o in self.scene._broad.near(cx, cx, cy, cy):
            if getattr(o, 'tk', None) in ('solid', 'debris', 'prop'):
                ph = o.physics
                if ph.solid and not ph.phantom and (cx, cy) in ph.getpixels():
                    return True
        return False

    def wall_at(self, x, y):
        return any((x, y) in s for s in self.wall_sets(x, x, y, y))

    def wall_sets(self, x0, x1, y0, y1, kinds=('solid', 'debris')):
        sets = []
        for o in self.scene._broad.near(int(x0) - 1, int(x1) + 1, int(y0) - 1, int(y1) + 1):
            if getattr(o, 'tk', None) in kinds:
                ph = o.physics
                if ph.solid and not ph.phantom:
                    sets.append(ph.getpixels())
        return sets

    def sight(self, ox, oy, box):
        sets = self.wall_sets(*box)
        cache = {}
        start = (int(round(ox)), int(round(oy)))

        def wall(x, y):
            for s in sets:
                if (x, y) in s:
                    return True
            return False

        def clear(x, y):
            key = (x, y)
            r = cache.get(key)
            if r is None:
                r = True
                if sets:
                    dx, dy = x - ox, y - oy
                    n = int(max(abs(dx), abs(dy)) * 2) + 1
                    last = None
                    for i in range(1, n):
                        c = (int(round(ox + dx * i / n)), int(round(oy + dy * i / n)))
                        if c == last or c == start or c == key:
                            continue
                        last = c
                        if wall(c[0], c[1]):
                            r = False
                            break
                cache[key] = r
            return r
        return clear, wall

    def clear_point(self, x0, y0, x1, y1):
        sets = self.wall_sets(min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1), ('solid', 'debris', 'prop'))
        if not sets:
            return x1, y1
        n = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        lx, ly = x0, y0
        for i in range(1, n + 1):
            x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
            c = (int(round(x)), int(round(y)))
            for s in sets:
                if c in s:
                    return lx, ly
            lx, ly = x, y
        return x1, y1

    def solid_at(self, cx, cy):
        return self.cell_obj(cx, cy) is not None

    def ground_below(self, x, y, limit=70):
        yy = int(y)
        for _ in range(limit):
            if self.solid_at(int(x), yy):
                return yy
            yy -= 1
        return None

    def objs_in(self, x0, x1, y0, y1):
        res = list(self.scene._broad.near(int(x0), int(x1), int(y0), int(y1)))
        for o, b in self.pbounds.items():
            if not (b[1] < x0 or b[0] > x1 or b[3] < y0 or b[2] > y1) and o not in res:
                res.append(o)
        return res

    # ------------------------------------------------------------ DESTRUCTION
    def cut(self, x, y, r, power=1.0, hard=False):
        if not hard:
            power *= (0.0, 0.6, 1.0, 1.5)[cfg['gameplay']['destruction']]
            if power <= 0:
                return False
        reach = int(r * 2.2) + 2
        did = False
        for o in self.objs_in(x - reach, x + reach, y - reach, y + reach):
            tk = getattr(o, 'tk', None)
            if tk in ('solid', 'debris'):
                tough = MATERIALS[o.mat]['tough']
                if tough <= 0:
                    continue
                reff = r * tough * power
                if reff < 0.7:
                    continue
                self.cutq.setdefault(o, []).append((int(round(x)), int(round(y)), reff))
                did = True
        return did

    def fix_pairs(self, o):
        """terrain is made of 2-cell pixels: a cut must never leave half a pixel (a lone '█') behind"""
        try:
            pix = o.physics.getpixels()
            lone = [(x, y) for x, y in pix if ((x + 1) if x % PX == 0 else (x - 1), y) not in pix]
            if not lone:
                return False
            cells = []
            for x, y in lone:
                cells.extend(o.transform._world_to_rtext_all(x, y))
            return o.transform._clear(cells)
        except Exception:
            return False

    def flush_cuts(self):
        if not self.cutq:
            return
        q, self.cutq = self.cutq, {}
        for o, pts in q.items():
            if getattr(o, 'transform', None) is None:
                continue
            groups = {}
            for x, y, r in pts:
                groups.setdefault(round(r * 2) / 2, []).append((x, y))
            changed = False
            for r, plist in groups.items():
                changed = o.transform.cutpoints(plist, max(1, r)) or changed
            if changed and o.mat != 'bed' and o.tk == 'solid' and not o.transform.rotation and int(round(o.transform.x)) % PX == 0:
                self.fix_pairs(o)
            if changed:
                self.mark_ladders(min(p_[0] for p_ in pts) - 8, max(p_[0] for p_ in pts) + 8, min(p_[1] for p_ in pts) - 8, max(p_[1] for p_ in pts) + 8)
                big = max(groups) >= 1.5
                if big:
                    rr = int(max(groups)) + 3
                    xs = [p_[0] for p_ in pts]
                    ys = [p_[1] for p_ in pts]
                    self.support_q.append((min(xs) - rr, max(xs) + rr, min(ys) - rr, max(ys) + rr))
                    self.wake_bodies(min(xs) - rr, max(xs) + rr, min(ys) - rr, max(ys) + rr + 1)
                if o not in self.dirty:
                    self.dirty[o] = self.tick + (0 if big else 8)
                elif big:
                    self.dirty[o] = min(self.dirty[o], self.tick)
        self.process_dirty(2)

    def process_dirty(self, limit=2):
        done = 0
        for o in list(self.dirty):
            if getattr(o, 'transform', None) is None:
                self.dirty.pop(o, None)
                continue
            if self.dirty[o] > self.tick or done >= limit:
                continue
            self.dirty.pop(o)
            done += 1
            if not o.physics.getpixels():
                self.discard_solid(o)
                continue
            o.transform.split(lambda parts, parent=o: self.on_split(parts, parent), diagonal=False)
        if self.support_q and done < 3:
            self.support_pass()

    def discard_solid(self, o):
        if o in self.terrain:
            self.terrain.remove(o)
        self.disturb(o.physics.bounds())
        o.discard()

    def disturb(self, box, structural=True):
        if box:
            self.disturbed.append((box, structural))

    def apart(self, o):
        return not getattr(o, 'checked', False) and not self.joined(o.physics.getpixels(), o.physics.bounds())

    @staticmethod
    def joined(cells, box):
        if not cells:
            return True
        x0, x1, y0, y1 = box
        if len(cells) == (x1 - x0 + 1) * (y1 - y0 + 1):
            return True
        span = x1 - x0 + 3
        left = {y * span + x for x, y in cells}
        stack = [left.pop()]
        while stack:
            k = stack.pop()
            for n in (k + 1, k - 1, k + span, k - span):
                if n in left:
                    left.remove(n)
                    stack.append(n)
        return not left

    def wake_resting(self):
        entries, self.disturbed = self.disturbed, []
        if not entries:
            return
        boxes = [b for b, _ in entries]
        x0 = min(b[0] for b in boxes)
        x1 = max(b[1] for b in boxes)
        y0 = min(b[2] for b in boxes)
        y1 = max(b[3] for b in boxes)
        self.support_q.extend(b for b, structural in entries if structural)

        def resting(o):
            ph = getattr(o, 'physics', None)
            b = ph.bounds() if ph is not None else None
            if b is None or b[1] < x0 - 1 or b[0] > x1 + 1 or b[3] < y0 or b[2] > y1 + 2:
                return False
            return any(b[1] >= q[0] and b[0] <= q[1] and q[2] <= b[2] <= q[3] + 2 for q in boxes)

        for o in self.props + self.items:
            if getattr(o, 'physics', None) is not None and not o.physics.dynamic and getattr(o, 'pk', None) != 'exit' and resting(o) and not self.supported([o]):
                self.wake_prop(o)
        for f in self.game.fighters:
            if f.dead and f.asleep_body and f.can_fall and any(resting(p) for p in f.body_objs()):
                f.wake_body()
        for g in list(self.game.gibs_still):
            if resting(g):
                self.game.wake_gib(g)

    def on_split(self, parts, parent):
        mat = getattr(parent, 'mat', 'rock')
        loose = getattr(parent, 'tk', None) == 'debris'
        vx = vy = 0.0
        if loose and getattr(parent, 'physics', None) is not None:
            vx, vy = parent.physics.xvel / parent.physics.mass, parent.physics.yvel / parent.physics.mass
        if parent in self.terrain:
            self.terrain.remove(parent)
        if parent in self.debris:
            self.debris.remove(parent)
        self.awake.pop(parent, None)
        bb = None
        for p in parts:
            if getattr(p, 'transform', None) is None:
                continue
            p.tk, p.mat, p.anchored = 'solid', mat, True
            n = len(p.physics.getpixels())
            if n < 4:
                t = p.transform
                self.game.fx.dust(t.x + 1, t.y - 1, self.color(MATERIALS[mat]['color']), 2)
                p.discard()
                continue
            if loose:
                self.make_debris(p)
                p.physics.xvel, p.physics.yvel = vx * p.physics.mass, vy * p.physics.mass
                continue
            if mat == 'strut':
                p.physics.solid = False
            self.terrain.append(p)
            e = p.physics.bounds()
            if e:
                bb = e if bb is None else (min(bb[0], e[0]), max(bb[1], e[1]), min(bb[2], e[2]), max(bb[3], e[3]))
        if bb:
            self.support_q.append(bb)

    def support_pass(self):
        q, self.support_q = self.support_q, []
        x0 = min(b[0] for b in q) - 3
        x1 = max(b[1] for b in q) + 3
        y0 = min(b[2] for b in q) - 3
        y1 = max(b[3] for b in q) + 3
        R = (x0 - 12, x1 + 12, y0 - 12, y1 + 12)
        objs = []
        for grow in range(3):
            objs = [o for o in self.objs_in(*R) if getattr(o, 'tk', None) == 'solid' and not o.physics.dynamic and o.mat != 'door']
            found = set(objs)
            for o in self.terrain:
                if o.mat != 'strut' or o in found or getattr(o, 'physics', None) is None or o.physics.dynamic:
                    continue
                b = o.physics.bounds()
                if b and not (b[1] < R[0] or b[0] > R[1] or b[3] < R[2] or b[2] > R[3]):
                    objs.append(o)
            nr = list(R)
            for o in objs:
                b = o.physics.bounds()
                if o.mat == 'bed' or b[2] <= -BED_ROW or b[1] - b[0] > 90:
                    continue
                nr = [min(nr[0], b[0] - 1), max(nr[1], b[1] + 1), min(nr[2], b[2] - 1), max(nr[3], b[3] + 1)]
            if tuple(nr) == R or grow == 2:
                break
            R = tuple(nr)
        if not objs:
            return
        broken = [o for o in objs if o.mat != 'bed' and self.apart(o)]
        if broken:
            for o in broken:
                o.checked = True
                o.transform.split(lambda parts, parent=o: self.on_split(parts, parent), diagonal=False)
            self.support_q.extend(q)
            return
        cells = {}
        boxes = {}
        for o in objs:
            cells[o] = o.physics.getpixels()
            boxes[o] = o.physics.bounds()
        anchored = set()
        for o in objs:
            b = boxes[o]
            if o.mat == 'bed' or b[2] <= -BED_ROW or b[0] < R[0] or b[1] > R[1] or b[2] < R[2] or b[3] > R[3]:
                anchored.add(o)
        frontier = list(anchored)
        rest = [o for o in objs if o not in anchored]
        while frontier and rest:
            a = frontier.pop()
            ac = cells[a]
            ab = boxes[a]
            for o in list(rest):
                b = boxes[o]
                if b[1] < ab[0] - 1 or b[0] > ab[1] + 1 or b[3] < ab[2] - 1 or b[2] > ab[3] + 1:
                    continue
                oc = cells[o]
                small, big = (oc, ac) if len(oc) < len(ac) else (ac, oc)
                touch = False
                for (cx, cy) in small:
                    if (cx + 1, cy) in big or (cx - 1, cy) in big or (cx, cy + 1) in big or (cx, cy - 1) in big:
                        touch = True
                        break
                if touch:
                    rest.remove(o)
                    frontier.append(o)
        fall = [o for o in rest if not (boxes[o][1] < x0 - 4 or boxes[o][0] > x1 + 4 or boxes[o][3] < y0 - 4 or boxes[o][2] > y1 + 4)]
        seen = set(fall)
        stack = list(fall)
        while stack:
            a = stack.pop()
            ac, ab = cells[a], boxes[a]
            for o in rest:
                if o in seen:
                    continue
                b = boxes[o]
                if b[1] < ab[0] - 1 or b[0] > ab[1] + 1 or b[3] < ab[2] - 1 or b[2] > ab[3] + 1:
                    continue
                oc = cells[o]
                small, big = (oc, ac) if len(oc) < len(ac) else (ac, oc)
                if any((cx + 1, cy) in big or (cx - 1, cy) in big or (cx, cy + 1) in big or (cx, cy - 1) in big for cx, cy in small):
                    seen.add(o)
                    stack.append(o)
        for o in seen:
            self.make_debris(o)
        if seen:
            self.mark_ladders(*R)
            self.game.sfx.play('collapse', 0.7, at=(x0, y0))

    def ghost_fighters(self, o):
        b = o.physics.bounds()
        if not b:
            return
        cx, cy = (b[0] + b[1]) / 2.0, (b[2] + b[3]) / 2.0
        rx, ry = (b[1] - b[0]) / 2.0 + GHOST_RANGE, (b[3] - b[2]) / 2.0 + GHOST_RANGE
        held = []
        ph = o.physics
        for part in self.game.part_map:
            t = getattr(part, 'transform', None)
            if t is not None and abs(t.x - cx) < rx and abs(t.y - cy) < ry:
                ph.ghost(part)
                held.append(part)
        if held:
            o.ghosted = held
            self.ghost_end[o] = self.tick + CLK.sec(1.5)

    def release_ghosts(self):
        now = self.tick
        for o, until in list(self.ghost_end.items()):
            if until > now and getattr(o, 'transform', None) is not None:
                continue
            self.ghost_end.pop(o, None)
            if getattr(o, 'transform', None) is None:
                continue
            for part in getattr(o, 'ghosted', ()):
                o.physics.unghost(part)
            o.ghosted = ()

    def make_debris(self, o):
        o.anchored = False
        self.disturb(o.physics.bounds())
        o.tk = 'debris'
        if o in self.terrain:
            self.terrain.remove(o)
        o.physics.dynamic = True
        o.physics.bounciness = 0.12
        o.physics.solid = True
        self.debris.append(o)
        self.awake[o] = 0
        self.ghost_fighters(o)
        cap = MAX_DEBRIS[cfg['graphics']['debris']]
        while len(self.debris) > cap:
            old = next((d for d in self.debris if d is not o and (getattr(d, 'transform', None) is None or len(d.physics.getpixels()) <= MAX_CULL_CELLS)), None)
            if old is None:
                break
            self.debris.remove(old)
            if getattr(old, 'transform', None) is not None:
                t = old.transform
                self.game.fx.dust(t.x, t.y, self.color(MATERIALS[old.mat]['color']), 3)
                self.awake.pop(old, None)
                old.discard()

    def steady(self, o, p):
        m = max(1.0, p.mass)
        t = o.transform
        pose = (round(t.x, 2), round(t.y, 2), round(t.rotation, 1))
        speed = math.hypot(p.xvel, p.yvel) / m
        if speed > 0.4 and pose == getattr(o, 'rest_pose', None):
            p.xvel = p.yvel = p.avel = 0
            return
        o.rest_pose = pose
        if speed > MAX_SPEED:
            k = MAX_SPEED / speed
            p.xvel *= k
            p.yvel *= k
        if abs(p.avel) / m > MAX_SPIN:
            p.avel = MAX_SPIN * m * (1 if p.avel > 0 else -1)

    def wake_prop(self, o):
        if not o.physics.dynamic:
            o.last_v = (0.0, 0.0)
            self.disturb(o.physics.bounds(), False)
        o.physics.dynamic = True
        if getattr(o, 'pk', None) in SOFT_PROPS:
            o.physics.solid = True
        self.awake[o] = 0

    def wake_area(self, x, y, r):
        for lst in (self.props, self.items, self.debris):
            for o in lst:
                if getattr(o, 'transform', None) is None:
                    continue
                t = o.transform
                if abs(t.x - x) < r and abs(t.y - y) < r * 0.7:
                    if not o.physics.dynamic and getattr(o, 'pk', None) != 'exit':
                        self.wake_prop(o)
        for f in self.game.fighters:
            if f.dead and f.asleep_body:
                t = f.root.transform
                if abs(t.x - x) < r and abs(t.y - y) < r * 0.7:
                    f.wake_body()
        for g in list(self.game.gibs_still):
            if getattr(g, 'transform', None) is None:
                continue
            t = g.transform
            if abs(t.x - x) < r and abs(t.y - y) < r * 0.7:
                self.game.wake_gib(g)

    def add_debris_text(self, mat, x, y, text, vx=0, vy=0):
        o = self.add_solid(mat, x, y, text, False)
        self.terrain.remove(o)
        self.make_debris(o)
        o.physics.xvel, o.physics.yvel = vx * o.physics.mass, vy * o.physics.mass
        return o

    # ------------------------------------------------------------ PROP DAMAGE
    def damage_prop(self, o, dmg, x=None, y=None, cut=1.0):
        spec = PROPS.get(o.pk)
        if spec is None or o.pk == 'exit' or getattr(o, 'transform', None) is None:
            return
        o.hp -= dmg
        t = o.transform
        fx = self.game.fx
        mat = spec['mat']
        if x is not None:
            fx.sparks(x, y, (255, 220, 120) if mat == 'metal' else (200, 150, 90), 3)
            if mat == 'wood' and o.hp > 0:
                o.transform.cut(int(x), int(y), 1)
        if o.pk == 'mine' or spec.get('explode'):
            if o.hp <= 0:
                self.destroy_prop(o)
            return
        if o.hp <= 0:
            self.destroy_prop(o)
        else:
            if o.physics.dynamic is False and mat != 'bed':
                self.awake[o] = 0

    def wake_bodies(self, x0, x1, y0, y1):
        game = self.game

        def touches(o):
            ph = getattr(o, 'physics', None)
            b = ph.bounds() if ph is not None else None
            return b is not None and not (b[1] < x0 or b[0] > x1 or b[3] < y0 or b[2] > y1)

        for f in game.fighters:
            if f.dead and f.asleep_body and any(touches(p) for p in f.body_objs()):
                f.wake_body()
        for g in list(game.gibs_still):
            if getattr(g, 'transform', None) is not None and touches(g):
                game.wake_gib(g)

    def pop_prop(self, o):
        t = o.transform
        cx, cy = t.center()
        col = t.fg or (200, 200, 200)
        b = o.physics.bounds()
        if o in self.props:
            self.props.remove(o)
        self.awake.pop(o, None)
        o.discard()
        if b is not None:
            self.wake_bodies(b[0] - 3, b[1] + 3, b[2] - 3, b[3] + 4)
            self.disturb(b, False)
        self.game.stats_destroyed()
        return cx, cy, col

    def blast_of(self, o):
        rad, dmg = PROPS[o.pk]['explode']
        return rad * LIGHT, dmg

    def destroy_prop(self, o, silent=False):
        if getattr(o, 'transform', None) is None:
            return
        spec = PROPS[o.pk]
        game = self.game
        rad, dmg = self.blast_of(o) if spec.get('explode') else (0, 0)
        cx, cy, col = self.pop_prop(o)
        if spec.get('explode'):
            game.combat.explode(cx, cy, rad, dmg, 3.0, 1.0, None)
            return
        if spec['mat'] == 'wood':
            game.sfx.play('crate_break', 0.9, at=(cx, cy))
            game.fx.emit('debris', cx, cy, 0, 0.5, col, 8, 0.7, 1.0)
        elif spec['mat'] == 'glass':
            game.sfx.play('glass_break', 0.6, at=(cx, cy))
            game.fx.sparks(cx, cy, (160, 240, 255), 8)
        else:
            game.sfx.play('hit_metal', 0.7, at=(cx, cy))
            game.fx.sparks(cx, cy, (255, 220, 120), 8)
        if spec.get('loot') and o.loot:
            self.spawn_loot(o.loot, cx, cy + 1)
        elif spec.get('loot') and random.random() < 0.35:
            self.spawn_loot(random.choice(('ammo', 'medkit', 'grenade')), cx, cy + 1)

    # ------------------------------------------------------------ SLEEP
    def update(self):
        self.tick += 1
        self.flush_cuts()
        self.wake_resting()
        self.update_doors()
        if self.ghost_end and self.tick % 6 == 0:
            self.release_ghosts()
        if self.dirty or self.support_q:
            self.process_dirty(1)
        elif self.ladder_chk and self.tick >= self.ladder_chk:
            self.check_ladders()
        gone = []
        for o, n in list(self.awake.items()):
            if getattr(o, 'physics', None) is None:
                gone.append(o)
                continue
            p = o.physics
            self.impact(o, p)
            if getattr(o, 'physics', None) is None or getattr(o, 'transform', None) is None:
                gone.append(o)
                continue
            self.steady(o, p)
            if abs(p.xvel) + abs(p.yvel) + abs(p.avel) < 0.02 * max(1, p.mass):
                n += 1
                self.awake[o] = n
                if n > 24 and self.supported([o]):   # never fall asleep in mid-air
                    p.dynamic = False
                    p.xvel = p.yvel = p.avel = 0
                    o.stood = True
                    if getattr(o, 'pk', None) in SOFT_PROPS:
                        o.physics.solid = False
                    if getattr(o, 'tk', None) == 'debris':
                        o.tk, o.anchored = 'solid', True
                        if o.mat == 'strut':
                            p.solid = False
                        if o in self.debris:
                            self.debris.remove(o)
                        self.terrain.append(o)
                    gone.append(o)
            else:
                self.awake[o] = 0
                if o.transform.y < -(H + 20):
                    gone.append(o)
                    o.discard()
        for o in gone:
            self.awake.pop(o, None)
        if self.tick % 20 == 0:
            self.props = [o for o in self.props if getattr(o, 'transform', None) is not None]
            self.items = [o for o in self.items if getattr(o, 'transform', None) is not None]
            self.debris = [o for o in self.debris if getattr(o, 'transform', None) is not None]
            self.terrain = [o for o in self.terrain if getattr(o, 'transform', None) is not None]
        if self.tick % 2 == 0:
            self.debris_damage()
        if self.tick % 5 == 0:
            self.item_fx()

    def impact(self, o, p):
        m = max(1.0, p.mass)
        vx, vy = p.xvel / m / CLK.k, p.yvel / m / CLK.k
        ox, oy = getattr(o, 'last_v', (0.0, 0.0))
        o.last_v = (vx, vy)
        was = math.hypot(ox, oy)
        if was < HARD_HIT or math.hypot(vx, vy) > was or math.hypot(ox - vx, oy - vy) < HARD_HIT * 0.7:
            return
        if self.tick - getattr(o, 'impact_t', -999) < 8:
            return
        o.impact_t = self.tick
        power = was - HARD_HIT * 0.7
        cells = p.getpixels()
        if not cells:
            return
        dx = 0 if abs(ox) < abs(oy) * 0.5 else (1 if ox > 0 else -1)
        dy = 0 if abs(oy) < abs(ox) * 0.5 else (1 if oy > 0 else -1)
        front = {(x + dx * i, y + dy * i) for x, y in cells for i in (1, 2)} - set(cells)
        hx = sum(c[0] for c in front) / max(1, len(front))
        hy = sum(c[1] for c in front) / max(1, len(front))
        heavy = min(2.0, max(0.4, m / 60.0))
        self.game.sfx.play('thud', min(1.0, 0.3 + power * 0.4), at=(hx, hy), gap=0.08)
        self.game.fx.dust(hx, hy, (170, 160, 150), 3)
        hit = set()
        for x, y in front:
            for other in self.scene._broad.near(x, x, y, y):
                if other is not o and other not in hit and getattr(other, 'tk', None) == 'prop' and (x, y) in other.physics.getpixels():
                    hit.add(other)
        for other in hit:
            if getattr(other, 'transform', None) is not None:
                self.damage_prop(other, power * 40 * heavy)
        if m > 30:
            self.cut(hx, hy, min(3.0, power * 1.5 * heavy))
        if getattr(o, 'tk', None) == 'prop':
            self.damage_prop(o, power * 50)
        else:
            self.cut(hx, hy, min(3.5, power * 2.0))

    def debris_damage(self):
        parts = self.game.part_map
        if not parts:
            return
        for o in list(self.awake):
            if getattr(o, 'tk', None) not in ('debris', 'prop') or getattr(o, 'physics', None) is None:
                continue
            p = o.physics
            sp = math.hypot(p.xvel, p.yvel) / max(1, p.mass)
            if sp < 0.8:
                continue
            seen = getattr(o, 'hit_at', None)
            if seen is None:
                seen = o.hit_at = {}
            for h in list(p.collides([k for k in parts if getattr(k, 'physics', None) is not None], full=False)):
                if getattr(o, 'transform', None) is None:
                    break
                if getattr(h, 'transform', None) is None:
                    continue
                f, name = parts[h]
                if self.tick - seen.get(f, -999) < 40:
                    continue
                seen[f] = self.tick
                self.game.combat.hit_part(None, h, min(60 if p.mass > 500 else 35, p.mass * sp * 0.12), h.transform.x, h.transform.y, 0, -0.3, 'blunt', 0.3)

    # ------------------------------------------------------------ SNAPSHOT
    def snapshot(self):
        terr = []
        for o in self.terrain + self.debris:
            if getattr(o, 'transform', None) is None or o.mat == 'door':
                continue
            t = o.transform
            terr.append([o.mat, int(round(t.x)), int(round(t.y)), t._text if False else t.vtext, 1 if getattr(o, 'anchored', True) else 0])
        props = [[o.pk, round(o.transform.x, 1), round(o.transform.y, 1), o.hp, o.loot] for o in self.props if getattr(o, 'transform', None) is not None]
        items = [[o.ik, round(o.transform.x, 1), round(o.transform.y, 1), o.wid, o.ammo, o.reserve] for o in self.items if getattr(o, 'transform', None) is not None]
        return dict(w=self.w, theme=self.theme_name, terrain=terr, props=props, items=items,
                    ladders=[[l[0], l[1], l[2]] for l in self.ladders], exit=[self.exit_x, self.exit_y],
                    seed=self.level.seed if self.level else 0, scale=SCALE,
                    start=list(self.level.start) if self.level else None,
                    doors=[[d['x'], d['y'], d['w'], d['h'], d['lever'], d['open']] for d in self.doors])

    def restore(self, d):
        self.w = d['w']
        self.set_theme(d['theme'])
        lv = Level(d.get('seed', 1), self.w, self.theme_name)
        if d.get('start'):
            lv.start = tuple(d['start'])
        self.level = lv
        for mat, x, y, text, anch in d['terrain']:
            self.add_solid(mat, x, y, text, bool(anch))
        for lx, y0, y1 in d['ladders']:
            self.add_ladder(lx - PX * 3 // 2, -y1, -y0)
        for pk, x, y, hp, loot in d['props']:
            self.add_prop(pk, x, y, hp=hp, loot=loot)
        for ik, x, y, wid, ammo, *rest in d['items']:
            self.add_item(ik, x, y, wid, ammo, reserve=rest[0] if rest else None)
        for dx, dy, dw, dh, dl, dopen in d.get('doors', []):
            self.add_door(dx, dy, dw, dh, dl, dopen)
        self.exit_x, self.exit_y = d['exit']
        self.build_backdrop()
        self.apply_lighting()
