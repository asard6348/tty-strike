import datetime
import math
import random

from .config import cfg
from .data import FIGHTERS, WEAPONS
from .gen import Level, Grid, DH, SCALE, fill_terrain, build_edges, build_platform, ladder, prop, scale_level, generate
from .util import CLK, px, PX, rnd, fmt_time

TEAM_FFA = 10
GROUND = 72


def fighter_y(row):
    return -row * SCALE + 9.5


def arena(theme_rng, w=230, name='Arena', platforms=True, cover=True):
    lvl = Level(theme_rng.randint(0, 10 ** 9), w, theme_rng.choice(('neon', 'amber', 'ice', 'toxic', 'crimson')))
    lvl.caves = []
    lvl.grid = Grid(w, DH)
    lvl.surface = [GROUND] * w
    fill_terrain(lvl, theme_rng, lvl.surface)
    build_edges(lvl)
    if platforms:
        for x in (32, w // 2 - 14, w - 60):
            row = GROUND - (22 if x == w // 2 - 14 else 14)
            build_platform(lvl, theme_rng, x, row, 28, struts=True, ground=GROUND)
            ladder(lvl, x - 3, row - 2, GROUND - 1)
    if cover:
        for x in (22, 68, w // 2 - 28, w // 2 + 28, w - 68, w - 22):
            prop(lvl, theme_rng.choice(('crate', 'bigcrate', 'barrel')), x, GROUND)
    for x in range(20, w, 48):
        prop(lvl, 'lamp', x, GROUND - 8)
    lvl.start = (18, GROUND - 10)
    lvl.start_row, lvl.start_floor = GROUND - 4, GROUND - 2
    lvl.exit = (w - 10, GROUND - 3)
    lvl.name = name
    return lvl


class Rules:
    key = name = blurb = ''
    versus = False
    multi_only = False
    streaming = False
    pickups = True
    goal_exit = False
    custom_loadout = True
    max_respawn = 3.0

    def __init__(self, game):
        self.game = game
        self.rng = random.Random()
        self.t = 0
        self.score = {}
        self.won = False
        self.ready = False

    @staticmethod
    def pid(f):
        rem = getattr(f, 'remote', None)
        return 0 if rem is None else rem.peer.id

    def name_of(self, f):
        return cfg['player']['name'] if f is self.game.player else f.name

    def humans(self):
        return self.game.humans()

    def alive(self):
        return [h for h in self.humans() if not h.dead]

    def secs(self, n):
        return CLK.sec(n)

    def arm(self, f, *weapons, grenades=0):
        f.inv = {'melee': dict(id='fists', ammo=0, reserve=0)}
        cur = 'melee'
        for wid in weapons:
            w = WEAPONS[wid]
            f.inv[w['slot']] = dict(id=wid, ammo=w.get('mag', 0), reserve=w.get('mag', 0) * 4)
            cur = w['slot']
        if grenades:
            f.inv['throw'] = dict(id='grenade', ammo=grenades, reserve=0)
        f.cur = cur
        f.refresh_gun()

    def place(self, f, x, row):
        f.teleport(x * SCALE, fighter_y(row))

    def foe(self, kind, x, row=GROUND, hunt=True):
        y = fighter_y(row) + (10 if FIGHTERS[kind]['size'] == 'drone' else 0)
        f = self.game.spawn(kind, x * SCALE, y, team=1, mode='patrol', zone=(x * SCALE - 60, x * SCALE + 60))
        f.hunting = hunt
        return f

    def foes(self):
        return [f for f in self.game.fighters if f.team == 1 and not f.dead]

    def hunt(self):
        if self.t % self.secs(2):
            return
        targets = self.alive()
        for f in self.foes():
            if targets and getattr(f, 'hunting', False) and f.ai is not None and f.ai.target is None:
                cx = f.center()[0]
                f.ai.alerted(f, min(targets, key=lambda h: abs(h.center()[0] - cx)))

    def win(self, text):
        if self.game.over is None:
            self.won = True
            self.finish(text)

    def finish(self, text):
        g = self.game
        g.begin_over(text)
        if g.mp is not None:
            g.mp.over(text)

    def record(self, key, value, better=max):
        if self.game.run.get('cheated'):
            return
        rec = cfg.data['records']
        old = rec.get(key) or 0
        rec[key] = value if not old else better(old, value)
        cfg.save()

    def level(self):
        return arena(self.rng, name=self.name)

    def setup(self):
        pass

    def spawn_point(self, pid):
        return self.game.level.start[0] + self.rng.randint(0, 20), fighter_y(GROUND)

    def on_spawn(self, f):
        pass

    def before_fighters(self):
        pass

    def update(self):
        pass

    def on_death(self, f, attacker, cause):
        if not self.game.is_human(f):
            return False
        if self.game.mp is None:
            self.finish(cause)
        else:
            self.game.log('%s is down' % self.name_of(f), (255, 150, 150), 3)
            f.respawn_at = None if self.max_respawn is None else self.game.tick + self.secs(self.max_respawn)
            if self.max_respawn is None and not self.alive():
                self.finish('team down')
        return True

    def status(self, viewer):
        return []

    def use_action(self, pl):
        return None


class Waves(Rules):
    key, name, blurb = 'waves', 'Wave Survival', 'Hold the arena against endless, ever tougher waves'
    max_respawn = None
    BREAK = 7.0

    def setup(self):
        self.wave, self.queue, self.pause = 0, [], self.secs(4)

    def next_wave(self):
        self.wave += 1
        tiers = [['trooper'], ['trooper', 'gunner'], ['trooper', 'gunner', 'drone'], ['gunner', 'rocketeer', 'cyborg'], ['cyborg', 'brute', 'rocketeer', 'drone']]
        pool = tiers[min(len(tiers) - 1, (self.wave - 1) // 2)]
        n = 2 + self.wave + 2 * (len(self.humans()) - 1)
        self.queue = [self.rng.choice(pool) for _ in range(n)]
        if self.wave % 5 == 0:
            self.queue.append('warden')
        self.game.log('Wave %d' % self.wave, (255, 220, 100), 4)
        self.revive_all()

    @staticmethod
    def is_auto(f):
        return bool(WEAPONS[f.inv[f.cur]['id']].get('auto'))

    def auto_cap(self):
        return (self.wave - 1) // 2 + len(self.humans()) - 1

    def limit_auto(self, f):
        if f.kind == 'warden' or not self.is_auto(f):
            return
        if sum(self.is_auto(o) for o in self.foes() if o is not f) >= self.auto_cap():
            melee = f.inv.get('melee')
            self.arm(f, 'shotgun' if f.kind == 'brute' else 'pistol')
            if melee:
                f.inv['melee'] = melee

    def revive_all(self):
        g = self.game
        if g.mp is not None:
            for h in self.humans():
                if h.dead:
                    h.respawn_at = g.tick

    def supply(self):
        g = self.game
        mid = g.level.w // 2
        for i, kind in enumerate(('ammo', 'medkit', 'ammo', 'medkit', 'weapon', 'armor')):
            g.world.spawn_loot(kind, mid - 30 + i * 12, fighter_y(GROUND) + 12)

    def update(self):
        self.hunt()
        if self.queue:
            if self.t % self.secs(0.8) == 0 and len(self.foes()) < 8:
                w = self.game.level.w // SCALE
                self.limit_auto(self.foe(self.queue.pop(), self.rng.choice((14, w - 14)) + self.rng.randint(-4, 4)))
        elif self.wave and not self.foes() and self.pause <= 0:
            self.record('waves', self.wave)
            self.pause = self.secs(self.BREAK)
            self.supply()
            self.revive_all()
            self.game.score += 100 * self.wave
            self.game.log('Wave %d cleared: resupply' % self.wave, (140, 255, 180), 4)
        if self.pause > 0 and not self.queue:
            self.pause -= 1
            if self.pause <= 0:
                self.next_wave()

    def status(self, viewer):
        if self.pause > 0 and not self.queue:
            return ['WAVE %d in %ds' % (self.wave + 1, self.pause // self.secs(1) + 1)]
        return ['WAVE %d  -  %d enemies left' % (self.wave, len(self.foes()) + len(self.queue))]


class ReviveSquad(Waves):
    key, name, blurb = 'revive', 'Revive or Die', 'Waves with no respawns: stand by fallen teammates to revive them'
    multi_only = True

    def setup(self):
        super().setup()
        self.down = {}

    def revive_all(self):
        pass

    def on_death(self, f, attacker, cause):
        if not self.game.is_human(f):
            return False
        f.respawn_at = None
        x, y = f.center()
        self.down[self.pid(f)] = [x, y, 0]
        self.game.log('%s is down: revive them!' % self.name_of(f), (255, 150, 150), 4)
        if not self.alive():
            self.finish('squad wiped out')
        return True

    def update(self):
        super().update()
        g = self.game
        for h in self.humans():
            d = self.down.get(self.pid(h))
            if d is None or not h.dead:
                self.down.pop(self.pid(h), None)
                continue
            near = any(abs(a.center()[0] - d[0]) < 9 and abs(a.center()[1] - d[1]) < 10 for a in self.alive())
            d[2] = d[2] + 1 if near else 0
            if near and self.t % self.secs(0.3) == 0:
                g.fx.sparks(d[0], d[1], (120, 255, 160), 4)
            if d[2] >= self.secs(3):
                del self.down[self.pid(h)]
                self.back_at = (d[0], d[1] + 3)
                g.mp.respawn(h)
                self.back_at = None

    def spawn_point(self, pid):
        return getattr(self, 'back_at', None) or super().spawn_point(pid)

    def status(self, viewer):
        lines = super().status(viewer)
        for h in self.humans():
            d = self.down.get(self.pid(h))
            if d is not None and viewer is not None:
                side = '>>' if d[0] > viewer.center()[0] else '<<'
                lines.append('REVIVE %s %s %d%%' % (self.name_of(h), side, 100 * d[2] // self.secs(3)))
        return lines


class CargoEscort(Rules):
    key, name, blurb = 'escort', 'Cargo Escort', 'Haul the cargo across. The carrier cannot fight'
    multi_only = True
    max_respawn = 6.0

    def level(self):
        return arena(self.rng, w=460, name=self.name)

    def setup(self):
        g = self.game
        self.carrier = None
        self.goal = g.level.w - 40
        self.pos = [70.0, fighter_y(GROUND) - 6]
        self.obj = g.scene.obj().create(px('▓▓▓\n▓▓▓'), int(self.pos[0]), int(self.pos[1]), dynamic=False, fg=(255, 210, 60), z=9)
        self.obj.physics.solid = False
        g.world.add_solid('hazard', self.goal - self.goal % PX, int(fighter_y(GROUND)) - 8, px('█' * 14))

    def before_fighters(self):
        c = self.carrier
        if c is not None:
            it = c.intent
            it['atk'] = it['atk_edge'] = it['kick'] = it['grenade'] = False

    def update(self):
        g = self.game
        self.hunt()
        c = self.carrier
        if c is not None and (c.dead or c.ko_t > 0 or c not in g.fighters):
            self.carrier = None
            g.log('Cargo dropped!', (255, 150, 150), 3)
        if self.carrier is None:
            for h in self.alive():
                x, y = h.center()
                if h.ko_t <= 0 and abs(x - self.pos[0]) < 6 and abs(y - self.pos[1]) < 12:
                    self.carrier = h
                    g.log('%s has the cargo' % self.name_of(h), (255, 220, 100), 3)
                    break
        if self.carrier is not None:
            x, y = self.carrier.center()
            self.pos = [x, y - 2]
            if x >= self.goal:
                self.win('cargo delivered in %s' % fmt_time(self.t / CLK.fps))
        t = self.obj.transform
        t.x, t.y = int(self.pos[0] - 3), int(self.pos[1] + (7 if self.carrier else 0))
        if self.t % self.secs(5) == self.secs(3) and len(self.foes()) < 3 + len(self.humans()):
            lead = self.pos[0] / SCALE
            x = min(g.level.w / SCALE - 14, max(14, lead + self.rng.choice((-55, 70, 85))))
            self.foe(self.rng.choice(('trooper', 'trooper', 'gunner', 'drone')), int(x))

    def status(self, viewer):
        left = max(0, int(self.goal - self.pos[0]))
        who = self.name_of(self.carrier) if self.carrier else 'DROPPED - walk into it'
        lines = ['CARGO %d to go  -  %s' % (left, who)]
        if viewer is not None and viewer is not self.carrier:
            lines.append('cargo %s' % ('>>' if self.pos[0] > viewer.center()[0] else '<<'))
        return lines


class TowerEscape(Rules):
    key, name, blurb = 'tower', 'Tower Escape', 'Climb to the flag before demolition charges reach you'
    pickups = True
    STEP = 8

    def level(self):
        lvl = arena(self.rng, w=110, name=self.name, platforms=False, cover=False)
        g = lvl.grid
        for x in (30, 78):
            g.rect(x, 4, x + 1, GROUND - 1, 'bed')
        g.rect(30, GROUND - 7, 31, GROUND - 1, None)
        rows = list(range(GROUND - self.STEP, 10, -self.STEP))
        for i, row in enumerate(rows):
            left = i % 2 == 0
            g.rect(32, row, 77, row, 'metal')
            hx = 36 if left else 66
            g.rect(hx, row, hx + 7, row, None)
            ladder(lvl, hx + 2, row - 2, row + self.STEP - 1)
            if i % 2:
                prop(lvl, 'crate', 52, row)
        self.top = rows[-1]
        lvl.start = (16, GROUND - 10)
        return lvl

    def setup(self):
        self.line = fighter_y(GROUND) - 18
        self.top_y = -self.top * SCALE + 4
        self.delay = self.secs(8)

    def update(self):
        g = self.game
        p = g.player
        if p.dead:
            return
        x, y = p.center()
        if y >= self.top_y - 2:
            secs = self.t / CLK.fps
            self.record('tower_time', secs, min)
            return self.win('escaped in %s' % fmt_time(secs))
        if self.t < self.delay:
            return
        self.line += 1.15 / CLK.fps * SCALE * (1.0 + self.t / CLK.fps / 120)
        if self.t % self.secs(0.7) == 0:
            bx = self.rng.randint(34, 75) * SCALE
            g.combat.explode(bx, self.line - 6, 4.0, 45, force=1.5)
        if y < self.line - 4 and self.t % self.secs(0.5) == 0:
            g.fx.fire(x, y, 4)
            p.hurt('torso', 14, None, 'blast', x, y, 0, 1, 0.5)

    def status(self, viewer):
        if self.t < self.delay:
            return ['CLIMB!  charges go off in %ds' % ((self.delay - self.t) // self.secs(1) + 1)]
        return ['FLAG %d above  -  blast %d below' % (max(0, self.top_y - viewer.center()[1]), max(0, viewer.center()[1] - self.line))]


class Demolition(Rules):
    key, name, blurb = 'demolition', 'Demolition Job', 'Bring the marked tower down with limited explosives'
    custom_loadout = False

    def level(self):
        lvl = arena(self.rng, w=190, name=self.name, platforms=False, cover=False)
        g = lvl.grid
        for x in (112, 126, 140):
            g.rect(x, 30, x + 2, GROUND - 1, 'metal')
        for row in (30, 44, 58):
            g.rect(108, row, 146, row + 1, 'hazard')
        ladder(lvl, 104, 28, GROUND - 1)
        return lvl

    def setup(self):
        g = self.game
        self.cells = [(x, -row) for x in range(216, 294, 4) for row in range(60, 124, 3) if g.world.terrain_at(x, -row)]
        self.left = 100
        self.idle = 0
        for x in (60, 100):
            self.foe('trooper', x, hunt=False)

    def on_spawn(self, f):
        self.arm(f, 'pistol', 'launcher', grenades=4)
        f.inv['main'].update(ammo=WEAPONS['launcher']['mag'], reserve=WEAPONS['launcher']['mag'])

    def update(self):
        g = self.game
        if self.t % self.secs(0.5):
            return
        total = max(1, len(self.cells))
        self.left = 100 * sum(g.world.terrain_at(x, y) for x, y in self.cells) // total
        p = g.player
        if self.left <= 30:
            spare = self.ammo(p)
            self.record('demolition', spare)
            g.score += spare * 100
            return self.win('tower down, %d charges to spare' % spare)
        busy = g.combat.projs or g.combat.nades or g.world.debris
        self.idle = 0 if busy or self.ammo(p) else self.idle + 1
        if self.idle > 12:
            self.finish('out of explosives')

    @staticmethod
    def ammo(f):
        main, throw = f.inv.get('main') or {}, f.inv.get('throw') or {}
        return int(main.get('ammo', 0) + main.get('reserve', 0) + throw.get('ammo', 0))

    def status(self, viewer):
        return ['Tower standing %d%%  -  get it to 30%%' % self.left, 'charges left %d' % self.ammo(viewer)]


class DailyRun(Rules):
    key, name, blurb = 'daily', 'Daily Speedrun', "Same level for everyone today: reach the flag, fastest time wins"
    custom_loadout = False
    streaming = True
    goal_exit = True

    def level(self):
        self.day = datetime.date.today().isoformat()
        return generate('daily-%s' % self.day, size=1, depth=3, enemies=1, allies=0, neutrals=0)

    def spawn_point(self, pid):
        sx, sy = self.game.level.start
        return sx, -sy + 3

    def use_action(self, pl):
        if not self.game.near_exit(pl):
            return None

        def done():
            secs = self.t / CLK.fps
            rec = cfg.data['records']
            if rec.get('daily_date') != self.day:
                rec['daily_date'], rec['daily_time'] = self.day, 0
            self.record('daily_time', secs, min)
            self.win('finished in %s' % fmt_time(secs))
        return 'FINISH', done

    def status(self, viewer):
        return ['DAILY %s  -  %s' % (self.day, fmt_time(self.t / CLK.fps))]


class BladeDuels(Rules):
    key, name, blurb = 'duels', 'Blade Duels', 'One-on-one melee ladder: time your parries'
    custom_loadout = False
    pickups = False
    LADDER = [('trooper', 'knife'), ('trooper', 'baton'), ('cyborg', 'katana'), ('cyborg', 'axe'), ('brute', 'maul'), ('warden', 'maul')]

    def level(self):
        return arena(self.rng, w=130, name=self.name, platforms=False, cover=False)

    def setup(self):
        self.round, self.enemy, self.pause = 0, None, self.secs(3)

    def on_spawn(self, f):
        self.arm(f, 'katana')

    def update(self):
        g = self.game
        self.hunt()
        if self.enemy is not None and self.enemy.dead:
            self.enemy = None
            self.round += 1
            self.record('duels', self.round)
            self.pause = self.secs(3)
            p = g.player
            p.hp, p.blood, p.bleed = p.hp_max, 100, 0
            if self.round >= len(self.LADDER):
                return self.win('duel champion')
        if self.enemy is None:
            self.pause -= 1
            if self.pause <= 0:
                kind, wid = self.LADDER[self.round]
                if self.round:
                    g.do_respawn()
                self.enemy = self.foe(kind, 95)
                self.arm(self.enemy, wid)
                g.log('Duel %d: %s' % (self.round + 1, self.enemy.name), (255, 220, 100), 4)

    def status(self, viewer):
        return ['DUEL %d / %d' % (min(self.round + 1, len(self.LADDER)), len(self.LADDER))]


class BossHunt(Rules):
    key, name, blurb = 'boss', 'Boss Hunt', 'Take apart bigger and bigger Wardens, limb by limb'
    custom_loadout = False

    def setup(self):
        self.n, self.bosses, self.pause = 0, [], self.secs(3)

    def on_spawn(self, f):
        self.arm(f, 'katana', 'revolver', 'rifle', grenades=3)

    def update(self):
        g = self.game
        self.hunt()
        if self.bosses and all(b.dead for b in self.bosses):
            self.bosses = []
            self.record('bosses', self.n)
            self.pause = self.secs(5)
            for i, kind in enumerate(('medkit', 'ammo', 'ammo', 'armor')):
                g.world.spawn_loot(kind, g.level.w // 2 - 18 + i * 12, fighter_y(GROUND) + 12)
        if not self.bosses:
            self.pause -= 1
            if self.pause <= 0:
                self.n += 1
                w = g.level.w // SCALE
                for i in range(1 + (self.n - 1) // 3):
                    b = self.foe('warden', w - 25 - i * 20)
                    b.hp = b.hp_max = b.hp_max * (1 + 0.25 * (self.n - 1))
                    self.bosses.append(b)
                g.log('Boss %d' % self.n, (255, 120, 120), 4)

    def status(self, viewer):
        hp = sum(max(0, b.hp) for b in self.bosses)
        mx = sum(b.hp_max for b in self.bosses) or 1
        return ['BOSS %d  -  %d%% health' % (self.n, 100 * hp / mx) if self.bosses else 'next boss incoming']


class Deathmatch(Rules):
    key, name, blurb = 'ffa', 'Free-for-All Deathmatch', 'Everyone for themselves. First to 10 kills'
    custom_loadout = False
    versus = multi_only = True
    GOAL = 10
    LOOT = ('weapon', 'weapon', 'ammo', 'medkit', 'armor')

    def setup(self):
        self.loot_t = 0

    def team_of(self, pid):
        ids = [0] + list(self.game.mp.remotes) if self.game.mp else [0]
        return TEAM_FFA + (ids.index(pid) if pid in ids else 0)

    def spawn_point(self, pid):
        w = self.game.level.w // SCALE
        foes = [h.center()[0] for h in self.alive() if self.pid(h) != pid]
        spots = [20, w // 4, w // 2, 3 * w // 4, w - 20]
        if foes:
            x = max(spots, key=lambda s: min(abs(s * SCALE - fx) for fx in foes))
        else:
            x = self.rng.choice(spots)
        return x * SCALE, fighter_y(GROUND)

    def on_spawn(self, f):
        f.team = self.team_of(self.pid(f))
        self.arm(f, 'pistol', 'smg', grenades=1)

    def update(self):
        g = self.game
        self.loot_t -= 1
        if self.pickups and self.loot_t <= 0:
            self.loot_t = self.secs(9)
            g.world.spawn_loot(self.rng.choice(self.LOOT), self.rng.randint(30, g.level.w - 30), fighter_y(GROUND) + 30)

    def killer(self, f, attacker):
        return attacker if attacker is not None and attacker is not f and self.game.is_human(attacker) else None

    def on_death(self, f, attacker, cause):
        super().on_death(f, attacker, cause)
        k = self.killer(f, attacker)
        if not self.game.is_human(f):
            return False
        if k is None:
            self.score[self.pid(f)] = max(0, self.score.get(self.pid(f), 0) - 1)
        elif k.team != f.team:
            self.point(k, f)
        return True

    def point(self, killer, victim):
        p = self.pid(killer)
        self.score[p] = self.score.get(p, 0) + 1
        self.game.log('%s > %s' % (self.name_of(killer), self.name_of(victim)), (255, 220, 100), 3)
        if self.score[p] >= self.GOAL:
            self.win('%s wins' % self.name_of(killer))

    def board(self):
        rows = sorted(((self.score.get(self.pid(h), 0), self.name_of(h)) for h in self.humans()), reverse=True)
        return '  '.join('%s %d' % (n, s) for s, n in rows[:5])

    def status(self, viewer):
        if len(self.humans()) < 2:
            return ['waiting for players to join...']
        return ['FIRST TO %d' % self.GOAL, self.board()]


class TeamDeathmatch(Deathmatch):
    key, name, blurb = 'tdm', 'Team Deathmatch', 'Blue against Red. First team to 20 kills'
    GOAL = 20
    TEAMS = {TEAM_FFA: 'BLUE', TEAM_FFA + 1: 'RED'}

    def setup(self):
        super().setup()
        self.side = {}

    def team_of(self, pid):
        if pid not in self.side:
            sides = [self.side.get(self.pid(h)) for h in self.humans() if self.pid(h) != pid]
            self.side[pid] = TEAM_FFA if sides.count(TEAM_FFA) <= sides.count(TEAM_FFA + 1) else TEAM_FFA + 1
        return self.side[pid]

    def spawn_point(self, pid):
        w = self.game.level.w // SCALE
        x = 18 if self.team_of(pid) == TEAM_FFA else w - 18
        return (x + self.rng.randint(-4, 4)) * SCALE, fighter_y(GROUND)

    def point(self, killer, victim):
        t = killer.team
        self.score[t] = self.score.get(t, 0) + 1
        self.game.log('%s > %s' % (self.name_of(killer), self.name_of(victim)), (255, 220, 100), 3)
        if self.score[t] >= self.GOAL:
            self.win('%s team wins' % self.TEAMS[t])

    def status(self, viewer):
        line = 'BLUE %d  -  RED %d  (to %d)' % (self.score.get(TEAM_FFA, 0), self.score.get(TEAM_FFA + 1, 0), self.GOAL)
        return ['You are %s' % self.TEAMS.get(getattr(viewer, 'team', 0), '?'), line]


class KingOfTheHill(TeamDeathmatch):
    key, name, blurb = 'koth', 'King of the Hill', 'Hold the centre platform. It can be shot out from under you'
    GOAL = 90

    def setup(self):
        super().setup()
        mid = self.game.level.w // 2
        self.x0, self.x1 = mid - 28, mid + 28
        self.tick_t = 0
        self.holder = None

    def point(self, killer, victim):
        pass

    def update(self):
        super().update()
        g = self.game
        self.tick_t += 1
        if self.tick_t < self.secs(1):
            return
        self.tick_t = 0
        row = (GROUND - 22) * SCALE
        cells = range(self.x0 + 2, self.x1 - 2, 4)
        standing = sum(g.world.terrain_at(x, -(row + 1)) for x in cells) > len(cells) * 0.4
        floor = fighter_y(GROUND - 22) - 5 if standing else -10 ** 6
        inside = {h.team for h in self.alive() if self.x0 <= h.center()[0] <= self.x1 and h.center()[1] > floor}
        self.holder = inside.pop() if len(inside) == 1 else None
        if self.holder is not None:
            self.score[self.holder] = self.score.get(self.holder, 0) + 1
            if self.score[self.holder] >= self.GOAL:
                self.win('%s team rules the hill' % self.TEAMS[self.holder])

    def status(self, viewer):
        lines = super().status(viewer)
        lines.append('HILL (centre): %s' % (self.TEAMS.get(self.holder) or 'contested / empty'))
        return lines


class GunGame(Deathmatch):
    key, name, blurb = 'gungame', 'Gun Game', 'Each kill swaps your weapon. Finish with fists to win'
    pickups = False
    ORDER = ['minigun', 'rifle', 'smg', 'machine_pistol', 'shotgun', 'plasma', 'sniper', 'revolver', 'pistol', 'katana', 'fists']

    def level_of(self, f):
        return min(len(self.ORDER) - 1, self.score.get(self.pid(f), 0))

    def equip(self, f):
        wid = self.ORDER[self.level_of(f)]
        self.arm(f, *([] if wid == 'fists' else [wid]))

    def on_spawn(self, f):
        f.team = self.team_of(self.pid(f))
        self.equip(f)

    def update(self):
        for h in self.alive():
            for s in h.inv.values():
                if 'reserve' in s and s['id'] != 'fists':
                    s['reserve'] = max(s['reserve'], WEAPONS[s['id']].get('mag', 0) * 2)

    def point(self, killer, victim):
        p = self.pid(killer)
        self.score[p] = self.score.get(p, 0) + 1
        self.game.log('%s levels up' % self.name_of(killer), (255, 220, 100), 3)
        if self.score[p] >= len(self.ORDER):
            return self.win('%s wins the gun game' % self.name_of(killer))
        if not killer.dead:
            self.equip(killer)

    def status(self, viewer):
        if viewer is None:
            return []
        i = self.level_of(viewer)
        return ['WEAPON %d / %d: %s' % (i + 1, len(self.ORDER), WEAPONS[self.ORDER[i]]['name']), self.board()]


class OneVsAll(Deathmatch):
    key, name, blurb = 'juggernaut', 'One vs All', 'One juggernaut against everybody. Kill it to become it'
    GOAL = 7

    def setup(self):
        super().setup()
        self.boss = 0

    def team_of(self, pid):
        return TEAM_FFA if pid == self.boss else TEAM_FFA + 1

    def on_spawn(self, f):
        self.dress(f)

    def dress(self, f):
        f.team = self.team_of(self.pid(f))
        if f.team == TEAM_FFA:
            f.hp = f.hp_max = 450.0
            f.armor = 100.0
            self.arm(f, 'maul', 'minigun', grenades=3)
        else:
            self.arm(f, 'pistol', 'rifle', grenades=1)

    def update(self):
        super().update()
        if self.boss not in [self.pid(h) for h in self.humans()]:
            self.crown(self.rng.choice(self.humans()))

    def crown(self, f):
        self.boss = self.pid(f)
        self.dress(f)
        self.game.log('%s is the JUGGERNAUT' % self.name_of(f), (255, 120, 120), 4)

    def point(self, killer, victim):
        if victim.team == TEAM_FFA:
            self.score_one(killer)
            if self.game.over is None and not killer.dead:
                self.crown(killer)
        else:
            self.score_one(killer)

    def score_one(self, f):
        p = self.pid(f)
        self.score[p] = self.score.get(p, 0) + 1
        if self.score[p] >= self.GOAL:
            self.win('%s wins' % self.name_of(f))

    def status(self, viewer):
        boss = next((self.name_of(h) for h in self.humans() if self.pid(h) == self.boss), '?')
        return ['JUGGERNAUT: %s' % ('YOU' if viewer is not None and self.pid(viewer) == self.boss else boss), self.board()]


class Infection(Deathmatch):
    key, name, blurb = 'infection', 'Zombie Infection', 'Survivors vs melee-only infected. Last 3 minutes to win'
    max_respawn = 3.0
    LIMIT = 180
    pickups = True
    LOOT = ('ammo', 'ammo', 'medkit')

    def setup(self):
        super().setup()
        self.infected, self.clock = set(), -self.secs(10)

    def team_of(self, pid):
        return TEAM_FFA + 1 if pid in self.infected else TEAM_FFA

    def on_spawn(self, f):
        f.team = self.team_of(self.pid(f))
        if f.team == TEAM_FFA:
            self.arm(f, 'pistol', 'shotgun', grenades=2)
        else:
            self.turn(f)

    def turn(self, f):
        f.team = TEAM_FFA + 1
        f.hp = f.hp_max = 160.0
        self.arm(f, 'knife')

    def before_fighters(self):
        for h in self.alive():
            if self.pid(h) in self.infected:
                h.intent['swap'] = None
                h.intent['grenade'] = False

    def pickup_ok(self, f):
        return f.team == TEAM_FFA

    def update(self):
        humans = self.humans()
        if len(humans) < 2:
            self.clock = -self.secs(10)
            return
        super().update()
        self.clock += 1
        if self.clock >= 0 and not self.infected:
            zero = self.rng.choice(humans)
            self.infected.add(self.pid(zero))
            self.turn(zero)
            self.game.log('%s is INFECTED' % self.name_of(zero), (140, 255, 60), 5)
        if not self.infected:
            return
        if all(self.pid(h) in self.infected for h in humans):
            self.win('the infected win')
        elif self.clock >= self.secs(self.LIMIT):
            self.win('survivors win')

    def on_death(self, f, attacker, cause):
        if not self.game.is_human(f):
            return False
        Rules.on_death(self, f, attacker, cause)
        if self.infected:
            self.infected.add(self.pid(f))
        return True

    def status(self, viewer):
        if len(self.humans()) < 2:
            return ['waiting for players to join...']
        if not self.infected:
            return ['infection starts in %ds - get ready' % (-self.clock // self.secs(1) + 1)]
        side = 'INFECTED' if viewer is not None and self.pid(viewer) in self.infected else 'SURVIVOR'
        n = sum(self.pid(h) not in self.infected for h in self.humans())
        return ['You are %s' % side, '%d survivors  -  %s left' % (n, fmt_time(max(0, self.LIMIT - self.clock / CLK.fps)))]


class BaseSiege(TeamDeathmatch):
    key, name, blurb = 'siege', 'Base Siege', 'Build a fort for 45 s, then destroy the enemy core'
    BUILD = 45
    BLOCKS = 40

    def level(self):
        return arena(self.rng, w=260, name=self.name, platforms=False, cover=False)

    def setup(self):
        super().setup()
        g = self.game
        self.blocks = {}
        self.cores = {}
        base = int(fighter_y(GROUND)) - 9
        for team, x in ((TEAM_FFA, 50), (TEAM_FFA + 1, g.level.w - 58)):
            rows = [y for y in range(base + 12, base - 12, -1) if g.world.terrain_at(x, y)]
            floor = max(rows) if rows else -GROUND * SCALE
            g.world.add_solid('hazard', x, floor + 6, px('\n'.join(['████'] * 6)))
            self.cores[team] = [(cx, cy) for cx in range(x, x + 8, 2) for cy in range(floor + 1, floor + 7)]

    def building(self):
        return self.t < self.secs(self.BUILD)

    def before_fighters(self):
        if not self.building():
            return
        g = self.game
        for h in self.alive():
            it = h.intent
            p = self.pid(h)
            if it.get('atk_edge') and self.blocks.get(p, 0) < self.BLOCKS:
                ax, ay = it['aim']
                x, y = int(ax) // 4 * 4, int(math.ceil(ay / 3.0)) * 3
                cx, cy = h.center()
                clear = not any(abs(o.center()[0] - (x + 2)) < 5 and abs(o.center()[1] - y) < 8 for o in self.alive())
                if abs(x - cx) < 40 and abs(y - cy) < 25 and clear and not g.world.terrain_at(x, y):
                    o = g.world.add_solid('metal', x, y, px('\n'.join(['██'] * 3)))
                    g.world.disturb(o.physics.bounds())
                    self.blocks[p] = self.blocks.get(p, 0) + 1
            it['atk'] = it['atk_edge'] = it['kick'] = it['grenade'] = False

    def update(self):
        super().update()
        g = self.game
        if self.t == self.secs(self.BUILD):
            for h in self.alive():
                self.arm(h, 'rifle', 'rocket', grenades=3)
            g.log('SIEGE! Destroy the enemy core', (255, 120, 120), 5)
        if self.building() or self.t % self.secs(0.5):
            return
        for team, cells in self.cores.items():
            if self.health(cells) < 40:
                return self.win('%s team wins' % self.TEAMS[TEAM_FFA + (team == TEAM_FFA)])

    def health(self, cells):
        return 100 * sum(self.game.world.terrain_at(x, y) for x, y in cells) // len(cells)

    def on_spawn(self, f):
        f.team = self.team_of(self.pid(f))
        if not self.building():
            self.arm(f, 'rifle', 'rocket', grenades=3)

    def point(self, killer, victim):
        pass

    def spawn_point(self, pid):
        w = self.game.level.w // SCALE
        return (14 if self.team_of(pid) == TEAM_FFA else w - 14) * SCALE, fighter_y(GROUND)

    def status(self, viewer):
        team = getattr(viewer, 'team', TEAM_FFA)
        lines = ['You are %s (%s side)' % (self.TEAMS.get(team, '?'), 'left' if team == TEAM_FFA else 'right')]
        if self.building():
            left = self.BLOCKS - self.blocks.get(self.pid(viewer), 0) if viewer is not None else 0
            lines.append('BUILD %ds - %s places a block at the crosshair (%d left)' % ((self.secs(self.BUILD) - self.t) // self.secs(1) + 1, cfg.label('attack'), left))
        else:
            lines.append('CORES  blue %d%%  red %d%%  (destroyed below 40%%)' % (self.health(self.cores[TEAM_FFA]), self.health(self.cores[TEAM_FFA + 1])))
        return lines


SOLO = [Waves, TowerEscape, Demolition, DailyRun, BladeDuels, BossHunt]
MULTI = [Waves, CargoEscort, ReviveSquad, Deathmatch, TeamDeathmatch, KingOfTheHill, GunGame, OneVsAll, Infection, BaseSiege]
MODES = {c.key: c for c in SOLO + MULTI}
