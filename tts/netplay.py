import math

from ttyengine import net

from .config import cfg
from .editor import Editor
from .ui import Menu, btn
from .util import CLK, clamp, rgb

EDITOR_KEYS = ('b', 'm', '[', ']', '=', '-', 'n', 'h')
EDGE = ('jump', 'atk_edge', 'kick', 'reload', 'grenade', 'drop', 'ragdoll', 'use')
HELD = ('mv', 'jump_held', 'down', 'atk', 'parry')
SYNC_NAME = 'tts'
DEFAULT_PORT = 7777
RESPAWN_SECONDS = 6.0


def split_address(text, default=DEFAULT_PORT):
    text = (text or '').strip()
    if text.count(':') == 1:
        host, port = text.rsplit(':', 1)
        return host or '127.0.0.1', int(port)
    return text or '127.0.0.1', default


def pair(v):
    if isinstance(v, (tuple, list)) and len(v) >= 2:
        return [float(v[0]), float(v[1])]
    return None


class Remote:
    def __init__(self, peer):
        self.peer = peer
        self.fighter = None
        self.held = {}
        self.edge = set()
        self.aim = None
        self.swap = None
        self.snap = None
        self.hint = ''
        self.tick = 0
        self.editor = None
        self.greeted = False
        self.ed_keys = set()
        self.ed_mouse = [False, False]
        self.ed_click = [False, False]
        self.ed_wheel = 0


