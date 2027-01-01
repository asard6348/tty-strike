import math
import random

try:
    from ttyengine import stateless
except ImportError:
    def stateless(fn):
        return fn

from .config import cfg
from .data import FIGHTERS, WEAPONS, LOOKS, BASE_PART_HP, PART_DMG_MULT, GUN_IDS
from . import anim
from .util import sector_test, px, PX, iround, CLK, rnd, clamp, rgb, ansi_fg, RESET, arm_angle, unit, vdist, mix, GLASS_ALPHA, world_only

# ---------------------------------------------------------------- BODY LAYOUT
GROUPS = {'head': 'head', 'torso': 'torso', 'larm': 'arm', 'rarm': 'arm', 'lforearm': 'forearm', 'rforearm': 'forearm',
          'lthigh': 'thigh', 'rthigh': 'thigh', 'lshin': 'shin', 'rshin': 'shin'}
ARM_PARTS = {'l': ('larm', 'lforearm'), 'r': ('rarm', 'rforearm')}
LEG_PARTS = ('lthigh', 'rthigh', 'lshin', 'rshin')
LEG_PARTS_ALL = ('lthigh', 'rthigh')
LEG_PARTS_ALL_SHIN = ('lshin', 'rshin')
KNEES = ('lshin', 'rshin')
ELBOWS = ('lforearm', 'rforearm')
WIDE = {'lshin': (-140.0, 140.0), 'rshin': (-140.0, 140.0), 'lforearm': (-150.0, 150.0), 'rforearm': (-150.0, 150.0)}
# sizes are in PIXELS (1 px = 2 cells wide x 1 cell tall); joint shifts are in cells
STOOP = 3
STEP_UP = 2
SLOPE_RUN = 4
LEDGE_RISE = 5
STEP_DOWN = 3       # rows of drop that count as a step (no fall) when walking off an edge
ENEMY_DMG = 0.6       # hostile fighters deal this share of their weapons' damage to the player
ENEMY_RATE = 1.5      # ... fire this much slower
ENEMY_SPREAD = 1.9    # ... and spread their shots this much wider
HEAD_HIT_CAP = 0.75
CORPSE_JOINT = 0.5
NECK_GUARD = 0.5
COYOTE_S = 0.22     # seconds after leaving the ground in which a jump still works
JUMP_BUFFER_S = 0.18  # seconds before landing in which a jump press is remembered
AUTO_STOOP = 2
DIMS = {
    'normal': dict(torso=(2, 3), head=(2, 2), arm=(1, 2), forearm=(1, 1), thigh=(1, 2), shin=(1, 2), tx=1.0, ax=-1.0),
    'heavy': dict(torso=(4, 4), head=(2, 2), arm=(2, 2), forearm=(2, 2), thigh=(2, 2), shin=(2, 2), tx=2.0, ax=-2.0),
}
CYCLES = {
    'walk': {'lthigh': {'amp': 34}, 'rthigh': {'amp': -34},
             'lshin': {'amp': 22, 'bias': 24, 'shift': 1.3}, 'rshin': {'amp': 22, 'bias': 24, 'shift': 1.3 + math.pi}},
    'run': {'lthigh': {'amp': 46}, 'rthigh': {'amp': -46},
            'lshin': {'amp': 30, 'bias': 40, 'shift': 1.2}, 'rshin': {'amp': 30, 'bias': 40, 'shift': 1.2 + math.pi}},
    'climb': {'lthigh': {'amp': 44, 'bias': -56}, 'rthigh': {'amp': -44, 'bias': -56},
              'lshin': {'amp': 45, 'bias': 70, 'shift': math.pi}, 'rshin': {'amp': 45, 'bias': 70, 'shift': 0.0}},
}
MOVE_BOOST = 1.5
WALK_SPEED = 1.4   # cells/tick: one pixel is two cells wide, so horizontal speed is doubled to feel the same as vertical


def block(w, h, ch='█'):
    return px('\n'.join([ch * w] * h))


def art_rows(rows, face):
    """rows of (glyph, colour) pixels, drawn for a fighter looking right and mirrored for the other side"""
    out = []
    for row in rows:
        cells = row if face > 0 else row[::-1]
        out.append(''.join(ansi_fg(color) + px(glyph) for glyph, color in cells))
    return '\n'.join(out) + RESET


def torso_text(w, h, spec, face=1):
    look = LOOKS[spec.get('look', 'player')]
    armor = spec['armor']
    base, trim, belt = ('\u2588', armor), ('\u2588', look['trim']), ('\u2588', rgb(armor, 0.45))
    emblem = ('\u2588', look['emblem'])
    pack = ('\u2593', look['pack']) if look['pack'] else base
    rows = []
    for i in range(h):
        if i == 0:
            row = [base] * (w - 1) + [trim]
            if w > 2:
                row[0] = trim
        elif i == h - 1:
            row = [belt] * w
            row[w - 1 if w <= 2 else w - 2] = emblem
        else:
            row = [pack] + [base] * (w - 1)
            if w > 2 and i == 1:
                row[w - 2] = emblem
        rows.append(row)
    return art_rows(rows, face)


def head_text(w, spec, face=1):
    look = LOOKS[spec.get('look', 'player')]
    top = [('\u2588', look['helmet'])] * w
    low = [('\u2588', look['face'] or spec['skin'])] * (w - 1) + [('\u2588', spec['visor'] if spec['visor'] != spec['skin'] else (60, 40, 35))]
    return art_rows([top, low], face)


def shin_text(w, h, color, boots):
    return art_rows([[('\u2588', color)] * w] * (h - 1) + [[('\u2588', boots)] * w], 1)


def snap_fig(fig):
    det = fig._detached
    for _ in range(3):
        moved = False
        for name in fig._order:
            node = fig._nodes[name]
            par = node['parent']
            if par is None or name in det or par in det:
                continue
            a, b = fig.parts[par], fig.parts[name]
            try:
                if a.joint._fix(a.joint.link(b), a.joint, b.joint, False, False):
                    moved = True
            except Exception:
                pass
        if not moved:
            break


def make_parts(spec):
    d = DIMS[spec['size']]
    tw, th = d['torso']
    aw, ah = d['arm']
    fw, fh = d['forearm']
    thw, thh = d['thigh']
    armor, skin = spec['armor'], spec['skin']
    boots = LOOKS[spec.get('look', 'player')]['boots']
    dark = rgb(armor, 0.7)
    darker = rgb(armor, 0.5)
    parts = {
        'torso': {'text': torso_text(tw, th, spec), 'density': 2, 'style': {'alpha': GLASS_ALPHA}},
        'head': {'text': head_text(d['head'][0], spec), 'parent': 'torso', 'at': 'top', 'joint': {'kind': 'hinge', 'range': (-35, 35), 'radius': 'keep', 'rest': 'keep'},
                 'style': {'alpha': GLASS_ALPHA}},
        'larm': {'text': block(aw, ah, '█'), 'parent': 'torso', 'at': 'top_left', 'pin': 'top', 'shift': (d['ax'], 0),
                 'joint': 'shoulder', 'group': 'arm', 'style': {'alpha': GLASS_ALPHA, 'fg': dark}, 'density': 1.5},
        'rarm': {'mirror': 'larm', 'flip': False},
        'lforearm': {'text': block(fw, fh, '█'), 'parent': 'larm', 'joint': {'kind': 'hinge', 'range': WIDE['lforearm'], 'radius': 'keep', 'rest': 'keep'},
                     'group': 'forearm', 'style': {'alpha': GLASS_ALPHA, 'fg': darker}, 'density': 1.5},
        'rforearm': {'mirror': 'lforearm', 'flip': False},
        'lthigh': {'text': block(thw, thh, '█'), 'parent': 'torso', 'at': 'bottom_left', 'pin': 'top', 'shift': (d['tx'], 0),
                   'joint': 'hip', 'group': 'thigh', 'density': 3, 'style': {'alpha': GLASS_ALPHA, 'fg': dark}},
        'rthigh': {'mirror': 'lthigh', 'flip': False},
        'lshin': {'text': shin_text(thw, thh, darker, boots), 'parent': 'lthigh', 'joint': {'kind': 'hinge', 'range': WIDE['lshin'], 'radius': 'keep', 'rest': 'keep'},
                  'group': 'shin', 'density': 3,
                  'style': {'alpha': GLASS_ALPHA}},
        'rshin': {'mirror': 'lshin', 'flip': False},
    }
    return parts


