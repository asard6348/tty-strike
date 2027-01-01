from operator import attrgetter, itemgetter

from ttyengine import net
from ttyengine.components import physics

from .config import cfg
from .editor import Editor
from . import chat
from .ui import Menu, btn
from .aim import KeyAim
from .hud import Hud, Roster, Notices
from .util import CLK, clamp, rgb

EDITOR_ACTIONS = ('tool_next', 'tool_item', 'size_down', 'size_up', 'cleanup', 'god')
EDGE = ('jump', 'atk_edge', 'kick', 'reload', 'grenade', 'drop', 'ragdoll', 'use')
HELD = ('mv', 'jump_held', 'down', 'atk', 'parry')
SYNC_NAME = 'tts'
DEFAULT_PORT = 7777
RESPAWN_SECONDS = 6.0
SEEN_PHYSICS = ('solid', 'phantom', 'hitbox')
UNSEEN = ('joint', 'force', 'pen') + tuple('physics.' + n for n in physics._settings if n not in SEEN_PHYSICS)


STORED = {'transform.htext': 'transform._htext', 'transform.rtext': 'transform._vbase', 'transform.aspect': 'transform._aspect'}
COMPUTED = ('transform.sprite', 'transform.turns')


class HostSync(net.Sync):
    def _collect(self, entity, force):
        if not force and not entity.vowners and entity.layer.kind == 'obj':
            plan = entity.compiled()
            batch = getattr(entity, 'batch', None)
            if batch is None or batch[0] is not plan:
                batch = entity.batch = (plan,) + self.batched(plan)
            if batch[1] is not None:
                try:
                    if batch[1](entity.target) == batch[2](entity.last):
                        return None
                except (AttributeError, KeyError):
                    pass
        return super()._collect(entity, force)

    @staticmethod
    def batched(plan):
        paths = ['%s.%s' % key for key, _, _, _ in plan]
        if len(paths) < 2 or any(path in COMPUTED for path in paths):
            return None, None
        return attrgetter(*(STORED.get(path, path) for path in paths)), itemgetter(*(key for key, _, _, _ in plan))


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
        self.loadout = None
        self.chat_at = 0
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
        self.sync = HostSync(self.node)
        self.sync.share(game.session, SYNC_NAME, filter=lambda o: not getattr(o, 'noshare', False), exclude=UNSEEN)
        self.remotes = {}
        self.node.on('@join', self.on_join)
        self.node.on('@leave', self.on_leave)
        self.node.on('input', self.on_input)
        self.node.on('chat', self.on_chat)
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
        if self.game.over is not None:
            rem.peer.send('over', str(self.game.over))
        elif self.game.level is not None and self.game.loading is None:
            self.spawn(rem)

    def on_leave(self, peer):
        rem = self.remotes.pop(peer.id, None)
        if rem is not None:
            self.game.log('%s left' % peer.name, (255, 200, 120), 4)
            self.drop(rem)
            self.check_wipe()

    def check_wipe(self):
        game = self.game
        humans = self.humans()
        if game.rules is not None or game.mode == 'sandbox' or game.over is not None or game.loading is not None or not humans or any(not h.dead for h in humans):
            return
        game.begin_over('team down')
        self.over(game.over)

    def on_chat(self, peer, data):
        rem = self.remotes.get(peer.id)
        if rem is None or not isinstance(data, str) or self.game.tick < rem.chat_at:
            return
        rem.chat_at = self.game.tick + CLK.sec(0.3)
        chat.submit(self.game, data, rem)

    def on_input(self, peer, data):
        rem = self.remotes.get(peer.id)
        if rem is None or not isinstance(data, dict):
            return
        if not rem.greeted:
            rem.greeted = True
            self.hello(rem)
        gear = data.get('l')
        if rem.loadout is None and isinstance(gear, dict):
            rem.loadout = gear
            if rem.fighter is not None and not rem.fighter.dead:
                self.equip(rem)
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
                if k in EDITOR_ACTIONS:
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
        seat = list(self.remotes).index(rem.peer.id) % 4
        x, y = game.level.start[0] + 5 + seat * 4, -game.level.start[1] + 3
        if game.rules is not None:
            x, y = game.rules.spawn_point(rem.peer.id)
        f = create_fighter(game, 'player', x, y, name=rem.peer.name)
        f.ai = None
        f.remote = rem
        if game.mode == 'sandbox':
            f.god = bool(cfg['sandbox']['god'])
            if rem.editor is None:
                rem.editor = Editor(game)
                rem.editor.owner = rem
        rem.fighter = f
        self.equip(rem)
        if rem.snap:
            f.apply_snapshot(rem.snap)
            rem.snap = None
        game.fighters.append(f)
        rem.fighter = f
        if game.rules is not None and game.rules.ready:
            game.rules.on_spawn(f)
        return f

    def equip(self, rem):
        rules = self.game.rules
        if rem.loadout is not None and (rules is None or rules.custom_loadout):
            rem.fighter.set_loadout(rem.loadout)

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
        if game.rules is not None:
            a = game.rules.spawn_point(game.rules.pid(h))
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
        if game.over is not None:
            return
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
                        rem.swap = 'prev' if rem.ed_wheel > 0 else 'next'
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
            game.interact(f, game.pickups(f))
            rem.hint = game.msg_hint
            game.msg_hint = saved
        for h in self.humans():
            at = getattr(h, 'respawn_at', None)
            if h.dead and at is not None and game.tick >= at:
                self.respawn(h)

    def hud(self, rem):
        game = self.game
        f = rem.fighter
        level = getattr(game, 'level', None)
        view = f
        if f is not None and f.dead:
            view = next((h for h in self.humans() if not h.dead), f)
        data = dict(roster=game.roster_lines(), notices=game.notices(view), score=game.score, depth=game.depth, hint='' if f is not None and f.dead else rem.hint, kills=game.run['kills'], time=int(game.run['time']),
                    zone=level.name if level else '', combat=game.fighting(),
                    logs=[(l[0], list(l[1])) for l in game.logs[-6:]] if hasattr(game, 'logs') else [],
                    players=[(getattr(h, 'name', '?') if h is not game.player else cfg['player']['name'], int(max(0, h.hp)), bool(h.dead))
                             for h in self.humans()])
        if f is not None:
            slot = view.inv.get(view.cur) or {}
            w = view.w
            data.update(who=id(view), hp=int(max(0, view.hp)), hpmax=int(view.hp_max), ar=int(getattr(view, 'armor', 0)), wp=w.get('name', ''),
                        gun=w.get('kind') == 'gun', ammo=int(slot.get('ammo', 0)), res=int(slot.get('reserve', 0)),
                        reload=int(max(0, view.reload_t)), dead=bool(f.dead), mag=int(w.get('mag', 0)),
                        bleeding=bool(view.bleed > 0), blood=int(view.blood), armless=bool(view.armless), cur=view.cur or '',
                        nades=int((view.inv.get('throw') or {}).get('ammo', 0)), slots=[k in view.inv for k in ('melee', 'side', 'main')], tool=rem.editor.status() if rem.editor is not None else '',
                        wait=max(0, int((getattr(f, 'respawn_at', None) or 0) - game.tick) / max(1, CLK.sec(1))) if f.dead and game.over is None else 0)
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
        self.keyaim = KeyAim()
        self.face = 1
        self.menu = None
        self.lines = {}
        self.node.on('tick', self.on_tick)
        self.node.on('hello', self.on_hello)
        self.node.on('over', self.on_over)
        self.node.on('reply', self.on_reply)
        self.chat = chat.ChatBox()
        self.typing = False
        self.replies = []
        self.node.on('sfx', self.on_sfx)
        self.node.on('@leave', self.on_leave)
        self.cross = self.ui.add('\U0001f7a5', 0, 0, fg=(255, 255, 255), z=200)
        self.vitals = Hud(self.ui, self.scene)
        self.roster = Roster(self.ui)
        self.notes = Notices(self.ui)
        self.mouse_pos = (self.scene.view.width // 2, self.scene.view.height // 2)
        try:
            self.node.connect((host, port), 'tcp', timeout=6.0)
        except Exception:
            self.destroy()
            raise

    def destroy(self):
        try:
            self.vitals.destroy()
        except Exception:
            pass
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
        self.mouse_pos = (min(self.mouse_pos[0], self.scene.view.width - 1), min(self.mouse_pos[1], self.scene.view.height - 1))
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
        self.app.music.restart('game')

    def on_over(self, peer, data):
        self.over = data or 'over'
        self.app.music.play('gameover', 0.5)

    def on_reply(self, peer, data):
        self.replies = (self.replies + [[str(data)[:80], CLK.sec(8)]])[-4:]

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
        return cfg.held(self.session.inp, action)

    def edge(self, action):
        return cfg.pressed(self.app.pressed, self.app.clicked, action)

    def key(self, k):
        if self.menu is not None:
            self.menu.key(k)
            return
        if k == 'esc' and not self.typing:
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
        if ev in ('move', 'click'):
            self.moved = True
        if ev == 'wheel':
            self.wheel = 1 if (data or 0) >= 0 else -1

    wheel = 0

    def read_input(self):
        rs = self.rscene
        inp = self.session.inp
        held = {}
        edges = []
        mv = (1 if self.down('right') else 0) - (1 if self.down('left') else 0)
        held['mv'] = mv
        held['jump_held'] = self.down('jump')
        held['down'] = self.down('crouch')
        held['atk'] = self.down('attack')
        held['parry'] = self.down('parry')
        if self.edge('jump'):
            edges.append('jump')
        if self.edge('attack'):
            edges.append('atk_edge')
        if self.edge('kick'):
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
        if self.edge('swap'):
            swap = 'next'
        if wheel and not sandbox:
            swap = 'prev' if wheel > 0 else 'next'
        t = self.target or (0.0, 0.0)
        up, dn, al, ar = (self.down('aim_' + n) for n in ('up', 'down', 'left', 'right'))
        if any(self.edge('aim_' + n) for n in ('up', 'down', 'left', 'right')):
            self.moved = False
        if mv:
            self.face = mv
        tool = sandbox and not self.hud.get('tool', 'FIGHT').startswith('FIGHT')
        if self.moved and rs is not None:
            aim = (rs.camera.transform.x + self.mouse_pos[0], rs.camera.transform.y - self.mouse_pos[1])
        elif tool and rs is not None:
            aim = self.keyaim.cursor(rs, t, self.aim or t, al, ar, up, dn)
        elif rs is not None:
            aim = self.keyaim.fight(rs, (t[0], t[1] + 1), self.face, mv, al, ar, up, dn)
        else:
            aim = t
        self.aim = aim
        if self.typing:
            held, edges, swap, wheel = {}, [], None, 0
        msg = dict(h=held, e=edges, a=[aim[0], aim[1]], s=swap, l=cfg['loadout'])
        if sandbox:
            msg['d'] = dict(k=[a for a in EDITOR_ACTIONS if self.edge(a)], m=[self.down('tool_fire'), self.down('tool_alt')],
                            c=[self.edge('tool_fire'), self.edge('tool_alt')], w=wheel)
            if self.typing:
                msg['d'] = dict(k=[], m=[False, False], c=[False, False], w=0)
        self.node.send('input', msg)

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
        rs.camera.transform.x = int(round(self.cam[0] - rs.view.width / 2))
        rs.camera.transform.y = int(round(self.cam[1] + rs.view.height / 2))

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
        W, H = self.scene.view.width, self.scene.view.height
        self.roster.draw(h.get('roster', []) if self.roster.open and self.menu is None else [], W, H)
        notices = ['waiting for the host'] if self.over else h.get('notices', [])
        self.notes.draw(notices if not self.roster.open and self.menu is None else [], W)
        if h.get('hp') is not None:
            sandbox = h.get('tool', '') if self.hello.get('mode') == 'sandbox' else None
            extra = [('%s  %s' % (name, 'DOWN' if dead else hp), (170, 190, 220)) for name, hp, dead in h.get('players', [])]
            self.vitals.update(dict(
                who=h.get('who'), hp=h['hp'], hpmax=h.get('hpmax', 100), ar=h.get('ar', 0), bleeding=h.get('bleeding'), blood=h.get('blood', 100),
                weapon=h.get('wp', ''), gun=h.get('gun'), mag=h.get('mag', 0), ammo=h.get('ammo', 0), reserve=h.get('res', 0),
                reload=int(h.get('reload') or 0), armless=h.get('armless'), nades=h.get('nades', 0), slots=h.get('slots', [False] * 3),
                cur=h.get('cur', ''), score=h.get('score', 0), kills=h.get('kills', 0), zone=h.get('zone', ''),
                depth=h.get('depth', 1), time=h.get('time', 0), sandbox=sandbox, extra=extra))
        if not self.over and self.app.music.files.get('combat'):
            self.app.music.play('combat' if h.get('combat') else 'game')
        for line in self.replies:
            line[1] -= 1
        self.replies = [line for line in self.replies if line[1] > 0]
        logs = h.get('logs', []) + [[line[0], (200, 200, 140)] for line in self.replies]
        self.text('chat', self.chat.line(W - 4), 2, H - 2, (255, 255, 255), 130)
        for i in range(6):
            line = logs[-1 - i] if i < len(logs) else None
            self.text('log%d' % i, line[0] if line else '', 2, H - 4 - i, tuple(line[1]) if line else (200, 200, 200))
        hint = h.get('hint') or ''
        self.text('hint', hint, max(0, (W - len(hint)) // 2), H - 6, (255, 240, 160))
        center = ''
        if h.get('dead'):
            center = 'YOU ARE DOWN - respawn in %d' % h.get('wait', 0)
        if self.over:
            center = '' if self.over == 'team down' else str(self.over).upper()
        self.text('center', center, max(0, (W - len(center)) // 2), H // 3, (255, 90, 90), 130)

    def update(self):
        self.sync.pull()
        if self.gone or not self.node.peers:
            self.app.notice = 'Disconnected from the host'
            self.app.go_menu()
            return
        self.find_scene()
        if self.menu is not None:
            self.menu.tick()
        if self.menu is None:
            was = self.chat.active
            sent = self.chat.feed(self.app.events)
            if sent:
                self.node.send('chat', sent)
            self.typing = was or self.chat.active
            if self.typing:
                self.app.pressed, self.app.clicked = set(), {}
            if self.edge('roster'):
                self.roster.open = not self.roster.open
            self.read_input()
        self.camera()
        self.draw_hud()
        rs = self.rscene
        cr = self.cross
        if cfg['graphics']['crosshair'] and self.menu is None and not self.hud.get('dead') and rs is not None:
            if self.moved:
                cr.sx, cr.sy = self.mouse_pos
            elif self.aim is not None:
                cr.sx, cr.sy = int(self.aim[0] - rs.camera.transform.x), int(rs.camera.transform.y - self.aim[1])
            self.ui.text(cr, '\U0001f7a5')
        else:
            self.ui.text(cr, '')
        self.ui.sync()