class MPHost:
    def __init__(self, game, port, password=''):
        self.game = game
        self.node = net.Node(cfg['player']['name'], password=password or None)
        self.node.host(port, '', 'tcp')
        self.port = self.node.addresses['tcp'][1]
        self.sync = net.Sync(self.node)
        self.sync.share(game.session, SYNC_NAME, filter=lambda o: not getattr(o, 'noshare', False))
        self.remotes = {}
        self.node.on('@join', self.on_join)
        self.node.on('@leave', self.on_leave)
        self.node.on('input', self.on_input)
        game.app.sfx.tap = self.on_sfx
        self.ticks = 0

    def close(self):
        self.game.app.sfx.tap = None
        for rem in list(self.remotes.values()):
            self.drop(rem)
        try:
            self.sync.close()
        except Exception:
            pass
        try:
            self.node.close()
        except Exception:
            pass

    def on_join(self, peer):
        rem = Remote(peer)
        self.remotes[peer.id] = rem
        self.game.log('%s joined' % peer.name, (140, 255, 180), 4)
        self.hello(rem)
        if self.game.level is not None and self.game.loading is None:
            self.spawn(rem)

    def on_leave(self, peer):
        rem = self.remotes.pop(peer.id, None)
        if rem is not None:
            self.game.log('%s left' % peer.name, (255, 200, 120), 4)
            self.drop(rem)

    def on_input(self, peer, data):
        rem = self.remotes.get(peer.id)
        if rem is None or not isinstance(data, dict):
            return
        if not rem.greeted:
            rem.greeted = True
            self.hello(rem)
        held = data.get('h')
        if isinstance(held, dict):
            rem.held = held
        for k in data.get('e') or ():
            if k in EDGE:
                rem.edge.add(k)
        aim = pair(data.get('a'))
        if aim is not None:
            rem.aim = aim
        if data.get('s'):
            rem.swap = data['s']
        ed = data.get('d')
        if isinstance(ed, dict):
            for k in ed.get('k') or ():
                if k in EDITOR_KEYS:
                    rem.ed_keys.add(k)
            m = ed.get('m')
            if isinstance(m, (list, tuple)) and len(m) == 2:
                rem.ed_mouse = [bool(m[0]), bool(m[1])]
            c = ed.get('c')
            if isinstance(c, (list, tuple)) and len(c) == 2:
                rem.ed_click[0] = rem.ed_click[0] or bool(c[0])
                rem.ed_click[1] = rem.ed_click[1] or bool(c[1])
            rem.ed_wheel += int(ed.get('w') or 0)

    def on_sfx(self, name, volume, at):
        if self.node.peers:
            self.node.send('sfx', [name, volume, pair(at)], reliable=False)

    def hello(self, rem=None):
        game = self.game
        data = dict(sky=list(game.world.theme['sky']) if 'sky' in game.world.theme else [0, 0, 0],
                    depth=game.depth, w=game.world.w, mode=game.mode)
        if rem is None:
            self.node.send('hello', data)
        else:
            rem.peer.send('hello', data)

    def humans(self):
        out = [self.game.player]
        out += [r.fighter for r in self.remotes.values() if r.fighter is not None]
        return [f for f in out if f is not None]

    def drop(self, rem):
        f = rem.fighter
        rem.fighter = None
        if f is not None:
            game = self.game
            if f in game.fighters:
                game.fighters.remove(f)
            try:
                f.destroy()
            except Exception:
                pass

    def on_reset(self):
        for rem in self.remotes.values():
            rem.fighter = None

    def carry(self):
        for rem in self.remotes.values():
            f = rem.fighter
            rem.snap = f.snapshot() if f is not None and not f.dead else None

    def anchor(self):
        for f in self.humans():
            if not f.dead:
                return f.center()
        return None

    def spawn(self, rem):
        from .fighters import create_fighter
        game = self.game
        a = self.anchor()
        if a is not None:
            x, y = a[0] + len(self.remotes) % 3 * 3 - 3, a[1] + 3
        else:
            x, y = game.level.start[0], -game.level.start[1] + 3
        f = create_fighter(game, 'player', x, y, name=rem.peer.name)
        f.ai = None
        f.remote = rem
        if game.mode == 'sandbox':
            f.god = bool(cfg['sandbox']['god'])
            if rem.editor is None:
                rem.editor = Editor(game)
                rem.editor.owner = rem
        if rem.snap:
            f.apply_snapshot(rem.snap)
            rem.snap = None
        game.fighters.append(f)
        rem.fighter = f
        return f

    def on_level(self):
        for rem in self.remotes.values():
            if rem.fighter is None:
                self.spawn(rem)
        self.hello()

    def on_human_death(self, f):
        game = self.game
        if game.mode == 'sandbox':
            f.respawn_at = game.tick + CLK.sec(2.0)
            return False
        f.respawn_at = game.tick + CLK.sec(RESPAWN_SECONDS)
        if any(not h.dead for h in self.humans()):
            return False
        return True

    def respawn(self, h):
        game = self.game
        a = self.anchor()
        if a is None:
            a = (game.level.start[0], -game.level.start[1] + 3)
        rem = getattr(h, 'remote', None)
        if h is game.player:
            if h in game.fighters:
                game.fighters.remove(h)
            try:
                h.destroy()
            except Exception:
                pass
            game.spawn_player(a[0], a[1])
            game.player.respawn_at = None
        elif rem is not None:
            self.drop(rem)
            f = self.spawn(rem)
            f.respawn_at = None

    def step(self):
        game = self.game
        for rem in list(self.remotes.values()):
            f = rem.fighter
            if f is None:
                if game.level is not None and game.loading is None:
                    self.spawn(rem)
                continue
            if f.dead:
                continue
            ed = rem.editor
            fight = True
            if ed is not None:
                if rem.ed_wheel:
                    if ed.tool == 'fight':
                        rem.swap = 'next'
                    else:
                        ed.mouse(0, 0, 'wheel', rem.ed_wheel)
                    rem.ed_wheel = 0
                ed.cursor = tuple(rem.aim) if rem.aim is not None else None
                if ed.cursor is None:
                    ed.clicked = ed.rclicked = False
                ed.clicked = ed.clicked or rem.ed_click[0]
                ed.rclicked = ed.rclicked or rem.ed_click[1]
                rem.ed_click = [False, False]
                if ed.cursor is not None:
                    ed.update(rem.ed_keys, rem.ed_mouse[0], rem.ed_mouse[1])
                rem.ed_keys = set()
                fight = ed.tool == 'fight'
            it = f.intent
            for k in HELD:
                if k in rem.held:
                    it[k] = rem.held[k]
            for k in EDGE:
                it[k] = k in rem.edge
            it['swap'] = rem.swap
            if not fight:
                it['atk'] = False
                it['atk_edge'] = False
                it['kick'] = False
            if rem.aim is not None:
                it['aim'] = tuple(rem.aim)
            rem.edge.clear()
            rem.swap = None
            saved = game.msg_hint
            game.pickups(f)
            game.interact(f)
            rem.hint = game.msg_hint
            if game.mode == 'play' and game.near_exit(f):
                rem.hint = '[%s] EXTRACT' % cfg['controls']['use'][0].upper()
                if f.intent['use'] and game.loading is None:
                    game.run_loading('SECTOR %d' % (game.depth + 1), game.finish_level)
            game.msg_hint = saved
        for h in self.humans():
            at = getattr(h, 'respawn_at', None)
            if h.dead and at is not None and game.tick >= at:
                self.respawn(h)

    def hud(self, rem):
        game = self.game
        f = rem.fighter
        data = dict(score=game.score, depth=game.depth, hint=rem.hint,
                    logs=[(l[0], list(l[1])) for l in game.logs[-6:]] if hasattr(game, 'logs') else [],
                    players=[(getattr(h, 'name', '?') if h is not game.player else cfg['player']['name'], int(max(0, h.hp)), bool(h.dead))
                             for h in self.humans()])
        if f is not None:
            slot = f.inv.get(f.cur) or {}
            w = f.w
            data.update(hp=int(max(0, f.hp)), hpmax=int(f.hp_max), ar=int(getattr(f, 'armor', 0)), wp=w.get('name', ''),
                        gun=w.get('kind') == 'gun', ammo=int(slot.get('ammo', 0)), res=int(slot.get('reserve', 0)),
                        reload=bool(f.reload_t > 0), dead=bool(f.dead), tool=rem.editor.status() if rem.editor is not None else '',
                        wait=max(0, int((getattr(f, 'respawn_at', None) or 0) - game.tick) / max(1, CLK.sec(1))) if f.dead else 0)
        return data

    def push(self):
        self.ticks += 1
        game = self.game
        for rem in self.remotes.values():
            f = rem.fighter
            tgt = f if f is not None else game.player
            c = None
            if tgt is not None:
                try:
                    c = pair(tgt.center())
                except Exception:
                    c = None
            if f is not None and f.dead:
                a = self.anchor()
                if a is not None:
                    c = pair(a)
            data = dict(c=c)
            if self.ticks % 3 == 0:
                data['h'] = self.hud(rem)
            rem.peer.send('tick', data, reliable=False)
        self.sync.push()

    def pull(self):
        self.sync.pull()

    def over(self, cause):
        self.node.send('over', str(cause))