# ---------------------------------------------------------------- FIGHTER
class Fighter:
    gnd_t = 0
    wj_t = 0
    wj_dir = 0
    wj_cd = 0
    coyote = 0
    jump_buf = 0
    settling = False
    settle_t = 0
    settle_ground = 0
    move_dir = 1
    box = None
    box_on = False
    kb = 0.0
    def __init__(self, game, kind, x, y, team=None, mode=None, zone=None, name=None, loadout=None, ai=None):
        self.game = game
        self.kind = kind
        self.spec = FIGHTERS[kind]
        self.team = self.spec['team'] if team is None else team
        self.mode = mode or 'guard'
        self.zone = zone
        self.name = name or self.spec['name']
        self.robot = self.spec.get('robot', False)
        self.dead = False
        self.asleep_body = False
        self.severed = set()
        self.fig = None
        self.root = None
        self.hp_max = 100.0 * self.spec['hp']
        self.hp = self.hp_max
        self.armor = 0.0
        self.blood = 100.0
        self.bleed = 0.0
        self.burn = 0.0
        self.stun_t = 0
        self.rag_t = 0
        self.ko_t = 0
        self.crawl_t = 0
        self.rag_wait = 0
        self.rag_v = (0.0, 0.0)
        self.impact_t = -999
        self.look_face = 1
        self.air_k = 0.0
        self.air_last = -999
        self.dead_t = 0
        self.invuln = 0
        self.god = False
        self.face = 1
        self.vy_peak = 0.0
        self.vy_est = 0.0
        self.fall_t = 0
        self.last_y = y
        self.cur_vx = 0.0
        self.grounded = False
        self.air_t = 0
        self.climbing = False
        self.lad_t = 0
        self.slide_t = 0
        self.phase = 0.0
        self.walk_v = 0.0
        self.ledge = None
        self.px_max = {}
        self.last_attacker = None
        self.last_hit_t = -999
        self.score_value = self.spec.get('score', 0)
        self.rescued = False
        self.sleeping = False
        self.pose_off = random.randint(0, 1)
        self.var = random.uniform(0, 6.28)
        self.lean = 0.0
        self.tilt = 0
        self.recoil = 0.0
        self.land_t = 0
        self.land_total = 1
        self.getup_t = 0
        self.getup_total = 1
        self.idle_t = 0
        self.idle_last = 0
        self.atk_strike = 1
        self.punch_side = 0
        self.swing_ang = 0.0
        self.atk_aim = 90.0
        self.kick_dir = 0
        self.atk_shift = 0
        self.prev_seg = None
        self.last_pos = None
        self.ai = ai
        self.intent = dict(mv=0, jump=False, jump_held=False, down=False, atk=False, atk_edge=False, kick=False, parry=False,
                           aim=(x + 10, y), reload=False, grenade=False, use=False, drop=False, swap=None, ragdoll=False, boost=1.0)
        self.atk_t = 0
        self.atk_kind = None
        self.atk_hit = None
        self.cool = 0
        self.reload_t = 0
        self.atk_was = False
        self.parry_t = 0
        self.parry_cd = 0
        self.parry_flash = 0
        self.inv = {}
        self.cur = 'melee'
        self.gun_o = None
        self.gun_sprite = None
        self.aim_phi = 0.0
        self.hand = (x, y)
        self.muzzle = (x, y)
        self.hand_ang = None
        self.settling = True        # no fall damage until the first landing after spawning / teleporting
        self.settle_t = 0
        self.settle_ground = 0
        self.build(x, y)
        self.give_loadout(loadout)

    # ------------------------------------------------------------ BUILD
    def build(self, x, y):
        sc = self.game.scene
        spec = self.spec
        parts = make_parts(spec)
        cfgd = {'parts': parts, 'cycles': CYCLES, 'physics': {'friction': 0.0, 'bounciness': 0.0, 'slope': True},
                'joints': {g: {'physical': False} for g in ('arm', 'forearm', 'thigh', 'shin', 'head')}}
        self.root = sc.obj().create(None, x, y, humanoid=cfgd, z=10)
        self.fig = self.root.humanoid
        self.ph = {}
        self.ph_max = {}
        mult = spec['hp']
        for n in self.fig.names:
            self.ph_max[n] = BASE_PART_HP[GROUPS[n]] * (0.9 + mult * 0.5 if spec['size'] == 'heavy' else 1.0) * (1.0 if not self.robot else 1.3)
            self.ph[n] = self.ph_max[n]
        self.ghost_cb = self.ghost
        for p in self.fig.parts.values():
            p._ghosts.append(self.ghost_cb)
        # Noita-style: while on its feet a humanoid collides only through ONE invisible box of fixed size; its
        # visible parts are weightless ghosts glued to that box and animate freely. Only ragdolling frees them.
        self.make_box(x, y)
        self.parts_active(False)
        self.set_gravity_scale(1.0)
        self.sync_body()
        self.set_limits(True)

    def set_limits(self, wide):
        side = 1 if self.face >= 0 else -1
        for n in KNEES + ELBOWS:
            node = self.fig._nodes.get(n)
            if node is None or node['limits'] is None:
                continue
            if wide:
                node['limits'] = WIDE[n]
            elif n in KNEES:
                node['limits'] = (0.0, 140.0) if side > 0 else (-140.0, 0.0)
            else:
                node['limits'] = (-150.0, 0.0) if side > 0 else (0.0, 150.0)

    def set_physical(self, on):
        for name, node in self.fig._nodes.items():
            if node['parent'] is None or name in self.fig._detached:
                continue
            part = self.fig.parts.get(name)
            if part is not None and getattr(part, 'joint', None) is not None:
                part.joint.apply(physical=on)

    def go_limp(self):
        side = 1 if self.face >= 0 else -1
        pose = {}
        a, b = random.uniform(6, 24), random.uniform(6, 24)
        if abs(a - b) < 8:
            b = a + 8 if a < 16 else a - 8
        pose['lthigh'], pose['rthigh'] = -side * a, -side * b
        pose['lshin'], pose['rshin'] = side * (a + random.uniform(14, 34)), side * (b + random.uniform(14, 34))
        pose['larm'], pose['rarm'] = side * random.uniform(-6, 18), side * random.uniform(-6, 18)
        pose['lforearm'], pose['rforearm'] = -side * random.uniform(12, 40), -side * random.uniform(12, 40)
        pose['head'] = side * random.uniform(-10, 10)
        rp = self.main_phys()
        vx = rp.xvel / max(1.0, rp.mass) if rp is not None else 0.0
        lean = side if abs(vx) < 0.05 else (1 if vx > 0 else -1)
        pose['torso'] = lean * random.uniform(14, 28)
        sev = self.severed
        moving = [(p.physics, p.physics.xvel, p.physics.yvel) for n, p in self.fig.parts.items() if n not in sev]
        self.fig.pose({k: v for k, v in pose.items() if k not in sev})
        self.snap_limbs()
        for ph, pvx, pvy in moving:
            ph.xvel, ph.yvel = pvx, pvy

    @stateless
    def ghost(self, partner):
        if getattr(partner, 'tk', None) in ('gib', 'item'):
            return not self.dead
        info = self.game.part_map.get(partner)
        if info is None:
            o = self.game.box_map.get(partner)
            if o is None:
                return False
        else:
            o = info[0]
        if o.dead:
            return not self.dead
        return not self.dead and (o.team == self.team or o.team == 2 or self.team == 2)

    # ------------------------------------------------------------ HITBOX
    def make_box(self, x, y):
        d = DIMS[self.spec['size']]
        self.head_h = d['head'][1]
        self.box_w = d['torso'][0]
        self.box_h = d['head'][1] + d['torso'][1] + d['thigh'][1] + d['shin'][1]
        self.cut = 0
        self.adj_y = 0.0
        self.stoop = False
        text = px('\n'.join(['█' * self.box_w] * self.box_h))
        o = self.game.scene.obj().create(text, x, y + self.head_h, dynamic=True, z=9, friction=0.0, bounciness=0.0)
        o.tk = 'hitbox'
        o.transform.show = False
        o.physics.slope = False
        o._ghosts.append(self.ghost_cb)
        self.box = o
        self.box_on = True
        self.game.box_map[o] = self

    def box_text(self, cut):
        return px('\n'.join(['█' * self.box_w] * (self.box_h - cut)))

    def head_room(self, lo, hi, shift=0):
        bt = self.box.transform
        bx, top = iround(bt.x) + shift, iround(bt.y)
        world = self.game.world
        return not any(world.terrain_at(bx + i, top + j) for i in range(0, self.box_w * 2, 2) for j in range(lo, hi + 1))

    def set_cut(self, cut):
        if cut == self.cut or not self.box_on:
            return
        bt = self.box.transform
        d = cut - self.cut
        if d < 0 and not self.head_room(1, -d):
            return
        bt.text = self.box_text(cut)
        bt.y -= d
        self.adj_y -= d
        self.cut = cut

    def update_stoop(self, want, mv):
        if not self.box_on or self.climbing:
            self.stoop = False
            return
        if want:
            target = STOOP
        else:
            lo, hi = self.cut - AUTO_STOOP + 1, self.cut + 1
            low = not self.head_room(lo, hi)
            if not low and mv and self.grounded:
                low = (not self.head_room(lo, hi, mv * 3) or not self.head_room(lo, hi, mv * 5)) and self.head_room(-6, -3, mv * 3)
            target = AUTO_STOOP if low else 0
        self.set_cut(target)
        self.stoop = self.cut > 0

    def parts_active(self, on):
        """on: ragdoll parts (collide, fall). off: weightless ghosts that only follow the hitbox"""
        for n, p in self.fig.parts.items():
            if n in self.severed:
                continue
            ph = p.physics
            ph.phantom = not on
            ph.gravity = None if on else (0, 0)
            if not on:
                ph.xvel = ph.yvel = ph.avel = 0

    def set_gravity_scale(self, k):
        g = None if k == 1.0 else (0, -CLK.grav(0.06) * k)
        if self.box_on:
            self.box.physics.gravity = g
        else:
            for p in self.fig.parts.values():
                p.physics.gravity = g

    def set_drag(self, v):
        targets = [self.box.physics] if self.box_on else [p.physics for p in self.fig.parts.values()]
        for ph in targets:
            ph.drag = v

    def set_vel(self, vx, vy):
        if self.box_on:
            p = self.box.physics
            if vx is not None:
                p.xvel = vx * p.mass
            if vy is not None:
                p.yvel = vy * p.mass
        else:
            self.fig.velocity = (vx, vy)

    def get_vel(self):
        if self.box_on:
            p = self.box.physics
            return (p.xvel / p.mass, p.yvel / p.mass)
        return self.fig.velocity

    def push(self, dvx, dvy=0.0):
        """knockback / recoil: an extra horizontal speed that fades out, plus a vertical kick"""
        if self.fig is None:
            ph = self.root.physics
            if ph.dynamic:
                ph.xvel += dvx * ph.mass
                ph.yvel += dvy * ph.mass
            return
        if self.box_on:
            self.kb += dvx
            if dvy and not self.grounded:
                p = self.box.physics
                p.yvel += dvy * p.mass
        else:
            for p in self.fig.parts.values():
                p.physics.xvel += dvx * p.physics.mass
                p.physics.yvel += dvy * p.physics.mass

    def main_phys(self):
        ph = getattr(self.root, 'physics', None)
        if ph is not None:
            return ph
        if self.fig is not None:
            for q in self.fig.parts.values():
                ph = getattr(q, 'physics', None)
                if ph is not None:
                    return ph
        return None

    def body_t(self):
        if self.box_on:
            return self.box.transform
        if getattr(self.root, 'transform', None) is not None:
            return self.root.transform
        q = next((q for q in self.fig.parts.values() if getattr(q, 'transform', None) is not None), None) if self.fig is not None else None
        return q.transform if q is not None else self.root.transform

    def enter_ragdoll(self):
        if not self.box_on:
            return
        vx, vy = self.get_vel()
        self.box_on = False
        ph = self.box.physics
        ph.xvel = ph.yvel = ph.avel = 0
        ph.dynamic = False
        ph.phantom = True
        self.parts_active(True)
        self.fig.velocity = (vx, vy)

    def leave_ragdoll(self):
        """stand up: the hitbox reappears around the torso (lifted out of any terrain) and the parts become ghosts again"""
        if self.box_on:
            return
        bt = self.box.transform
        if self.cut:
            bt.text = self.box_text(0)
            self.cut = 0
        self.stoop = False
        tt = self.fig.parts['torso'].transform
        bx = iround(tt.x)
        by = iround(tt.y) + self.head_h
        world = self.game.world
        for _ in range(16):
            hit = any(world.terrain_at(bx + i, by - j) for i in range(self.box_w) for j in range(self.box_h))
            if not hit:
                break
            by += 1
        bt.x, bt.y = bx, by
        ph = self.box.physics
        ph.xvel = ph.yvel = ph.avel = 0
        self.vy_peak = 0.0
        self.fall_t = 0
        self.coyote = self.jump_buf = 0
        self.fall_grace = self.game.tick + CLK.sec(1.0)
        ph.phantom = False
        ph.dynamic = True
        self.parts_active(False)
        self.box_on = True
        self.set_gravity_scale(1.0)
        self.set_drag(None)
        self.kb = 0.0
        self.sync_body()

    def sync_body(self):
        """Glue the visible figure to the hitbox: torso under the box top, limbs re-attached to the pose, and the lowest
        foot on the bottom of the box - so animations never change where the body collides."""
        if not self.box_on:
            return
        fig = self.fig
        bt = self.box.transform
        self.box.physics.avel = 0
        bt.rotation = 0
        tt = fig.parts['torso'].transform
        bx, by = iround(bt.x), iround(bt.y)
        shift = self.atk_shift   # visual lean into a strike; the hitbox stays put
        if shift and any(self.game.world.terrain_at(bx + shift + (self.box_w - 1 if shift > 0 else 0), by - j) for j in range(self.box_h)):
            shift = 0
        dx, dy = bx + shift - tt.x, (by - self.head_h) - tt.y
        if dx or dy:
            fig.move(dx, dy)
        self.snap_limbs()
        legs = [n for n in ('lshin', 'rshin') if n in fig.parts and n not in self.severed and n not in fig._detached]
        low = None
        for n in legs:
            pix = fig.parts[n].physics.getpixels()
            if pix:
                m = min(y for x, y in pix)
                low = m if low is None else min(low, m)
        bottom = by - self.box_h + self.cut + 1
        self.foot_y = bottom
        drop = getattr(self, 'foot_drop', 0)   # visual only: the hitbox does not move, so fall speed is unaffected
        if low is not None:
            d = bottom - drop - low
            if d and abs(d) <= 6:
                fig.move(0, d)

    def give_loadout(self, loadout):
        spec = self.spec
        self.inv = {'melee': dict(id=spec['melee'], ammo=0, reserve=0)}
        order = loadout if loadout is not None else spec['weapons']
        for wid in order:
            self.pick_weapon(wid, silent=True)
        if 'main' in self.inv:
            self.cur = 'main'
        elif 'side' in self.inv:
            self.cur = 'side'
        else:
            self.cur = 'melee'
        if self.kind == 'player' or self.kind == 'marine':
            self.inv['throw'] = dict(id='grenade', ammo=2, reserve=0)
        self.refresh_gun()

    def set_loadout(self, chosen):
        self.inv = {'melee': dict(id='fists', ammo=0, reserve=0)}
        self.cur = 'melee'
        for slot in ('melee', 'side', 'main'):
            wid = chosen.get(slot)
            if isinstance(wid, str) and wid in WEAPONS and WEAPONS[wid]['slot'] == slot:
                self.pick_weapon(wid, silent=True)
                if wid != 'fists' and (slot != 'melee' or self.cur == 'melee'):
                    self.cur = slot
        grenades = chosen.get('grenades')
        if isinstance(grenades, int) and grenades > 0:
            self.inv['throw'] = dict(id='grenade', ammo=min(5, grenades), reserve=0)
        self.refresh_gun()

    def pick_weapon(self, wid, ammo=None, silent=False, reserve=None):
        w = WEAPONS[wid]
        slot = w['slot']
        old = self.inv.get(slot)
        if w['kind'] == 'thrown':
            cur = self.inv.get(slot)
            n = ammo if ammo else 1
            if cur and cur['id'] == wid:
                cur['ammo'] += n
            else:
                self.inv[slot] = dict(id=wid, ammo=n, reserve=0)
            return None
        self.inv[slot] = dict(id=wid, ammo=ammo if ammo is not None else w.get('mag', 0), reserve=reserve if reserve is not None else w.get('mag', 0) * 3)
        if not silent:
            self.cur = slot
            self.refresh_gun()
        return old

    @property
    def wid(self):
        return self.inv.get(self.cur, {}).get('id', 'fists')

    @property
    def w(self):
        return WEAPONS[self.wid]

    @property
    def parts(self):
        return self.fig.parts

    def detached(self):
        return self.severed

    def center(self):
        parts = self.fig.parts if self.fig is not None else {}
        o = parts.get('torso')
        if getattr(o, 'transform', None) is None:
            o = self.root if getattr(self.root, 'transform', None) is not None else None
        if o is None:
            o = next((q for q in parts.values() if getattr(q, 'transform', None) is not None), None)
        if o is None:
            return getattr(self, 'last_center', (0.0, 0.0))
        self.last_center = o.transform.center()
        return self.last_center

    def group_of(self, name):
        return GROUPS.get(name, 'torso')

    def teleport(self, x, y):
        if self.box_on:
            bt = self.box.transform
            bt.x, bt.y = x, y + self.head_h
            self.box.physics.xvel = self.box.physics.yvel = 0
            self.sync_body()
        else:
            self.fig.place(x, y)
        self.last_y = self.body_t().y
        self.vy_est = self.vy_peak = 0.0
        self.air_t = 0
        self.cur_vx = 0.0
        self.coyote = self.jump_buf = 0
        self.settling, self.settle_t, self.settle_ground = True, 0, 0

    # ------------------------------------------------------------ GUN SPRITE
    def refresh_gun(self):
        if self.gun_o is not None:
            self.gun_o.discard()
            self.gun_o = None
        w = self.w
        sprite = w.get('sprite', '')
        if not sprite or self.dead or self.armless:
            return
        self.gun_sprite = sprite
        self.gun_o = self.game.scene.obj().create(sprite, 0, 0, fg=w.get('color', (240, 240, 240)), z=12)
        self.gun_flip = 1
        self.move_dir = 1
        self.gnd_t = 0

    def update_gun(self):
        o = self.gun_o
        if o is None:
            return
        t = o.transform
        t.show = not self.scaling
        sprite = self.gun_sprite
        phi = self.aim_phi
        face = 1 if math.cos(phi) >= 0 else -1
        if self.atk_t > 0 and self.atk_kind == 'swing':
            rad = math.radians(self.swing_ang)
            phi = math.atan2(-2.0 * math.cos(rad), -math.sin(rad))
        elif self.w['kind'] == 'melee' and self.hand_ang is not None:
            rad = math.radians(self.hand_ang - 90 * face)
            phi = math.atan2(-2.0 * math.cos(rad), -math.sin(rad))
        text = sprite if face == 1 else sprite[::-1]
        if t.text != text:
            t.text = text
        psi = phi if face == 1 else (phi - math.pi if phi > 0 else phi + math.pi)
        deg = -math.degrees(psi)
        t.rotation = 0 if abs(deg) < 25 else deg   # shallow angles keep the pixel art intact
        n = len(sprite)
        hx, hy = self.hand
        gx = hx + math.cos(phi) * n * 0.5
        gy = hy + math.sin(phi) * n * 0.25
        t.x, t.y = gx - n / 2.0 + 0.5, gy
        self.muzzle = (hx + math.cos(phi) * (n + 0.5), hy + math.sin(phi) * (n + 0.5) * 0.5)

    # ------------------------------------------------------------ SENSE
    def sense(self):
        cx, cy = self.center()
        world = self.game.world
        self.grounded = self.box.physics.grounded if self.box_on else self.fig.grounded
        self.gnd_t = 0 if self.grounded else self.gnd_t + 1
        if not self.grounded and self.box_on and self.gnd_t <= 4:
            self.stick_to_ground()
        lad = world.ladder_at(int(cx), int(cy))
        want = self.intent
        if self.lad_t > 0:
            self.lad_t -= 1
        if lad and (want['jump_held'] or want['down']) and not self.climbing and want['mv'] == 0 and self.lad_t == 0:
            self.climbing = True
            self.set_gravity_scale(0.0)
            self.lad = lad
        if self.climbing and (not lad or (want['mv'] != 0 and (want['jump'] or self.ai is None))):
            leap = bool(lad)
            self.climbing = False
            self.set_gravity_scale(1.0)
            self.set_vel(0, 0)
            if leap:
                self.lad_t = CLK.sec(0.35)
                armed = not self.armless
                vx = want['mv'] * WALK_SPEED * MOVE_BOOST * (0.8 if armed else 0.4)
                self.cur_vx = vx
                if want['down']:
                    vy = -CLK.v(0.3) if armed else 0.0
                elif want['jump_held'] or want['jump']:
                    vy = CLK.v(0.8) if armed else CLK.v(0.5)
                else:
                    vy = CLK.v(0.3)
                self.set_vel(vx, vy)
                self.game.sfx.play('jump', 0.4, at=self.center())

    def stick_to_ground(self):
        """Walking off a tiny step (a pixel or two) must not turn into a fall: gravity needs several ticks to drop the
        hitbox even one row, which made the legs flail and the speed stutter. If solid ground is only a few rows below
        the feet and we are not moving upwards (no jump, hop, ledge, ladder or launch), lower the hitbox onto it."""
        if self.ledge is not None or self.climbing or self.wj_t > 0 or self.stun_t > 0 or self.slide_t > 0:
            return
        if self.get_vel()[1] > CLK.v(0.02):
            return
        world = self.game.world
        bt = self.box.transform
        bx, top = iround(bt.x), iround(bt.y)
        bottom = top - (self.box_h - self.cut) + 1
        cols = range(bx, bx + self.box_w * PX)
        for k in range(1, STEP_DOWN + 1):
            row = bottom - 1 - k
            if any(world.terrain_at(c, row) for c in cols):
                bt.y -= k
                self.adj_y -= k
                self.box.physics.yvel = 0
                self.grounded = True
                self.gnd_t = 0
                return

    def step_up(self, vx):
        """Walk up stairs, rubble and slanted surfaces: follow the ground under the leading edge one column at a time and
        raise the hitbox onto it before physics can run into it, as long as no single column is a real wall."""
        if not self.box_on or self.ledge is not None or self.climbing or not vx:
            return False
        world = self.game.world
        bt = self.box.transform
        bx, top = iround(bt.x), iround(bt.y)
        bw = self.box_w * PX
        h = self.box_h - self.cut
        bottom = top - h + 1
        side = 1 if vx > 0 else -1
        near = bx + bw if side > 0 else bx - 1
        level = bottom
        wall = False
        for i in range(int(math.ceil(abs(vx))) + 1):
            col = near + side * i
            rise = 0
            while rise <= STEP_UP and world.terrain_at(col, level + rise):
                rise += 1
            if rise > STEP_UP:
                wall = True
                break
            level += rise
        lift = min(level - bottom, STEP_UP * 2)
        if lift <= 0:
            return wall
        ahead = bx + side * int(math.ceil(abs(vx)))
        cols = range(min(bx, ahead), max(bx, ahead) + bw)
        if any(world.terrain_at(c, r) for r in range(top + 1, top + lift + 1) for c in cols):
            return True
        bt.y += lift
        self.adj_y += lift
        self.box.physics.yvel = 0
        self.grounded = True
        self.gnd_t = 0
        return wall

    def slope_speed(self, vx):
        if not self.box_on or not vx:
            return vx
        world = self.game.world
        bt = self.box.transform
        bx, top = iround(bt.x), iround(bt.y)
        bw = self.box_w * PX
        bottom = top - (self.box_h - self.cut) + 1
        side = 1 if vx > 0 else -1
        lead = bx + bw - 1 if side > 0 else bx
        trail = bx if side > 0 else bx + bw - 1
        climb = drop = 0
        level = bottom
        for i in range(1, SLOPE_RUN + 1):
            rise = 0
            while rise <= STEP_UP and world.terrain_at(lead + side * i, level + rise):
                rise += 1
            if rise > STEP_UP:
                break
            level += rise
            climb += rise
        level = bottom
        for i in range(1, SLOPE_RUN + 1):
            fall = 0
            while fall <= STEP_DOWN and not world.terrain_at(trail + side * i, level - 1 - fall):
                fall += 1
            if fall > STEP_DOWN:
                break
            level -= fall
            drop += fall
        return vx / math.hypot(1.0, max(climb, drop) / float(SLOPE_RUN) / self.game.scene.aspect)

    # ------------------------------------------------------------ UPDATE
    def view_gap(self):
        pl = self.game.player
        if pl is None:
            return 0
        return abs(self.center()[0] - pl.center()[0]) - (self.game.scene.view.width * 0.5 + 12)

    def crowd_gap(self):
        xs = self.game.human_xs()
        if not xs:
            return 0
        x = self.center()[0]
        return min(abs(x - hx) for hx in xs) - (self.game.scene.view.width * 0.5 + 12)

    def snap_limbs(self):
        snap_fig(self.fig)

    def set_dynamic(self, on):
        if self.box_on:
            ph = self.box.physics
            ph.dynamic = on
            if not on:
                ph.xvel = ph.yvel = ph.avel = 0
            return
        for p in self.fig.parts.values():
            p.physics.dynamic = on
            if not on:
                p.physics.xvel = p.physics.yvel = p.physics.avel = 0

    def update(self):
        if self.dead:
            self.update_dead()
            return
        game = self.game
        if self.sleeping:
            if game.tick % 6 == 0 and (self.crowd_gap() < 0 or game.tick - self.last_hit_t < 30 or (self.ai and self.ai.target) or self.team == 1 and game.near_ally(self)):
                self.sleeping = False
                self.set_dynamic(True)
            return
        if self.ai is not None and game.tick % 20 == 0 and self.team != 0 and self.ai.target is None and self.grounded \
                and self.rag_t == 0 and self.crowd_gap() > 16 and game.tick - self.last_hit_t > 90 and not self.fig.ragdolled \
                and not (self.team == 1 and game.near_ally(self)):
            self.sleeping = True
            self.set_dynamic(False)
            return
        if self.invuln > 0:
            self.invuln -= 1
        if self.cool > 0:
            self.cool -= 1
        if self.parry_cd > 0:
            self.parry_cd -= 1
        if self.stun_t > 0:
            self.stun_t -= 1
        self.status()
        if self.dead:
            return
        if self.ai is not None:
            self.ai.think(self)
        if self.rag_t > 0 or self.fig.ragdolled:
            self.update_ragdoll()
            return
        ty = self.body_t().y
        self.vy_est = ty - self.last_y - self.adj_y
        self.adj_y = 0.0
        self.last_y = ty
        self.sense()
        if self.intent['ragdoll']:
            self.go_ragdoll(1.8)
            return
        stunned = self.stun_t > 0
        self.snap_limbs()
        self.control(stunned)
        self.pose_and_aim(stunned)
        self.track_fall()

    # ------------------------------------------------------------ STATUS
    def status(self):
        dt = 1.0 / CLK.fps
        game = self.game
        if self.burn > 0:
            self.burn -= dt
            self.take_dot(9.0 * dt)
            if random.random() < 0.5:
                cx, cy = self.center()
                game.fx.fire(cx + rnd(-1.5, 1.5), cy + rnd(-2, 2), 1)
        if self.bleed > 0 and not self.dead:
            self.blood -= self.bleed * dt
            if random.random() < 0.3 * self.bleed:
                cx, cy = self.center()
                game.fx.blood(cx, cy, 0, -0.2, 1, self.spec['blood'])
            if self.blood <= 0:
                self.die('bled out', None)
                return
        if self.hp <= 0 and not self.dead:
            self.die('wounds', self.last_attacker)

    def take_dot(self, amt):
        if self.god:
            return
        self.hp -= amt
        if self.hp <= 0 and not self.dead:
            self.die('burned', self.last_attacker)

    def ignite(self, sec):
        self.burn = max(self.burn, sec)

    def stun(self, sec):
        self.stun_t = max(self.stun_t, CLK.sec(sec))

    # ------------------------------------------------------------ CONTROL
    def control(self, stunned):
        it = self.intent
        fig = self.fig
        spec = self.spec
        mv = 0 if stunned else it['mv']
        if mv:
            self.face = mv
        cur_heavy = self.w.get('heavy', False)
        base = WALK_SPEED * MOVE_BOOST * spec['speed'] * (0.75 if cur_heavy else 1.0)
        if self.blood < 40 or self.hp < self.hp_max * 0.25:
            base *= 0.8
        base *= it.get('boost', 1.0)
        if self.severed & set(LEG_PARTS):
            self.go_ragdoll(99, False)
            return
        if self.ledge is not None:
            self.ledge_step(stunned)
            return
        # jump buffer: a press just before landing (or just before the coyote window opens) is remembered
        if self.adv_moves():
            if it['jump'] and not stunned:
                self.jump_buf = CLK.sec(JUMP_BUFFER_S)
            elif self.jump_buf > 0:
                self.jump_buf -= 1
            want_jump = it['jump'] or self.jump_buf > 0
        else:
            want_jump = it['jump']
        down = it['down'] and not stunned
        self.update_stoop(down and self.grounded or self.slide_t > 0, mv)
        crouched = (down or self.stoop) and self.grounded
        speed = CLK.v(base * (0.7 if crouched else 1.0))
        vx = mv * speed + self.kb
        self.kb = self.kb * 0.78 if abs(self.kb) > 0.02 else 0.0
        if self.slide_t > 0:
            self.slide_t -= 1
            vx = self.slide_dir * CLK.v(2.1) * (self.slide_t / float(CLK.sec(0.7)) * 0.8 + 0.2)
            if self.slide_t == 0 or not self.grounded:
                self.slide_t = 0
            self.slide_hit()
        elif down and mv and self.grounded and abs(self.walk_v) > CLK.v(base) * 0.7 and self.cool_slide() and not self.climbing:
            self.slide_t = CLK.sec(0.7)
            self.slide_dir = mv
            self.game.sfx.play('slide', 0.5, at=self.center())
            self.slide_hit_set = set()
        if self.climbing:
            self.coyote = 0
            vy = 0.0
            if it['jump_held']:
                vy = CLK.v(0.6)
            elif it['down']:
                vy = -CLK.v(0.6)
            lx = self.lad[0]
            cx = self.center()[0]
            self.set_vel(clamp((lx - cx) * 0.2, -0.2, 0.2) + mv * CLK.v(0.05), vy)
            self.phase += abs(vy) * 0.6
            self.climb_dir = 1 if vy > 0 else -1 if vy < 0 else getattr(self, 'climb_dir', 1)
            return
        if self.grounded:
            self.air_t = 0
            self.wj_t = 0
            # arm the coyote window only while not already rising, so a jump can never re-arm itself
            self.coyote = CLK.sec(COYOTE_S) if self.get_vel()[1] <= CLK.v(0.1) else 0
            if mv and vx * mv > 0 and (want_jump or self.vy_est > CLK.v(0.05)) and self.wall_side(mv) == mv:
                vx = -mv * CLK.v(0.03)
            leap = want_jump and not stunned and not crouched
            gait = vx if leap else self.slope_speed(vx)
            if leap and mv and vx * mv > 0 and (self.low_obstacle(mv) or 0) > STEP_UP:
                gait = -mv * CLK.v(0.03)
            self.cur_vx = gait
            self.set_vel(gait, None)
            wall = not leap and self.step_up(gait)
            if leap:
                self.coyote = 0
                self.jump_buf = 0
                self.set_vel(vx, CLK.v(0.95))
                self.game.sfx.play('jump', 0.4, at=self.center())
            elif mv and wall:
                self.try_mantle(mv, CLK.v(base))
        else:
            self.air_t += 1
            hop = None
            if self.wj_t > 0:
                self.wj_t -= 1
                vx = self.wj_dir * speed * 0.6
            elif mv and vx * mv > 0 and self.wall_side(mv) == mv:
                vx = -mv * CLK.v(0.03)
                self.cur_vx = vx
            elif mv and vx * mv > 0:
                low = self.low_obstacle(mv)
                if low is None:
                    pass
                elif low == 0:
                    vx = -mv * CLK.v(0.03)
                    self.cur_vx = vx
                elif low > STEP_UP:
                    hop = CLK.v(math.sqrt(2 * 0.06 * (low + 1.6)))
                    vx = -mv * CLK.v(0.03)
                    self.cur_vx = vx
                    if self.get_vel()[1] >= hop * 0.7:
                        hop = None
            cur = self.cur_vx
            self.cur_vx = cur + (vx - cur) * 0.6
            self.set_vel(self.cur_vx, None)
            if hop is not None:
                self.set_vel(None, hop)
            elif mv and self.get_vel()[1] <= CLK.v(0.1) and self.wj_t == 0:
                self.step_up(vx)
            jumped = False
            if self.coyote > 0:
                self.coyote -= 1
                if want_jump and not stunned and not it['down'] and self.ledge is None and self.vy_est <= CLK.v(0.05) \
                        and self.wj_t == 0 and self.get_vel()[1] <= CLK.v(0.1):
                    self.coyote = 0
                    self.jump_buf = 0
                    jumped = True
                    self.set_vel(None, CLK.v(0.95))
                    self.game.sfx.play('jump', 0.4, at=self.center())
            if mv and (it['jump_held'] or self.vy_est > CLK.v(0.05)) and self.air_t > 2 and not stunned:
                self.try_ledge(mv)
            if not jumped and self.ledge is None and self.adv_moves() and it['jump'] and not stunned and self.air_t > 2 \
                    and not self.cut and self.wj_cd < self.game.tick:
                side = self.wall_side(mv or self.face)
                if side:
                    self.jump_buf = 0
                    self.wall_jump(side, base)
        self.walk_v = vx if self.slide_t == 0 else self.walk_v
        # the stride is driven by the distance really covered, so feet never skate and a blocked body stops stepping;
        # the phase always runs forward and the legs are mirrored by the direction of travel
        rx = self.body_t().x
        dx = rx - getattr(self, 'last_rx', rx)
        self.last_rx = rx
        if self.gnd_t <= 4 and abs(dx) > 0.02:
            self.phase += min(abs(dx) / MOVE_BOOST, 2.5) * 0.36
            self.move_dir = 1 if dx > 0 else -1
        elif mv and self.gnd_t <= 4:
            self.move_dir = mv

    def adv_moves(self):
        return self.ai is None or cfg['gameplay']['difficulty'] > 0

    def wall_side(self, pref):
        if not self.box_on:
            return 0
        world = self.game.world
        bt = self.box.transform
        bw = self.box_w * PX
        bx, top = iround(bt.x), iround(bt.y)
        h = self.box_h - self.cut
        rows = range(top - h + 3, top - 1)
        first = 1 if pref >= 0 else -1
        for side in (first, -first):
            near = bx + bw if side > 0 else bx - 1
            hits = sum(1 for r in rows if world.terrain_at(near, r) or world.terrain_at(near + side, r))
            if hits >= 3:
                return side
        return 0

    def low_obstacle(self, side):
        if not self.box_on:
            return None
        world = self.game.world
        bt = self.box.transform
        bw = self.box_w * PX
        bx, top = iround(bt.x), iround(bt.y)
        h = self.box_h - self.cut
        bottom = top - h + 1
        near = bx + bw if side > 0 else bx - 1
        rows = [r for r in range(bottom + 1, top - 1) if world.terrain_at(near, r) or world.terrain_at(near + side, r)]
        if not rows:
            return None
        height = max(rows) - bottom + 1
        if height > 6 or self.cut:
            return 0
        for col in (near, near + side):
            if any(world.terrain_at(col, r) for r in range(max(rows) + 1, max(rows) + h + 1)):
                return 0
        return height

    def wall_jump(self, side, base):
        self.wj_dir = -side
        self.wj_t = CLK.sec(0.22)
        self.wj_cd = self.game.tick + CLK.sec(0.3)
        self.face = -side
        self.move_dir = -side
        self.kb = 0.0
        self.vy_peak = 0.0
        self.fall_t = 0
        self.cur_vx = -side * CLK.v(base) * 0.6
        self.set_vel(self.cur_vx, CLK.v(0.95))
        cx, cy = self.center()
        self.game.sfx.play('jump', 0.4, at=(cx, cy))
        self.game.fx.dust(cx + side * 2, cy, (170, 170, 170), 4, 0, 0.5)

    def cool_slide(self):
        return getattr(self, 'slide_cd', 0) < self.game.tick

    def slide_hit(self):
        if self.slide_t % 3:
            return
        cx, cy = self.center()
        d = self.slide_dir
        box = (min(cx + d * 1, cx + d * 6), max(cx + d * 1, cx + d * 6), cy - 4, cy + 1)
        sight = self.game.world.sight(cx, cy, box)
        r = self.game.combat.melee(self, {'stun': 0.6}, box, d, 14, 'kick', self.slide_hit_set, 2.0, push_all=True, sight=sight)
        if r > 0:
            self.game.sfx.play('kick', 0.8, at=(cx, cy))
        if self.slide_t == 1:
            self.slide_cd = self.game.tick + CLK.sec(0.5)

    def try_mantle(self, mv, spd):
        cx, cy = self.center()
        world = self.game.world
        front = int(round(cx + mv * 3.0))
        feet = getattr(self, 'foot_y', int(round(cy - 5)))      # lowest row of the legs (the row just above the ground)
        if not (world.terrain_at(front, feet) or world.terrain_at(front, feet + 1)):
            return
        if abs(self.vy_est) > CLK.v(0.15):
            return
        for h in range(1, 5):
            if all(not world.terrain_at(front, feet + h + k) for k in range(0, 7)):
                self.set_vel(mv * spd, CLK.v(math.sqrt(2 * 0.06 * (h + 1.4))))
                return

    def try_ledge(self, mv):
        if self.ledge is not None or self.cut or self.climbing or not self.box_on or self.stun_t > 0:
            return
        world = self.game.world
        bt = self.box.transform
        bw = self.box_w * PX
        bx, top = iround(bt.x), iround(bt.y)
        near = bx + bw if mv > 0 else bx - 1
        for col in (near, near + mv):
            if not any(world.terrain_at(col, r) for r in range(top - 2, top + 2)):
                continue
            for ye in range(top + 1, top - 3, -1):
                if world.terrain_at(col, ye) and not world.terrain_at(col, ye + 1):
                    plan = self.ledge_plan(mv, col, ye, bx)
                    if plan is not None:
                        self.ledge_grab(mv, col, ye, plan, bt)
                        return
                    break

    def ledge_plan(self, side, col, ye, bx):
        world = self.game.world
        bw = self.box_w * PX
        hx = col - bw if side > 0 else col + 1
        base = col + PX if side > 0 else col - bw + 1 - PX
        need = max(2, bw // 2)
        for off in range(0, PX * 4 + 1, PX):
            dx = base + side * off
            held = 0
            surf = ye
            for c in range(dx, dx + bw):
                rows = [r for r in range(ye - 8, ye + LEDGE_RISE + 1) if world.terrain_at(c, r)]
                if rows:
                    held += 1
                    surf = max(surf, rows[-1])
            if held < need:
                continue
            lo, hi = min(hx, dx, bx), max(hx, dx, bx) + bw
            cols = list(range(lo, hi, PX)) + [hi - 1]
            if any(world.terrain_at(c, r) for r in range(surf + 1, surf + self.box_h + 1) for c in cols):
                continue
            if any(world.terrain_at(c, r) for r in range(ye + 1, surf + 1) for c in range(hx, hx + bw, PX)):
                continue
            if hx != bx:
                if any(world.terrain_at(c, r) for r in range(ye - 3, ye) for c in range(hx, hx + bw, PX)):
                    return None
            return hx, dx, surf
        return None

    def ledge_grab(self, side, col, ye, plan, bt):
        self.ledge = dict(side=side, col=col, ye=ye, hx=plan[0], dx=plan[1], top=plan[2], x0=iround(bt.x), y0=iround(bt.y), t=0, total=CLK.sec(0.72))
        self.face = side
        self.move_dir = side
        self.atk_t = 0
        self.atk_kind = None
        self.parry_t = 0
        self.slide_t = 0
        self.cur_vx = 0.0
        self.kb = 0.0
        self.vy_peak = 0.0
        self.fall_t = 0
        self.set_gravity_scale(0.0)
        self.set_vel(0.0, 0.0)
        self.game.sfx.play('land', 0.3, at=self.center(), gap=0.1)

    def ledge_step(self, stunned):
        L = self.ledge
        side = L['side']
        it = self.intent
        self.face = side
        self.move_dir = side
        L['t'] += 1
        p = L['t'] / float(L['total'])
        if stunned or (it['down'] and p < 0.6) or not self.game.world.terrain_at(L['col'], L['ye']):
            self.ledge_release()
            return
        if L['t'] >= L['total']:
            bt = self.box.transform
            bt.x, bt.y = L['dx'], L['top'] + self.box_h
            self.ledge_release()
            if it['jump_held'] and self.adv_moves():
                self.jump_buf = CLK.sec(JUMP_BUFFER_S)
            return
        hy, ty = L['ye'] - 1, L['top'] + self.box_h
        a = anim.ease(p / 0.2)
        r = anim.ease((p - 0.2) / 0.48)
        s = anim.ease((p - 0.7) / 0.3)
        if p < 0.2:
            x = L['x0'] + (L['hx'] - L['x0']) * a
            y = L['y0'] + (hy - L['y0']) * a
        else:
            x = L['hx'] + (L['dx'] - L['hx']) * s
            y = hy + (ty - hy) * r
        bt = self.box.transform
        bt.x, bt.y = iround(x), iround(y)
        self.set_vel(0.0, 0.0)
        self.walk_v = 0.0
        self.vy_peak = 0.0
        self.fall_t = 0

    def ledge_release(self):
        self.ledge = None
        self.jump_buf = self.coyote = 0
        self.set_gravity_scale(1.0)
        self.set_vel(0.0, 0.0)
        self.cur_vx = 0.0
        self.walk_v = 0.0
        bt = self.body_t()
        self.last_rx = bt.x
        self.last_y = bt.y
        self.vy_est = 0.0
        self.vy_peak = 0.0
        self.fall_t = 0
        self.air_t = 0

    # ------------------------------------------------------------ POSE
    def pose_and_aim(self, stunned):
        it = self.intent
        fig = self.fig
        cx, cy = self.center()
        ax, ay = it['aim']
        sx, sy = cx, cy + 1.0
        phi = self.adapt_aim(math.atan2(2.0 * (ay - sy), ax - sx), sx, sy)
        self.aim_phi = phi
        crouched = (it['down'] or self.stoop) and self.grounded and self.slide_t == 0
        aimface = 1 if math.cos(phi) >= 0 else -1
        if self.ledge is not None:
            aimface = self.ledge['side']
        airborne = not self.grounded and (self.gnd_t > 4 or self.vy_est > CLK.v(0.25))
        if self.land_t > 0:
            self.land_t -= 1
        if self.getup_t > 0:
            self.getup_t -= 1
        self.recoil *= 0.8
        P = anim.compute(self, phi, aimface, stunned, crouched, airborne)
        self.lean += (P['lean'] - self.lean) * P['follow']
        tilt = int(round(clamp(self.lean, -46, 46)))
        if self.ai is None or self.game.tick % 2 == (self.pose_off) or self.atk_t > 0:
            if tilt != self.tilt:
                fig.pose({'torso': tilt})
                self.tilt = tilt
            sev = self.severed
            aiming = self.w['kind'] in ('gun', 'thrown') and not stunned and not self.scaling and self.atk_kind is None
            if self.ledge is not None:
                bend_l = bend_r = P.get('bend', 24.0)
            elif self.scaling:
                bend_l = bend_r = 24.0
            else:
                bend_l, bend_r = self.forearm_bend(P['larm'], aimface, aiming), self.forearm_bend(P['rarm'], aimface, aiming)
                bend_l, bend_r = P.get('lbend', bend_l), P.get('rbend', bend_r)
            P['lforearm'], P['rforearm'] = -aimface * bend_l, -aimface * bend_r
            arms = {'larm': P['larm'] - tilt, 'rarm': P['rarm'] - tilt, 'lforearm': P['lforearm'], 'rforearm': P['rforearm']}
            body = {'lthigh': P['lthigh'] - tilt, 'rthigh': P['rthigh'] - tilt, 'lshin': P['lshin'], 'rshin': P['rshin'], 'head': P['head'] - tilt}
            fig.pose({k: v for k, v in arms.items() if k not in sev})
            fig.pose({k: v for k, v in body.items() if k not in sev}, weight=P['limb_w'])
        self.update_hands(P['larm'], P['rarm'], P.get('lforearm', 0.0), P.get('rforearm', 0.0))
        self.speed_effects()
        self.combat_tick(phi)
        self.update_gun()
        self.swing_trail()

    def arm_gone(self, side):
        return any(n in self.severed for n in ARM_PARTS[side])

    @property
    def armless(self):
        return self.arm_gone('l') and self.arm_gone('r')

    def forearm_bend(self, arm, F, aiming):
        if aiming:
            return 6.0
        return 10.0 + min(30.0, 0.3 * max(0.0, -F * arm))

    @property
    def scaling(self):
        return self.ledge is not None or (self.climbing and (self.intent['jump_held'] or self.intent['down']))

    def climb_arms(self):
        """hand over hand: the arms alternate between reaching up and pulling down while the legs step on the rungs"""
        s = -1 if self.face > 0 else 1
        k = math.sin(self.phase)
        return (s * (125 + 55 * k), s * (125 - 55 * k))

    def aim_clear(self, sx, sy, phi, need):
        world = self.game.world
        c, k = math.cos(phi), math.sin(phi) * 0.5
        d = 1.0
        while d <= need:
            if world.terrain_at(int(round(sx + c * d)), int(round(sy + k * d))):
                return d
            d += 1.5
        return need + 1.0

    def adapt_aim(self, phi, sx, sy):
        self.blocked = False
        if self.w['kind'] not in ('gun', 'thrown') or self.scaling or self.game.is_human(self):
            self.low_key = None
            return phi
        tt = self.fig.parts['torso'].transform
        face = 1 if math.cos(phi) >= 0 else -1
        sx = tt.x + (self.box_w * 2 - 0.5 if face > 0 else 0.5)
        sy = tt.y - 0.5
        glen = len(self.w.get('sprite', ''))
        need = glen + (3 if self.spec['size'] == 'normal' else 4) * 2.0 + 1.0
        out, best, best_d = None, phi, self.aim_clear(sx, sy, phi, need)
        if best_d > need:
            out = phi
        for k in range(1, 10):
            if out is not None:
                break
            for sgn in (1, -1):
                cand = phi + math.radians(10 * k * sgn) * face
                if math.cos(cand) * face <= 0.03:
                    continue
                d = self.aim_clear(sx, sy, cand, need)
                if d > need:
                    out = cand
                    break
                if d > best_d + 0.01:
                    best, best_d = cand, d
        if out is None:
            self.blocked = True
            self.low_key = (self.box.transform.x, math.degrees(phi), face)
            return -math.pi / 2 + face * 0.17
        hx, hy = self.hand
        dx, dy = math.cos(out), math.sin(out) * 0.5
        world = self.game.world
        hit = any(world.terrain_at(int(round(hx + dx * t)), int(round(hy + dy * t))) for t in (0.0, glen * 0.5, glen))
        bx = self.box.transform.x
        key = getattr(self, 'low_key', None)
        deg = math.degrees(phi)
        if key is not None and (abs(key[0] - bx) > 2 or abs(key[1] - deg) > 14 or key[2] != face):
            key = None
        if hit and key is None:
            key = (bx, deg, face)
        self.low_key = key
        if key is not None:
            self.blocked = True
            return -math.pi / 2 + face * 0.17
        return out

    def update_hands(self, arm_l, arm_r, fore_l=0.0, fore_r=0.0):
        face = 1 if math.cos(self.aim_phi) >= 0 else -1
        side = 'r' if face > 0 else 'l'
        if self.arm_gone(side):
            side = 'l' if side == 'r' else 'r'
        names = [n for n in ARM_PARTS[side] if n not in self.severed and n in self.fig.parts]
        part = self.fig.parts[names[-1]] if names else None
        if part is None:
            return
        ang = (arm_r + fore_r) if side == 'r' else (arm_l + fore_l)
        cx, cy = part.transform.center()
        rad = math.radians(ang)
        dvx, dvy = -math.sin(rad), -math.cos(rad)
        half = 1.0 if self.spec['size'] == 'normal' else 1.5
        self.hand = (cx + dvx * half * 1.8, cy + dvy * half * 0.9)
        self.hand_ang = ang

    # ------------------------------------------------------------ COMBAT ACTIONS
    def combat_tick(self, phi):
        it = self.intent
        game = self.game
        pulled = it['atk_edge'] and not self.atk_was
        self.atk_was = it['atk']
        if self.ledge is not None:
            return
        if self.scaling:
            self.atk_t = 0
            self.atk_kind = None
            return
        if self.reload_t > 0:
            self.reload_t -= 1
            if self.reload_t == 0:
                self.finish_reload()
        if self.parry_t > 0:
            self.parry_t += 1
            if not it['parry'] or self.parry_t > CLK.sec(1.6):
                self.parry_t = 0
                self.parry_cd = CLK.sec(0.35)
        elif it['parry'] and self.parry_cd == 0 and self.stun_t == 0 and self.atk_t == 0 and not self.armless:
            self.parry_t = 1
            game.sfx.play('whoosh', 0.3, at=self.center())
        if self.atk_t > 0:
            self.atk_t -= 1
            total = self.atk_total
            frame = total - self.atk_t
            if frame < self.atk_strike:
                self.atk_aim = anim.aim_arm(self.aim_phi)
            if frame == self.atk_strike:
                self.melee_strike()
            if self.atk_t == 0:
                self.atk_kind = None
            return
        if self.stun_t > 0 or self.parry_t > 0 or self.slide_t > 0:
            return
        downed = self.fig.ragdolled
        if self.armless:
            if it['kick'] and self.cool == 0 and not downed:
                self.begin_melee('kick', 'kick', 1.15, 0.62)
            return
        if it['swap'] is not None:
            self.swap(it['swap'])
        if it['drop']:
            self.drop_weapon()
        if it['reload']:
            self.start_reload()
        if it['grenade']:
            self.throw_nade(phi)
        if it['kick'] and self.cool == 0 and not downed:
            self.begin_melee('kick', 'kick', 1.15, 0.62)
            return
        w = self.w
        kind = w['kind']
        wants = it['atk'] if (kind == 'gun' and w.get('auto')) or kind == 'fist' else it['atk_edge']
        if kind == 'thrown':
            if it['atk_edge']:
                self.throw_nade(phi)
            return
        if wants and self.cool == 0 and (self.reload_t == 0 or (pulled and kind == 'gun' and self.inv[self.cur]['ammo'] > 0)):
            if kind == 'gun':
                self.shoot(phi)
            else:
                self.begin_melee('swing' if kind == 'melee' else 'punch', 'swing' if kind == 'melee' else 'punch', w['rate'], w['rate'])
        elif it['atk_edge'] and kind == 'gun' and self.reload_t == 0 and self.inv[self.cur]['ammo'] <= 0:
            game.sfx.play('empty', 0.5, at=self.center())
            self.start_reload()

    def begin_melee(self, kind, style, rate, dur):
        self.atk_kind = style
        self.atk_total = max(4, CLK.sec(dur))
        self.atk_t = self.atk_total
        self.atk_strike = max(1, int(self.atk_total * (0.58 if style == 'kick' else 0.45)))
        self.cool = CLK.sec(rate)
        self.atk_hit = set()
        self.atk_aim = anim.aim_arm(self.aim_phi)
        rise = math.sin(self.aim_phi)
        self.kick_dir = 1 if rise > 0.35 else -1 if rise < -0.2 else 0
        if style != 'kick':
            self.punch_side ^= 1   # alternates jab / cross and the katana's two cuts
        self.prev_seg = None
        self.game.sfx.play('whoosh', 0.35, at=self.center())

    def melee_shape(self):
        face = 1 if math.cos(self.aim_phi) >= 0 else -1
        cx, cy = self.center()
        cx -= self.atk_shift   # leaning in must not add reach
        if self.atk_kind == 'kick':
            ox, oy = cx + face * 0.5, cy - 1.0
            mid, half, rin, rout = math.atan2(self.kick_dir, face), 0.62, 2.0, 18.0
        elif self.atk_kind == 'swing':
            ox, oy = cx, cy + 1.2
            mid, half, rin, rout = self.aim_phi, 1.45, 1.0, 10.0 + self.w.get('reach', 3) * 2.4
        else:
            ox, oy = cx + face * 0.5, cy + 1.2
            mid, half, rin, rout = self.aim_phi, 0.64, 2.0, 15.0
        box = (ox - rout, ox + rout, oy - rout * 0.5, oy + rout * 0.5)
        return sector_test(ox, oy, mid, half, rin, rout), box, (ox, oy, mid, half, rin, rout)

    def melee_strike(self):
        game = self.game
        w = self.w
        cx, cy = self.center()
        face = 1 if math.cos(self.aim_phi) >= 0 else -1
        if self.atk_kind == 'kick':
            dmg, force, snd, ww = 12, 2.0, 'kick', {'stun': 0.0}
        elif self.atk_kind == 'swing':
            dmg, force, snd, ww = w.get('dmg', 8), w.get('force', 1.0) * 2.0, w.get('sfx', 'punch'), w
        else:
            dmg, force, snd, ww = 8, 1.2, 'punch', {'stun': 0.0}
        region, box, (ox, oy, mid, half, rin, rout) = self.melee_shape()
        sight = game.world.sight(cx, oy, box)
        r = game.combat.melee(self, ww, box, face, dmg, 'blade' if (self.atk_kind == 'swing' and w.get('blade')) else 'blunt', self.atk_hit, force, region, push_all=self.atk_kind == 'kick', sight=sight, aim=(math.cos(mid), math.sin(mid)))
        if self.atk_kind != 'swing' and cfg['graphics']['trails']:
            game.fx.slash(sector_test(ox, oy, mid, half, rout * 0.35, rout), box, sight=sight)
        if r > 0:
            game.sfx.play(snd, 0.8, at=(cx, cy))
            game.stat('melee_hits')
        self.push(face * CLK.v(0.1) * 0.35)

    def speed_effects(self):
        pos = self.center()
        last = self.last_pos
        self.last_pos = pos
        if self.dead or last is None or not cfg['graphics']['trails']:
            return
        dx, dy = pos[0] - last[0], pos[1] - last[1]
        if math.hypot(dx, dy * 2.0) > CLK.v(3.5):
            self.game.fx.trail(last, pos, mix(self.spec['armor'], (255, 255, 255), 0.35))

    def swing_trail(self):
        if self.atk_t > 0 and self.atk_kind == 'swing' and self.gun_o is not None and cfg['graphics']['trails']:
            t = 1.0 - self.atk_t / float(self.atk_total)
            seg = (self.hand, self.muzzle)
            if 0.3 <= t <= 0.75 and self.prev_seg is not None:
                cx, cy = self.center()
                self.game.fx.swoosh(self.prev_seg[0], self.prev_seg[1], seg[0], seg[1], mix(self.w.get('color', (240, 240, 240)), (255, 255, 255), 0.4), origin=(cx, cy + 1.2))
            self.prev_seg = seg
        else:
            self.prev_seg = None

    def try_parry(self, attacker, dirx, kind):
        if self.parry_t <= 0 or self.dead or kind in ('blast', 'beam'):
            return False
        face = 1 if math.cos(self.aim_phi) >= 0 else -1
        if dirx * face > 0:
            return False
        perfect = self.parry_t <= CLK.sec(0.3)
        game = self.game
        cx, cy = self.center()
        game.fx.sparks(cx + face * 3, cy + 1, (255, 255, 200), 14)
        game.fx.flash(cx + face * 3, cy + 1, (255, 255, 220), 10, 0.12)
        if perfect:
            game.sfx.play('parry_perfect', 0.9, at=(cx, cy))
            attacker.stun(1.0)
            game.fx.text(cx, cy + 3, 'PARRY!', (255, 255, 120), 0.8)
            game.fx.shake(0.7)
            self.parry_flash = 8
            self.cool = 0
            if game.is_human(self):
                game.stat('parries')
        else:
            game.sfx.play('block', 0.8, at=(cx, cy))
            self.hp -= 2
        return perfect

    def on_parried(self):
        self.atk_t = 0
        self.atk_kind = None
        self.stun(0.9)

    # ------------------------------------------------------------ WEAPONS
    def shoot(self, phi):
        if getattr(self, 'blocked', False):
            return
        slot = self.inv[self.cur]
        w = self.w
        game = self.game
        if slot['ammo'] <= 0:
            game.sfx.play('empty', 0.5, at=self.center())
            self.cool = CLK.sec(0.3)
            self.start_reload()
            return
        self.reload_t = 0
        slot['ammo'] -= 1
        self.cool = max(1, CLK.sec(w['rate'] * (ENEMY_RATE if self.ai is not None and self.team == 1 else 1.0)))
        mx, my = self.muzzle
        sm = 1.0 + (0.5 if not self.grounded else 0) + (0.6 if abs(self.walk_v) > 0.1 else 0)
        if self.ai is not None:
            if self.team == 1:
                sm *= ENEMY_SPREAD - self.spec.get('aim', 0.6) * 0.4     # hostiles are sloppy
            else:
                sm *= 1.0 - self.spec.get('aim', 0.6) * 0.5
        game.combat.fire(self, self.wid, mx, my, phi, sm)
        game.fx.sparks(mx, my, w['color'], 2, math.cos(phi) * 0.5, math.sin(phi) * 0.3)
        game.fx.flash(mx, my, w['color'], 9, 0.08)
        rec = w['recoil'] * (0.6 if self.grounded else 1.0)
        self.recoil = min(14.0, self.recoil + 3.0 + rec * 5.0)
        self.push(-math.cos(phi) * CLK.v(0.05) * rec)
        if game.is_human(self):
            game.stat('shots')
            if self is game.player:
                game.fx.shake(rec * 0.35)
        if slot['ammo'] <= 0 and slot['reserve'] > 0:
            self.start_reload()

    def start_reload(self):
        slot = self.inv.get(self.cur)
        if not slot or self.w['kind'] != 'gun' or self.reload_t > 0:
            return
        if slot['ammo'] >= self.w['mag'] or slot['reserve'] <= 0:
            if self.ai is not None and slot['reserve'] <= 0 and slot['ammo'] <= 0:
                slot['reserve'] = self.w['mag']
            else:
                return
        self.reload_t = CLK.sec(self.w['reload'])
        self.game.sfx.play('reload', 0.6, at=self.center())

    def finish_reload(self):
        slot = self.inv.get(self.cur)
        if not slot or self.w['kind'] != 'gun':
            return
        need = self.w['mag'] - slot['ammo']
        take = min(need, slot['reserve'])
        slot['ammo'] += take
        slot['reserve'] -= take
        self.game.sfx.play('reload_done', 0.6, at=self.center())

    def throw_nade(self, phi):
        slot = self.inv.get('throw')
        if not slot or slot['ammo'] <= 0:
            return
        slot['ammo'] -= 1
        cx, cy = self.center()
        power = 1.0
        if self.game.is_human(self):
            ax, ay = self.intent['aim']
            power = clamp(math.hypot(ax - cx, (ay - cy) * 2) / 28.0, 0.5, 1.4)
        x, y = self.game.world.clear_point(cx, cy, cx + math.cos(phi) * 3, cy + 2 + math.sin(phi))
        self.game.combat.throw(self, slot['id'], x, y, phi, power)
        self.cool = CLK.sec(0.5)
        if slot['ammo'] <= 0:
            del self.inv['throw']

    def swap(self, which):
        order = ['melee', 'side', 'main', 'throw']
        if which in ('next', 'prev'):
            avail = [s for s in order[:3] if s in self.inv]
            i = avail.index(self.cur) if self.cur in avail else 0
            which = avail[(i + (1 if which == 'next' else -1)) % len(avail)]
        elif isinstance(which, int):
            which = order[which]
        if which in self.inv and which != self.cur and which != 'throw':
            self.cur = which
            self.reload_t = 0
            self.refresh_gun()
            self.game.sfx.play('pickup', 0.3, at=self.center())

    def drop_weapon(self):
        if self.cur == 'melee' and self.wid == 'fists':
            return
        slot = self.inv.get(self.cur)
        if slot and WEAPONS[slot['id']]['kind'] == 'thrown' and slot['ammo'] > 1:
            slot['ammo'] -= 1
            cx, cy = self.center()
            self.game.world.add_item('weapon', cx + self.face * 3, cy + 2, wid=slot['id'], ammo=1, vx=self.face * 0.3, vy=0.3)
            return
        slot = self.inv.pop(self.cur, None)
        if slot and slot['id'] != 'fists':
            cx, cy = self.center()
            self.game.world.add_item('weapon', cx + self.face * 3, cy + 2, wid=slot['id'], ammo=slot['ammo'], reserve=slot.get('reserve'), vx=self.face * 0.3, vy=0.3)
        if self.cur == 'melee':
            self.inv['melee'] = dict(id='fists', ammo=0, reserve=0)
        else:
            self.cur = 'melee'
        self.refresh_gun()

    def add_ammo(self, frac=1.0):
        for slot in ('side', 'main'):
            s = self.inv.get(slot)
            if s:
                s['reserve'] += int(WEAPONS[s['id']]['mag'] * 2 * frac)

    # ------------------------------------------------------------ DAMAGE
    def hurt(self, name, dmg, attacker, kind, x, y, dx, dy, force):
        if self.god or self.invuln > 0 or name in self.severed:
            return 0
        game = self.game
        grp = GROUPS.get(name, 'torso')
        if kind != 'blast':
            dmg *= PART_DMG_MULT[grp]
        if game.is_human(self):
            if not (game.rules and game.rules.versus):
                dmg *= (0.7, 1.0, 1.3, 1.7)[min(3, cfg['gameplay']['difficulty'])]
            if attacker is not None and attacker is not self and attacker.ai is not None and attacker.team == 1:
                dmg *= ENEMY_DMG
            if grp == 'head' and not self.dead and kind != 'blast' and attacker is not None and attacker is not self:
                dmg = min(dmg, self.hp_max * HEAD_HIT_CAP)
        if self.armor > 0 and grp in ('torso', 'head') and kind != 'blast':
            ab = min(self.armor, dmg * 0.5)
            self.armor -= ab
            dmg -= ab
        if self.dead:
            dmg *= 0.7
        dmg = max(0.0, dmg)
        if dmg <= 0:
            return 0
        if self.dead and self.asleep_body:
            self.wake_body()
        if not self.px_max:
            self.px_max = {n: len(q.physics.getpixels()) for n, q in self.fig.parts.items() if getattr(q, 'physics', None) is not None}
        self.ph[name] -= dmg
        if not self.dead:
            self.hp -= dmg * (0.65 if grp in ('arm', 'forearm', 'thigh', 'shin') else 1.0)
        self.last_attacker = attacker or self.last_attacker
        self.last_hit_t = game.tick
        if grp == 'head' and kind != 'fall' and not self.dead:
            self.impact_t = game.tick
        fx = game.fx
        col = self.spec['blood']
        part = self.fig.parts.get(name)
        if self.dead:
            force *= 0.25
        if self.robot:
            fx.sparks(x, y, (255, 230, 120), 4)
            fx.emit('blood', x, y, dx * 0.4, 0.2, col, int(dmg / 12) + 1, 0.5, 1.0)
            game.sfx.play('hit_metal', 0.6, at=(x, y), gap=0.04)
        else:
            fx.blood(x, y, dx, dy, int(dmg / 6) + 1, col)
            game.sfx.play('hit_head' if grp == 'head' else 'hit_flesh', 0.7, at=(x, y), gap=0.04)
        if self is game.player:
            game.hurt_flash(dmg)
        elif attacker is not None and attacker is game.player and attacker.team != self.team and not self.dead:
            game.hit_mark(False, grp == 'head')
        if part is not None:
            if self.box_on:
                if kind != 'blast' or getattr(self, 'blast_t', -1) != game.tick:
                    self.blast_t = game.tick
                    self.push(dx * force * CLK.v(0.12), dy * force * CLK.v(0.06) + CLK.v(0.01))
            else:
                m = part.physics.mass
                part.physics.xvel += dx * force * CLK.v(0.2) * m
                part.physics.yvel += dy * force * CLK.v(0.1) * m + CLK.v(0.02) * m
            if cfg['gameplay']['dismember'] and (dmg >= (4 if self.dead else 12) or kind in ('blast', 'blade')) and kind != 'beam':
                r = clamp(dmg / (12.0 if self.dead else 22.0), 1.0, 3.5) if kind != 'blast' else 1.5
                if kind == 'blade':
                    r = 1.6
                if not self.dead and grp in ('head', 'torso'):
                    r = min(r, 1.0)
                elif name == 'torso':
                    r = min(r, 1.6)
                if self.dead:
                    keep = 4 if name == 'torso' else 0
                else:
                    keep = 14 if kind == 'blast' else 9 if name == 'torso' else 6
                spared = not self.dead and (kind == 'blast' and name == 'head' or grp in ('head', 'torso') and self.near_neck(x, y, r))
                if len(part.physics.getpixels()) > keep and not spared:
                    part.transform.cut(int(round(x)), int(round(y)), r)
                    self.fragment(part, dx, dy)
        if kind != 'blast' and self.rag_t == 0 and not self.dead and (dmg > 40 or force > 2.5 and dmg > 18):
            self.go_ragdoll(rnd(0.6, 1.3))
        if self.team != 0 and attacker is not None and attacker.team != self.team:
            game.alert(x, y, self.team, attacker)
        if not self.dead and 'head' in self.fig._detached and 'head' not in self.severed:
            self.sever('head', dx, dy, force)
        limit = -self.ph_max[name] * CORPSE_JOINT if self.dead else 0
        neck_holds = name == 'head' and not self.dead and self.hp > 0
        if self.ph[name] <= limit and name not in self.severed and not neck_holds and cfg['gameplay']['dismember']:
            self.sever(name, dx, dy, force)
        elif self.ph[name] <= 0 and grp == 'torso' and not self.dead:
            self.die('destroyed', attacker)
        if not self.dead:
            self.wreck_check(name, attacker, dx, dy, force)
        if self.hp <= 0 and not self.dead:
            self.die('killed', attacker, headshot=(grp == 'head'))
        return dmg

    def near_neck(self, x, y, r):
        head = self.fig.parts.get('head')
        joint = getattr(head, 'joint', None)
        if joint is None:
            return False
        for edge in joint._edges.values():
            if edge.follower is joint:
                px, py = edge.pin()
                return math.hypot((x - px) * head.transform.aspect, y - py) <= r + NECK_GUARD
        return False

    def fragment(self, part, dx, dy):
        if part is None or getattr(part, 'transform', None) is None:
            return
        pieces = []
        try:
            part.transform.split(lambda found: pieces.extend(found), diagonal=False)
        except Exception:
            return
        if len(pieces) > 1:
            for nm, q in self.fig.parts.items():
                if nm == 'torso' and q is not part:
                    self.root = q
        game = self.game
        col = self.spec['blood']
        keep = {id(q) for q in self.fig.parts.values()}
        pm = game.part_map
        if part in pm:
            info = pm.pop(part)
            heir = next((q for nm, q in self.fig.parts.items() if nm == info[1]), None)
            if heir is not None:
                pm[heir] = info
        for q in pieces:
            if id(q) in keep or getattr(q, 'transform', None) is None:
                continue
            n = len(q.physics.getpixels())
            t = q.transform
            if n < 2:
                game.fx.blood(t.x, t.y, dx, dy, 2, col)
                q.discard()
                continue
            self.free_part(q)
            q.tk = 'gib'
            q.gib_t = CLK.sec(12)
            game.gibs.append(q)
            q.physics.xvel += (dx * 0.25 + rnd(-0.2, 0.2)) * CLK.v(1) * q.physics.mass
            q.physics.yvel += rnd(0.1, 0.5) * CLK.v(1) * q.physics.mass
            q.physics.avel += rnd(-20, 20) * q.physics.mass * 0.2
            game.fx.blood(t.x, t.y, dx, dy, 2, col)

    def wreck_check(self, name, attacker, dx, dy, force):
        if self.dead or not self.px_max:
            return
        left = {}
        for n, q in self.fig.parts.items():
            if n in self.severed or getattr(q, 'physics', None) is None:
                continue
            left[n] = len(q.physics.getpixels())
        for n, frac in (('torso', 0.4),):
            m = self.px_max.get(n, 0)
            if m and n in left and left[n] <= m * frac:
                self.die('destroyed', attacker)
                return
        if sum(1 for n in ('larm', 'rarm', 'lthigh', 'rthigh') if n in self.severed) >= 3:
            self.die('destroyed', attacker)
            return
        total = sum(self.px_max.values())
        if total and sum(left.values()) <= total * 0.4:
            self.die('destroyed', attacker)
            return
        if name in left and not left[name] and self.px_max.get(name) and name not in ('head', 'torso'):
            self.sever(name, dx, dy, force)

    def sever(self, name, dx, dy, force, restore=False):
        game = self.game
        fx = game.fx
        col = self.spec['blood']
        if name == 'torso':
            cx, cy = self.center()
            for n in list(self.fig.names):
                if n != 'torso' and n not in self.severed:
                    try:
                        sub = set(self.fig._subtree(n))
                        self.fig.detach(n)
                        self.severed |= sub
                        for m in sub:
                            q = self.fig.parts.get(m)
                            if q is not None and getattr(q, 'tk', None) != 'gib':
                                self.free_part(q)
                                q.tk = 'gib'
                                q.gib_t = CLK.sec(12)
                                game.gibs.append(q)
                                q.physics.xvel += (dx * 0.4 + rnd(-0.3, 0.3)) * CLK.v(1) * q.physics.mass
                                q.physics.yvel += rnd(0.2, 0.7) * CLK.v(1) * q.physics.mass
                    except Exception:
                        pass
            fx.gore(cx, cy, col, 14, dx * 0.5, 0.5)
            fx.sparks(cx, cy, (255, 200, 100), 8) if self.robot else None
            game.sfx.play('gib', 1.0, at=(cx, cy))
            game.fx.shake(1.2)
            self.die('gibbed', self.last_attacker, gibbed=True)
            return
        subtree = set(self.fig._subtree(name)) if hasattr(self.fig, '_subtree') else {name}
        freed = self.fig.detach(name)
        self.severed |= subtree
        for n in subtree:
            p = self.fig.parts.get(n)
            if p is not None:
                self.free_part(p)
                p.tk = 'gib'
                p.gib_t = CLK.sec(25)
                game.gibs.append(p)
                p.physics.xvel += dx * CLK.v(0.4) * p.physics.mass
                p.physics.yvel += CLK.v(0.35) * p.physics.mass
                p.physics.avel += rnd(-40, 40) * p.physics.mass * 0.2
        if restore:
            self.refresh_gun()
            return
        cx, cy = self.fig.parts[name].transform.center() if name in self.fig.parts else self.center()
        fx.gore(cx, cy, col, 9, dx * 0.5, 0.4)
        game.sfx.play('limb', 0.9, at=(cx, cy))
        game.stat('limbs')
        if name == 'head':
            if not self.dead:
                self.die('decapitated', self.last_attacker, headshot=True)
            return
        self.bleed += 3.0
        if self.armless:
            self.reload_t = 0
            self.parry_t = 0
            if self.atk_kind != 'kick':
                self.atk_t = 0
                self.atk_kind = None
        self.refresh_gun()

    def free_part(self, p):
        """a severed piece is a real physical object again"""
        ph = p.physics
        if self.box_on:
            vx, vy = self.get_vel()
            ph.xvel, ph.yvel = vx * ph.mass, vy * ph.mass
        ph.phantom = False
        ph.gravity = None
        ph.dynamic = True
        ph.unghost(self.ghost_cb)

    def go_ragdoll(self, sec, knock=True):
        if self.dead:
            return
        if self.climbing:
            self.climbing = False
        self.ledge = None
        self.enter_ragdoll()
        self.set_gravity_scale(1.0)
        self.rag_t = max(self.rag_t, CLK.sec(sec))
        if knock:
            self.ko_t = max(self.ko_t, CLK.sec(sec))
            self.reload_t = 0
        self.rag_wait = 0
        if not self.fig.ragdolled:
            self.rag_v = (0.0, 0.0)
            self.go_limp()
            self.set_limits(False)
            self.fig.ragdoll(True, solid=True)
            self.set_physical(True)
            self.set_friction(0.35)
            self.game.sfx.play('ragdoll', 0.4, at=self.center())
        self.parry_t = 0
        self.atk_t = 0
        if self.gun_o is not None:
            self.update_gun()

    def clamp_speed(self):
        cap = CLK.v(5.0)
        ps = list(self.fig.parts.values())
        if self.box_on and getattr(self, 'box', None) is not None:
            ps.append(self.box)
        for p in ps:
            ph = getattr(p, 'physics', None)
            if ph is None:
                continue
            sp = math.hypot(ph.xvel, ph.yvel) / max(1.0, ph.mass)
            if sp > cap:
                k = cap / sp
                ph.xvel *= k
                ph.yvel *= k

    def clamp_spin(self):
        for p in self.fig.parts.values():
            ph = p.physics
            cap = 45.0 * ph.mass
            if ph.avel > cap:
                ph.avel = cap
            elif ph.avel < -cap:
                ph.avel = -cap

    def sag(self):
        fig = self.fig
        nodes = fig._nodes
        kids = {}
        for n, node in nodes.items():
            if node['parent'] is not None and n in fig.parts and n not in fig._detached:
                kids.setdefault(node['parent'], []).append(n)

        def tree(n):
            out = [n]
            for k in kids.get(n, ()):
                out += tree(k)
            return out

        def pull(names, pivot, target):
            m = i = mx = 0.0
            for n in names:
                p = fig.parts[n]
                ph = p.physics
                c = p.transform.center()
                dx = (c[0] - pivot[0]) * p.transform.aspect
                dy = c[1] - pivot[1]
                m += ph.mass
                mx += ph.mass * dx
                i += ph.mass * (dx * dx + dy * dy + 1.5)
            if i > 0 and target.physics.dynamic:
                target.physics.avel += math.degrees(0.06 * mx / i) * target.physics.mass

        pins = []
        for n in kids.get('torso', ()):
            if n in LEG_PARTS_ALL:
                part = fig.parts[n]
                for e in part.joint._edges.values():
                    if e.follower is part.joint:
                        pins.append(e.pin())
        if pins and 'torso' in fig.parts:
            hip = (sum(p[0] for p in pins) / len(pins), sum(p[1] for p in pins) / len(pins))
            upper = [n for n in tree('torso') if n not in LEG_PARTS_ALL and n not in LEG_PARTS_ALL_SHIN]
            pull(upper, hip, fig.parts['torso'])
        for n, node in nodes.items():
            if node['parent'] is None or n not in fig.parts or n in fig._detached:
                continue
            part = fig.parts[n]
            if not part.physics.dynamic:
                continue
            for e in part.joint._edges.values():
                if e.follower is part.joint:
                    pull(tree(n), e.pin(), part)
                    break
        terrain_at = self.game.world.terrain_at
        for n in ARM_PARTS['l'] + ARM_PARTS['r'] + LEG_PARTS:
            part = fig.parts.get(n)
            if part is None or n in fig._detached or not part.physics.dynamic:
                continue
            cells = part.physics.getpixels()
            if not cells:
                continue
            low = min(c[1] for c in cells)
            tips = [c[0] for c in cells if c[1] == low]
            tx = sum(tips) / len(tips)
            if not any(terrain_at(x, low - 1) for x in tips):
                continue
            for e in part.joint._edges.values():
                if e.follower is part.joint:
                    pin = e.pin()
                    dx = (pin[0] - tx) * part.transform.aspect
                    dy = pin[1] - low
                    part.physics.avel += math.degrees(0.06 * 2.5 * dx / (dx * dx + dy * dy + 1.5)) * part.physics.mass
                    break
        for p in fig.parts.values():
            if p.physics.dynamic:
                p.physics.avel *= 0.94 if self.fig.grounded else 0.985

    def tear(self):
        fig = self.fig
        strain = self.__dict__.setdefault('tear_strain', {})
        for n in list(fig.names):
            node = fig._nodes.get(n)
            if node is None or node['parent'] is None or n in fig._detached or n in self.severed:
                continue
            p = fig.parts.get(n)
            if p is None:
                continue
            try:
                edge = next(e for e in p.joint._edges.values() if e.follower is p.joint)
                dist = edge.error(False)[2]
            except Exception:
                continue
            limit = 10.0 if n == 'head' else 4.0
            if dist > limit:
                strain[n] = strain.get(n, 0) + 1
                if strain[n] >= (CLK.sec(0.4) if n == 'head' else 1):
                    self.sever(n, 0.0, 0.0, 0.0)
                    return
            else:
                strain.pop(n, None)

    def body_impact(self, limit):
        ph = self.main_phys()
        if ph is None:
            return
        m = max(1.0, ph.mass)
        vx, vy = ph.xvel / m / CLK.k, ph.yvel / m / CLK.k
        ox, oy = self.rag_v
        self.rag_v = (vx, vy)
        was = math.hypot(ox, oy)
        if was < limit or math.hypot(vx, vy) > was or math.hypot(ox - vx, oy - vy) < limit * 0.7:
            return
        if self.game.tick - self.impact_t < CLK.sec(0.4) or self.god or not cfg['gameplay']['fall_damage']:
            return
        self.impact_t = self.game.tick
        dmg = min(80.0, (was - limit * 0.8) * 35)
        cx, cy = self.center()
        self.game.sfx.play('thud', 0.8, at=(cx, cy))
        self.game.fx.dust(cx, cy - 2, (170, 160, 170), 5)
        for name, share in (('torso', 1.0), ('head', 0.4)):
            part = self.fig.parts.get(name)
            if part is not None and name not in self.severed and getattr(part, 'transform', None) is not None:
                self.hurt(name, dmg * share, None, 'fall', cx, cy, 0.0, 1.0, 0.0)

    def update_ragdoll(self):
        self.body_impact(1.4)
        if self.dead:
            return
        self.tear()
        self.sag()
        self.clamp_spin()
        self.clamp_speed()
        self.rag_t -= 1
        self.rag_wait += 1
        self.aim_phi = math.atan2(2.0 * (self.intent['aim'][1] - self.center()[1]), self.intent['aim'][0] - self.center()[0])
        self.ko_t = max(0, self.ko_t - 1)
        legless = bool(self.severed & set(LEG_PARTS))
        if legless and self.ko_t == 0 and self.stun_t <= 0:
            self.crawl()
        if (self.game.is_human(self) or self.adv_moves()) and self.ko_t == 0 and legless:
            self.downed_combat()
        else:
            self.ragdoll_hands()
            self.update_gun()
        if self.rag_t <= 0:
            p = self.main_phys()
            sp = (abs(p.xvel) + abs(p.yvel)) / max(1.0, p.mass) if p is not None else 0.0
            low = sp < 0.12
            if (low and self.fig.grounded) or self.rag_wait > CLK.sec(6):
                if self.severed & set(LEG_PARTS):
                    self.rag_t = 1
                    return
                self.stand_up()

    def crawl(self):
        it = self.intent
        mv = it['mv']
        if not mv or self.fig is None or not self.fig.grounded:
            self.crawl_t = 0
            return
        self.crawl_t += 1
        pulse = 0.35 + 0.65 * max(0.0, math.sin(self.crawl_t * 0.28 * 30.0 / CLK.fps))
        sp = CLK.v(WALK_SPEED * 0.3 * self.spec['speed'] * it.get('boost', 1.0) * pulse)
        for n in ('torso', 'head', 'larm', 'rarm', 'lforearm', 'rforearm'):
            q = self.fig.parts.get(n)
            ph = getattr(q, 'physics', None)
            if ph is None or n in self.severed or not ph.dynamic:
                continue
            ph.xvel += (mv * sp * ph.mass - ph.xvel) * 0.3
        self.face = mv

    def ragdoll_hands(self):
        rot = {n: self.fig.parts[n].transform.rotation for n in ARM_PARTS['l'] + ARM_PARTS['r'] if n in self.fig.parts and n not in self.severed}
        self.update_hands(rot.get('lforearm', rot.get('larm', 0.0)), rot.get('rforearm', rot.get('rarm', 0.0)))

    def downed_combat(self):
        self.blocked = False
        self.atk_shift = 0
        self.walk_v = 0.0
        self.grounded = self.fig.grounded
        self.recoil *= 0.8
        self.face = 1 if math.cos(self.aim_phi) >= 0 else -1
        self.ragdoll_hands()
        self.combat_tick(self.aim_phi)
        self.drive_arms()
        self.ragdoll_hands()
        self.dress()
        self.update_gun()
        self.swing_trail()

    def dress(self):
        face = 1 if self.face >= 0 else -1
        if face == self.look_face or self.dead:
            return
        self.look_face = face
        tw, th = DIMS[self.spec['size']]['torso']
        for name, text in (('torso', torso_text(tw, th, self.spec, face)), ('head', head_text(DIMS[self.spec['size']]['head'][0], self.spec, face))):
            part = self.fig.parts.get(name)
            if part is not None and name not in self.severed and getattr(part, 'transform', None) is not None:
                part.transform.text = text

    def drive_arms(self):
        if self.armless or self.stun_t > 0:
            return
        if self.atk_t > 0 and self.atk_kind in ('punch', 'swing'):
            P = anim.blank()
            anim.attack_pose(self, self.face, P, 1.0 - self.atk_t / float(self.atk_total), False)
            goals = {}
            for s in ('l', 'r'):
                goals[s + 'arm'] = P[s + 'arm']
                goals[s + 'forearm'] = P[s + 'arm'] - self.face * P[s + 'bend']
        elif self.w['kind'] in ('gun', 'thrown'):
            a = anim.arm_angle_of(self.aim_phi)
            goals = {n: a for n in ARM_PARTS['l'] + ARM_PARTS['r']}
        else:
            return
        for n, goal in goals.items():
            part = self.fig.parts.get(n)
            if part is None or n in self.severed or not part.physics.dynamic:
                continue
            turn = (goal - part.transform.rotation + 180.0) % 360.0 - 180.0
            part.physics.avel = turn * 0.35 * part.physics.mass

    def set_friction(self, f):
        for p in self.fig.parts.values():
            p.physics.friction = f

    def stand_up(self):
        self.set_friction(0.0)
        self.set_physical(False)
        self.fig.ragdoll(False)
        self.set_limits(True)
        self.fig.pose({'torso': 0}, reset=True)
        self.lean = 0.0
        self.tilt = 0
        self.leave_ragdoll()
        self.rag_t = self.ko_t = 0
        self.getup_total = max(2, CLK.sec(0.25))
        self.getup_t = self.getup_total
        self.stun(0.25)

    def track_fall(self):
        if self.ledge is not None:
            self.vy_peak = 0.0
            self.fall_t = 0
            return
        air = self.fall_t
        if self.settling:
            # just spawned (or teleported): wait for the first landing, so spawning above the ground never hurts
            self.settle_t += 1
            self.settle_ground = self.settle_ground + 1 if self.grounded else 0
            if self.settle_ground >= 3 or self.settle_t > CLK.sec(6):
                self.settling = False
            self.vy_peak = 0.0
            self.fall_t = 0
            return
        if self.game.tick < getattr(self, 'fall_grace', 0):
            self.vy_peak = 0.0
            self.fall_t = 0
            return
        self.fall_t = 0 if self.grounded else self.fall_t + 1
        vy = self.vy_est
        if vy < self.vy_peak:
            self.vy_peak = vy
        if self.grounded and self.vy_peak < -CLK.v(2.0) and cfg['gameplay']['fall_damage'] and air > 6:
            sp = -self.vy_peak / CLK.k
            dmg = min(100.0, (sp - 2.0) * 40)
            cx, cy = self.center()
            self.game.sfx.play('thud', 0.8, at=(cx, cy))
            self.game.fx.dust(cx, cy - 4, (170, 160, 170), 6)
            if dmg > 4 and not self.god:
                for n in ('lshin', 'rshin', 'lthigh', 'rthigh'):
                    if n in self.ph:
                        self.hurt(n, dmg * 0.6, None, 'fall', cx, cy - 3, 0, 1, 0)
                if dmg > 45:
                    self.go_ragdoll(1.4)
        if self.grounded:
            if self.vy_peak < -CLK.v(0.5):
                self.game.sfx.play('land', 0.3, at=self.center(), gap=0.1)
            if self.vy_peak < -CLK.v(0.6) and air > 5:
                self.land_total = CLK.sec(min(0.34, 0.10 + (-self.vy_peak / CLK.k) * 0.07))
                self.land_t = self.land_total
            self.vy_peak = 0.0

    # ------------------------------------------------------------ DEATH
    def die(self, cause, attacker, headshot=False, gibbed=False):
        if self.dead:
            return
        game = self.game
        self.dead = True
        self.dead_t = 0
        self.hp = 0
        cx, cy = self.center()
        if self.climbing:
            self.climbing = False
        self.ledge = None
        self.enter_ragdoll()
        self.set_gravity_scale(1.0)
        for p in self.fig.parts.values():
            p.physics.drag = None
        if not self.fig.ragdolled:
            self.go_limp()
            self.set_limits(False)
        self.fig.ragdoll(True, solid=True)
        self.set_physical(True)
        self.set_friction(0.6)
        if self.gun_o is not None:
            self.gun_o.discard()
            self.gun_o = None
        if self.robot:
            game.sfx.play('death_robot', 0.9, at=(cx, cy))
            game.fx.sparks(cx, cy, (255, 220, 100), 14)
            game.fx.boom(cx, cy, 3)
        else:
            game.sfx.play('death', 0.7, at=(cx, cy))
            game.fx.blood(cx, cy, 0, 0.3, 6, self.spec['blood'])
        for slot in list(self.inv.values()):
            if slot['id'] != 'fists':
                game.world.add_item('weapon', cx + rnd(-1.5, 1.5), cy + 4, wid=slot['id'], ammo=slot['ammo'], reserve=slot.get('reserve'), vx=rnd(-0.3, 0.3), vy=rnd(0.2, 0.4))
        if self.kind not in ('player',) and random.random() < 0.25:
            game.world.spawn_loot(random.choice(('medkit', 'ammo', 'ammo')), cx, cy + 2)
        game.on_death(self, attacker, cause, headshot)
        if self.ai is not None:
            self.ai = None

    def shed_loose(self):
        for n in self.fig._detached - self.severed:
            p = self.fig.parts.get(n)
            self.severed.add(n)
            if getattr(p, 'transform', None) is None:
                continue
            self.free_part(p)
            p.tk = 'gib'
            p.gib_t = CLK.sec(25)
            self.game.gibs.append(p)

    def update_dead(self):
        self.dead_t += 1
        self.shed_loose()
        if self.asleep_body:
            return
        self.body_impact(1.8)
        self.tear()
        self.sag()
        self.clamp_spin()
        self.clamp_speed()
        if self.burn > 0:
            self.burn -= 1.0 / CLK.fps
            if random.random() < 0.4:
                cx, cy = self.center()
                self.game.fx.fire(cx + rnd(-1.5, 1.5), cy + rnd(-1, 2), 1)
        if self.dead_t > CLK.sec(1.8) and self.dead_t % 8 == 0:
            p = self.main_phys()
            settled = p is None or ((abs(p.xvel) + abs(p.yvel)) / max(1.0, p.mass) < 0.06 and self.fig.grounded)
            if (settled or self.dead_t > CLK.sec(5) or self.view_gap() > 30) and self.game.world.body_supported(self.body_objs()):
                self.sleep_body()

    can_fall = True

    def body_objs(self):
        return [p for n, p in self.fig.parts.items() if n not in self.severed and getattr(p, 'physics', None) is not None]

    def sleep_body(self):
        self.asleep_body = True
        for p in self.body_objs():
            p.physics.dynamic = False
            p.physics.xvel = p.physics.yvel = p.physics.avel = 0

    def wake_body(self):
        self.asleep_body = False
        self.dead_t = 0
        for p in self.body_objs():
            if not p.physics.dynamic:
                self.game.world.disturb(p.physics.bounds())
            p.physics.dynamic = True

    def destroy(self):
        if self.gun_o is not None:
            self.gun_o.discard()
            self.gun_o = None
        if self.box is not None:
            self.game.box_map.pop(self.box, None)
            if getattr(self.box, 'transform', None) is not None:
                self.box.discard()
        if getattr(self.root, 'transform', None) is not None:
            self.root.discard()

    # ------------------------------------------------------------ SAVE
    def snapshot(self):
        if self.box_on:
            cx, cy = self.box.transform.x, self.box.transform.y - self.head_h
        else:
            t = self.body_t()
            cx, cy = t.x, t.y
        return dict(kind=self.kind, x=cx, y=cy, team=self.team, mode=self.mode, zone=self.zone, name=self.name,
                    hp=self.hp, armor=self.armor, blood=self.blood, bleed=self.bleed,
                    inv=self.inv, cur=self.cur, severed=sorted(self.severed))

    def apply_snapshot(self, d):
        for n in d.get('severed', []):
            if n in self.fig.parts and n not in self.severed:
                self.sever(n, 0, 0, 0, restore=True)
        self.hp = d.get('hp', self.hp)
        self.armor = d.get('armor', 0)
        self.blood = d.get('blood', 100)
        self.bleed = d.get('bleed', 0)
        if d.get('inv'):
            self.inv = d['inv']
            self.cur = d.get('cur', 'melee')
            self.refresh_gun()


# ---------------------------------------------------------------- MACHINES
class Machine(Fighter):
    def __init__(self, game, kind, x, y, team=None, mode=None, zone=None, name=None, loadout=None, ai=None):
        self.game = game
        self.kind = kind
        self.spec = FIGHTERS[kind]
        self.team = self.spec['team'] if team is None else team
        self.mode = mode or 'guard'
        self.zone = zone
        self.name = name or self.spec['name']
        self.robot = True
        self.dead = False
        self.asleep_body = False
        self.severed = set()
        self.hp_max = 100.0 * self.spec['hp']
        self.hp = self.hp_max
        self.armor = self.blood = 0
        self.blood = 100
        self.bleed = self.burn = 0
        self.stun_t = self.rag_t = self.ko_t = self.rag_wait = self.dead_t = self.invuln = 0
        self.god = False
        self.face = 1
        self.grounded = True
        self.climbing = False
        self.ledge = None
        self.recoil = 0.0
        self.slide_t = 0
        self.last_attacker = None
        self.last_hit_t = -999
        self.score_value = self.spec.get('score', 0)
        self.rescued = False
        self.ai = ai
        self.intent = dict(mv=0, jump=False, jump_held=False, down=False, atk=False, atk_edge=False, kick=False, parry=False,
                           aim=(x + 10, y), reload=False, grenade=False, use=False, drop=False, swap=None, ragdoll=False, boost=1.0)
        self.atk_t = 0
        self.atk_kind = None
        self.cool = 0
        self.reload_t = 0
        self.parry_t = 0
        self.parry_cd = 0
        self.inv = {}
        self.cur = 'main'
        self.gun_o = None
        self.aim_phi = 0.0
        self.hand = (x, y)
        self.muzzle = (x, y)
        self.hand_ang = None
        self.fig = None
        self.phase = 0.0
        self.walk_v = 0.0
        self.t0 = random.random() * 6
        sc = game.scene
        if self.spec['size'] == 'drone':
            self.root = sc.obj().create(px('██\n██'), x, y, fg=self.spec['armor'], z=10, dynamic=True, gravity=(0, 0), drag=0.85,
                                        bounciness=0.3)
            if cfg['graphics']['lighting']:
                self.root.set('light', light={'color': (255, 60, 80), 'radius': 8, 'shadows': False, 'alpha': 0.6, 'affect': world_only})
        else:
            self.root = sc.obj().create(px('██\n██'), x, y, fg=self.spec['armor'], z=10, dynamic=False)
        self.ph = {'body': 60.0 * self.spec['hp']}
        self.ph_max = dict(self.ph)
        self.parts_d = {'body': self.root}
        for wid in loadout if loadout is not None else self.spec['weapons']:
            self.pick_weapon(wid, silent=True)
        self.cur = 'main' if 'main' in self.inv else 'side'
        self.refresh_gun()
        self.home = (x, y)

    @property
    def parts(self):
        return self.parts_d

    def center(self):
        return self.root.transform.center()

    def group_of(self, name):
        return 'torso'

    def update(self):
        if self.dead:
            self.update_dead()
            return
        if self.cool > 0:
            self.cool -= 1
        if self.reload_t > 0:
            self.reload_t -= 1
            if self.reload_t == 0:
                self.finish_reload()
        if self.stun_t > 0:
            self.stun_t -= 1
        self.status()
        if self.dead:
            return
        if self.ai is not None:
            self.ai.think(self)
        it = self.intent
        cx, cy = self.center()
        ax, ay = it['aim']
        self.aim_phi = math.atan2(2.0 * (ay - cy), ax - cx)
        self.hand = (cx + math.cos(self.aim_phi) * 1.5, cy + math.sin(self.aim_phi) * 0.8)
        if self.spec['size'] == 'drone':
            p = self.root.physics
            self.root.physics.gravity = (0, 0)
            p.xvel += it['mv'] * CLK.v(0.1) * p.mass
            p.yvel += it.get('fly', 0) * CLK.v(0.05) * p.mass
        self.update_gun()
        if self.stun_t == 0:
            if it['atk'] and self.cool == 0 and self.reload_t == 0:
                self.shoot(self.aim_phi)
        self.root.transform.show = True

    def hurt(self, name, dmg, attacker, kind, x, y, dx, dy, force):
        if self.god or self.dead:
            return 0
        game = self.game
        if self.kind == 'turret' and kind in ('bullet',):
            dmg *= 0.8
        self.ph['body'] -= dmg
        self.hp -= dmg
        self.last_attacker = attacker or self.last_attacker
        game.fx.sparks(x, y, (255, 220, 120), 4)
        game.sfx.play('hit_metal', 0.6, at=(x, y), gap=0.04)
        if self.spec['size'] == 'drone':
            p = self.root.physics
            p.xvel += dx * force * CLK.v(0.3) * p.mass
            p.yvel += dy * force * CLK.v(0.2) * p.mass
        if kind in ('blast', 'blade') or dmg >= 14:
            self.root.transform.cut(int(round(x)), int(round(y)), 1.0)
        if attacker is not None and attacker.team != self.team:
            game.alert(x, y, self.team, attacker)
        if self.hp <= 0:
            self.die('destroyed', attacker)
        return dmg

    def die(self, cause, attacker, headshot=False, gibbed=False):
        if self.dead:
            return
        self.dead = True
        game = self.game
        cx, cy = self.center()
        game.sfx.play('death_robot', 0.8, at=(cx, cy))
        game.fx.boom(cx, cy, 3.5)
        game.fx.sparks(cx, cy, (255, 220, 120), 12)
        if self.gun_o is not None:
            self.gun_o.discard()
            self.gun_o = None
        if self.spec['size'] == 'drone':
            self.root.physics.gravity = None
            self.root.physics.drag = None
        game.on_death(self, attacker, cause, False)
        self.ai = None
        self.asleep_body = False
        self.dead_t = 0

    def update_dead(self):
        self.dead_t += 1
        if self.dead_t > CLK.sec(2.5) and not self.asleep_body and (not self.can_fall or self.game.world.body_supported(self.body_objs())):
            self.asleep_body = True
            if getattr(self.root, 'physics', None):
                self.root.physics.dynamic = False
        if self.dead_t % 6 == 0 and self.dead_t < CLK.sec(4):
            cx, cy = self.center()
            self.game.fx.smoke(cx, cy + 1, 1)

    @property
    def can_fall(self):
        return self.spec['size'] == 'drone'

    def body_objs(self):
        return [self.root] if getattr(self.root, 'physics', None) is not None else []

    def wake_body(self):
        self.asleep_body = False
        self.dead_t = 0
        if self.can_fall:
            self.root.physics.dynamic = True

    def go_ragdoll(self, sec):
        pass

    def teleport(self, x, y):
        self.root.transform.x, self.root.transform.y = x, y

    def snapshot(self):
        t = self.root.transform
        return dict(kind=self.kind, x=t.x, y=t.y, team=self.team, mode=self.mode, zone=self.zone, name=self.name,
                    hp=self.hp, armor=0, blood=100, bleed=0, inv=self.inv, cur=self.cur, severed=[])

    def apply_snapshot(self, d):
        self.hp = d.get('hp', self.hp)

    def detached(self):
        return ()

    def stand_up(self):
        pass


def create_fighter(game, kind, x, y, **kw):
    spec = FIGHTERS[kind]
    if spec['size'] in ('drone', 'turret'):
        return Machine(game, kind, x, y, **kw)
    return Fighter(game, kind, x, y, **kw)
