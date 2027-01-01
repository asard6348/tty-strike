import math
import os
import random
import time

from .ai import Brain
from .combat import Combat
from .config import cfg, save_slot, delete_slot, THEMES, THEME_ORDER
from .data import FIGHTERS, WEAPONS, TIPS
from . import figtext as ft
from .fighters import create_fighter
from .fx import Fx
from .hud import Hud, DIM, Roster, Notices
from .gen import generate, scale_level, H, START_GAP, SCALE
from .screens import SettingsPanel
from .ui import UI, Menu, btn, sep
from .netplay import MPHost
from .modes import MODES
from . import chat
from . import term
from .aim import KeyAim
from .util import CLK, tune_gc, PX, clamp, rnd, rgb, mix, fmt_time, lerp
from .world import World

# ---------------------------------------------------------------- CONSTANTS
ACT_R = 120
MAX_CORPSES = (4, 8, 14)
DIFF_NAMES = ['Casual', 'Standard', 'Hard', 'Brutal']
FAR_AWAY = 130


class Game:
    def __init__(self, app, mode, opts, slot=None, data=None):
        self.mark_at = self.hurt_at = self.banner_at = -9999
        self.mark_kind, self.banner_text = 0, ''
        self.app = app
        self.scene = app.scene
        self.session = app.session
        self.sfx = app.sfx
        self.music = app.music
        self.mode = mode
        self.slot = slot
        self.opts = dict(opts)
        self.ui = UI(self.scene)
        self.tick = 0
        self.fighters = []
        self.part_map = {}
        self.box_map = {}
        self.gibs = []
        self.gibs_still = []
        self.pending = []
        self.corpses = []
        self.player = None
        self.level = None
        self.mp = None
        self.allies_carry = []
        self.logs = []
        self.chat = chat.ChatBox()
        self.chat_o = None
        self.guest_cheats = False
        self.hud_due = 0
        self.menu = None
        self.menu_kind = None
        self.paused = False
        self.blurred = False
        self.autosave_t = CLK.sec(45)
        self.over = None
        self.over_t = 0
        self.depth = 1
        self.score = 0
        self.run = dict(kills=0, shots=0, hits=0, limbs=0, time=0.0, parries=0, rescued=0)
        self.editor = None
        self.msg_hint = ''
        self.t_start = time.time()
        self.accum = 0.0
        self.mouse = (60, 15)
        self.mouse_moved = False
        self.keyaim = KeyAim()
        self.free_cam = False
        self.wheel_swap = None
        self.closed = False
        self.time_scale = 1.0
        self.fade = 0
        self.loading = None
        self.calm = 0
        self.input_lock_on = False
        self.lock_min = self.lock_max = 0.0
        scene = self.scene
        CLK.set(cfg['graphics']['fps'])
        scene.physics.gravity = (0, -CLK.grav(0.06))
        scene.framerate = CLK.fps
        scene.camera.transform.x = scene.camera.transform.y = 0
        self.app.world.pausephysics = False
        self.world = World(self)
        self.fx = Fx(self)
        self.combat = Combat(self)
        rules = MODES.get(self.opts.get('rules'))
        self.rules = rules(self) if rules else None
        self.hud_built = False
        self.roster = Roster(self.ui)
        self.notes = Notices(self.ui)
        if self.opts.get('mp_host'):
            self.mp = MPHost(self, int(self.opts.get('mp_port') or 7777), self.opts.get('mp_password') or '')
        if data:
            self.load(data)
        else:
            self.new_level(1)
        if not self.hud_built:
            self.build_hud()
        self.arm_input()
        self.music.play('sandbox' if mode == 'sandbox' else 'game')
        if self.editor is None and mode == 'sandbox':
            from .editor import Editor
            self.editor = Editor(self)

    # ------------------------------------------------------------ STATS
    def stat(self, key, amount=1):
        cfg.stat(key, amount)
        if key in self.run:
            self.run[key] += amount

    def stats_destroyed(self):
        cfg.stat('destroyed')

    def log(self, text, color=(220, 230, 250), ttl=4.0):
        self.logs.append([text, color, CLK.sec(ttl)])
        if len(self.logs) > 6:
            self.logs.pop(0)

    # ------------------------------------------------------------ LEVEL
    def new_level(self, depth, carry=None):
        self.depth = depth
        gp = cfg['gameplay']
        if self.rules is not None:
            self.rules = type(self.rules)(self)
            lvl = self.rules.level()
            if not self.rules.streaming:
                lvl = scale_level(lvl, SCALE, random.Random(lvl.seed))
        elif self.mode == 'sandbox':
            sb = cfg['sandbox']
            arena = None if sb['arena'] == 'random' else sb['arena']
            seed = sb['seed'] or str(random.randint(0, 10 ** 9))
            lvl = generate(seed, size=gp['world_size'], depth=3, biome=gp['biome'], enemies=0, allies=0, neutrals=0, populate=False, arena=arena)
        else:
            seed = self.opts.get('seed') or str(random.randint(0, 10 ** 9))
            self.opts['seed'] = seed
            biome = gp['biome']
            if carry is not None and biome == 'random':
                others = [t for t in THEME_ORDER if t != self.world.theme_name]
                biome = random.Random('%s/%d/biome' % (seed, depth)).choice(others)
            lvl = generate('%s/%d' % (seed, depth), size=gp['world_size'], depth=depth, biome=biome,
                           enemies=gp['enemies'], allies=gp['allies'] if carry is None else 0, neutrals=gp['neutrals'])
        self.reset_world()
        self.world.build_level(lvl)
        self.level = lvl
        self.pending = []
        if self.rules is not None:
            self.rules.setup()
        for sp in lvl.spawns:
            self.pending.append(dict(sp, y=None))
        sx, sy = lvl.start
        self.spawn_player(sx, -sy + 3, carry)
        if carry:
            for i, snap in enumerate(carry):
                s = dict(snap)
                s['x'], s['y'] = sx - START_GAP * (i + 1), -sy + 3
                self.spawn_from_snapshot(s, immediate=True)
        if carry is not None and self.mode == 'play':
            missing = gp['allies'] - sum(s['kind'] == 'marine' for s in carry)
            for i in range(len(carry), len(carry) + missing):
                self.spawn('marine', sx - START_GAP * (i + 1), -sy + 3, team=0, mode='follow')
        if self.mp is not None:
            self.mp.on_level()
        self.activate_pending(force=True)
        if self.rules is not None:
            for h in self.humans():
                self.rules.on_spawn(h)
            self.rules.ready = True
        tune_gc()
        self.calm = CLK.sec(2.0)
        self.part_map = {}
        if carry is not None:
            self.combat_until = 0
            self.music.restart('game')
        if not self.hud_built:
            self.build_hud()
        if self.mode == 'play':
            self.banner_text = 'SECTOR %d' % self.depth
            self.banner_at = self.tick
            self.sfx.play('banner', 0.7)
        self.log('%s' % lvl.name, (120, 255, 200), 5)
        if self.mode == 'play':
            self.save_run(quiet=True)

    def reset_world(self):
        if self.mp is not None:
            self.mp.on_reset()
        for f in self.fighters:
            f.destroy()
        self.fighters, self.gibs, self.corpses, self.pending = [], [], [], []
        self.fx.clear()
        self.combat.projs, self.combat.nades, self.combat.beams = [], [], []
        self.world.clear()
        self.ui.clear()
        self.roster.reset()
        self.notes.reset()
        self.hud_built = False
        self.scene.camera.transform.x = self.scene.camera.transform.y = 0

    def spawn_player(self, x, y, carry=None):
        name = cfg['player']['name']
        f = create_fighter(self, 'player', x, y, name=name)
        f.ai = None
        f.god = bool(cfg['sandbox']['god']) if self.mode == 'sandbox' else False
        if self.rules is None or self.rules.custom_loadout:
            f.set_loadout(cfg['loadout'])
        if getattr(self, 'player_snap', None):
            f.apply_snapshot(self.player_snap)
            self.player_snap = None
        self.player = f
        self.fighters.append(f)
        if self.rules is not None and self.rules.ready:
            self.rules.on_spawn(f)
        return f

    def spawn(self, kind, x, y, team=None, mode=None, zone=None, name=None, loadout=None):
        f = create_fighter(self, kind, x, y, team=team, mode=mode, zone=zone, name=name, loadout=loadout)
        spec = FIGHTERS[kind]
        if spec['ai'] != 'player':
            f.ai = Brain(f)
        if f.team == 0 and kind != 'player':
            f.mode = 'follow'
        self.fighters.append(f)
        return f

    def spawn_from_snapshot(self, d, immediate=False):
        d = dict(d)
        f = self.spawn(d['kind'], d['x'], d['y'], team=d.get('team'), mode=d.get('mode'), zone=d.get('zone'), name=d.get('name'))
        f.apply_snapshot(d)
        if d.get('rescued'):
            f.rescued = True
        return f

    # ------------------------------------------------------------ STREAMING
    def ally_xs(self):
        return [f.center()[0] for f in self.fighters if f.team == 0 and not f.dead and not self.is_human(f)]

    def near_ally(self, f, reach=70):
        x = f.center()[0]
        return any(abs(x - ax) < reach for ax in self.ally_xs())

    def activate_pending(self, force=False):
        xs = (self.human_xs() or [0]) + self.ally_xs()
        rad = self.scene.view.width * 0.6 + 45
        keep = []
        count = 0
        for sp in self.pending:
            dist = min(abs(sp['x'] - px) for px in xs)
            if force and dist > 200:
                keep.append(sp)
                continue
            if dist < rad and count < (4 if force else 1):
                count += 1
                kind = sp['kind']
                if 'snap' in sp:
                    self.spawn_from_snapshot(sp['snap'])
                    continue
                row = sp['row']
                size = FIGHTERS[kind]['size']
                y = -row + (14 if size == 'drone' else 2.2 if size == 'turret' else 8.8)
                f = self.spawn(kind, sp['x'], y, team=sp.get('team'), mode=sp.get('mode'), zone=sp.get('zone'))
            else:
                keep.append(sp)
        self.pending = keep

    def deactivate_far(self):
        xs = (self.human_xs() or [self.player.center()[0]]) + self.ally_xs()
        rad = (self.scene.view.width * 0.6 + 45) * 1.35
        removed = 0
        for f in list(self.fighters):
            if removed >= 2:
                break
            if self.is_human(f) or f.team == 0 and f.mode == 'follow':
                continue
            if f.dead:
                continue
            fx, fy = f.center()
            if min(abs(fx - px) for px in xs) > rad and (f.ai is None or f.ai.target is None):
                snap = f.snapshot()
                snap['rescued'] = f.rescued
                self.pending.append(dict(kind=f.kind, x=fx, row=0, snap=snap))
                f.destroy()
                self.fighters.remove(f)
                removed += 1

    # ------------------------------------------------------------ EVENTS
    def hostile_count(self):
        return sum(1 for f in self.fighters if not f.dead and f.team == 1) + sum(1 for s in self.pending if s['kind'] in FIGHTERS and FIGHTERS[s['kind']]['team'] == 1)

    def alert(self, x, y, team, attacker):
        for f in self.fighters:
            if f.team == team and not f.dead and f.ai is not None and abs(f.center()[0] - x) < 55:
                f.ai.alerted(f, attacker)

    def camera_center(self):
        return self.scene.camera.transform.x + self.scene.view.width / 2, self.scene.camera.transform.y - self.scene.view.height / 2

    def on_death(self, f, attacker, cause, headshot):
        pl = self.player
        if self.rules is not None and self.over is None and self.rules.on_death(f, attacker, cause):
            return
        if self.is_human(f):
            if self.over is not None:
                return
            if f is pl:
                self.fx.shake(2.5)
            if self.mp is None:
                self.begin_over(cause)
                return
            self.log('%s is down' % f.name, (255, 150, 150), 3)
            if self.mp.on_human_death(f):
                self.begin_over(cause)
                self.mp.over(cause)
            return
        self.corpses.append(f)
        if f.team == 1 and attacker is not None and (self.is_human(attacker) or attacker.team == 0):
            if self.is_human(attacker):
                self.stat('kills')
                pts = f.score_value * (1.5 if headshot else 1.0)
                self.score += int(pts)
                if headshot:
                    self.stat('headshots')
                    self.log('HEADSHOT +%d' % pts, (255, 220, 100), 2)
                else:
                    self.log('%s down +%d' % (f.name, pts), (200, 240, 255), 2)
                if attacker.atk_kind in ('punch', 'kick', 'swing'):
                    self.stat('melee_kills')
                if attacker is pl:
                    self.hit_mark(True, headshot)
            else:
                self.stat('kills', 0)
        elif f.team == 2 and attacker is pl:
            self.stat('civ_killed')
            pts = f.score_value // max(1, cfg['gameplay']['neutrals'])
            self.score += pts
            self.log('Civilian killed %d' % pts, (255, 100, 100), 3)
        elif f.team == 0:
            self.log('%s is down' % f.name, (255, 140, 120), 3)
        cap = MAX_CORPSES[cfg['graphics']['debris']]
        dead = [c for c in self.corpses if c in self.fighters]
        while len(dead) > cap:
            old = dead.pop(0)
            if old in self.fighters:
                self.fighters.remove(old)
            if old in self.corpses:
                self.corpses.remove(old)
            old.destroy()

    # ------------------------------------------------------------ SAVE / LOAD
    def meta(self):
        return dict(name=cfg['player']['name'], depth=self.depth, level=self.level.name if getattr(self, 'level', None) else '',
                    score=self.score, kills=self.run['kills'], time=self.run['time'], theme=self.world.theme_name, mode=self.mode,
                    difficulty=DIFF_NAMES[min(3, cfg['gameplay']['difficulty'])])

    def snapshot(self):
        fighters = []
        for f in self.fighters:
            if f is self.player or f.dead:
                continue
            s = f.snapshot()
            s['rescued'] = f.rescued
            fighters.append(s)
        for sp in self.pending:
            if 'snap' in sp:
                fighters.append(dict(sp['snap']))
            else:
                row = sp['row']
                size = FIGHTERS[sp['kind']]['size']
                fighters.append(dict(kind=sp['kind'], x=sp['x'], y=-row + (14 if size == 'drone' else 2.2 if size == 'turret' else 8.8),
                                     team=sp.get('team'), mode=sp.get('mode'), zone=sp.get('zone'), name=None, hp=None,
                                     armor=0, blood=100, bleed=0, inv=None, cur=None, severed=[], fresh=True))
        pl = self.player.snapshot() if self.player and not self.player.dead else None
        return dict(version=2, mode=self.mode, meta=self.meta(), opts=self.opts, depth=self.depth, score=self.score, run=self.run,
                    world=self.world.snapshot(), fighters=fighters, player=pl, level_name=self.level.name,
                    gameplay=dict(cfg['gameplay']), sandbox=dict(cfg['sandbox']), seed=self.opts.get('seed'))

    def save_run(self, quiet=False):
        if self.slot is None:
            return False
        # a dead player must never be written back: the permadeath slot was deleted (or, without permadeath, the
        # last good save stays untouched) and a snapshot without a player would resurrect a broken world
        if self.over is not None or self.player is None or self.player.dead:
            return False
        ok = save_slot(self.slot, self.snapshot(), 'run' if self.mode == 'play' else 'sbx')
        if ok and not quiet:
            self.log('Saved to slot %d' % self.slot, (140, 255, 180), 2)
            self.sfx.play('save', 0.7)
        return ok

    def load(self, data):
        self.opts = data.get('opts', {})
        self.depth = data.get('depth', 1)
        self.score = data.get('score', 0)
        self.run.update(data.get('run', {}))
        self.reset_world()
        self.world.restore(data['world'])
        self.level = type('L', (), {'name': data.get('level_name', ''), 'w': self.world.w, 'exit': (self.world.exit_x, -self.world.exit_y), 'start': self.world.level.start})()
        for k, v in data.get('gameplay', {}).items():
            if k in cfg['gameplay']:
                cfg['gameplay'][k] = v
        for k, v in data.get('sandbox', {}).items():
            if k in cfg['sandbox']:
                cfg['sandbox'][k] = v
        p = data.get('player')
        px, py = (p['x'], p['y']) if p else (20, -30)
        self.player_snap = p
        self.spawn_player(px, py)
        for d in data.get('fighters', []):
            if d.get('fresh'):
                sp = dict(kind=d['kind'], x=d['x'], row=int(round(-d['y'] + 8.8)), team=d.get('team'), mode=d.get('mode'), zone=d.get('zone'))
                if FIGHTERS[d['kind']]['size'] == 'drone':
                    sp['row'] = int(round(-d['y'] + 14))
                elif FIGHTERS[d['kind']]['size'] == 'turret':
                    sp['row'] = int(round(-d['y'] + 2.2))
                self.pending.append(sp)
            else:
                self.pending.append(dict(kind=d['kind'], x=d['x'], row=0, snap=d))
        self.activate_pending()
        self.log('Game loaded', (140, 255, 180), 3)

    # ------------------------------------------------------------ INPUT
    def down(self, action, mouse=True, skip=()):
        return cfg.held(self.session.inp, action, mouse, skip)

    def edge(self, action, mouse=True, skip=()):
        return cfg.pressed(self.app.pressed, self.app.clicked, action, mouse, skip)

    def on_mouse(self, x, y, ev, data):
        if self.closed:
            return
        self.mouse = (x, y)
        if ev in ('move', 'click'):
            self.mouse_moved = True
        if self.menu is not None:
            if self.menu_kind == 'over' and time.time() - self.menu_opened < 0.8 and ev != 'move':
                return      # clicks/keys spammed while dying must not hit a button of the freshly opened menu
            self.menu.mouse(x, y, ev, data)
            return
        if self.editor is not None:
            self.editor.mouse(x, y, ev, data)
        if ev == 'wheel' and self.player and not self.player.dead and not self.paused and (self.editor is None or self.editor.tool == 'fight'):
            self.wheel_swap = 'prev' if data > 0 else 'next'

    def player_input(self):
        pl = self.player
        it = pl.intent
        sc = self.scene
        tool = self.editor is not None and self.editor.tool != 'fight'
        ok = not tool and not self.input_locked()
        skip = set(cfg.binds('tool_fire') + cfg.binds('tool_alt')) if tool else ()

        def down(action):
            return self.down(action, ok, skip)

        def edge(action):
            return self.edge(action, ok, skip)

        it['mv'] = (1 if down('right') else 0) - (1 if down('left') else 0)
        it['jump_held'] = down('jump')
        it['jump'] = edge('jump')
        it['down'] = down('crouch')
        it['atk'] = down('attack')
        it['atk_edge'] = edge('attack')
        it['kick'] = edge('kick')
        it['parry'] = down('parry')
        it['reload'] = edge('reload')
        it['grenade'] = edge('grenade')
        it['drop'] = edge('drop')
        it['ragdoll'] = edge('ragdoll')
        it['use'] = edge('use')
        swap = None
        for i, k in enumerate(('1', '2', '3')):
            if k in self.app.pressed:
                swap = i
        if self.edge('swap'):
            swap = 'next'
        if self.wheel_swap:
            swap = self.wheel_swap
        it['swap'] = swap
        cx, cy = pl.center()
        up, dn, al, ar = (self.down('aim_' + n) for n in ('up', 'down', 'left', 'right'))
        if self.aim_pressed():
            self.mouse_moved = False
        if self.mouse_moved:
            mx, my = self.mouse
            it['aim'] = (sc.camera.transform.x + mx, sc.camera.transform.y - my)
        elif tool:
            it['aim'] = self.keyaim.point or (cx + pl.face * 25, cy)
        else:
            foes = [f.center() for f in self.fighters if not f.dead and f.team == 1]

            def blocked(x, y):
                return self.world.wall_at(int(x), int(y)) or any(abs(fx - x) < 2.5 and abs(fy - y) < 3 for fx, fy in foes)

            it['aim'] = self.keyaim.fight(sc, (cx, cy + 1), pl.face, it['mv'], al, ar, up, dn, blocked)

    def aim_pressed(self):
        return any(self.edge('aim_' + n) for n in ('up', 'down', 'left', 'right'))

    def update_cursor(self):
        sc = self.scene
        ka = self.keyaim
        start = None
        if self.mouse_moved:
            if not self.aim_pressed():
                ka.offset = ka.point = None
                return
            start = (sc.camera.transform.x + self.mouse[0], sc.camera.transform.y - self.mouse[1])
            self.mouse_moved = False
            ka.offset = None
        if self.editor.free_cam:
            anchor = (sc.camera.transform.x + sc.view.width // 2, sc.camera.transform.y - sc.view.height // 2)
            start = start or anchor
        else:
            anchor = self.player.center()
            start = start or self.player.intent['aim']
        al, ar, up, dn = (self.down('aim_' + n) for n in ('left', 'right', 'up', 'down'))
        ka.cursor(sc, anchor, start, al, ar, up, dn)

    def type_chat(self):
        app = self.app
        was = self.chat.active
        sent = self.chat.feed(app.events)
        if sent:
            chat.submit(self, sent)
        busy = was or self.chat.active
        if busy:
            app.pressed, app.clicked = set(), {}
        self.draw_chat()
        if self.mp is None:
            app.world.pausephysics = self.chat.active
            if self.chat.active:
                self.finish_frame()
                return True
        return False

    def draw_chat(self):
        view = self.scene.view
        if self.chat_o is None or getattr(self.chat_o, 'transform', None) is None:
            self.chat_o = self.ui.add('', 2, view.height - 2, fg=(255, 255, 255), z=130, shadow=True)
        self.chat_o.sy = view.height - 2
        self.ui.text(self.chat_o, self.chat.line(view.width - 4))

    def neutral(self, pl):
        it = pl.intent
        for k in ('jump_held', 'jump', 'down', 'atk', 'atk_edge', 'kick', 'parry', 'reload', 'grenade', 'drop', 'ragdoll', 'use'):
            it[k] = False
        it['mv'] = 0
        it['swap'] = None

    # ------------------------------------------------------------ UPDATE
    def keep_inside(self, f):
        if not getattr(f, 'box_on', False) or getattr(f, 'box', None) is None:
            return
        t = f.box.transform
        lo, hi = 8, self.world.w - 8 - f.box_w * PX
        if t.x < lo or t.x > hi:
            t.x = min(max(t.x, lo), hi)
            f.box.physics.xvel = 0

    def focus_lost(self):
        inp = self.session.inp
        if inp is None or getattr(self.session, '_debug', None) is not None:
            return False
        lost = not getattr(inp, 'focused', True)
        edge = lost and not self.blurred
        self.blurred = lost
        return edge

    def update(self):
        if self.closed:
            return
        app = self.app
        if self.loading is not None:
            self.tick_loading()
            return
        if self.mp is not None:
            self.mp.pull()
        if self.focus_lost() and self.menu is None and self.over is None:
            self.open_pause()
            self.finish_frame()
            return
        had_menu = self.menu is not None
        if had_menu:
            self.chat.active = False
            self.draw_chat()
            for k in app.pressed:
                if self.closed or self.menu is None:
                    break
                if self.menu_kind == 'over' and time.time() - self.menu_opened < 0.8:
                    continue
                self.menu.key(k)
            if self.closed:
                return
            if self.menu is not None:
                self.tick_menu()
                self.ui.sync()
            live = self.menu is not None and (self.menu_kind == 'over' or (self.mp is not None and self.menu_kind == 'pause'))
            if not live:
                self.finish_frame()
                return
        if not had_menu and self.menu is None and self.over is None and (self.chat.active or not (self.editor and self.editor.palette_open)):
            if self.type_chat():
                return
        if 'esc' in app.pressed and self.over is None and self.menu is None:
            if self.editor is not None and self.editor.palette_open:
                pass
            else:
                self.open_pause()
                self.finish_frame()
                return
        if cfg.pressed(app.pressed, app.clicked, 'roster') and (self.editor is None or self.editor.tool == 'fight'):
            self.roster.open = not self.roster.open
        if self.over is not None:
            self.update_over()
        self.tick += 1
        if self.over is None:
            self.run['time'] += 1.0 / CLK.fps
        pl = self.player
        if self.mode == 'play' and self.slot is not None and pl and not pl.dead:
            self.autosave_t -= 1
            if self.autosave_t <= 0:
                self.autosave_t = CLK.sec(45)
                self.save_run(quiet=True)
        self.update_music()
        if pl and pl.settling:
            self.calm = max(self.calm, CLK.sec(1.2))        # nobody shoots while the player is still dropping in
        elif self.calm > 0:
            self.calm -= 1
        if self.editor is not None and not self.chat.active:
            self.editor.update()
        if pl and not pl.dead and not (self.editor and self.editor.free_cam):
            if self.menu is None and not self.chat.active:
                self.player_input()
            else:
                self.neutral(pl)
        self.wheel_swap = None
        if self.mp is not None:
            self.mp.step()
        rules = self.rules if self.over is None else None
        if rules is not None:
            rules.t += 1
            rules.before_fighters()
        pm = {}
        for f in self.fighters:
            if f.dead and f.asleep_body and isinstance(f.parts, dict) and 'body' in f.parts:
                pass
            for name, o in f.parts.items():
                if name not in f.detached():
                    pm[o] = (f, name)
        self.part_map = pm
        for f in list(self.fighters):
            f.update()
            self.keep_inside(f)
        self.combat.update()
        self.world.update()
        self.fx.update()
        if rules is not None and self.over is None:
            rules.update()
        if self.tick % 3 == 0:
            self.activate_pending()
        if self.tick % 30 == 0 and (self.rules is None or self.rules.streaming):
            self.deactivate_far()
        self.update_gibs()
        if self.tick % 10 == 0:
            self.drop_unsupported()
        if pl and not pl.dead and not (self.editor and self.editor.free_cam):
            self.interact(pl, self.pickups(pl))
        else:
            self.msg_hint = ''
        self.finish_frame()

    def drawable(self):
        return not self.closed and self.player is not None and getattr(self.player.root, 'transform', None) is not None

    def finish_frame(self):
        if self.drawable():
            self.hud_due += 1
        else:
            self.update_hud()
            self.ui.sync()

    def drop_unsupported(self):
        """anything left hanging in the air starts falling again"""
        self.world.drop_unsupported()
        for f in self.fighters:
            if f.dead and f.asleep_body and f.can_fall and not self.world.body_supported(f.body_objs()):
                f.wake_body()
        for g in list(self.gibs_still):
            if getattr(g, 'physics', None) is not None and not self.world.supported([g]):
                self.wake_gib(g)

    def wake_gib(self, g):
        if g not in self.gibs_still:
            return
        self.gibs_still.remove(g)
        g.physics.dynamic = True
        g.gib_t, g.rest = CLK.sec(2), 0
        self.world.disturb(g.physics.bounds())
        self.gibs.append(g)

    def update_gibs(self):
        keep = []
        for g in self.gibs:
            if getattr(g, 'transform', None) is None:
                continue
            g.gib_t -= 1
            p = g.physics
            sp = math.hypot(p.xvel, p.yvel) / max(1.0, p.mass)
            if sp > CLK.v(5.0):
                p.xvel *= CLK.v(5.0) / sp
                p.yvel *= CLK.v(5.0) / sp
            calm = abs(p.xvel) + abs(p.yvel) + abs(p.avel) < 0.03 * max(1, p.mass)
            g.rest = (getattr(g, 'rest', 0) + 1) if calm else 0
            if g.transform.y < -(H + 20):
                g.discard()
                continue
            if (g.gib_t <= 0 or g.rest > 12) and self.world.supported([g]):
                p.dynamic = False
                p.xvel = p.yvel = p.avel = 0
                self.gibs_still.append(g)   # every resting piece stays tracked, so it can be woken again
                continue
            if self.tick % 5 == 0 and random.random() < 0.3 and abs(g.physics.yvel) + abs(g.physics.xvel) > 0.2:
                t = g.transform
                self.fx.blood(t.x, t.y, 0, 0, 1, (150, 20, 30))
            keep.append(g)
        self.gibs = keep
        if len(self.gibs_still) > 40:
            for old in self.gibs_still[:len(self.gibs_still) - 40]:
                if getattr(old, 'transform', None) is not None:
                    old.discard()
            self.gibs_still = self.gibs_still[-40:]

    # ------------------------------------------------------------ CAMERA
    def final(self):
        sc = self.scene
        if not self.drawable():
            return
        for f in self.fighters:
            if f.fig is not None and not f.dead and not f.sleeping and f.box_on:
                f.sync_body()
        self.world.build_part_cache(self.fighters)
        if self.editor is not None and self.editor.free_cam:
            tx, ty = self.editor.cam
        else:
            pl = self.cam_player()
            tx, ty = pl.box.transform.center() if pl.box_on else pl.center()
            if self.mouse_moved and not self.player.dead and not self.menu:
                mx, my = self.mouse
                tx += (mx - sc.view.width / 2) * 0.28
                ty -= (my - sc.view.height / 2) * 0.28
        W = self.world.w
        half_w, half_h = sc.view.width / 2.0, sc.view.height / 2.0
        tx = clamp(tx, half_w, max(half_w, W - half_w))
        ty = clamp(ty, -H + half_h + 1, 2 - half_h)
        cam = getattr(self, 'cam_c', None)
        k = 0.35 if not (self.editor and self.editor.free_cam) else 0.5
        if cam is None or abs(cam[0] - tx) > 80 or abs(cam[1] - ty) > 40:
            cam = (tx, ty)
        else:
            cam = (cam[0] + (tx - cam[0]) * k, cam[1] + (ty - cam[1]) * k)
        self.cam_c = cam
        ox, oy = self.fx.offset()
        cx_i = sc.iround(cam[0] + ox)
        cy_i = sc.iround(cam[1] + oy)
        sc.camera.follow(cx_i + (sc.view.width % 2) * 0.5, cy_i - (sc.view.height % 2) * 0.5)
        sc.camera.transform.x, sc.camera.transform.y = sc.iround(sc.camera.transform.x), sc.iround(sc.camera.transform.y)
        self.world.update_backdrop()
        self.update_hud()
        self.ui.sync()
        if self.mp is not None:
            self.mp.push()

    # ------------------------------------------------------------ PICKUPS
    def take_item(self, it):
        if getattr(it, 'transform', None) is not None:
            x, y = it.transform.center()
            self.fx.item_burst(it.ik, x, y, self.world.item_color(it))
        self.world.remove_item(it)

    def pickups(self, pl):
        cx, cy = pl.center()
        self.msg_hint = ''
        if pl.ko_t > 0:
            return
        if self.rules is not None and not (self.rules.pickups and getattr(self.rules, 'pickup_ok', lambda f: True)(pl)):
            return
        healed = pl.hp >= pl.hp_max - 1 and pl.bleed <= 0 and pl.blood >= 100
        it = self.world.nearest_item(cx, cy, 6.5, lambda o: (o.ik == 'medkit' and healed) or getattr(o, 'until', 0) > self.tick
                                     or self.world.walled_off(cx, cy, *o.transform.center()))
        if it is None:
            return
        k = it.ik
        if k == 'medkit':
            if pl.hp < pl.hp_max - 1 or pl.bleed > 0 or pl.blood < 100:
                pl.hp = min(pl.hp_max, pl.hp + 45)
                pl.blood = 100
                pl.bleed = 0
                self.take_item(it)
                self.sfx.play('medkit', 0.8)
                self.log('Medkit applied', (255, 130, 160), 2)
        elif k == 'armor':
            pl.armor = min(100, pl.armor + 50)
            self.take_item(it)
            self.sfx.play('armor', 0.7)
            self.log('Armor +50', (140, 210, 255), 2)
        elif k == 'ammo':
            pl.add_ammo()
            self.take_item(it)
            self.sfx.play('pickup', 0.7)
            self.log('Ammo restocked', (255, 230, 120), 2)
        elif k == 'grenade' and not pl.armless:
            pl.pick_weapon('grenade', silent=True)
            self.take_item(it)
            self.sfx.play('pickup', 0.7)
            self.log('Grenade', (170, 255, 140), 2)
        elif k == 'weapon' and not pl.armless:
            return it

    def take_weapon(self, pl, it):
        cx, cy = pl.center()
        w = WEAPONS[it.wid]
        same = pl.inv.get(w['slot'], {}).get('id') == it.wid
        if w['kind'] == 'thrown':
            pl.pick_weapon(it.wid, it.ammo, silent=True)
        elif same:
            pl.add_ammo()
            pl.inv[w['slot']]['ammo'] = w.get('mag', 0)
            pl.inv[w['slot']]['reserve'] += it.reserve or 0
        else:
            old = pl.pick_weapon(it.wid, it.ammo, reserve=it.reserve)
            if old and old['id'] != 'fists':
                dropped = self.world.add_item('weapon', cx + pl.face * 3, cy + 2, wid=old['id'], ammo=old['ammo'], reserve=old.get('reserve'), vx=pl.face * 0.2, vy=0.25)
                dropped.until = self.tick + CLK.sec(1.5)
        self.take_item(it)
        self.sfx.play('pickup_weapon', 0.8)
        self.log('Took %s' % w['name'], (255, 240, 160), 2)

    def rescue(self, f):
        fx_, fy_ = f.center()
        f.rescued = True
        f.team = 0
        f.mode = 'follow'
        self.stat('rescued')
        self.run['rescued'] += 1
        self.score += 300
        self.sfx.play('rescue', 0.8)
        self.log('%s rescued +300' % f.name, (150, 255, 200), 3)
        self.world.spawn_loot('medkit', fx_, fy_ + 2)
        if f.inv.get('side') is None:
            f.pick_weapon('pistol', silent=True)

    def use_action(self, pl, weapon):
        if pl.ko_t > 0:
            return None
        if self.mode == 'play' and self.near_exit(pl):
            return 'EXTRACT', lambda: self.run_loading('SECTOR %d' % (self.depth + 1), self.finish_level)
        if self.rules is not None:
            action = self.rules.use_action(pl)
            if action is not None:
                return action
        cx, cy = pl.center()
        lv = self.world.lever_near(cx, cy)
        if lv is None:
            for f in self.fighters:
                if f.dead or f.team != 2 or f.rescued:
                    continue
                fx_, fy_ = f.center()
                if abs(fx_ - cx) < 7 and abs(fy_ - cy) < 6:
                    return 'rescue %s' % f.name, lambda: self.rescue(f)
        if weapon is not None:
            return 'take %s' % WEAPONS[weapon.wid]['name'], lambda: self.take_weapon(pl, weapon)
        if lv is not None:
            return '%s door' % ('close' if lv['open'] else 'open'), lambda: self.world.toggle_door(lv)
        return None

    def interact(self, pl, weapon=None):
        action = self.use_action(pl, weapon)
        if action is None:
            return
        label, run = action
        self.msg_hint = '[%s] %s' % (cfg.label('use'), label)
        if pl.intent['use']:
            self.msg_hint = ''
            run()

    def is_human(self, f):
        return f is not None and (f is self.player or getattr(f, 'remote', None) is not None)

    def humans(self):
        return self.mp.humans() if self.mp is not None else ([self.player] if self.player else [])

    def human_xs(self):
        return [h.center()[0] for h in self.humans() if not h.dead] or ([self.player.center()[0]] if self.player else [])

    def near_exit(self, f):
        cx, cy = f.center()
        return abs(cx - self.world.exit_x) < 9 * SCALE and abs(cy - self.world.exit_y) < 14 * SCALE

    def condition(self, f, down):
        if f.dead:
            return down
        if getattr(f, 'ko_t', 0) > 0:
            return 'KNOCKED OUT'
        if getattr(f, 'bleed', 0) > 0:
            return 'BLEEDING'
        if getattr(f, 'armless', False):
            return 'NO ARMS'
        return 'HURT' if f.hp < f.hp_max * 0.4 else 'FINE'

    def roster_lines(self):
        def row(name, f, down):
            return '  %-18s HP %3d/%-3d  %s' % (name[:18], max(0, int(f.hp)), int(f.hp_max), self.condition(f, down))
        humans = self.humans()
        others = [f for f in self.fighters if not self.is_human(f) and f.team == 0]
        groups = (('PLAYERS', [row(cfg['player']['name'] if h is self.player else h.name, h, 'DOWN') for h in humans]),
                  ('ALLIES', [row(f.name, f, 'KIA') for f in others if not f.rescued]),
                  ('RESCUED', [row(f.name, f, 'KIA') for f in others if f.rescued]))
        lines = ['TEAM ROSTER  [%s] close' % cfg.label('roster')]
        for title, rows in groups:
            lines += ['', '%s (%d)' % (title, len(rows))] + (rows or ['  none'])
        return lines

    def notices(self, viewer):
        if self.over is not None:
            return [str(self.over).upper()] if self.rules else ['the run has ended']
        lines = self.rules.status(viewer) if self.rules and viewer is not None else []
        if viewer is None or viewer.dead:
            return lines
        status = len(lines)
        x = viewer.center()[0]
        for f in self.fighters:
            human = self.is_human(f)
            if f is viewer or f.team != 0 or (self.mode == 'sandbox' and not human):
                continue
            name = cfg['player']['name'] if f is self.player else f.name
            if f.dead:
                if human:
                    lines.append('%s is down' % name)
                continue
            if f.hp < f.hp_max * 0.3 or (getattr(f, 'bleed', 0) > 0 and f.hp < f.hp_max * 0.6):
                lines.append('%s is dying' % name)
            away = f.center()[0] - x
            if abs(away) > FAR_AWAY:
                lines.append('%s is too far %s' % (name, '>>' if away > 0 else '<<'))
        lines = list(dict.fromkeys(lines))
        keep = status + 4
        return lines if len(lines) <= keep else lines[:keep - 1] + ['and %d more warnings' % (len(lines) - keep + 1)]

    def cam_player(self):
        pl = self.player
        if pl is not None and pl.dead and self.mp is not None:
            for h in self.humans():
                if not h.dead:
                    return h
        return pl

    def finish_level(self):
        pl = self.cam_player()
        if self.mp is not None:
            self.mp.carry()
        self.sfx.play('level_clear', 0.9)
        cfg.stat('levels')
        if not self.run.get('cheated'):
            cfg.data['stats']['best_depth'] = max(cfg.data['stats']['best_depth'], self.depth)
        bonus = 500 + 100 * self.depth
        self.score += bonus
        carry = []
        cx, cy = pl.center()
        for f in self.fighters:
            if self.is_human(f) or f.dead or f.team != 0:
                continue
            if not f.rescued or abs(f.center()[0] - cx) < 60 * SCALE:
                s = f.snapshot()
                s['rescued'] = f.rescued
                s['blood'], s['bleed'] = 100, 0
                carry.append(s)
        host = self.player
        if host is not None and not host.dead:
            psnap = host.snapshot()
            psnap['hp'] = min(host.hp_max, host.hp + 40)
            psnap['blood'] = 100
            psnap['bleed'] = 0
            self.player_snap = psnap
        else:
            self.player_snap = None
        self.new_level(self.depth + 1, carry)
        self.log('Level cleared +%d' % bonus, (255, 240, 120), 4)
        cfg.save()

    # ------------------------------------------------------------ GAME OVER
    def begin_over(self, cause):
        self.over = cause
        self.over_t = 0
        self.sync_physics()
        won = self.rules is not None and self.rules.won
        self.sfx.play('level_clear' if won else 'game_over', 0.9)
        self.music.play('gameover', 0.5)
        if not won:
            cfg.stat('deaths')
        cfg.stat('runs') if self.mode == 'play' else None
        st = cfg.data['stats']
        if not self.run.get('cheated'):
            st['best_score'] = max(st.get('best_score', 0), self.score)
        st['best_depth'] = max(st.get('best_depth', 0), self.depth)
        st['playtime'] += self.run['time']
        if self.mode == 'play' and self.slot is not None:
            if cfg['gameplay']['permadeath']:
                delete_slot(self.slot, 'run')
            elif self.mp is None:
                data = self.snapshot()
                sx, sy = self.level.start
                data['player'] = dict(x=sx, y=-sy + 3)
                save_slot(self.slot, data, 'run')
        cfg.save()

    def update_over(self):
        self.over_t += 1
        if self.over_t == CLK.sec(2.2):
            self.open_over_menu()

    def open_over_menu(self):
        perma = self.mode == 'play' and cfg['gameplay']['permadeath']
        items = [sep('K.I.A.' if perma else 'DOWN'),
                 sep('Depth %d   Score %d' % (self.depth, self.score)),
                 sep('Kills %d   Time %s' % (self.run['kills'], fmt_time(self.run['time'])))]
        if self.rules is not None:
            items = [sep(self.rules.name), sep(str(self.over).upper()), sep('Time %s' % fmt_time(self.run['time']))]
            if self.mp is None or self.rules is not None:
                items.append(btn('Play again', self.restart))
            items.append(btn('Main menu', self.app.go_menu))
            return self.open_menu(items, 'Victory' if self.rules.won else 'Match over', 'over')
        if not perma and self.mp is None:
            items.append(btn('Respawn', self.respawn))
        if self.mode == 'play':
            items.append(btn('Restart run', self.restart))
        items.append(btn('Main menu', self.app.go_menu))
        self.open_menu(items, 'Operation over' if perma else 'You died', 'over')

    def respawn(self):
        self.close_menu()
        self.run_loading('RESPAWN', self.do_respawn)

    def do_respawn(self):
        pl = self.player
        self.over = None
        self.sync_physics()
        self.part_map = {}
        if self.editor is not None:
            self.editor.grabbed = None
        for f in list(self.fighters):
            if f is pl:
                self.fighters.remove(f)
                f.destroy()
        sx, sy = self.level.start
        self.spawn_player(sx, -sy + 3)
        self.calm = CLK.sec(2.0)
        self.music.play('sandbox' if self.mode == 'sandbox' else 'game')

    def restart(self):
        self.close_menu()
        self.run_loading('NEW RUN', self.do_restart)

    def do_restart(self):
        """throw the dead run away and start sector 1 again with the same options"""
        self.over = None
        self.sync_physics()
        self.player_snap = None
        self.score = 0
        self.run = dict(kills=0, shots=0, hits=0, limbs=0, time=0.0, parries=0, rescued=0)
        self.opts['seed'] = cfg['gameplay'].get('seed', '')
        self.editor = None
        self.new_level(1)
        self.music.play('game')

    # ------------------------------------------------------------ MENUS
    def open_menu(self, items, title, kind, on_back=None, on_change=None, uniform=None):
        self.close_menu()
        if on_back is None and kind == 'pause':
            on_back = self.close_menu
        self.menu = Menu(self.ui, self.sfx, items, title, on_back=on_back, on_change=on_change, z=140, uniform=uniform)
        self.menu_kind = kind
        self.menu_opened = time.time()
        self.paused = True
        self.sync_physics()

    def sync_physics(self):
        frozen = self.mp is None and self.menu is not None and self.menu_kind != 'over'
        self.app.world.pausephysics = frozen
        if frozen:
            self.fx.shake_amt = 0.0

    def on_resize(self):
        self.cam_c = None
        if self.menu is not None:
            self.menu.relayout()
        if self.editor is not None and hasattr(self.editor, 'on_resize'):
            self.editor.on_resize()
        self.update_hud()
        self.ui.sync()

    def close_menu(self):
        if self.menu is not None:
            self.menu.destroy()
        self.menu = None
        self.menu_kind = None
        self.paused = False
        self.sync_physics()
        self.arm_input()

    def open_pause(self):
        items = [btn('Resume', self.close_menu)]
        if self.mode == 'sandbox' and self.editor:
            items.append(btn('Spawn palette', self.editor.open_palette))
        if self.mode == 'sandbox':
            items.append(btn('Save to slot...', self.open_save_slots))
        items += [btn('How to play', self.open_help), btn('Settings', self.open_settings), sep()]
        if self.mode == 'play':
            items.append(btn('Save & quit to menu', self.save_quit))
        else:
            items.append(btn('Quit to menu', self.app.go_menu))
        self.open_menu(items, 'Paused', 'pause')
        self.sfx.play('ui_open', 0.6)

    def open_help(self):
        k = cfg.label
        items = [sep('Goal'), sep(self.rules.blurb if self.rules else 'Reach the flag, press %s' % k('use')),
                 sep('Move and jump'), sep('%s %s move   %s jump   %s crouch' % (k('left'), k('right'), k('jump'), k('crouch'))),
                 sep('Fight'), sep('%s fire   %s kick   %s parry' % (k('attack'), k('kick'), k('parry'))),
                 sep('%s team roster' % k('roster')),
                 sep('%s reload   %s grenade   %s swap' % (k('reload'), k('grenade'), k('swap'))),
                 sep('Aim: mouse, or %s %s %s %s' % (k('aim_up'), k('aim_down'), k('aim_left'), k('aim_right'))),
                 sep('Survive'), sep('No limbs = bleeding out. Grab medkits.'),
                 *([sep('Sandbox'), sep('%s use tool   %s erase / alt' % (k('tool_fire'), k('tool_alt'))),
                    sep('%s tool   %s item   %s palette' % (k('tool_next'), k('tool_item'), k('palette')))] if self.mode == 'sandbox' else []),
                 sep(), btn('Back', self.open_pause)]
        self.open_menu(items, 'How to play', 'help', on_back=self.open_pause)

    def open_save_slots(self):
        def mk(i):
            return btn('Slot %d' % i, lambda i=i: self.sbx_save(i))
        self.open_menu([mk(1), mk(2), mk(3), btn('Back', self.open_pause)], 'Save sandbox', 'slots')

    def sbx_save(self, i):
        self.slot = i
        self.save_run()
        self.close_menu()

    def open_settings(self):
        GameSettings(self).build()

    def exit_save(self):
        if self.closed or self.over is not None or self.mode != 'play' or self.slot is None:
            return
        if self.player is None or self.player.dead:
            return
        self.save_run(quiet=True)
        cfg['stats']['playtime'] += self.run['time']

    def save_quit(self):
        if self.over is None and self.player is not None and not self.player.dead:
            self.save_run(quiet=True)
            cfg['stats']['playtime'] += self.run['time']
        cfg.save()
        self.app.go_menu()

    # ------------------------------------------------------------ INPUT LOCK / LOADING
    def arm_input(self, secs=0.3):
        """The click or key that started the game / closed a menu must not also fire the weapon: mouse buttons stay
        dead until they have been released (and at least `secs` have passed)."""
        now = time.time()
        self.input_lock_on = True
        self.lock_min = now + secs
        self.lock_max = now + 2.5

    def input_locked(self):
        if not self.input_lock_on:
            return False
        now = time.time()
        inp = self.session.inp
        held = any(inp.mouseheld(b) for b in (0, 1, 2))
        if now >= self.lock_min and (not held or now >= self.lock_max):
            self.input_lock_on = False
        return self.input_lock_on

    def run_loading(self, label, fn):
        """cover the screen with a loading card, let it render for a couple of frames, then run the heavy work"""
        if self.loading is not None:
            return
        ui, sc = self.ui, self.scene
        W, Hh = sc.view.width, sc.view.height
        ft.configure(Hh)
        th = cfg.theme
        bg = ui.add('\n'.join([' ' * W] * Hh), 0, 0, fg=th['accent'], z=190, bg=th['sky'])
        font = ft.BODY
        for f in (ft.TITLE, ft.BODY):
            if ft.width(label, f) <= W - 4 and ft.height(f) + 6 <= Hh:
                font = f
                break
        ty = max(1, Hh // 2 - ft.height(font) // 2 - 1)
        title = ui.add(label, max(0, (W - ft.width(label, font)) // 2), ty, fg=th['accent'], z=195, font=font, shadow=True)
        tip = random.choice(TIPS).translate(ft._SUBS)
        tip = 'Loading...  ' + tip
        tip = tip[:max(0, W - 4)]
        sub = ui.add(tip, max(0, (W - len(tip)) // 2), min(Hh - 1, ty + ft.height(font) + 2), fg=(200, 210, 230), z=195)
        self.loading = dict(n=2, fn=fn, objs=[bg, title, sub])
        self.paused = True
        self.ui.sync()

    def tick_loading(self):
        ld = self.loading
        ld['n'] -= 1
        if ld['n'] > 0:
            self.ui.sync()
            return
        self.loading = None
        try:
            ld['fn']()
        finally:
            for o in ld['objs']:
                self.ui.remove(o)       # already gone when the work rebuilt the whole UI
            self.paused = self.menu is not None
        self.arm_input()
        self.finish_frame()

    # ------------------------------------------------------------ HUD
    def restyle(self):
        self.vitals.destroy()
        for o in [v for k, v in self.hud.items() if k != 'logs'] + self.hud.get('logs', []):
            self.ui.remove(o)
        self.build_hud()
        if term.ascii_art() != self.world.art:
            self.world.reskin()

    def build_hud(self):
        ui = self.ui
        t = cfg.theme
        self.hud = {}
        self.vitals = Hud(ui, self.scene)
        self.hud['hint'] = ui.add('', 40, 3, fg=(255, 255, 140), z=120, font=ft.BODY, shadow=True)
        self.hud['logs'] = [ui.add('', 1, 0, z=120, font=ft.PLAIN, shadow=True) for i in range(6)]
        self.hud['bar'] = ui.add('', 1, self.scene.view.height - 1, fg=rgb(t['accent'], 0.8), z=120)
        self.hud['goal'] = ui.add('', 1, 0, fg=(255, 230, 120), z=120, font=ft.COMPACT, shadow=True)
        self.hud['cross'] = ui.add('\u254b', 0, 0, fg=(255, 255, 255), z=130)
        self.hud['over'] = ui.add('', 0, 0, fg=(255, 60, 60), z=135, font=ft.TITLE, shadow=True)
        self.hud['mark'] = ui.add('', 0, 0, fg=(255, 255, 255), z=131)
        self.hud['edge_l'] = ui.add('', 0, 0, fg=(255, 50, 70), z=114)
        self.hud['edge_r'] = ui.add('', 0, 0, fg=(255, 50, 70), z=114)
        self.hud['banner'] = ui.add('', 0, 0, fg=(255, 255, 255), z=125, font=ft.BODY, shadow=True)
        self.hud['rule_a'] = ui.add('', 0, 0, fg=rgb(t['accent'], 0.9), z=124)
        self.hud['rule_b'] = ui.add('', 0, 0, fg=rgb(t['accent'], 0.9), z=124)
        self.hud_built = True

    def hit_mark(self, lethal, head):
        if lethal or self.tick - self.mark_at >= CLK.sec(0.08):
            self.mark_at = self.tick
            self.mark_kind = 2 if lethal else 1 if head else 0
            self.sfx.play('kill_mark' if lethal else 'hit_mark', 0.8, gap=0.06)

    def hurt_flash(self, dmg):
        if self.tick - self.hurt_at >= CLK.sec(0.25):
            self.sfx.play('hurt', min(1.0, 0.45 + dmg / 60.0), gap=0.2)
        self.hurt_at = self.tick

    def draw_effects(self, cr, W, H):
        ui, h = self.ui, self.hud
        age = self.tick - self.mark_at
        if age < CLK.sec(0.22) and h['cross'].transform.text.strip():
            mark = '\\   /\n     \n/   \\' if self.mark_kind == 2 else '\\ /\n   \n/ \\'
            h['mark'].transform.fg = ((255, 255, 255), (255, 225, 90), (255, 70, 90))[self.mark_kind]
            ui.text(h['mark'], mark)
            h['mark'].sx, h['mark'].sy = cr.sx - (2 if self.mark_kind == 2 else 1), cr.sy - 1
        else:
            ui.text(h['mark'], '')
        age = self.tick - self.hurt_at
        shade = '\u2593' if age < CLK.sec(0.1) else '\u2592' if age < CLK.sec(0.22) else '\u2591' if age < CLK.sec(0.4) else ''
        top = self.vitals.height
        column = '\n'.join([shade] * max(1, H - top - 1)) if shade else ''
        for key, x in (('edge_l', 0), ('edge_r', W - 1)):
            h[key].sx, h[key].sy = x, top
            ui.text(h[key], column)
        age = self.tick - self.banner_at
        text = self.banner_text
        length = CLK.sec(2.4)
        if text and age < length and self.menu is None and H >= 18:
            grow = min(1.0, age / float(CLK.sec(0.35)), (length - age) / float(CLK.sec(0.35)))
            shown = text[:max(1, int(len(text) * min(1.0, age / float(CLK.sec(0.5)))))]
            wide = min(W - 4, ft.width(text, ft.BODY) + 8)
            rule = '\u2501' * max(1, int(wide * grow))
            y = max(top + 1, H // 4)
            tall = ft.height(ft.BODY)
            h['banner'].sx, h['banner'].sy = max(0, (W - ft.width(text, ft.BODY)) // 2), y + 1
            ui.text(h['banner'], shown if ft.width(text, ft.BODY) < W - 2 else '')
            for key, row in (('rule_a', y), ('rule_b', y + tall + 1)):
                h[key].sx, h[key].sy = (W - len(rule)) // 2, row
                ui.text(h[key], rule)
        else:
            for key in ('banner', 'rule_a', 'rule_b'):
                ui.text(h[key], '')

    def bar(self, v, mx, n=14, fill='\u2588', empty='\u2591', rows=1):
        k = int(round(clamp(v / float(mx or 1), 0, 1) * n))
        return '\n'.join([fill * k + empty * (n - k)] * rows)

    def fig_lines(self, s, limit, font=ft.COMPACT):
        lines = ft.wrap(s, limit, font) if s else []
        return lines, max((ft.width(ln, font) for ln in lines), default=0)

    def hud_state(self, pl):
        w = pl.w
        slot = pl.inv.get(pl.cur) or {}
        throw = pl.inv.get('throw')
        level = getattr(self, 'level', None)
        sandbox = None
        if self.mode == 'sandbox':
            sandbox = self.editor.status() if self.editor else ''
        extra = []
        if os.environ.get('TTS_DEBUG'):
            extra.append((self.debug_line(pl), DIM))
        return dict(who=id(pl), hp=int(max(0, pl.hp)), hpmax=int(pl.hp_max), ar=int(max(0, pl.armor)), bleeding=pl.bleed > 0, blood=int(pl.blood),
                    weapon=w['name'], gun=w['kind'] == 'gun', mag=w.get('mag', 0), ammo=slot.get('ammo', 0), reserve=slot.get('reserve', 0),
                    reload=pl.reload_t, armless=pl.armless, nades=throw['ammo'] if throw else 0,
                    slots=[k in pl.inv for k in ('melee', 'side', 'main')], cur=pl.cur or '', score=self.score, kills=self.run['kills'],
                    zone=level.name if level else '', depth=self.depth, time=self.run['time'], sandbox=sandbox, extra=extra)

    def debug_line(self, pl):
        self.dbg_n = getattr(self, 'dbg_n', 0) + 1
        now = time.perf_counter()
        if not hasattr(self, 'dbg_t'):
            self.dbg_t = now
            self.dbg = ''
        if now - self.dbg_t >= 1.0:
            self.dbg = '%.1ffps o%d f%d p%d' % (self.dbg_n / (now - self.dbg_t), len(self.scene.objs), len(self.fighters), len(self.fx.parts))
            self.dbg_n, self.dbg_t = 0, now
            if os.environ.get('TTS_FPSLOG'):
                with open(os.environ['TTS_FPSLOG'], 'a') as lf:
                    lf.write(self.dbg + '\n')
        c = pl.center()
        return '%s pl(%.0f,%.0f) cam(%.0f,%.0f) %s' % (self.dbg, c[0], c[1], self.scene.camera.transform.x, self.scene.camera.transform.y, 'DEAD' if pl.dead else '')

    def update_music(self):
        if self.over is not None or self.tick % max(1, CLK.sec(0.5)) or not self.music.files.get('combat'):
            return
        pl = self.player
        if pl is not None and not pl.dead:
            px, py = pl.center()
            for f in self.fighters:
                brain = getattr(f, 'ai', None)
                if f.dead or f.team != 1 or brain is None or brain.target is None:
                    continue
                fx_, fy_ = f.center()
                if abs(fx_ - px) < 90 and abs(fy_ - py) < 45:
                    self.combat_until = self.tick + CLK.sec(6)
                    break
        if self.tick < getattr(self, 'combat_until', 0):
            self.music.play('combat')
        elif self.music.want == 'combat':
            self.music.play('sandbox' if self.mode == 'sandbox' else 'game')

    def fighting(self):
        return self.music.want == 'combat'

    def tick_menu(self):
        if self.menu is not None:
            self.menu.tick()

    def update_hud(self):
        if not self.hud_built:
            return
        sc = self.scene
        ui = self.ui
        pl = self.player
        h = self.hud
        W = sc.view.width
        if pl is None:
            return
        view = self.cam_player()
        steps = 1 + self.hud_due
        self.hud_due = 0
        ft.configure(sc.view.height)
        small = W < 80 or sc.view.height < 20
        body = ft.PLAIN if small else ft.BODY
        compact = ft.PLAIN if small else ft.COMPACT
        title = ft.TITLE if ft.width('K.I.A.', ft.TITLE) <= W - 2 and not small else ft.PLAIN
        for key, font in (('hint', body), ('over', title), ('goal', compact)):
            h[key].font = font
        fb = ft.height(body)
        fc = ft.height(compact)
        top = self.vitals.update(self.hud_state(view), steps)
        hint = '' if self.over is not None else self.msg_hint
        hl, hw = self.fig_lines(hint, W - 4, body)
        h['hint'].sx = max(1, (W - hw) // 2)
        h['hint'].sy = max(top + 1, sc.view.height // 3)
        ui.text(h['hint'], hl[0] if hl else '')
        ui.show(h['hint'], bool(hl))
        goal = ''
        if (self.mode == 'play' or self.rules and self.rules.goal_exit) and not view.dead and getattr(self.world, 'exit_x', None) is not None:
            gdx = self.world.exit_x - view.center()[0]
            if abs(gdx) > sc.view.width / 2 - 6:
                step = int(self.tick / max(1, CLK.sec(0.25))) % 3
                chevrons = ('>' * (step + 1)).ljust(3) if gdx > 0 else ('<' * (step + 1)).rjust(3)
                goal = ('EXIT %s %d' % (chevrons, abs(int(gdx)))) if gdx > 0 else ('%s EXIT %d' % (chevrons, abs(int(gdx))))
        gw = ft.width(goal, compact) if goal else 0
        fh = ft.height(compact)
        h['goal'].sx = max(1, (W - gw) // 2)
        h['goal'].sy = max(0, sc.view.height - 3 - fh)
        ui.text(h['goal'], goal)
        for i, o in enumerate(h['logs']):
            if i < len(self.logs):
                txt, col, ttl = self.logs[-1 - i]
                o.transform.fg = col
                ui.text(o, ft.wrap(txt, W - 4, ft.PLAIN)[0])
            else:
                ui.text(o, '')
            o.sy = sc.view.height - 4 - fh - i
        for lg in self.logs:
            lg[2] -= steps
        self.logs = [lg for lg in self.logs if lg[2] > 0]
        if self.mode == 'play' and getattr(self, 'level', None):
            n = min(60, W - 2)
            pos = int(clamp(view.center()[0] / max(1, self.world.w), 0, 1) * (n - 1))
            ex = int(clamp(self.world.exit_x / max(1, self.world.w), 0, 1) * (n - 1))
            row = ['\u00b7'] * n
            row[ex] = '\u2691'
            row[pos] = '\u25b2'
            h['bar'].sx = max(1, (W - n) // 2)
            h['bar'].sy = sc.view.height - 1
            ui.text(h['bar'], ''.join(row))
        else:
            ui.text(h['bar'], '')
        cr = h['cross']
        if cfg['graphics']['crosshair'] and self.menu is None and not pl.dead and self.mouse_moved:
            cr.sx, cr.sy = self.mouse
            ui.text(cr, '\U0001f7a5')
        elif cfg['graphics']['crosshair'] and self.menu is None and not pl.dead:
            ax, ay = self.keyaim.point or pl.intent['aim']
            cr.sx, cr.sy = int(ax - sc.camera.transform.x), int(sc.camera.transform.y - ay)
            ui.text(cr, '\U0001f7a5')
        else:
            ui.text(cr, '')
        self.draw_effects(cr, W, sc.view.height)
        self.roster.draw(self.roster_lines() if self.roster.open and self.menu is None else [], W, sc.view.height)
        self.notes.draw(self.notices(view) if not self.roster.open and self.menu is None else [], W)
        ov = h['over']
        if self.over is not None and self.menu is None:
            msg = ('VICTORY' if self.rules.won else 'GAME OVER') if self.rules else 'K.I.A.' if self.mode == 'play' else 'DOWN'
            ov.sx, ov.sy = max(0, (W - ft.width(msg, title)) // 2), max(0, sc.view.height // 2 - ft.height(title) // 2)
            ui.text(ov, msg)
        else:
            ui.text(ov, '')
        for o in [v for k, v in h.items() if k != 'logs'] + h['logs']:
            if o.sh is not None:
                o.sh.transform.show = o.transform.show and not small

    # ------------------------------------------------------------ CLEANUP
    def shutdown(self):
        self.closed = True
        self.app.world.pausephysics = False
        if self.mp is not None:
            self.mp.close()
            self.mp = None
        self.ui.clear()
        self.fx.clear()
        for f in self.fighters:
            f.destroy()
        self.fighters = []


class GameSettings(SettingsPanel):
    ingame = True

    def __init__(self, game):
        self.game = game
        self.app = game.app
        self.sfx = game.sfx
        self.tabs = self.ALL_TABS
        self.tab = 1
        self.pending_rebuild = False
        self.style = self.current_style()

    def build(self, sel=0):
        self.game.open_menu(self.items(), 'Settings', 'settings', on_back=self.back, on_change=self.on_change, uniform=self.other_tabs())
        menu = self.game.menu
        menu.sel = sel
        menu.ensure_visible()
        menu.layout()
        menu.refresh()

    def set_tab(self, i):
        self.tab = i
        self.pending_rebuild = True

    def on_change(self):
        self.game.fx.apply_cfg()
        if self.style != self.current_style():
            self.style = self.current_style()
            sel = self.game.menu.sel
            self.game.restyle()
            self.build(sel)
            return
        if self.pending_rebuild:
            self.pending_rebuild = False
            self.build(0)

    def back(self):
        cfg.save()
        self.game.open_pause()
