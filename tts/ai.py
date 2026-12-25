import math
import random

from .config import cfg
from .data import WEAPONS, FIGHTERS
from .util import CLK, PX, rnd, clamp, bresenham

# ---------------------------------------------------------------- HELPERS
def level():
    return min(3, cfg['gameplay']['difficulty'])


RANGES = {
    'pistol': (10, 28), 'revolver': (12, 30), 'machine_pistol': (8, 22), 'sawedoff': (3, 9), 'smg': (10, 26),
    'rifle': (18, 42), 'shotgun': (4, 12), 'sniper': (55, 100), 'plasma': (14, 34), 'railgun': (35, 80),
    'arc': (12, 30), 'rocket': (24, 50), 'launcher': (22, 44), 'flamer': (3, 9), 'minigun': (14, 36),
}


SIGHT_K = 2.5
LONG_SHOTS = ('bullet', 'plasma', 'rail', 'beam')
WALL_LOOK = 3
JUMP_REACH = (999, 44, 30, 20, 12)


def reach_of(f):
    sight = f.spec.get('sight', 60)
    if f.w['kind'] == 'gun' and f.w.get('proj') in LONG_SHOTS:
        return sight * SIGHT_K
    return sight


def los(game, x0, y0, x1, y1):
    world = game.world
    pts = bresenham(x0, y0, x1, y1)
    for i in range(3, len(pts) - 2, 2):
        o = world.cell_obj(pts[i][0], pts[i][1])
        if o is not None and getattr(o, 'tk', None) in ('solid', 'debris'):
            return False
    return True


def prop_between(game, x0, y0, x1, y1):
    world = game.world
    pts = bresenham(x0, y0, x1, y1)
    for i in range(3, len(pts) - 2, 2):
        o = world.cell_obj(pts[i][0], pts[i][1])
        if o is not None and getattr(o, 'tk', None) == 'prop':
            return True
    return False


def hostile(a, b):
    return a != b and a != 2 and b != 2


