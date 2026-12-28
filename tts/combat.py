import math
import random

from .config import cfg
from .data import WEAPONS, MATERIALS
from .util import px, CLK, rnd, unit, vdist, clamp, disc, ASPECT
from .world import bomb_sprite, grenade_sprite, mine_sprite

BOOSTED_K = 6.0
RANGE_K = 10.0
BOOSTED = ('bullet', 'plasma')


# ---------------------------------------------------------------- PROJECTILES
class Proj:
    __slots__ = ('x', 'y', 'vx', 'vy', 'owner', 'w', 'life', 'pierce', 'o', 'hit', 'age', 'tunnel', 'dmg', 'dead', 'ch', 'spent', 'streak')


class Grenade:
    __slots__ = ('o', 'fuse', 'w', 'owner', 'mine', 'armed', 'blast', 'dmg', 'art', 'look')


class Beam:
    __slots__ = ('objs', 'life')


class Combat:
    def __init__(self, game):
        self.game = game
        self.scene = game.scene
        self.projs = []
        self.nades = []
        self.beams = []
        self.pending = []

    # ------------------------------------------------------------ RULES
    def can_hit(self, owner, f):
        if owner is None:
            return True
        if f is owner:
            return False
        if f.dead:
            return True
        if f.team == owner.team and f.team != 2:
            return owner.team == 0 and cfg['gameplay']['friendly_fire']
        return True

    # ------------------------------------------------------------ FIRE
    def fire(self, owner, wid, x, y, phi, spread_mult=1.0):
        w = WEAPONS[wid]
        proj = w['proj']
        n = w['pellets']
        sfx = self.game.sfx
        sfx.play(w['sfx'], 0.9, at=(x, y))
        if owner is not None:
            ox, oy = owner.center()
            x, y = self.game.world.clear_point(ox, oy, x, y)
        if proj == 'beam' or proj == 'rail':
            self.fire_beam(owner, w, x, y, phi + math.radians(rnd(-1, 1) * w['spread'] * spread_mult))
            return
        for _ in range(n):
            a = phi + math.radians(rnd(-1, 1) * w['spread'] * spread_mult)
            p = Proj()
            p.x, p.y, p.owner, p.w = x, y, owner, w
            boost = BOOSTED_K if proj in BOOSTED else 1.0
            sp = CLK.v(w['speed'] * boost * (rnd(0.9, 1.1) if n > 1 else 1.0))
            p.vx, p.vy = unit(a, sp)
            p.life = CLK.sec(w['life'] * (RANGE_K if proj in BOOSTED else 1.0) / boost)
            p.pierce = w['pierce']
            p.hit = set()
            p.age = 0
            p.dmg = w['dmg']
            p.dead = False
            p.tunnel = 0
            p.spent = False
            p.ch = None
            col = w['color']
            p.streak = proj in BOOSTED and cfg['graphics']['tracers']
            if p.streak:
                text, tx, ty = self.streak_of(p)
                p.o = self.scene.obj().create(text, tx, ty, fg=col, z=35)
                p.ch = text
            else:
                ch = self.glyph(p.vx, p.vy, proj)
                nx, ny = self.nose(p) if p.w['proj'] in ('rocket', 'grenade') else (x, y)
                p.o = self.scene.obj().create(ch, x, y, fg=col, z=35, alpha=0.7) if proj == 'flame' else self.scene.obj().create(ch, nx, ny, fg=col, z=35)
                p.ch = ch
            self.projs.append(p)

    def streak_of(self, p):
        length = max(abs(p.vx), abs(p.vy), 0.5)
        k = min(max(1.0, 5.0 / length), 30.0 / length)
        return self.game.fx.streak(p.x - p.vx * k, p.y - p.vy * k, p.x, p.y)

    @staticmethod
    def glyph(vx, vy, proj):
        # every projectile is a whole pixel (two cells wide); the shape comes from the shade, not a thin glyph
        if proj == 'rocket':
            return bomb_sprite(('oyswr' if vx >= 0 else 'rwsyo',))
        if proj == 'grenade':
            return bomb_sprite(('dgw' if vx >= 0 else 'wgd',))
        return px('█')

    @staticmethod
    def nose(p):
        if p.w['proj'] in ('rocket', 'grenade'):
            wide = 8 if p.w['proj'] == 'rocket' else 4
            return p.x - (wide if p.vx >= 0 else 0), p.y
        return p.x, p.y

    def fire_beam(self, owner, w, x, y, phi):
        dx, dy = unit(phi, 1.0)
        pts = []
        cx, cy = x, y
        hit_f = set()
        pierce = w['pierce']
        tunnel = w.get('tunnel', 0)
        world = self.game.world
        parts = self.game.part_map
        length = int(w['speed'] * w['life'] * 30 * 0.5 * RANGE_K) + 30
        length = min(length, int(160 * RANGE_K))
        color = w['color']
        last = (x, y)
        for i in range(length):
            cx += dx
            cy += dy
            ix, iy = int(round(cx)), int(round(cy))
            if (ix, iy) != last:
                pts.append((ix, iy))
                last = (ix, iy)
            o = world.cell_obj(ix, iy)
            if o is None:
                continue
            if o in parts:
                f, name = parts[o]
                if f in hit_f or not self.can_hit(owner, f):
                    continue
                hit_f.add(f)
                self.hit_part(owner, o, w['dmg'], cx, cy, dx, dy, 'beam', w['force'])
                pierce -= 1
                if pierce < 0:
                    break
                continue
            tk = getattr(o, 'tk', None)
            if tk == 'prop':
                world.damage_prop(o, w['dmg'], cx, cy)
                pierce -= 1
                if pierce < 0:
                    break
            elif tk in ('solid', 'debris'):
                if tunnel > 0:
                    world.cut(cx, cy, w['cut'] + 0.6, 1.4)
                    tunnel -= 1
                    if tunnel % 3 == 0:
                        self.game.fx.sparks(cx, cy, color, 2)
                else:
                    self.game.fx.sparks(cx, cy, color, 4)
                    break
                if tunnel <= 0:
                    break
        b = Beam()
        b.life = CLK.sec(0.12)
        ch = px('█')
        b.objs = [self.scene.obj().create(ch, px, py, fg=color, z=36) for (px, py) in pts[::2][:80]]
        self.beams.append(b)
        self.game.fx.flash(x, y, color, 12, 0.1)

    def throw(self, owner, wid, x, y, phi, power=1.0):
        w = WEAPONS[wid]
        g = Grenade()
        g.w, g.owner = w, owner
        g.mine = wid == 'mine'
        g.fuse = CLK.sec(w['fuse']) if not g.mine else -1
        g.armed = CLK.sec(1.0) if g.mine else 0
        g.blast, g.dmg = w['blast'], w['blastdmg']
        g.o = self.scene.obj().create(px('█'), x, y, dynamic=True, fg=w['color'], z=34, bounciness=0.45 if not g.mine else 0.0,
                                      friction=0.5, gravity=None)
        g.o.tk = 'nade'
        vx, vy = unit(phi, CLK.v(1.25 * power))
        g.o.physics.xvel, g.o.physics.yvel = vx * g.o.physics.mass, (vy + CLK.v(0.35)) * g.o.physics.mass
        g.look = 'y' if g.mine else 'r'
        g.art = self.scene.obj().create(mine_sprite(g.look) if g.mine else grenade_sprite(g.look), x, y, z=35)
        g.art.unlit = True
        self.place_art(g)
        self.nades.append(g)
        self.game.sfx.play('throw', 0.7, at=(x, y))

    # ------------------------------------------------------------ UPDATE
    def update(self):
        game = self.game
        world = game.world
        parts = game.part_map
        fx = game.fx
        alive = []
        for p in self.projs:
            if p.dead:
                continue
            w = p.w
            proj = w['proj']
            p.age += 1
            p.life -= 1
            if p.life <= 0:
                self.end(p, explode=proj in ('rocket', 'grenade'))
                continue
            if proj == 'grenade':
                p.vy -= CLK.grav(w['gravity'])
                if p.age % 2 == 0:
                    fx.sparks(p.x - p.vx, p.y - p.vy, (170, 255, 90), 1)
                    fx.smoke(p.x - p.vx, p.y - p.vy, 1, (150, 170, 140))
            elif proj == 'rocket':
                sp = math.hypot(p.vx, p.vy)
                if sp < CLK.v(2.4):
                    p.vx *= 1.04
                    p.vy *= 1.04
                fx.smoke(p.x - p.vx, p.y - p.vy, 1)
                if p.age % 2 == 0:
                    fx.fire(p.x - p.vx * 1.5, p.y - p.vy * 1.5, 1)
            elif proj == 'plasma' and p.age % 3 == 0:
                fx.sparks(p.x, p.y, w['color'], 1)
            elif proj == 'flame':
                fx.fire(p.x, p.y, 1, p.vx * 0.2, p.vy * 0.2)
            dist = math.hypot(p.vx, p.vy * 2)
            n = max(1, int(dist / 0.8) + 1)
            sx, sy = p.vx / n, p.vy / n
            stop = False
            for _ in range(n):
                p.x += sx
                p.y += sy
                ix, iy = int(round(p.x)), int(round(p.y))
                o = world.cell_obj(ix, iy)
                if o is None or o in p.hit:
                    continue
                if o in parts:
                    f, name = parts[o]
                    if (p.age < 3 and f is p.owner) or not self.can_hit(p.owner, f):
                        continue
                    p.hit.add(o)
                    self.hit_part(p.owner, o, p.dmg, p.x, p.y, p.vx, p.vy, proj, w['force'])
                    if proj in ('rocket', 'grenade', 'plasma'):
                        self.end(p, True)
                        stop = True
                        break
                    if proj == 'flame':
                        f.ignite(1.5)
                        continue
                    if p.pierce > 0:
                        p.pierce -= 1
                        p.dmg *= 0.75
                        continue
                    p.dead = True
                    stop = True
                    break
                tk = getattr(o, 'tk', None)
                if tk in ('item', 'nade', 'lever', None):
                    continue
                if tk == 'gib':
                    p.hit.add(o)
                    fx.blood(p.x, p.y, p.vx, p.vy, 2, (150, 20, 30))
                    o.physics.xvel += p.vx * w['force'] * o.physics.mass * 0.2
                    continue
                if tk == 'prop':
                    p.hit.add(o)
                    if proj in ('rocket', 'grenade', 'plasma') and o.pk != 'exit':
                        world.damage_prop(o, p.dmg, p.x, p.y)
                        self.end(p, True)
                        stop = True
                        break
                    world.damage_prop(o, p.dmg, p.x, p.y)
                    if getattr(o, 'transform', None) is not None and o.physics.dynamic is False and w['force'] > 1.5:
                        world.wake_area(p.x, p.y, 3)
                    if proj == 'flame':
                        continue
                    p.dead = True
                    stop = True
                    break
                if tk in ('solid', 'debris'):
                    mat = o.mat
                    if proj in ('rocket', 'grenade', 'plasma'):
                        self.end(p, True)
                    elif proj == 'flame':
                        p.dead = True
                    else:
                        self.impact(p, o, mat)
                        p.dead = True
                    stop = True
                    break
            if p.dead or stop:
                if p.o is not None and getattr(p.o, 'transform', None) is not None:
                    if p.streak:
                        length = max(abs(p.vx), abs(p.vy), 0.5)
                        k = min(max(1.0, 5.0 / length), 30.0 / length)
                        fx.stamp(fx.line(p.x - p.vx * k, p.y - p.vy * k, p.x, p.y), w['color'], 0.5, 0.12, z=35)
                    p.o.discard()
                continue
            t = p.o.transform
            if p.streak:
                text, tx, ty = self.streak_of(p)
                if text != p.ch:
                    t.text = text
                    p.ch = text
                t.x, t.y = tx, ty
            else:
                t.x, t.y = self.nose(p)
            alive.append(p)
        self.projs = alive
        self.update_nades()
        keep = []
        for b in self.beams:
            b.life -= 1
            if b.life <= 0:
                for o in b.objs:
                    o.discard()
            else:
                keep.append(b)
        self.beams = keep
        if self.pending:
            todo, self.pending = self.pending, []
            for args in todo[:3]:
                self.explode(*args)
            self.pending += todo[3:]

    def end(self, p, explode=False):
        p.dead = True
        if p.o is not None and getattr(p.o, 'transform', None) is not None:
            p.o.discard()
        if explode and p.w['blast']:
            self.explode(p.x, p.y, p.w['blast'], p.w['blastdmg'], p.w['force'], p.w['cut'], p.owner)

    def impact(self, p, o, mat):
        w, fx, world = p.w, self.game.fx, self.game.world
        tough = MATERIALS[mat]['tough']
        col = world.color(MATERIALS[mat]['color'])
        sfxname = {'metal': 'hit_metal', 'hull': 'hit_metal', 'hazard': 'hit_metal', 'glass': 'hit_glass', 'rock': 'hit_rock', 'bed': 'hit_rock'}.get(mat, 'hit_dirt')
        self.game.sfx.play(sfxname, 0.5, at=(p.x, p.y), gap=0.05)
        if mat == 'glass':
            world.cut(p.x, p.y, 1.6, 1.5)
            fx.sparks(p.x, p.y, col, 5)
            self.game.sfx.play('glass_break', 0.4, at=(p.x, p.y), gap=0.1)
        elif tough > 0:
            world.cut(p.x - p.vx * 0.3, p.y - p.vy * 0.3, w['cut'], 1.0)
        fx.dust(p.x, p.y, col, 2, -p.vx * 0.3, -p.vy * 0.3)
        if tough < 0.8 or mat in ('metal', 'hull', 'hazard'):
            fx.sparks(p.x, p.y, (255, 230, 150), 3, -p.vx * 0.4, -p.vy * 0.4)

    # ------------------------------------------------------------ NADES
    def place_art(self, g):
        t = g.o.transform
        g.art.transform.x, g.art.transform.y = t.x - 2, t.y + (1 if g.mine else 2)

    def drop_nade(self, g):
        g.art.discard()
        if getattr(g.o, 'transform', None) is not None:
            g.o.discard()

    def light_nade(self, g, look):
        if look != g.look:
            g.look = look
            g.art.transform.text = mine_sprite(look) if g.mine else grenade_sprite(look)

    def animate_nade(self, g):
        fx, t = self.game.fx, g.o.transform
        x, y = t.x + 1, t.y
        self.place_art(g)
        if g.mine:
            if g.armed > 0:
                self.light_nade(g, 'y' if g.armed % 6 < 3 else 'k')
                return
            beat = self.game.tick % CLK.sec(0.8)
            self.light_nade(g, 'r' if beat < CLK.sec(0.2) else 'x')
            if beat == 0:
                fx.flash(x, y + 1, (255, 40, 40), 7, 0.18)
                fx.stamp([(int(x + dx), int(y + 1 + dy)) for dx, dy in disc(5) if dy >= 0], (255, 50, 50), 0.22, 0.3)
            return
        period = max(2, min(CLK.sec(0.4), g.fuse // 4))
        lit = g.fuse % period * 2 < period
        if lit and g.look != 'r':
            fx.flash(x, y + 2, (255, 70, 40), 6, 0.1)
        self.light_nade(g, 'r' if lit else 'w')
        if g.fuse % 2 == 0:
            fx.sparks(x + 1, y + 2, (255, 220, 90), 1)
        if g.fuse % 4 == 0:
            fx.smoke(x, y + 2, 1)

    def update_nades(self):
        keep = []
        for g in self.nades:
            if getattr(g.o, 'transform', None) is None:
                g.art.discard()
                continue
            t = g.o.transform
            self.animate_nade(g)
            if g.mine:
                if g.armed > 0:
                    g.armed -= 1
                    if g.armed == 0:
                        self.game.sfx.play('mine_arm', 0.6, at=(t.x, t.y))
                else:
                    x, y = t.x, t.y
                    triggered = False
                    for f in self.game.fighters:
                        if not f.dead:
                            fx_, fy_ = f.center()
                            if abs(fx_ - x) < 4 and abs(fy_ - y) < 6:
                                triggered = True
                                break
                    if triggered:
                        self.explode(x, y, g.blast, g.dmg, 3.0, 1.0, g.owner)
                        self.drop_nade(g)
                        continue
                if g.o.physics.dynamic:
                    if abs(g.o.physics.yvel) + abs(g.o.physics.xvel) < 0.01 and self.game.world.supported([g.o]):
                        g.o.physics.dynamic = False
                elif (self.game.tick + id(g)) % 10 == 0 and not self.game.world.supported([g.o]):
                    g.o.physics.dynamic = True
                keep.append(g)
                continue
            g.fuse -= 1
            if g.fuse <= 0:
                self.explode(t.x, t.y, g.blast, g.dmg, 3.0, 1.0, g.owner)
                self.drop_nade(g)
                continue
            if g.fuse % 15 == 0:
                self.game.sfx.play('beep', 0.2, at=(t.x, t.y))
            keep.append(g)
        self.nades = keep

    # ------------------------------------------------------------ EXPLOSIONS
    def explode(self, x, y, radius, dmg, force=2.0, cutp=1.0, owner=None):
        radius *= 1.8
        game = self.game
        world, fx = game.world, game.fx
        game.stat('explosions')
        big = radius >= 8
        game.sfx.play('explosion_big' if big else 'explosion' if radius >= 4.5 else 'explosion_small', 1.0, at=(x, y), gap=0.0)
        fx.boom(x, y, radius)
        fx.flash(x, y, (255, 190, 100), radius * 3, 0.35)
        px, py = game.camera_center()
        fx.shake(clamp(radius * 0.4 - math.hypot(px - x, (py - y) * 2) * 0.02, 0, 3.5))
        reach = radius * 2.2
        world.cut(x, y, radius * cutp, 1.0)
        for o in world.objs_in(x - reach, x + reach, y - radius * 1.2, y + radius * 1.2):
            tk = getattr(o, 'tk', None)
            if tk == 'prop' and getattr(o, 'transform', None) is not None and o.pk != 'exit':
                ex, ey, hw, hh = o.transform.extent()
                d = math.hypot(max(0.0, abs(ex - x) - hw), max(0.0, abs(ey - y) - hh) * 2) / radius
                if d < 1.2:
                    hit = dmg * (1.3 - d) * 1.6
                    if o.pk in ('barrel', 'barrel_fuel', 'mine'):
                        o.hp -= hit
                        if o.hp <= 0 and len(self.pending) < 40:
                            brad, bdmg = world.blast_of(o)
                            cx, cy, col = world.pop_prop(o)
                            self.pending.append((cx, cy, brad, bdmg, 3.0, 1.0, owner))
                    else:
                        world.damage_prop(o, hit, ex, ey)
        world.wake_area(x, y, radius * 2.2)
        for o in list(world.items):
            if getattr(o, 'transform', None) is None:
                continue
            t = o.transform
            d = math.hypot(t.x - x, (t.y - y) * 2)
            if d < radius * 2:
                k = (1 - d / (radius * 2)) * force * 0.6
                o.physics.xvel += (t.x - x) / max(1, d) * k * o.physics.mass
                o.physics.yvel += k * 0.8 * o.physics.mass
        for f in list(game.fighters):
            if f.dead and f.asleep_body:
                continue
            hurt_any = False
            fcx, fcy = f.center()
            fd = math.hypot(fcx - x, (fcy - y) * 2)
            fk = max(0.0, 1.0 - fd / (radius * 1.5)) ** 0.7
            fang = math.atan2((fcy - y) * 2, fcx - x)
            fdx, fdy = math.cos(fang), math.sin(fang)
            for name, part in list(f.parts.items()):
                if name in f.detached() or getattr(part, 'transform', None) is None:
                    continue
                t = part.transform
                cx, cy = t.center()
                d = math.hypot(cx - x, (cy - y) * 2)
                if d > radius * 1.5:
                    continue
                k = max(0.0, 1.0 - d / (radius * 1.5)) ** 0.7
                if f.team == (owner.team if owner else -1) and f.team == 0 and not cfg['gameplay']['friendly_fire'] and f is not owner:
                    continue
                self.hit_part(owner, part, dmg * k, cx, cy, fdx, fdy, 'blast', force * (0.4 + fk), cut=(d < radius * 0.6))
                hurt_any = True
            if hurt_any and not f.dead and f.fig is not None:
                d = math.hypot(f.center()[0] - x, (f.center()[1] - y) * 2)
                if d < radius * 1.2 and dmg > 30:
                    f.go_ragdoll(rnd(1.2, 2.2))

    # ------------------------------------------------------------ HIT RESOLUTION
    def hit_part(self, attacker, part, dmg, x, y, dx, dy, kind, force=1.0, cut=None):
        info = self.game.part_map.get(part)
        if info is None:
            return 0
        f, name = info
        fx = self.game.fx
        mag = math.hypot(dx, dy) or 1.0
        ndx, ndy = dx / mag, dy / mag
        if f.dead and kind not in ('blast',):
            dmg *= 0.6
        dealt = f.hurt(name, dmg, attacker, kind, x, y, ndx, ndy, force)
        if dealt <= 0:
            return 0
        if attacker is not None and self.game.is_human(attacker) and f is not attacker:
            self.game.stat('hits')
            self.game.stat('damage', dealt)
        if cfg['graphics']['damage_numbers'] and kind != 'blast' and self.game.is_human(attacker) and f is not attacker:
            fx.text(x, y, '%d' % dealt, (255, 90, 90) if name == 'head' else (255, 240, 200), 0.7)
        return dealt

    # ------------------------------------------------------------ MELEE
    def knock(self, o, dirx, force, lift=0.25):
        ph = getattr(o, 'physics', None)
        if ph is None or not ph.dynamic:
            return
        k = min(force, 4.0) * 0.3
        ph.xvel += dirx * k * ph.mass
        ph.yvel += max(lift, -0.5) * k * ph.mass

    def wake_obj(self, o):
        ph = getattr(o, 'physics', None)
        if ph is None:
            return False
        if ph.dynamic:
            return True
        world = self.game.world
        if getattr(o, 'transform', None) is None or getattr(o, 'pk', None) == 'exit':
            return False
        if o in world.props or o in world.items or o in world.debris:
            world.wake_prop(o)
            return True
        return False

    def melee(self, attacker, wdef, box, dirx, dmg, kind, hit_set, force=1.0, region=None, push_all=False, sight=None, aim=None):
        game = self.game
        world = game.world
        x0, x1, y0, y1 = box
        parts = game.part_map
        hits = 0
        vis = sight[0] if sight else None
        ay = aim[1] if aim else 0.0
        hx = dirx * max(0.25, abs(aim[0])) if aim else dirx

        def ok(cx, cy):
            return (region is None or region(cx, cy)) and (vis is None or vis(cx, cy))
        for o in world.objs_in(x0, x1, y0, y1):
            if o in hit_set or getattr(o, 'transform', None) is None:
                continue
            tk = getattr(o, 'tk', None)
            if vis is not None and tk in ('item', 'gib') and getattr(o, 'transform', None) is not None:
                ccx, ccy = o.transform.center()
                if not vis(int(round(ccx)), int(round(ccy))):
                    continue
            if o in parts:
                f, name = parts[o]
                if not (f.dead or self.can_hit(attacker, f)):   # team rules protect the living, not bodies
                    continue
                cells = o.physics.getpixels()
                px = next(((cx, cy) for cx, cy in cells if x0 <= cx <= x1 and y0 <= cy <= y1 and ok(cx, cy)), None)
                if px is None:
                    continue
                hit_set.add(o)
                if f in hit_set:
                    continue
                if f.try_parry(attacker, dirx, kind):
                    hit_set.add(f)
                    attacker.on_parried()
                    return -1
                hit_set.add(f)
                if f.dead and f.asleep_body:
                    f.wake_body()
                self.hit_part(attacker, o, dmg, px[0], px[1], hx, 0.15 + ay * 0.6, kind, force)
                if f.fig is not None:
                    if f.dead or f.fig.ragdolled:
                        for bp in f.fig.parts.values():
                            self.knock(bp, hx, force * 0.8, 0.3 + ay * 0.5)
                    else:
                        f.push(hx * min(force, 3.0) * 0.12, ay * min(force, 3.0) * 0.08)
                if wdef.get('stun') and not f.dead:
                    f.stun(wdef['stun'])
                if not f.dead and f.fig is not None and force > 1.4:
                    f.go_ragdoll(rnd(0.3, 0.55))
                hits += 1
            elif tk == 'prop':
                if getattr(o, 'physics', None) is None:
                    continue
                cells = o.physics.getpixels()
                if any(x0 <= cx <= x1 and y0 <= cy <= y1 and ok(cx, cy) for cx, cy in cells):
                    hit_set.add(o)
                    world.damage_prop(o, dmg * 1.4, (x0 + x1) / 2, (y0 + y1) / 2)
                    if push_all:
                        self.wake_obj(o)
                    self.knock(o, hx, force * 1.4, 0.35 + ay * 0.6)
                    hits += 1
            elif tk in ('solid', 'debris') and wdef.get('terrain') and o not in hit_set:
                if getattr(o, 'physics', None) is None:
                    continue
                cells = o.physics.getpixels()
                hitc = next(((cx, cy) for cx, cy in cells if x0 <= cx <= x1 and y0 <= cy <= y1 and ok(cx, cy)), None)
                if hitc:
                    hit_set.add(o)
                    world.cut(hitc[0], hitc[1], wdef['terrain'] * 2.0, 1.0)
                    game.fx.dust(hitc[0], hitc[1], world.color(MATERIALS[o.mat]['color']), 5)
                    if wdef.get('shake'):
                        game.fx.shake(wdef['shake'])
                    hits += 1
            elif tk == 'item':
                if getattr(o, 'physics', None) is not None:
                    hit_set.add(o)
                    if push_all:
                        self.wake_obj(o)
                    self.knock(o, hx, force * 1.6, 0.6 + ay * 0.6)
                    hits += 1
            elif tk == 'gib':
                hit_set.add(o)
                game.wake_gib(o)
                o.physics.xvel += hx * force * o.physics.mass * 0.8
                o.physics.yvel += (0.3 + ay * 0.5) * o.physics.mass
            elif push_all and getattr(o, 'physics', None) is not None and getattr(o, 'transform', None) is not None and tk != 'hitbox':
                if not (o.physics.dynamic or o in world.debris):
                    continue
                cells = o.physics.getpixels()
                if any(x0 <= cx <= x1 and y0 <= cy <= y1 and ok(cx, cy) for cx, cy in cells):
                    hit_set.add(o)
                    self.wake_obj(o)
                    self.knock(o, hx, force * 1.4, 0.45 + ay * 0.6)
                    hits += 1
        return hits
