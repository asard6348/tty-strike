import math
import random

from .config import cfg, SANDBOX_ACTIONS
from .data import FIGHTERS, WEAPONS, BRUSH_MATS, MATERIALS
from .ui import Menu, btn, choice, sep, toggle
from .util import px, PX, CLK, clamp
from .world import PROPS, even

# ---------------------------------------------------------------- PALETTE
TOOLS = ['fight', 'draw', 'spawn', 'blast', 'grab', 'teleport']
CATS = ['fighter', 'weapon', 'prop', 'item']
ITEMS = {
    'fighter': [k for k in FIGHTERS if k != 'player'],
    'weapon': [k for k in WEAPONS if k != 'fists'],
    'prop': [k for k in PROPS if k != 'exit'],
    'item': ['medkit', 'ammo', 'armor', 'grenade'],
}
SCALES = [1.0, 0.5, 0.25, 2.0]




class Editor:
    def __init__(self, game):
        self.game = game
        self.tool = 'fight'
        self.cat = 'fighter'
        self.idx = 0
        self.mat = 0
        self.size = 3
        self.team = None
        self.scale_i = 0
        self.free_cam = False
        self.cam = (0, 0)
        self.palette_open = False
        self.grabbed = None
        self.last_paint = None
        self.clicked = False
        self.rclicked = False
        self.owner = None
        self.cursor = None

    def player(self):
        return self.owner.fighter if self.owner is not None else self.game.player

    # ------------------------------------------------------------ STATE
    def status(self):
        g = self.game
        pl = self.player()
        if self.tool == 'draw':
            what = '%s r%d' % (MATERIALS[BRUSH_MATS[self.mat]]['name'], self.size)
        elif self.tool == 'spawn':
            what = '%s:%s' % (self.cat, ITEMS[self.cat][self.idx % len(ITEMS[self.cat])])
        elif self.tool == 'blast':
            what = 'r%d' % (self.size * 2)
        else:
            what = ''
        flags = ('GOD ' if pl and pl.god else '') + ('CAM ' if self.free_cam else '') + ('x%.2f' % SCALES[self.scale_i] if self.scale_i else '')
        return '%s %s %s' % (self.tool.upper(), what, flags)

    def world_pos(self):
        g = self.game
        if self.owner is not None:
            return self.cursor or (0, 0)
        if g.mouse_moved:
            mx, my = g.mouse
        elif g.keyaim.point is not None:
            return g.keyaim.point
        elif self.free_cam:
            mx, my = g.scene.view.width // 2, g.scene.view.height // 2
        else:
            return tuple(g.player.intent['aim'])
        return g.scene.camera.transform.x + mx, g.scene.camera.transform.y - my

    @property
    def payload(self):
        lst = ITEMS[self.cat]
        return lst[self.idx % len(lst)]

    # ------------------------------------------------------------ INPUT
    def mouse(self, x, y, ev, data):
        if ev == 'wheel' and self.game.menu is None:
            if self.tool == 'fight':
                return                      # the wheel swaps weapons as usual
            if self.tool == 'draw' or self.tool == 'blast':
                self.size = int(clamp(self.size + data, 1, 10))
            else:
                self.idx += data
            self.game.wheel_swap = False

    def update(self, actions=None, left=None, right=None):
        g = self.game
        remote = self.owner is not None
        pl = self.player()
        if not remote:
            ok = not g.input_locked()
            actions = {a for a in SANDBOX_ACTIONS if g.edge(a, ok)}
            left, right = g.down('tool_fire', ok), g.down('tool_alt', ok)
            self.clicked, self.rclicked = 'tool_fire' in actions, 'tool_alt' in actions
        if 'palette' in actions and not remote:
            self.open_palette()
            return
        if 'tool_next' in actions:
            self.tool = TOOLS[(TOOLS.index(self.tool) + 1) % len(TOOLS)]
            g.sfx.play('tool', 0.6)
        if 'tool_item' in actions:
            if self.tool == 'draw':
                self.mat = (self.mat + 1) % len(BRUSH_MATS)
            else:
                self.idx += 1
            g.sfx.play('tool', 0.5)
        if 'size_down' in actions:
            self.size = max(1, self.size - 1)
        if 'size_up' in actions:
            self.size = min(10, self.size + 1)
        if 'slowmo' in actions and not remote:
            self.scale_i = (self.scale_i + 1) % len(SCALES)
            g.scene.framerate = CLK.fps * SCALES[self.scale_i]
            g.sfx.play('tool', 0.5)
        if 'god' in actions and pl:
            pl.god = not pl.god
            if not remote:
                cfg['sandbox']['god'] = pl.god
            g.log('God mode %s' % ('ON' if pl.god else 'OFF'), (255, 230, 120), 2)
        if 'camera' in actions and not remote:
            self.free_cam = not self.free_cam
            self.cam = g.camera_center()
            g.keyaim.offset = g.keyaim.point = None
        if 'cleanup' in actions:
            self.cleanup()
        if self.free_cam and not remote:
            sp = 2.2
            cx, cy = self.cam
            cx += (g.down('right') - g.down('left')) * sp * 1.5
            cy += (g.down('jump') - g.down('crouch')) * sp
            self.cam = (cx, cy)
        if not remote and self.tool != 'fight' and g.menu is None and pl:
            g.update_cursor()
        x, y = self.world_pos()
        if self.tool == 'draw':
            if left and not (self.last_paint and abs(self.last_paint[0] - x) < 2 and abs(self.last_paint[1] - y) < 1.5):
                self.paint(x, y)
                self.last_paint = (x, y)
            elif right:
                g.world.cut(x, y, self.size + 1.5, 3.0, hard=True)
            if not left:
                self.last_paint = None
        elif self.tool == 'spawn':
            if self.clicked:
                self.place(x, y)
            if self.rclicked:
                self.remove_near(x, y)
        elif self.tool == 'blast':
            if self.clicked:
                g.combat.explode(x, y, self.size * 2.0, 90, 3.0, 1.0, pl)
            if self.rclicked:
                g.combat.explode(x, y, self.size * 3.2, 160, 5.0, 1.2, pl)
        elif self.tool == 'teleport':
            if self.clicked and pl:
                pl.teleport(x, y)
        elif self.tool == 'grab':
            self.grab(x, y, left)
        self.clicked = self.rclicked = False

    # ------------------------------------------------------------ TOOLS
    def paint(self, x, y, ):
        g = self.game
        mat = BRUSH_MATS[self.mat]
        pr = max(1, int(round(self.size / 2.0)))          # brush radius in pixels (1 px = 2 cells wide x 1 cell tall)
        chars = MATERIALS[mat]['chars']
        rows = []
        for dy in range(-pr, pr + 1):
            row = ''
            for dx in range(-pr, pr + 1):
                row += chars[(dx * 3 + dy * 5) % len(chars)] if dx * dx + dy * dy <= pr * pr + pr * 0.5 else ' '
            rows.append(row)
        g.world.add_solid(mat, even(x) - pr * PX, int(round(y)) + pr, px('\n'.join(rows)), True)
        g.sfx.play('hit_dirt', 0.3, gap=0.08)

    def place(self, x, y):
        g = self.game
        p = self.payload
        if self.cat == 'fighter':
            f = g.spawn(p, x, y + 4, team=self.team)
            g.sfx.play('spawn', 0.5, at=(x, y))
        elif self.cat == 'weapon':
            g.world.add_item('weapon', x, y, wid=p)
        elif self.cat == 'prop':
            g.world.add_prop(p, int(x), int(y), dynamic=True)
            g.world.awake[g.world.props[-1]] = 0
        else:
            g.world.add_item(p, x, y)
        g.fx.sparks(x, y, (120, 255, 220), 6)

    def remove_near(self, x, y):
        g = self.game
        best, bd = None, 6.0
        for f in g.fighters:
            if g.is_human(f):
                continue
            cx, cy = f.center()
            d = math.hypot(cx - x, (cy - y) * 2)
            if d < bd:
                best, bd = f, d
        if best is not None:
            g.fighters.remove(best)
            best.destroy()
            return
        for lst, rm in ((g.world.props, g.world.destroy_prop), (g.world.items, g.world.remove_item)):
            for o in list(lst):
                if getattr(o, 'transform', None) is None:
                    continue
                t = o.transform
                if math.hypot(t.x - x, (t.y - y) * 2) < 6:
                    rm(o)
                    return

    def grab(self, x, y, held):
        g = self.game
        if not held:
            self.grabbed = None
            return
        if self.grabbed is None or getattr(self.grabbed, 'transform', None) is None:
            best, bd = None, 6.0
            for o, (f, name) in list(g.part_map.items()):
                if getattr(o, 'transform', None) is None:      # part of a fighter that was destroyed since the map was built
                    continue
                cx, cy = o.transform.center()
                d = math.hypot(cx - x, (cy - y) * 2)
                if d < bd:
                    best, bd = o, d
            if best is None:
                for lst in (g.world.props, g.world.items, g.world.debris):
                    for o in list(lst):
                        if getattr(o, 'transform', None) is None:
                            continue
                        cx, cy = o.transform.center()
                        d = math.hypot(cx - x, (cy - y) * 2)
                        if d < bd:
                            best, bd = o, d
            self.grabbed = best
            if best is not None:
                g.world.wake_prop(best)
                info = g.part_map.get(best)
                if info and info[0].dead and info[0].asleep_body:
                    info[0].wake_body()
            return
        o = self.grabbed
        if getattr(o, 'transform', None) is None:
            self.grabbed = None
            return
        cx, cy = o.transform.center()
        m = o.physics.mass
        o.physics.xvel = (x - cx) * 0.25 * m
        o.physics.yvel = (y - cy) * 0.25 * m
        info = g.part_map.get(o)
        if info and not info[0].dead:
            info[0].go_ragdoll(1.0)

    def cleanup(self):
        g = self.game
        for f in list(g.fighters):
            if f.dead and not g.is_human(f):
                g.fighters.remove(f)
                f.destroy()
        for o in list(g.world.debris):
            g.world.awake.pop(o, None)
            o.discard()
        g.world.debris = []
        g.fx.clear()
        for gb in g.gibs:
            if getattr(gb, 'transform', None) is not None:
                gb.discard()
        g.gibs = []
        g.log('Cleaned up', (160, 220, 255), 2)

    # ------------------------------------------------------------ PALETTE
    def open_palette(self):
        g = self.game
        self.palette_open = True

        def build():
            lst = ITEMS[self.cat]
            return [
                sep('Tool'),
                choice('Tool', lambda: TOOLS.index(self.tool), lambda i: setattr(self, 'tool', TOOLS[i]), [t.upper() for t in TOOLS]),
                choice('Brush material', lambda: self.mat, lambda i: setattr(self, 'mat', i), [MATERIALS[m]['name'] for m in BRUSH_MATS]),
                choice('Brush / blast size', lambda: self.size - 1, lambda i: setattr(self, 'size', i + 1), [str(i) for i in range(1, 11)]),
                sep('Spawn'),
                choice('Category', lambda: CATS.index(self.cat), lambda i: (setattr(self, 'cat', CATS[i]), setattr(self, 'idx', 0)), CATS),
                choice('Item', lambda: self.idx % len(lst), lambda i: setattr(self, 'idx', i), lst),
                choice('Fighter team', lambda: {None: 0, 0: 1, 1: 2, 2: 3}[self.team], lambda i: setattr(self, 'team', (None, 0, 1, 2)[i]), ['Default', 'Ally', 'Enemy', 'Neutral']),
                sep(),
                btn('Close', self.close_palette),
            ]
        g.open_menu(build(), 'Sandbox palette', 'palette')

        def rebuild():
            g.menu.set_items(build())
        g.menu.on_change = rebuild
        g.menu.on_back = self.close_palette

    def close_palette(self):
        self.palette_open = False
        self.game.close_menu()