class Brain:
    def __init__(self, f):
        self.state = 'idle'
        self.target = None
        self.last_seen = None
        self.seen_t = 0
        self.react = 0
        self.burst = 0
        self.pause = 0
        self.dir = random.choice((-1, 1))
        self.dir_t = 0
        self.strafe = 0
        self.strafe_t = 0
        self.scan_t = random.randint(0, 8)
        self.home = None
        self.wait = 0
        self.lost_t = 0
        self.stuck = 0
        self.last_x = None
        self.panic = 0
        self.threat = None
        self.detour = 0
        self.jump_cd = 0
        self.commit_t = 0
        self.commit_m = 0
        self.commit_x = 0.0
        self.prog_d = None
        self.prog_t = 0
        self.aim_off = (0.0, 0.0)
        self.aim_off_t = 0
        self.drop_ok = False
        self.flip_t = 0
        self.crouch_t = 0
        self.lever_t = 0
        self.last_hp = None
        self.apart = False
        self.hunt_t = 0
        self.hunt_cd = 0

    # ------------------------------------------------------------ TARGETING
    def scan(self, f):
        game = f.game
        if getattr(game, 'calm', 0) > 0 and f.team != 0:
            return          # the player is still dropping in / loading: nobody notices them yet
        fx, fy = f.center()
        best, bd = None, 1e9
        sight = f.spec.get('sight', 60)
        for o in game.fighters:
            if o.dead or not hostile(f.team, o.team) or getattr(o.root, 'transform', None) is None:
                continue
            ox, oy = o.center()
            dx, dy = ox - fx, (oy - fy) * 2
            d = math.hypot(dx, dy)
            held = o is self.target
            if d < bd and d < (reach_of(f) if held else sight) and abs(oy - fy) < (45 * SIGHT_K if held else 45):
                if los(game, fx, fy, ox, oy):
                    best, bd = o, d
        if best is not None:
            if self.target is None:
                self.react = CLK.sec((rnd(0.25, 0.5) if f.team == 1 else rnd(0.2, 0.45)) * (1.0, 0.9, 0.75, 0.6)[level()])
            self.target = best
            self.seen_t = game.tick
            self.last_seen = best.center()
        elif self.target is not None and game.tick - self.seen_t > CLK.sec(1.2):
            self.target = None

    def alerted(self, f, attacker):
        if attacker is not None and not attacker.dead and hostile(f.team, attacker.team):
            self.target = attacker
            self.seen_t = f.game.tick
            self.last_seen = attacker.center()
            self.react = CLK.sec(0.2 if f.team == 1 else 0.3)

    # ------------------------------------------------------------ MAIN
    def think(self, f):
        it = f.intent
        if self.target is not None and getattr(self.target.root, 'transform', None) is None:
            self.target = None
            self.last_seen = None
        if self.threat is not None and getattr(self.threat.root, 'transform', None) is None:
            self.threat = None
        it['mv'] = 0
        it['jump'] = False
        it['atk'] = False
        it['atk_edge'] = False
        it['kick'] = False
        it['reload'] = False
        it['down'] = False
        it['parry'] = False
        it['grenade'] = False
        it['swap'] = None
        it['jump_held'] = False
        it['fly'] = 0
        it['boost'] = 1.0
        self.drop_ok = False
        if self.jump_cd > 0:
            self.jump_cd -= 1
        game = f.game
        self.scan_t -= 1
        if self.scan_t <= 0 and f.spec['ai'] != 'civilian':
            self.scan(f)
            self.scan_t = int(random.randint(6, 12) * (1.6, 1.0, 0.8, 0.6)[level()])
        kind = f.spec['ai']
        if f.team == 0 and f.kind != 'player':
            kind = 'ally'
        if f.mode == 'follow' and f.team == 0:
            kind = 'ally'
        if f.armless and kind == 'sniper':
            kind = 'soldier'
        if self.commit_t > 0:
            self.commit_t -= 1
            if f.grounded and self.commit_t < CLK.sec(0.6) or f.climbing or f.ledge is not None:
                self.commit_t = 0
        getattr(self, 'do_' + kind, self.do_soldier)(f)
        if self.commit_t > 0 and not f.grounded and f.ledge is None:
            if (f.center()[0] - self.commit_x) * self.commit_m >= -2:
                it['mv'] = 0
            elif it['mv'] == 0:
                it['mv'] = self.commit_m

    # ------------------------------------------------------------ MOVEMENT HELPERS
    def walk_to(self, f, tx, stop=2.0):
        cx, cy = f.center()
        d = tx - cx
        if abs(d) > stop:
            f.intent['mv'] = 1 if d > 0 else -1
            self.hop(f)
            return False
        return True

    def edge_ahead(self, f, dist=5):
        cx, cy = f.center()
        world = f.game.world
        x = int(round(cx + f.intent['mv'] * dist))
        for k in range(0, 14):
            if world.terrain_at(x, int(round(cy - 3 - k))):
                return False
        return True

    def sim_jump(self, f, mv, limit=999):
        from .fighters import WALK_SPEED, MOVE_BOOST
        world = f.game.world
        cx, cy = f.center()
        sp = WALK_SPEED * MOVE_BOOST * f.spec['speed'] * f.intent.get('boost', 1.0) if mv else 0.0
        x, y, vy = cx, cy, 0.95
        for _ in range(90):
            if (x - cx) * mv >= limit:
                mv = 0
            x += mv * sp
            y += vy
            vy -= 0.06
            col = int(round(x + mv * 3)) if mv else int(round(x))
            if mv and vy > -0.2 and any(world.terrain_at(col, r) for r in range(int(round(y - 3)), int(round(y + 5)))):
                return None
            if vy > 0 and world.terrain_at(int(round(x)), int(round(y + 6))):
                vy = 0.0
            if vy < 0:
                row = int(round(y - 5.5))
                if world.terrain_at(int(round(x)), row):
                    side = int(round(x - mv * 2)) if mv else int(round(x + 2))
                    if not (world.terrain_at(side, row) or world.terrain_at(int(round(x + mv * 2)) if mv else int(round(x - 2)), row)):
                        continue
                    ly = row + 1 + 5.5
                    if any(world.terrain_at(int(round(x)), r) for r in range(int(ly) + 1, int(ly) + 9)):
                        return None
                    return x, ly
                if y < cy - 40:
                    return None
        return None

    def gap_jump(self, f):
        if self.jump_cd > 0 or f.fig is None:
            return False
        mv = f.intent['mv']
        if not mv:
            return False
        cx, cy = f.center()
        for limit in JUMP_REACH:
            plan = self.sim_jump(f, mv, limit)
            if plan is not None and (plan[0] - cx) * mv >= 6 and plan[1] >= cy - 9:
                break
        else:
            return False
        it = f.intent
        it['jump'] = True
        it['jump_held'] = True
        self.jump_cd = CLK.sec(0.6)
        self.commit_m = mv
        self.commit_x = plan[0]
        self.commit_t = CLK.sec(0.9)
        return True

    def best_jump(self, f, px, py):
        if self.jump_cd > 0 or not f.grounded or f.fig is None:
            return False
        cx, cy = f.center()
        cur = abs(px - cx) + 1.5 * abs(py - cy)
        best, bs, bx = None, cur - 4, cx
        for m in (1, -1, 0):
            plan = self.sim_jump(f, m)
            if plan is None:
                continue
            sc = abs(px - plan[0]) + 1.5 * abs(py - plan[1])
            if sc < bs:
                best, bs, bx = m, sc, plan[0]
        if best is None:
            return False
        it = f.intent
        it['mv'] = best
        it['jump'] = True
        it['jump_held'] = True
        self.jump_cd = CLK.sec(0.7)
        self.commit_m = best
        self.commit_x = bx
        self.commit_t = CLK.sec(0.9)
        return True

    def wall_ahead(self, f, mv):
        if not f.box_on:
            return False
        from .fighters import STEP_UP, AUTO_STOOP
        world = f.game.world
        bt = f.box.transform
        bx, top = int(round(bt.x)), int(round(bt.y))
        h = f.box_h - f.cut
        level = top - h + 1
        near = bx + f.box_w * PX if mv > 0 else bx - 1
        for i in range(WALL_LOOK):
            col = near + mv * i
            rise = 0
            while rise <= STEP_UP and world.terrain_at(col, level + rise):
                rise += 1
            if rise > STEP_UP:
                return True
            level += rise
            if any(world.terrain_at(col, r) for r in range(level + 1, level + h - AUTO_STOOP)):
                return True
        return False

    def hop(self, f):
        it = f.intent
        if f.fig is None or not it['mv']:
            return
        adv = f.adv_moves()
        if self.flip_t > 0:
            self.flip_t -= 1
            it['mv'] = self.dir
        mv = it['mv']
        if not f.grounded:
            if f.climbing or f.ledge is not None:
                return
            if not self.drop_ok:
                it['jump_held'] = True
            if adv and f.air_t > 3 and f.vy_est <= CLK.v(0.05) and f.wj_cd < f.game.tick and f.wall_side(mv) == mv:
                it['jump'] = True
            elif adv and not self.drop_ok and f.coyote > 0 and f.air_t < 6:
                self.gap_jump(f)
            return
        if not self.drop_ok and not f.climbing and self.edge_ahead(f):
            if not self.edge_ahead(f, 3):
                return
            if adv and self.gap_jump(f):
                return
            self.dir = -mv
            it['mv'] = 0
            self.stuck = 0
            return
        cx, cy = f.center()
        blocked = self.wall_ahead(f, mv)
        if self.last_x is not None and abs(cx - self.last_x) < 0.05:
            self.stuck += 1
        else:
            self.stuck = 0
        self.last_x = cx
        if blocked:
            it['jump'] = True
            it['jump_held'] = True
        if blocked and self.stuck > 22:
            self.clear_obstacle(f, it['mv'])
        if self.stuck > 70:
            self.dir = -it['mv']
            self.flip_t = CLK.sec(1.2)
            self.stuck = 0

    def clear_obstacle(self, f, mv):
        it = f.intent
        cx, cy = f.center()
        it['aim'] = (cx + mv * 8, cy)
        slot = f.inv.get(f.cur)
        if f.w['kind'] == 'gun' and slot and slot['ammo'] > 0:
            it['atk'] = True
            it['atk_edge'] = True
        elif f.w['kind'] in ('melee', 'fist'):
            it['atk'] = True
            it['atk_edge'] = True
            it['kick'] = random.random() < 0.3
        else:
            it['kick'] = True
        if f.w['kind'] == 'gun' and (not slot or slot['ammo'] <= 0):
            it['kick'] = True

    def lead(self, f, tgt, tx, ty):
        w = f.w
        if w['kind'] != 'gun' or w.get('proj') in ('beam', 'rail') or tgt.fig is None:
            return tx, ty
        try:
            vx, vy = tgt.get_vel()
        except Exception:
            return tx, ty
        from .combat import BOOSTED, BOOSTED_K
        cx, cy = f.center()
        sp = CLK.v(w['speed'] * (BOOSTED_K if w.get('proj') in BOOSTED else 1.0))
        t = min(60.0, math.hypot(tx - cx, (ty - cy) * 2) / max(sp, 0.05))
        k = (0.45 + 0.55 * f.spec.get('aim', 0.5)) * (0.5, 1.0, 1.0, 1.1)[level()]
        return tx + vx * t * k, ty + vy * t * k * 0.5

    def vnav(self, f, tx, ty):
        it = f.intent
        cx, cy = f.center()
        dy = ty - cy
        face = 1 if tx > cx else -1
        if f.climbing:
            lad = getattr(f, 'lad', None)
            top = lad[2] if lad else cy
            bot = lad[1] if lad else cy
            if dy > 3:
                if cy >= top - 1.5 or cy >= ty - 1:
                    it['mv'] = face
                    it['jump'] = True
                it['jump_held'] = True
            elif dy < -3:
                it['down'] = True
                if cy <= bot + 3 or cy <= ty + 3:
                    it['mv'] = face
                    it['jump'] = True
            else:
                it['mv'] = face
                it['jump'] = True
                it['jump_held'] = dy >= 0
                it['down'] = dy < 0
            return True
        if abs(dy) <= 7:
            return False
        up = dy > 0
        best, bd = None, 1e9
        for lx, y0, y1, _ in f.game.world.ladders:
            if not (y0 - 3 <= cy <= y1 + 3):
                continue
            if up and y1 < ty - 6:
                continue
            if not up and y0 > ty + 6:
                continue
            d = abs(lx - cx) + (0 if up else 0)
            if d < bd and d < 220:
                best, bd = lx, d
        if best is None or self.prog_t > CLK.sec(6):
            self.drop_ok = not up
            return False
        if abs(best - cx) > 3.5:
            it['mv'] = 1 if best > cx else -1
            self.hop(f)
            if not up:
                self.drop_ok = False
        else:
            it['mv'] = 0
            it['jump_held'] = up
            it['down'] = not up
        return True

    def lever_route(self, f, tx, ty):
        if level() < 1 or f.armless:
            return False
        world = f.game.world
        cx, cy = f.center()
        self.lever_t -= 1
        for d in world.doors:
            if d['open'] or d['cur'] <= 0:
                continue
            dx = d['x'] + d['w'] / 2
            if (cx - dx) * (tx - dx) >= 0 or abs(cx - dx) > 90 or abs(cy - d['y']) > 40:
                continue
            side = 1 if cx > dx else -1
            for i in (0, 2):
                lx, ly = d['lever'][i], d['lever'][i + 1]
                if (1 if lx > dx else -1) != side:
                    continue
                if world.lever_near(cx, cy) is d and self.lever_t <= 0:
                    world.toggle_door(d)
                    self.lever_t = CLK.sec(3)
                    return False
                if abs(2 - ly - cy) > 8 and self.vnav(f, lx, 2 - ly):
                    return True
                self.walk_to(f, lx, 3)
                return True
        return False

    def goto(self, f, tx, ty, stop=2.0):
        if self.vnav(f, tx, ty):
            return False
        return self.walk_to(f, tx, stop)

    def aim_at(self, f, tx, ty, err=0.0):
        d = math.hypot(tx - f.center()[0], (ty - f.center()[1]) * 2)
        if f.team == 1:
            # hostiles hold a persistent aim error that is re-rolled every ~0.6 s (random jitter would average out to
            # perfect aim): you can read it and sidestep, and they correct only slowly
            self.aim_off_t -= 1
            if self.aim_off_t <= 0:
                m = d * (0.05 + 0.06 * err)
                self.aim_off = (rnd(-m, m), rnd(-m, m) * 0.5)
                self.aim_off_t = CLK.sec(rnd(0.45, 0.9))
            ox, oy = self.aim_off
            f.intent['aim'] = (tx + ox, ty + oy)
            return
        e = err * d * 0.1
        f.intent['aim'] = (tx + rnd(-e, e), ty + rnd(-e, e) * 0.5)

    def aligned(self, f, tgt):
        if tgt is None or getattr(tgt.root, 'transform', None) is None:
            return False
        cx, cy = f.center()
        tx, ty = tgt.center()
        ax, ay = f.intent['aim']
        want = math.atan2(2.0 * (ty - cy), tx - cx)
        have = math.atan2(2.0 * (ay - cy), ax - cx)
        return abs((want - have + math.pi) % (2 * math.pi) - math.pi) < 0.3

    def fire_control(self, f, d, tgt):
        it = f.intent
        w = f.w
        if f.w['kind'] != 'gun':
            return
        slot = f.inv.get(f.cur)
        if slot and slot['ammo'] <= 0:
            it['reload'] = True
            return
        on_target = self.aligned(f, tgt)
        if self.react > 0:
            self.react -= 2 if on_target else 1
            return
        if self.pause > 0:
            self.pause -= 4 if on_target else 1
            if self.pause > 0:
                return
            self.pause = 0
        if self.burst <= 0:
            auto = w.get('auto')
            hostile_team = f.team == 1
            self.burst = (random.randint(2, 5) if hostile_team else random.randint(3, 8)) if auto else 1
            if not auto:
                self.pause = CLK.sec(rnd(0.15, 0.6) * max(0.5, w['rate']) * (1.3 if hostile_team else 1.0))
        it['atk'] = True
        it['atk_edge'] = True
        if f.cool == 0:
            self.burst -= 1
            if self.burst <= 0 and w.get('auto'):
                self.pause = CLK.sec(rnd(0.4, 1.0) if f.team == 1 else rnd(0.2, 0.7))

    def choose_weapon(self, f, d):
        it = f.intent
        if 'main' in f.inv or 'side' in f.inv:
            if d < 5 and f.cur != 'melee' and f.wid not in ('shotgun', 'sawedoff', 'flamer'):
                it['swap'] = 0
            elif d >= 10 and f.cur == 'melee':
                it['swap'] = 2 if 'main' in f.inv else 1

    # ------------------------------------------------------------ SOLDIER
    def do_soldier(self, f):
        it = f.intent
        game = f.game
        cx, cy = f.center()
        tgt = self.target
        if f.climbing:
            if tgt is not None and not tgt.dead:
                self.vnav(f, tgt.center()[0], tgt.center()[1])
            elif self.last_seen is not None:
                self.vnav(f, self.last_seen[0], self.last_seen[1])
            else:
                it['down'] = True
            return
        if tgt is not None and not tgt.dead:
            tx, ty = tgt.center()
            d = abs(tx - cx)
            vd = math.hypot(tx - cx, (ty - cy) * 2)
            ax, ay = self.lead(f, tgt, tx, ty)
            self.aim_at(f, ax, ay + 1, (1.0 - f.spec.get('aim', 0.5)) * 2.5 * (1.4, 1.0, 0.75, 0.5)[level()])
            self.choose_weapon(f, d)
            lo, hi = RANGES.get(f.wid, (6, 14))
            face = 1 if tx > cx else -1
            melee_only = f.w['kind'] in ('melee', 'fist') or f.armless
            if melee_only:
                lo, hi = 0, 4 + f.w.get('reach', 3)
            seen = los(game, cx, cy, tx, ty)
            if self.last_hp is not None and f.hp < self.last_hp - 0.01 and level() >= 1 and random.random() < (0, 0.3, 0.5, 0.7)[level()]:
                self.crouch_t = CLK.sec(rnd(0.6, 1.4))
            elif self.crouch_t <= 0 and seen and d > lo and random.random() < (0.002, 0.004, 0.008, 0.012)[level()]:
                self.crouch_t = CLK.sec(rnd(0.8, 2.0))
            self.last_hp = f.hp
            if self.lever_route(f, tx, ty):
                pass
            elif abs(ty - cy) > 8 and self.vnav(f, tx, ty):
                pass
            elif not seen and self.seen_t < game.tick - CLK.sec(0.3):
                it['mv'] = face
                self.hop(f)
            elif d > hi:
                it['mv'] = face
                self.hop(f)
            elif d < 7 and abs(ty - cy) < 8:
                it['mv'] = 0
            elif d < lo:
                it['mv'] = -face
                self.hop(f)
            else:
                self.strafe_t -= 1
                if self.strafe_t <= 0:
                    self.strafe = random.choice((-1, 0, 0, 1))
                    self.strafe_t = CLK.sec(rnd(0.8, 2.2))
                it['mv'] = self.strafe
                self.hop(f)
            close = d < 4 + (f.w.get('reach', 3) if f.w['kind'] in ('melee', 'fist') else 3) and abs(ty - cy) < 8
            if f.armless:
                it['kick'] = close and random.random() < 0.2
            elif close and f.w['kind'] in ('melee', 'fist'):
                it['atk'] = True
                it['atk_edge'] = True
                it['kick'] = d < 6.5 and random.random() < 0.18
            elif close and f.w['kind'] == 'gun' and f.cur != 'melee':
                self.fire_control(f, d, tgt)
            elif close:
                it['kick'] = d < 6.5 and random.random() < 0.2
            elif seen and vd < reach_of(f) + 10:
                blocked = prop_between(game, cx, cy, tx, ty)
                if 3 < d < 60 and 'throw' in f.inv and random.random() < (0.02 if blocked else 0.004):
                    it['grenade'] = True
                self.fire_control(f, d, tgt)
            if self.crouch_t > 0:
                self.crouch_t -= 1
                if f.grounded and not f.climbing:
                    it['down'] = True
                    it['mv'] = 0
            if abs(ty - cy) > 6 and f.grounded and not it['jump_held'] and not it['down'] and random.random() < 0.01:
                it['jump'] = True
            return
        if self.last_seen is not None and game.tick - self.seen_t < CLK.sec(6):
            lx, ly = self.last_seen
            if self.lever_route(f, lx, ly):
                return
            if self.goto(f, lx, ly, 3) and abs(ly - cy) <= 8:
                self.last_seen = None
            if not f.climbing:
                self.aim_at(f, lx, ly + 1)
            return
        self.idle(f)

    def idle(self, f):
        it = f.intent
        cx, cy = f.center()
        if self.home is None:
            self.home = cx
        zone = f.zone or (self.home - 15, self.home + 15)
        it['aim'] = (cx + f.face * 12, cy + 1)
        if f.mode == 'patrol' or f.mode == 'wander':
            if self.wait > 0:
                self.wait -= 1
                return
            x0, x1 = zone
            if cx < x0 + 2:
                self.dir = 1
                self.wait = CLK.sec(rnd(0.5, 2))
            elif cx > x1 - 2:
                self.dir = -1
                self.wait = CLK.sec(rnd(0.5, 2))
            it['mv'] = self.dir if self.wait == 0 else 0
            self.hop(f)
            if random.random() < 0.004:
                self.wait = CLK.sec(rnd(1, 3))
            if self.stuck > 30:
                self.dir *= -1
                self.stuck = 0
        else:
            if random.random() < 0.003:
                f.face = -f.face
                it['aim'] = (cx + f.face * 12, cy + 1)

    do_brute = do_soldier

    # ------------------------------------------------------------ SNIPER
    def do_sniper(self, f):
        it = f.intent
        tgt = self.target
        cx, cy = f.center()
        if tgt is not None and not tgt.dead:
            tx, ty = tgt.center()
            self.aim_at(f, tx, ty + 1, 0.4)
            d = abs(tx - cx)
            if d < 18:
                it['mv'] = -1 if tx > cx else 1
                self.hop(f)
            self.fire_control(f, d, tgt)
            return
        self.idle(f)

    # ------------------------------------------------------------ DRONE
    def do_drone(self, f):
        it = f.intent
        cx, cy = f.center()
        tgt = self.target
        if tgt is not None and not tgt.dead:
            tx, ty = tgt.center()
            self.strafe_t += 1
            hx = tx + math.sin(self.strafe_t * 0.03 + id(f) % 7) * 18
            hy = ty + 9
            it['mv'] = 1 if hx > cx + 2 else -1 if hx < cx - 2 else 0
            it['fly'] = 1 if hy > cy + 1 else -1 if hy < cy - 1 else 0
            self.aim_at(f, tx, ty + 1, 1.5)
            d = abs(tx - cx)
            self.fire_control(f, d, tgt)
        else:
            self.strafe_t += 1
            hx = (self.home or cx) + math.sin(self.strafe_t * 0.01) * 20
            if self.home is None:
                self.home = cx
                self.hy = cy
            it['mv'] = 1 if hx > cx + 2 else -1 if hx < cx - 2 else 0
            it['fly'] = 1 if self.hy > cy + 1 else -1 if self.hy < cy - 1 else 0
            it['aim'] = (cx + 10, cy)

    # ------------------------------------------------------------ TURRET
    def do_turret(self, f):
        tgt = self.target
        cx, cy = f.center()
        if tgt is not None and not tgt.dead:
            tx, ty = tgt.center()
            self.aim_at(f, tx, ty + 1, 1.0)
            self.fire_control(f, abs(tx - cx), tgt)
        else:
            f.intent['aim'] = (cx + 10 * math.cos(self.strafe_t * 0.02), cy + 4)
            self.strafe_t += 1

    # ------------------------------------------------------------ CIVILIAN
    def do_civilian(self, f):
        it = f.intent
        game = f.game
        cx, cy = f.center()
        if f.rescued:
            return self.do_ally(f)
        self.scan_t -= 1
        threat = None
        if self.scan_t <= 0:
            self.scan_t = 10
            best = 1e9
            for o in game.fighters:
                if o.dead or o.team == 2 or o is f:
                    continue
                ox, oy = o.center()
                d = math.hypot(ox - cx, (oy - cy) * 2)
                danger = o.team == 1 or o.last_hit_t > game.tick - CLK.sec(2)
                if danger and d < 38 and d < best and (o.atk_t > 0 or o.cool > 0 or o.team == 1):
                    best, threat = d, o
            self.threat = threat
            if f.last_hit_t > game.tick - CLK.sec(4):
                self.panic = CLK.sec(4)
        if self.threat is not None and not self.threat.dead and self.panic > 0 or (self.threat is not None and not self.threat.dead and abs(self.threat.center()[0] - cx) < 22):
            tx = self.threat.center()[0]
            it['mv'] = -1 if tx > cx else 1
            self.hop(f)
            self.panic -= 1
            it['aim'] = (cx + it['mv'] * 10, cy)
            return
        self.panic = max(0, self.panic - 1)
        f.mode = f.mode if f.mode in ('wander', 'patrol') else 'wander'
        self.idle(f)

    # ------------------------------------------------------------ ALLY
    def find_ladder(self, f, cx, cy, py):
        best, bd = None, 1e9
        for lx, y0, y1, _ in f.game.world.ladders:
            if y0 - 2 <= cy <= y1 + 2 and y1 >= py - 6:
                d = abs(lx - cx)
                if d < bd and d < 140:
                    best, bd = lx, d
        return best

    def climb_control(self, f, cx, cy, px, py):
        it = f.intent
        lad = getattr(f, 'lad', None)
        face = 1 if px > cx else -1
        if py > cy + 2:
            if lad is None or cy >= lad[2] - 3:
                it['mv'] = face
                it['jump'] = True
            it['jump_held'] = True
        else:
            it['down'] = True
            if f.grounded:
                it['mv'] = face
                it['jump'] = True

    def part_ways(self, f, detour=False):
        self.apart = True
        self.prog_d = None
        self.prog_t = 0
        self.stuck = 0
        if detour:
            self.dir = -self.dir
            self.detour = CLK.sec(rnd(2.0, 4.0))

    def find_prey(self, f, reach=220):
        game = f.game
        cx, cy = f.center()
        spots = [o.center() for o in game.fighters if not o.dead and o.team == 1 and getattr(o.root, 'transform', None) is not None]
        spots += [(s['x'], cy) for s in game.pending if s['kind'] in FIGHTERS and FIGHTERS[s['kind']]['team'] == 1]
        spots = [p for p in spots if abs(p[0] - cx) < reach]
        return min(spots, key=lambda p: abs(p[0] - cx) + 1.5 * abs(p[1] - cy), default=None)

    def hunt(self, f):
        if self.detour > 0:
            return False
        if self.hunt_cd > 0:
            self.hunt_cd -= 1
            return False
        prey = self.find_prey(f)
        if prey is None:
            return False
        self.hunt_t += 1
        if self.hunt_t > CLK.sec(15):
            self.hunt_t = 0
            self.hunt_cd = CLK.sec(20)
            return False
        tx, ty = prey
        f.intent['boost'] = 1.25
        f.intent['aim'] = (f.center()[0] + f.face * 14, f.center()[1] + 1)
        if not self.lever_route(f, tx, ty):
            self.goto(f, tx, ty, 8)
        self.prog_d = None
        self.prog_t = 0
        return True

    def do_ally(self, f):
        it = f.intent
        game = f.game
        pl = game.player
        cx, cy = f.center()
        have = pl is not None and not pl.dead
        if have:
            px, py = pl.center()
            gap = abs(px - cx)
        else:
            px, py, gap = cx, cy, 0
        tgt = self.target
        weak = f.hp < f.hp_max * 0.3
        reach = 30 if weak else 95
        if have:
            if not self.apart and f.view_gap() > 40:
                self.part_ways(f)
            elif self.apart and f.view_gap() < 0 and abs(py - cy) < 25:
                self.apart = False
                self.prog_d = None
                self.prog_t = 0
        near = self.apart or gap < reach and abs(py - cy) < 25
        if tgt is not None and not tgt.dead and (f.w['kind'] in ('gun', 'melee') or f.armless) and near:
            self.prog_t = 0
            self.hunt_t = 0
            self.do_soldier(f)
            return
        slot = f.inv.get(f.cur)
        if slot and f.w['kind'] == 'gun' and slot['ammo'] < f.w['mag'] // 2 and slot['reserve'] > 0:
            it['reload'] = True
        if not have:
            return self.idle(f)
        it['aim'] = (cx + f.face * 14, cy + 1)
        if f.climbing:
            self.vnav(f, px, py)
            return
        if self.apart and not weak and self.hunt(f):
            return
        idx = sum(1 for o in game.fighters if o.team == 0 and o is not pl and not o.dead and id(o) < id(f))
        dist = abs(px - cx) + 1.5 * abs(py - cy)
        if self.prog_d is None or dist < self.prog_d - 3 or dist < 12:
            self.prog_d = dist
            self.prog_t = 0
        else:
            self.prog_t += 1
        if self.prog_t > CLK.sec(12) and f.view_gap() > 6 or self.prog_t > CLK.sec(25):
            self.part_ways(f, detour=True)
        dy = py - cy
        if abs(dy) > 7 and self.vnav(f, px, py):
            it['boost'] = 1.3
            return
        adv = f.adv_moves()
        if self.detour > 0:
            self.detour -= 1
            it['mv'] = self.dir
            it['boost'] = 1.3
            self.drop_ok = dy < -6
            self.hop(f)
            if f.grounded and random.random() < 0.06:
                it['jump'] = True
                it['jump_held'] = True
            return
        want = px - pl.face * (7 + idx * 5)
        far = abs(cx - want)
        it['boost'] = 1.0 if far < 14 else 1.25 if far < 45 else 1.5
        goal = want
        if dy > 6 and f.grounded and self.prog_t <= CLK.sec(6):
            lx = self.find_ladder(f, cx, cy, py)
            if lx is not None:
                goal = lx
                if abs(lx - cx) <= 4.5:
                    it['jump_held'] = True
                    return
                far = abs(lx - cx)
        level_ok = abs(dy) <= 6
        if goal == want and not level_ok:
            goal = px
        if abs(cx - goal) > (5 if goal == want else 1.0):
            it['mv'] = 1 if goal > cx else -1
            self.drop_ok = dy < -6
            self.hop(f)
            if adv and f.grounded and dy > 6 and self.prog_t > CLK.sec(1.5):
                self.best_jump(f, px, py)
            if self.stuck > 24 or (dy >= -6 and self.prog_t > CLK.sec(6) and self.prog_t % CLK.sec(6) == 1):
                self.dir = -it['mv']
                self.detour = CLK.sec(1.1)
                self.stuck = 0
        elif dy > 6 and f.grounded:
            if adv and self.best_jump(f, px, py):
                return
            if random.random() < 0.05:
                it['jump'] = True
        elif dy < -6 and f.grounded:
            it['mv'] = 1 if px > cx else -1
            self.drop_ok = True
            self.hop(f)