class ClientView:
    def __init__(self, app, address, password=''):
        self.app = app
        self.scene = app.scene
        self.session = app.session
        self.ui = app.ui
        host, port = split_address(address)
        self.node = net.Node(cfg['player']['name'], password=password or None)
        self.node.connect((host, port), 'tcp', timeout=6.0)
        self.sync = net.Sync(self.node)
        self.sync.share(self.session, SYNC_NAME, filter=lambda o: False)
        self.own = self.session.worlds[0]
        self.own.autobg = False
        self.fronted = False
        self.rscene = None
        self.cam = None
        self.hud = {}
        self.hello = {}
        self.over = None
        self.gone = False
        self.moved = False
        self.aim_a = 0.0
        self.face = 1
        self.menu = None
        self.lines = {}
        self.node.on('tick', self.on_tick)
        self.node.on('hello', self.on_hello)
        self.node.on('over', self.on_over)
        self.node.on('sfx', self.on_sfx)
        self.node.on('@leave', self.on_leave)
        self.cross = self.ui.add('\U0001f7a5', 0, 0, fg=(255, 255, 255), z=200)
        self.mouse_pos = (self.scene.dimx // 2, self.scene.dimy // 2)

    def destroy(self):
        for o in list(self.lines.values()):
            try:
                self.ui.remove(o)
            except Exception:
                pass
        try:
            self.ui.remove(self.cross)
        except Exception:
            pass
        if self.menu is not None:
            self.menu.destroy()
        try:
            self.sync.close()
        except Exception:
            pass
        try:
            self.node.close()
        except Exception:
            pass
        for w in list(self.session.worlds):
            if w is not self.own:
                w.unregister()
        self.rscene = None
        self.own.autobg = True

    def on_resize(self):
        self.cam = None
        self.mouse_pos = (min(self.mouse_pos[0], self.scene.dimx - 1), min(self.mouse_pos[1], self.scene.dimy - 1))
        if self.menu is not None:
            self.menu.relayout()
        self.ui.sync()

    def on_tick(self, peer, data):
        if data.get('c'):
            self.target = data['c']
        if data.get('h'):
            self.hud = data['h']
            self.over = None if not self.hud.get('dead') and self.over == 'dead' else self.over

    def on_hello(self, peer, data):
        self.hello = data
        self.over = None

    def on_over(self, peer, data):
        self.over = data or 'over'

    def on_sfx(self, peer, data):
        try:
            name, vol, at = data
            self.app.sfx.tap = None
            self.app.sfx.play(name, vol, at=tuple(at) if at else None)
        except Exception:
            pass

    def on_leave(self, peer):
        self.gone = True

    target = None

    def find_scene(self):
        if self.rscene is not None and self.rscene in [w.scene for w in self.session.worlds]:
            return self.rscene
        for w in self.session.worlds:
            if w is not self.own:
                self.rscene = w.scene
                break
        if self.rscene is not None and not self.fronted:
            self.own.front()
            self.fronted = True
        return self.rscene

    def down(self, action):
        inp = self.session.inp
        return any(inp.held(k) for k in cfg['controls'][action])

    def edge(self, action):
        return any(k in self.app.pressed for k in cfg['controls'][action])

    def key(self, k):
        if self.menu is not None:
            self.menu.key(k)
            return
        if k == 'esc':
            self.open_menu()

    def open_menu(self):
        items = [btn('Resume', self.close_menu), btn('Disconnect', self.leave)]
        self.menu = Menu(self.ui, self.app.sfx, items, 'Multiplayer', z=150, on_back=self.close_menu)

    def close_menu(self):
        if self.menu is not None:
            self.menu.destroy()
            self.menu = None

    def leave(self):
        self.app.go_menu()

    def mouse(self, x, y, ev, data):
        if self.menu is not None:
            self.menu.mouse(x, y, ev, data)
            return
        self.mouse_pos = (x, y)
        if ev == 'move':
            self.moved = True
        if ev == 'wheel':
            self.wheel = 1 if (data or 0) >= 0 else -1

    wheel = 0

    def read_input(self):
        rs = self.rscene
        inp = self.session.inp
        clicked = self.app.clicked
        held = {}
        edges = []
        mv = (1 if self.down('right') else 0) - (1 if self.down('left') else 0)
        held['mv'] = mv
        held['jump_held'] = self.down('jump')
        held['down'] = self.down('crouch')
        held['atk'] = self.down('attack') or inp.mouseheld(0)
        held['parry'] = self.down('parry') or inp.mouseheld(2)
        if self.edge('jump'):
            edges.append('jump')
        if self.edge('attack') or clicked.get(0):
            edges.append('atk_edge')
        if self.edge('kick') or clicked.get(1):
            edges.append('kick')
        for act in ('reload', 'grenade', 'drop', 'ragdoll', 'use'):
            if self.edge(act):
                edges.append(act)
        swap = None
        for i, k in enumerate(('1', '2', '3')):
            if k in self.app.pressed:
                swap = i
        sandbox = self.hello.get('mode') == 'sandbox'
        wheel, self.wheel = self.wheel, 0
        if self.edge('swap') or (wheel and not sandbox):
            swap = 'next'
        t = self.target or (0.0, 0.0)
        al, ar = self.down('aim_left'), self.down('aim_right')
        if any(self.edge(a) for a in ('aim_up', 'aim_down', 'aim_left', 'aim_right')):
            self.moved = False
        if self.moved and rs is not None:
            aim = (rs.camx + self.mouse_pos[0], rs.camy - self.mouse_pos[1])
        else:
            if self.down('aim_up'):
                self.aim_a = clamp(self.aim_a + 0.1, -1.2, 1.2)
            if self.down('aim_down'):
                self.aim_a = clamp(self.aim_a - 0.1, -1.2, 1.2)
            if al != ar:
                self.aim_face = -1 if al else 1
            elif mv and mv != self.last_mv:
                self.aim_face = 0
            if mv:
                self.face = mv
            face = self.aim_face or self.face
            aim = (t[0] + face * 25, t[1] + math.tan(self.aim_a) * 13)
        self.last_mv = mv
        self.aim = aim
        msg = dict(h=held, e=edges, a=[aim[0], aim[1]], s=swap)
        if sandbox:
            msg['d'] = dict(k=[k for k in EDITOR_KEYS if k in self.app.pressed], m=[inp.mouseheld(0), inp.mouseheld(2)],
                            c=[bool(clicked.get(0)), bool(clicked.get(2))], w=wheel)
        self.node.send('input', msg)

    aim_face = 0
    last_mv = 0
    aim = None

    def camera(self):
        rs = self.find_scene()
        if rs is None or self.target is None:
            return
        sky = self.hello.get('sky')
        if sky:
            rs.bgcolor = tuple(sky)
        tx, ty = self.target
        if self.cam is None:
            self.cam = [tx, ty]
        self.cam[0] += (tx - self.cam[0]) * 0.35
        self.cam[1] += (ty - self.cam[1]) * 0.35
        rs.camx = int(round(self.cam[0] - rs.dimx / 2))
        rs.camy = int(round(self.cam[1] + rs.dimy / 2))

    def text(self, key, text, x, y, fg=(230, 240, 255), z=120):
        old = self.lines.get(key)
        if old is not None and getattr(old, 'label', None) == (text, x, y, fg):
            return
        if old is not None:
            self.ui.remove(old)
        if not text:
            self.lines.pop(key, None)
            return
        o = self.ui.add(text, x, y, fg=fg, z=z)
        o.label = (text, x, y, fg)
        self.lines[key] = o

    def draw_hud(self):
        h = self.hud
        W, H = self.scene.dimx, self.scene.dimy
        if h.get('hp') is not None:
            frac = clamp(h['hp'] / max(1, h.get('hpmax', 100)), 0, 1)
            bar = '█' * int(frac * 20) + '·' * (20 - int(frac * 20))
            col = (90, 255, 140) if frac > 0.5 else (255, 200, 80) if frac > 0.25 else (255, 80, 80)
            self.text('hp', 'HP %3d  %s' % (h['hp'], bar), 2, 1, col)
            self.text('ar', 'ARMOR %d' % h.get('ar', 0) if h.get('ar') else '', 2, 2, (120, 200, 255))
            ammo = '%s  %d/%d%s' % (h.get('wp', ''), h.get('ammo', 0), h.get('res', 0), '  RELOADING' if h.get('reload') else '') if h.get('gun') else h.get('wp', '')
            self.text('wp', ammo, 2, 3, (255, 230, 120))
        if self.hello.get('mode') == 'sandbox':
            self.text('info', h.get('tool', ''), 2, H - 2, (180, 230, 210))
        else:
            self.text('info', 'SECTOR %d   SCORE %d' % (h.get('depth', 1), h.get('score', 0)), 2, H - 2, (180, 200, 230))
        names = '   '.join('%s %s' % (n, 'DOWN' if d else hp) for n, hp, d in h.get('players', []))
        self.text('players', names, max(2, W - len(names) - 2), 1, (170, 190, 220))
        logs = h.get('logs', [])
        for i in range(6):
            line = logs[-1 - i] if i < len(logs) else None
            self.text('log%d' % i, line[0] if line else '', 2, H - 4 - i, tuple(line[1]) if line else (200, 200, 200))
        hint = h.get('hint') or ''
        self.text('hint', hint, max(0, (W - len(hint)) // 2), H - 6, (255, 240, 160))
        center = ''
        if h.get('dead'):
            center = 'YOU ARE DOWN - respawn in %d' % h.get('wait', 0)
        if self.over:
            center = 'GAME OVER'
        self.text('center', center, max(0, (W - len(center)) // 2), H // 3, (255, 90, 90), 130)

    def update(self):
        self.sync.pull()
        if self.gone or not self.node.peers:
            self.app.notice = 'Disconnected from the host'
            self.app.go_menu()
            return
        self.find_scene()
        if self.menu is None:
            self.read_input()
        self.camera()
        self.draw_hud()
        rs = self.rscene
        cr = self.cross
        if cfg['graphics']['crosshair'] and self.menu is None and not self.hud.get('dead') and rs is not None:
            if self.moved:
                cr.sx, cr.sy = self.mouse_pos
            elif self.aim is not None:
                cr.sx, cr.sy = int(self.aim[0] - rs.camx), int(rs.camy - self.aim[1])
            self.ui.text(cr, '\U0001f7a5')
        else:
            self.ui.text(cr, '')
        self.ui.sync()

    def final(self):
        self.sync.push()
