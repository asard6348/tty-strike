import math
import random

from .config import cfg, THEMES, THEME_ORDER, BIOMES, SLOTS, slot_meta, delete_slot
from .data import FIGHTERS, TIPS, CREDITS, WEAPONS
from .fighters import make_parts, snap_fig, CYCLES
from ttyengine import __version__ as ENGINE_VERSION
from . import figtext as ft
from . import term
from .modes import SOLO, MULTI, MODES
from .data import WEAPONS
from .term import COLOR_MODES, CHARSETS, CHARSET_ORDER, UNICODE
from .ui import UI, Menu, tint, shadow_color, panel_color, PANEL_ALPHA, readable, btn, toggle, choice, sep, text_input, key_bind, slot_row
from .util import px, PX, iround, rgb, mix, ansi_fg, RESET, fmt_time, arm_angle, clamp, CLK

SKY_MARGIN = 40
SKY_FRAC = 0.07
FORE_DEPTH = 1.1
SKY_RATE = 9.0
LABELS = ['Low', 'Medium', 'High']
ACTION_NAMES = [('left', 'Move left'), ('right', 'Move right'), ('jump', 'Jump / climb up'), ('crouch', 'Crouch / slide / down'),
                ('attack', 'Attack / fire'), ('kick', 'Kick'), ('parry', 'Parry / block'), ('reload', 'Reload'),
                ('use', 'Use / pick up'), ('grenade', 'Throw grenade'), ('drop', 'Drop held item'), ('swap', 'Next weapon'),
                ('ragdoll', 'Go limp (ragdoll)'), ('roster', 'Team roster'), ('aim_up', 'Aim up'), ('aim_down', 'Aim down'),
                ('aim_left', 'Aim left'), ('aim_right', 'Aim right')]
SANDBOX_NAMES = [('tool_fire', 'Tool fire'), ('tool_alt', 'Tool erase / alt'), ('tool_next', 'Next tool'),
                 ('tool_item', 'Next material / item'), ('size_down', 'Tool size down'), ('size_up', 'Tool size up'),
                 ('palette', 'Palette'), ('camera', 'Free camera'), ('slowmo', 'Slow motion'), ('god', 'God mode'),
                 ('cleanup', 'Clean up')]


# ---------------------------------------------------------------- MAIN MENU
class MainMenu:
    BUTTONS = [('SINGLEPLAYER', 'Play a campaign run or build in the sandbox'), ('MULTIPLAYER', 'Host or join a co-op game over the network'),
               ('SETTINGS', 'Change graphics, sound and key bindings'), ('CREDITS', 'See who made this'), ('QUIT', 'Exit to the terminal')]

    def __init__(self, app):
        self.app = app
        self.scene = app.scene
        self.ui = app.ui
        self.sfx = app.sfx
        self.sel = 0
        self.panel = None
        self.panel_x = 0
        self.panel_target = 0
        self.mode = 'main'
        self.t = 0
        self.mouse_moved = False
        self.cam = [0.0, 0.0]
        self.bx = []
        self.cur_y = None
        self.fore = (0, 0)
        self.embers = []
        self.btns = []
        self.sub = None
        self.live = True
        self.build()

    # ------------------------------------------------------------ BUILD
    def build(self):
        sc = self.scene
        ui = self.ui
        W, Hh = sc.view.width, sc.view.height
        th = cfg.theme
        self.theme = th
        sc.bgcolor = th['sky']
        sc.ambient = 1.0
        sc.physics.gravity = (0, -0.06)
        rng = random.Random(7)
        layers = [(0.5, 0.4, 8, 16), (0.95, 0.7, 4, 10)]
        self.sky = []
        self.sky_k = []
        m = SKY_MARGIN
        for f, br, hmin, hmax in layers:
            heights = []
            x = 0
            while x < W // PX + 2 * m + 16:
                bw = rng.randint(2, 6)
                heights += [rng.randint(hmin // 2, hmax // 2)] * bw
                x += bw
            top = max(heights)
            rows = []
            for r in range(top):
                rows.append(''.join('█' if r >= top - h else ' ' for h in heights[:W // PX + 2 * m + 4]))
            rows += ['█' * (W // PX + 2 * m + 4)] * (m + 3)
            o = ui.add(px('\n'.join(rows)), -PX * m, Hh - top - 3, fg=rgb(th['far'], 0.5 + br * 0.5), z=-30 + int(f * 10))
            o.base_y = Hh - top - 3
            self.sky.append(o)
            self.sky_k.append(f)
        stars = px('\n'.join(''.join('█' if rng.random() < 0.008 else ' ' for _ in range(W // PX + 2 * m + 1)) for _ in range(Hh - 8 + 2 * m)))
        o = ui.add(stars, -PX * m, -m, fg=rgb(th['accent'], 0.8), z=-45, alpha=0.45)
        o.base_y = -m
        self.sky.append(o)
        self.sky_k.append(0.08)
        stripe = '\n'.join(''.join(' ' for _ in range(40)) for _ in range(Hh))
        ui.add(stripe, 0, 0, bg=rgb(th['sky2'], 1.0), z=-20)
        for i in range(Hh):
            ui.add(px('█'), (40 + (i % 4) * 2 - 4 + (Hh - i) // 3) // PX * PX, i, fg=rgb(th['alt'], 0.9), z=-19, alpha=0.4)
        self.build_main()
        ver = f'tty-engine {ENGINE_VERSION}'
        self.ver = ui.add(ver, max(0, W - len(ver) - 2), Hh - 1, fg=tint('dim'), z=52)
        self.build_showcase()
        self.refresh_stats()
        self.refresh_buttons()

    def build_main(self):
        ui = self.ui
        sc = self.scene
        W, Hh = sc.view.width, sc.view.height
        th = self.theme
        self.btns = []
        ft.configure(Hh)
        names = [n for n, _ in self.BUTTONS]
        low = self.footer_rows() + 2
        plain = [('TTY STRIKE', th['accent'])]
        chosen = None
        for font, limit in ((ft.S, W * 0.5), (ft.S, W - 4)):
            for mode in ('stack', 'line', 'plain'):
                lines = plain if mode == 'plain' else self.title_lines(mode)
                if not lines or max(ft.width(n, font) for n in names) + 12 > limit:
                    continue
                if len(lines) + 1 + len(names) * (ft.height(font) + ft.gap(font) + 1) + low <= Hh:
                    chosen = (lines, font, mode)
                    break
            if chosen:
                break
        if chosen is None:
            chosen = (plain, ft.PLAIN, 'plain')
        lines, self.btn_font, tmode = chosen
        self.title_o = [ui.add(r, 3, 1 + i, fg=c, z=60, shadow=tmode == 'line') for i, (r, c) in enumerate(lines)]
        self.title_h = len(lines) + 1
        self.title_txt = [r for r, _ in lines]
        self.btn_h = ft.height(self.btn_font)
        self.btn_w = max(ft.width(n, self.btn_font) for n in names) + 8
        y0 = self.title_h + 1
        self.cursor = ui.add('\n'.join(['\u2588\u2588'] * self.btn_h), 0, 0, fg=th['accent'], z=51)
        self.bx = []
        self.intro = 0
        for i in range(len(self.BUTTONS)):
            o = ui.add('', 5 + i * 2, y0 + i * (self.btn_h + ft.gap(self.btn_font) + 1), z=50)
            self.btns.append(o)
            self.bx.append(float(o.sx))
        self.cur_y = None
        self.foot_back = self.foot_rule = self.foot_scan = None
        self.hint = ui.add('', 3, Hh - 5, fg=mix(self.theme['accent'], (255, 255, 255), 0.25), z=50)
        self.stats = ui.add('', 3, Hh - 4, fg=rgb(th['accent'], 0.95), z=50)
        self.keys = ui.add('', 3, Hh - 3, fg=tint('dim'), z=50)
        self.tip = ui.add('', 0, Hh - 2, fg=mix(th['alt'], (255, 255, 255), 0.35), z=50)
        self.layout_footer()
        unit = '   *   '.join(random.sample(TIPS, len(TIPS))) + '   *   '
        unit = unit.translate(ft._SUBS)
        self.tip_str = unit * 2 + unit[:W]
        self.tip_period = len(unit)

    def clear_main(self):
        for o in self.btns + self.title_o + [self.cursor, self.hint, self.stats, self.tip, self.keys, self.foot_back, self.foot_rule, self.foot_scan]:
            self.ui.remove(o)
        self.btns, self.title_o = [], []

    def title_lines(self, mode):
        W, Hh = self.scene.view.width, self.scene.view.height
        th = self.theme
        styler = self.app.session.styler
        limit = int(W * 0.52)
        lines = []
        if mode == 'stack':
            try:
                parts = []
                for word, a, b in (('TTY', th['accent'], th['alt']), ('STRIKE', th['alt'], th['accent'])):
                    art = styler.style(word, font='ansi_shadow')
                    rows = [r.rstrip() for r in (art.split('\n') if isinstance(art, str) else list(art)) if r.strip()]
                    parts.append((rows, a, b))
            except Exception:
                return []
            if max(len(x) for rows, _, _ in parts for x in rows) > limit:
                return []
            for rows, a, b in parts:
                for i, r in enumerate(rows):
                    lines.append((r, mix(a, b, i / max(1, len(rows) - 1))))
            return lines
        for font in (ft.M, ft.S):
            rows = list(ft.rows('TTY STRIKE', font))
            if max(len(r) for r in rows) <= limit:
                return [(r, mix(th['accent'], th['alt'], i / max(1, len(rows) - 1))) for i, r in enumerate(rows)]
        return []

    def build_showcase(self):
        sc = self.scene
        ui = self.ui
        W, Hh = sc.view.width, sc.view.height
        spec = dict(FIGHTERS['player'])
        spec['armor'] = rgb(self.theme['accent'], 0.8)
        gx = int(W * 0.72)
        gy = Hh - self.footer_rows() - 2
        self.ground = self.hero = self.fig = self.gun = self.ring = None
        if gx - 13 < 8 + self.btn_w + 4 or gy < 16:
            self.mx = (W // 2, 5)
            return
        wx = (iround(sc.camera.transform.x) + gx) // PX * PX
        wy = iround(sc.camera.transform.y) - gy
        ground = sc.obj().create(px(ansi_fg(rgb(self.theme['alt'], 0.9)) + '█' * 19 + RESET + '\n' + ansi_fg(rgb(self.theme['alt'], 0.6)) + '█' * 19 + RESET), wx - 19 - (19 % PX) + 1 - 1, wy, dynamic=False, z=5)
        self.ground = ground
        self.hero = sc.obj().create(None, wx - 2, wy + 7, humanoid={'parts': make_parts(spec), 'cycles': CYCLES, 'physics': {'friction': 0.0, 'bounciness': 0.0}, 'joints': {g: {'physical': False} for g in ('arm', 'forearm', 'thigh', 'shin', 'head')}}, z=10)
        self.fig = self.hero.humanoid
        self.fig.parts['torso'].physics.dynamic = False
        self.gun = sc.obj().create(px('████'), wx, wy + 5, fg=(255, 240, 160), z=12)
        self.ring = ui.add(px(' ████████████ \n█            █\n ████████████ '), gx - 13, gy - 12, fg=rgb(self.theme['accent'], 0.9), z=2, alpha=0.35)
        self.mx = (W // 2, 5)

    # ------------------------------------------------------------ BUTTONS
    def room(self):
        return max(8, self.scene.view.width - 6)

    def wrap_parts(self, parts, wide=5):
        room = self.room()
        for gap in (wide, 3, 2):
            line = (' ' * gap).join(parts)
            if len(line) <= room:
                return [line]
        lines = []
        for part in parts:
            if lines and len(lines[-1]) + 2 + len(part) <= room:
                lines[-1] += '  ' + part
            else:
                lines.append(part[:room])
        return lines

    def hint_lines(self, text):
        return ft.wrap(str(text).translate(ft._SUBS), self.room(), ft.PLAIN)

    def key_parts(self):
        return ['Up/Down choose', 'Enter select', 'Esc quit', 'Mouse: hover and click']

    def stat_parts(self):
        s = cfg['stats']
        name = cfg['player']['name']
        if not (s['kills'] or s['deaths'] or s['best_depth']):
            return ['Welcome, %s.' % name, 'Start a run to set your first record.']
        parts = [name, 'Kills %d' % s['kills'], 'Deaths %d' % s['deaths'], 'Best depth %d' % s['best_depth'],
                 'Best score %d' % s['best_score'], 'Played %s' % fmt_time(s['playtime'])]
        if len('  '.join(parts)) > self.room():
            parts = [p.replace('Best depth', 'Depth').replace('Best score', 'Score').replace('Played', 'Time') for p in parts]
        return parts

    def footer_rows(self):
        hint = max(len(self.hint_lines(d)) for _, d in self.BUTTONS)
        return hint + len(self.wrap_parts(self.stat_parts())) + len(self.wrap_parts(self.key_parts())) + 3

    def layout_footer(self):
        W, Hh = self.scene.view.width, self.scene.view.height
        rows = self.footer_rows()
        counts = [o.transform.text.count('\n') + 1 for o in (self.hint, self.stats, self.keys)]
        rows = max(rows, sum(counts) + 3)
        if self.foot_back is None or self.foot_rows != rows:
            if self.foot_back is not None:
                for o in (self.foot_back, self.foot_rule, self.foot_scan):
                    self.ui.remove(o)
            self.foot_rows = rows
            self.foot_back = self.ui.add('\n'.join([' ' * W] * rows), 0, Hh - rows, z=46, bg=panel_color(), bgalpha=PANEL_ALPHA)
            accent = self.theme['accent']
            self.foot_rule = self.ui.add('\u2500' * W, 0, Hh - rows, fg=rgb(accent, 0.45), z=47)
            self.foot_scan = self.ui.add('\u2501' * max(3, W // 10), 0, Hh - rows, fg=mix(accent, (255, 255, 255), 0.5), z=48)
        y = Hh - 2
        for o, n in zip((self.keys, self.stats, self.hint), reversed(counts)):
            y -= n
            o.sy = y
        self.ui.sync()

    def say(self, o, lines):
        self.ui.text(o, '\n'.join(str(line).translate(ft._SUBS) for line in lines))
        self.layout_footer()

    def refresh_buttons(self):
        if not self.live or self.mode != 'main':
            return
        th = self.theme
        for i, o in enumerate(self.btns):
            name, desc = self.BUTTONS[i]
            sel = i == self.sel
            self.ui.text(o, '\n'.join(ft.rows(name, self.btn_font)))
            o.transform.fg = (255, 255, 255) if sel else readable(rgb(th['accent'], 0.8), th['sky'], 4.5)
        self.say(self.hint, self.hint_lines(self.BUTTONS[self.sel][1]))
        self.say(self.keys, self.wrap_parts(self.key_parts()))

    def refresh_stats(self):
        if self.mode != 'main':
            return
        self.say(self.stats, self.wrap_parts(self.stat_parts()))

    # ------------------------------------------------------------ UPDATE
    def update(self):
        if not self.live:
            return
        self.t += 1
        if self.panel is not None:
            self.panel.tick()
        if self.foot_scan is not None:
            run = max(1, self.scene.view.width - max(3, self.scene.view.width // 10))
            spot = int(self.t * 30.0 / CLK.fps) % (run * 2)
            self.foot_scan.sx = spot if spot < run else run * 2 - spot
        if self.app.notice and self.mode == 'main':
            self.notice_t = getattr(self, 'notice_t', 0) + 1
            self.say(self.hint, self.hint_lines(self.app.notice))
            if self.notice_t > 360:
                self.app.notice = ''
                self.notice_t = 0
                self.refresh_buttons()
        sc = self.scene
        W, Hh = sc.view.width, sc.view.height
        if self.mode == 'main' and self.t % 3 == 0 and self.tip.transform is not None:
            off = (self.t // 3) % self.tip_period
            self.ui.text(self.tip, self.tip_str[off:off + W])
        if len(self.embers) < 24 and random.random() < 0.4:
            o = self.ui.add(px('█'), random.randint(0, W // PX - 1) * PX, Hh - 1, fg=mix(self.theme['accent'], self.theme['alt'], random.random()), z=40, alpha=0.6)
            self.embers.append([o, random.uniform(0.15, 0.4), random.uniform(-0.08, 0.08), float(Hh - 1), float(o.sx)])
        keep = []
        for e in self.embers:
            e[3] -= e[1]
            e[4] += e[2]
            o = e[0]
            o.sy, o.sx = int(e[3]), int(e[4])
            if e[3] < 0:
                self.ui.remove(o)
            else:
                keep.append(e)
        self.embers = keep
        self.follow_cursor()
        if self.hero is not None:
            self.animate_hero()
        if self.panel is not None:
            if abs(self.panel_x - self.panel_target) > 0.5:
                self.panel_x += (self.panel_target - self.panel_x) * 0.35
                self.panel.reposition(int(self.panel_x), self.panel.y)
        self.ui.sync()

    def follow_cursor(self):
        W, Hh = self.scene.view.width, self.scene.view.height
        if self.mouse_moved:
            nx = clamp(self.mx[0] / max(1.0, W - 1.0) * 2.0 - 1.0, -1.0, 1.0)
            ny = clamp(self.mx[1] / max(1.0, Hh - 1.0) * 2.0 - 1.0, -1.0, 1.0)
        else:
            nx = 0.3 * math.sin(self.t * 0.011)
            ny = 0.25 * math.sin(self.t * 0.008 + 1.3)
        rx = min(W * SKY_FRAC, (SKY_MARGIN - 6) / FORE_DEPTH)
        ry = min(Hh * SKY_FRAC, (SKY_MARGIN - 6) / FORE_DEPTH)
        tx, ty = nx * rx, ny * ry
        k = 1.0 - math.exp(-SKY_RATE / CLK.fps)
        self.cam[0] += (tx - self.cam[0]) * k
        self.cam[1] += (ty - self.cam[1]) * k
        for o, f in zip(self.sky, self.sky_k):
            o.sx = -PX * (SKY_MARGIN + int(round(f * self.cam[0] / PX)))
            o.sy = o.base_y - int(round(f * self.cam[1]))
        self.shift_foreground()
        self.animate_buttons()

    def shift_foreground(self):
        if self.ground is None or getattr(self.ground, 'transform', None) is None:
            return
        ox = -int(round(FORE_DEPTH * self.cam[0] / PX)) * PX
        oy = -int(round(FORE_DEPTH * self.cam[1]))
        dx, dy = ox - self.fore[0], oy - self.fore[1]
        if not (dx or dy):
            return
        self.fore = (ox, oy)
        self.ground.transform.x += dx
        self.ground.transform.y -= dy
        self.fig.move(dx, -dy)
        self.ring.sx += dx
        self.ring.sy += dy

    def animate_buttons(self):
        if not self.btns:
            return
        k = 1.0 - math.exp(-14.0 / CLK.fps)
        self.intro += 1
        for i, o in enumerate(self.btns):
            if getattr(o, 'transform', None) is None:
                continue
            base = 5 + i * 2
            target = base + (3 if i == self.sel else 0)
            self.bx[i] += (target - self.bx[i]) * k
            delay = i * CLK.sec(0.07)
            rise = clamp((self.intro - delay) / CLK.sec(0.35), 0.0, 1.0)
            slide = (1.0 - rise) ** 3 * 24
            o.sx = int(round(self.bx[i] - slide))
        if 0 <= self.sel < len(self.btns):
            tgt = self.btns[self.sel].sy
            self.cur_y = tgt if self.cur_y is None else self.cur_y + (tgt - self.cur_y) * k
            self.cursor.sy = int(round(self.cur_y))
            self.cursor.sx = int(round(self.bx[self.sel])) - 4

    def animate_hero(self):
        sc = self.scene
        fig = self.fig
        mx, my = self.mx
        hc = self.hero.humanoid.parts['torso'].transform.center()
        ax, ay = sc.camera.transform.x + mx, sc.camera.transform.y - my
        phi = math.atan2(2 * (ay - (hc[1] + 1)), ax - hc[0])
        a = arm_angle(math.cos(phi), math.sin(phi) * 0.5)
        bob = math.sin(self.t * 0.07) * 3
        fig.pose({'larm': a + 8, 'rarm': a, 'lthigh': bob, 'rthigh': -bob, 'lshin': abs(bob), 'rshin': abs(bob)})
        tt = fig.parts['torso'].transform
        dx, dy = iround(tt.x) - tt.x, iround(tt.y) - tt.y
        if dx or dy:
            fig.move(dx, dy)
        snap_fig(fig)
        face = 1 if math.cos(phi) >= 0 else -1
        t = self.gun.transform
        sprite = px('████')
        t.text = sprite if face > 0 else sprite[::-1]
        psi = phi if face > 0 else (phi - math.pi if phi > 0 else phi + math.pi)
        t.rotation = -math.degrees(psi)
        arm = fig.parts['rarm' if face > 0 else 'larm']
        ac = arm.transform.center()
        rad = math.radians(a)
        hx, hy = ac[0] - math.sin(rad) * 2.7, ac[1] - math.cos(rad) * 1.35
        t.x, t.y = hx + math.cos(phi) * 4 - 4, hy + math.sin(phi) * 1.0

    # ------------------------------------------------------------ INPUT
    def key(self, k):
        if self.sub is not None:
            return self.sub_key(k)
        if self.panel is not None:
            if k == 'esc':
                self.close_panel()
            else:
                self.panel.key(k)
            return
        if k in ('up', 'w'):
            self.sel = (self.sel - 1) % len(self.BUTTONS)
            self.sfx.play('ui_move', 0.6)
        elif k in ('down', 's'):
            self.sel = (self.sel + 1) % len(self.BUTTONS)
            self.sfx.play('ui_move', 0.6)
        elif k in ('enter', 'space', 'right', 'd'):
            self.activate(self.sel)
            return
        elif k == 'esc':
            self.sel = len(self.BUTTONS) - 1
        self.refresh_buttons()

    def mouse(self, x, y, ev, data):
        if not self.live:
            return
        self.mx = (x, y)
        self.mouse_moved = True
        if self.sub is not None:
            return
        if self.panel is not None:
            if self.panel.mouse(x, y, ev, data):
                return
            if ev == 'click' and x < self.panel.x - 3:
                self.close_panel()
            return
        if ev == 'wheel':
            if data:
                self.sel = (self.sel + (-1 if data > 0 else 1)) % len(self.BUTTONS)
                self.sfx.play('ui_move', 0.6)
                self.refresh_buttons()
            return
        for i, o in enumerate(self.btns):
            if o.sy <= y < o.sy + self.btn_h and 5 + i * 2 - 4 <= x < 5 + i * 2 + self.btn_w:
                if ev == 'move' and self.sel != i:
                    self.sel = i
                    self.sfx.play('ui_move', 0.4, gap=0.05)
                    self.refresh_buttons()
                elif ev == 'click':
                    self.sel = i
                    self.activate(i)
                return

    def activate(self, i):
        name = self.BUTTONS[i][0]
        self.sfx.play('ui_select', 0.8)
        if name == 'SINGLEPLAYER':
            last = cfg['singleplayer']['mode']
            self.open_panel(last if last in self.SOLO_KINDS else 'play')
        elif name == 'MULTIPLAYER':
            self.open_panel('multi')
        elif name == 'SETTINGS':
            self.app.open_settings()
        elif name == 'CREDITS':
            self.app.open_credits()
        elif name == 'QUIT':
            self.app.quit()

    # ------------------------------------------------------------ SIDE PANEL
    def open_panel(self, kind):
        self.mode = kind
        self.confirm = None
        self.panel_kind = kind
        W = self.scene.view.width
        if self.btns:
            self.clear_main()
        self.build_panel(initial=True)

    def close_panel(self):
        if self.panel is not None:
            self.panel.destroy()
        self.panel = None
        self.mode = 'main'
        self.sfx.play('ui_back', 0.7)
        self.build_main()
        self.refresh_stats()
        self.refresh_buttons()

    def slot_label(self, i, kind):
        m = slot_meta(i, kind)
        if not m:
            return 'Slot %d - empty' % i
        if kind == 'sbx':
            return 'Slot %d - sandbox, %s' % (i, m.get('level', ''))
        return 'Slot %d - depth %d, %s, %d pts, %s' % (i, m['depth'], m.get('level', ''), m.get('score', 0), fmt_time(m.get('time', 0)))

    SOLO_KINDS = ['play', 'sandbox'] + [c.key for c in SOLO]

    def record_text(self, key):
        r = cfg.data['records']
        if key == 'waves' and r['waves']:
            return 'Best: wave %d' % r['waves']
        if key == 'tower' and r['tower_time']:
            return 'Best: %s' % fmt_time(r['tower_time'])
        if key == 'demolition' and r['demolition']:
            return 'Best: %d charges spared' % r['demolition']
        if key == 'daily' and r['daily_time']:
            return 'Best on %s: %s' % (r['daily_date'], fmt_time(r['daily_time']))
        if key == 'duels' and r['duels']:
            return 'Best: %d duels won' % r['duels']
        if key == 'boss' and r['bosses']:
            return 'Best: %d bosses' % r['bosses']
        return 'No record yet'

    def switch_mode(self, i):
        kind = self.SOLO_KINDS[i]
        cfg['singleplayer']['mode'] = kind
        cfg.save()
        if kind != self.panel_kind:
            self.panel_kind = kind
            self.mode = kind
            self.confirm = None
            self.build_panel()

    def common_options(self, g):
        return [
            toggle('Friendly fire', lambda: g['friendly_fire'], lambda v: g.__setitem__('friendly_fire', v)),
            choice('Destruction', lambda: g['destruction'], lambda i: g.__setitem__('destruction', i), ['Off', 'Low', 'Normal', 'High'], 'Crater power'),
            toggle('Dismemberment', lambda: g['dismember'], lambda v: g.__setitem__('dismember', v)),
            toggle('Fall damage', lambda: g['fall_damage'], lambda v: g.__setitem__('fall_damage', v)),
        ]

    def loadout_options(self):
        lo = cfg['loadout']

        def row(label, slot):
            ids = ([] if slot == 'melee' else ['none']) + [k for k, w in WEAPONS.items() if w['slot'] == slot]
            return choice(label, lambda: ids.index(lo[slot]) if lo[slot] in ids else 0, lambda i: lo.__setitem__(slot, ids[i]),
                          [WEAPONS[k]['name'] if k in WEAPONS else 'None' for k in ids], 'Starting gear for new runs and respawns')
        return [sep('Loadout'), row('Primary', 'main'), row('Sidearm', 'side'), row('Melee', 'melee'),
                choice('Grenades', lambda: max(0, min(5, lo['grenades'])), lambda i: lo.__setitem__('grenades', i), ['0', '1', '2', '3', '4', '5'],
                       'Frag grenades you start with')]

    def mission_options(self, g):
        return [
            choice('Difficulty', lambda: g['difficulty'], lambda i: g.__setitem__('difficulty', i), ['Casual', 'Standard', 'Hard', 'Brutal'], 'Enemy aim and reactions, and the damage you take'),
            choice('Enemy density', lambda: g['enemies'], lambda i: g.__setitem__('enemies', i), ['None', 'Normal', 'High', 'Insane']),
            choice('Allied squad', lambda: g['allies'], lambda i: g.__setitem__('allies', i), ['0', '1', '2', '3', '4'], 'Marines that follow and fight beside you'),
            choice('Civilians', lambda: g['neutrals'], lambda i: g.__setitem__('neutrals', i), ['None', 'Some', 'Many'], 'Neutral people you can rescue for rewards'),
            choice('World size', lambda: g['world_size'], lambda i: g.__setitem__('world_size', i), ['Small', 'Medium', 'Large']),
            choice('Biome', lambda: BIOMES.index(g['biome']), lambda i: g.__setitem__('biome', BIOMES[i]), [b.title() for b in BIOMES]),
            text_input('Seed', lambda: g['seed'], lambda v: g.__setitem__('seed', v), 14, 'Blank for random'),
        ]

    def switch_multi_mode(self, i):
        cfg['multiplayer']['mode'] = i
        self.build_panel()

    def multi_items(self, mode):
        g = cfg['gameplay']
        sb = cfg['sandbox']
        mp = cfg['multiplayer']
        names = ['Campaign', 'Sandbox'] + [c.name for c in MULTI]
        hints = ['Co-op run through the sectors', 'Shared free play'] + [('Versus: ' if c.versus else 'Co-op: ') + c.blurb for c in MULTI]
        items = [choice('Mode', lambda: mp['mode'], self.switch_multi_mode, names, hints[mode]),
                 sep('Host a game'),
                 text_input('Port', lambda: mp['port'], lambda v: mp.__setitem__('port', v), 5, 'TCP port to listen on'),
                 text_input('Password', lambda: mp['password'], lambda v: mp.__setitem__('password', v), 16, 'Blank for an open game')]
        if mode == 0:
            items += self.mission_options(g)
        elif mode == 1:
            items += [
                choice('Arena', lambda: ['random', 'flat', 'void'].index(sb['arena']), lambda i: sb.__setitem__('arena', ['random', 'flat', 'void'][i]), ['Random world', 'Flat arena', 'Void']),
                choice('World size', lambda: g['world_size'], lambda i: g.__setitem__('world_size', i), ['Small', 'Medium', 'Large']),
                choice('Biome', lambda: BIOMES.index(g['biome']), lambda i: g.__setitem__('biome', BIOMES[i]), [b.title() for b in BIOMES]),
                text_input('Seed', lambda: sb['seed'], lambda v: sb.__setitem__('seed', v), 14, 'Blank for random'),
                toggle('God mode', lambda: sb['god'], lambda v: sb.__setitem__('god', v)),
            ]
        items += self.common_options(g) + self.loadout_options()
        items += [btn('Host game', self.app.start_host, 'Start a server and play'),
                  sep('Join a game'),
                  text_input('Address', lambda: mp['address'], lambda v: mp.__setitem__('address', v), 40, 'host or host:port'),
                  text_input('Password', lambda: mp['join_password'], lambda v: mp.__setitem__('join_password', v), 16, 'If the host set one'),
                  btn('Join game', self.app.join_game, 'Connect to a host'),
                  sep(),
                  btn('Back', self.close_panel)]
        return items

    def panel_items(self, kind):
        g = cfg['gameplay']
        sb = cfg['sandbox']
        mp = cfg['multiplayer']
        if kind == 'multi':
            return self.multi_items(mp['mode']), 'Multiplayer'
        names = ['Campaign', 'Sandbox'] + [c.name for c in SOLO]
        mode_row = lambda hint: choice('Mode', lambda: self.SOLO_KINDS.index(self.panel_kind), self.switch_mode, names, hint)
        if kind in MODES:
            items = [mode_row(MODES[kind].blurb), sep(self.record_text(kind)),
                     btn('Start', lambda: self.app.start_mode(kind), MODES[kind].blurb), sep('Options'),
                     choice('Difficulty', lambda: g['difficulty'], lambda i: g.__setitem__('difficulty', i), ['Casual', 'Standard', 'Hard', 'Brutal'], 'Enemy aim and the damage you take')]
            items += self.common_options(g) + (self.loadout_options() if MODES[kind].custom_loadout else [])
            return items + [sep(), btn('Back', self.close_panel)], MODES[kind].name
        slot_kind = 'run' if kind == 'play' else 'sbx'
        items = [mode_row('' if kind == 'play' else 'Free play: build, break and spawn anything'),
                 sep('Save slots' if kind == 'play' else 'Sandbox slots')]
        for i in range(1, SLOTS + 1):
            m = slot_meta(i, slot_kind)
            lab = self.slot_label(i, slot_kind)
            verb = 'CONTINUE' if m else ('NEW RUN' if kind == 'play' else 'NEW SANDBOX')
            if m and self.confirm == i:
                lab = 'Delete slot %d? Press again to confirm' % i
                hint = 'This cannot be undone'
            else:
                hint = {'CONTINUE': 'Continue this save', 'NEW RUN': 'Start a new run in this slot', 'NEW SANDBOX': 'Start a new sandbox in this slot'}[verb]
            items.append(slot_row(lab, lambda i=i: self.app.start_game(kind, i), hint,
                                  (lambda i=i, k=slot_kind: self.delete(i, k)) if m else None))
        items.append(sep('Options'))
        if kind == 'play':
            items += self.mission_options(g) + [toggle('Perma-death', lambda: g['permadeath'], lambda v: g.__setitem__('permadeath', v), 'Dying deletes this save slot')]
        else:
            items += [
                choice('Arena', lambda: ['random', 'flat', 'void'].index(sb['arena']), lambda i: sb.__setitem__('arena', ['random', 'flat', 'void'][i]), ['Random world', 'Flat arena', 'Void']),
                choice('World size', lambda: g['world_size'], lambda i: g.__setitem__('world_size', i), ['Small', 'Medium', 'Large']),
                choice('Biome', lambda: BIOMES.index(g['biome']), lambda i: g.__setitem__('biome', BIOMES[i]), [b.title() for b in BIOMES]),
                text_input('Seed', lambda: sb['seed'], lambda v: sb.__setitem__('seed', v), 14, 'Blank for random'),
                toggle('God mode', lambda: sb['god'], lambda v: sb.__setitem__('god', v)),
            ]
        items += self.common_options(g) + self.loadout_options() + [sep(), btn('Back', self.close_panel)]
        return items, 'Mission setup' if kind == 'play' else 'Sandbox setup'

    def build_panel(self, initial=False):
        kind = self.panel_kind
        items, title = self.panel_items(kind)
        if kind == 'multi':
            siblings = [self.multi_items(m) for m in (0, 1) if m != cfg['multiplayer']['mode']]
        else:
            siblings = [self.panel_items(k)[0] for k in ('play', 'sandbox') if k != kind]
        W = self.scene.view.width
        sel = 0 if kind == 'multi' else 2
        if self.panel is not None:
            if not initial:
                sel = self.panel.sel
            self.panel.destroy()
        self.panel = Menu(self.ui, self.sfx, items, title, z=140, on_back=self.close_panel, anchor='right', min_inner=50, uniform=siblings)
        self.panel.sel = min(sel, len(items) - 1)
        if self.confirm is not None:
            self.panel.zone = 1
        self.panel.ensure_visible()
        self.panel_target = self.panel.x
        if initial:
            self.panel.reposition(W + 2, self.panel.y)
        self.panel.layout()
        self.panel.refresh()
        self.panel_x = self.panel.x

    def delete(self, i, kind):
        if self.confirm == i:
            delete_slot(i, kind)
            self.confirm = None
            self.sfx.play('ui_back', 0.8)
        else:
            self.confirm = i
        self.build_panel()

    def sub_key(self, k):
        return True

    def destroy(self):
        self.live = False
        if self.panel is not None:
            self.panel.destroy()
        self.ui.clear()
        for o in (self.ground, self.hero, self.gun):
            if getattr(o, 'transform', None) is not None:
                o.discard()


# ---------------------------------------------------------------- SETTINGS
class SettingsPanel:
    ALL_TABS = ['Player', 'Graphics', 'Audio', 'Controls']
    ingame = False
    tabs = ALL_TABS
    tab = 1

    def items(self):
        return self.build_items()

    def other_tabs(self):
        cur = self.tab
        out = []
        for t in range(len(self.tabs)):
            if t != cur:
                self.tab = t
                out.append(self.items())
        self.tab = cur
        return out

    def back_btn(self):
        b = btn('Back', self.back)
        b['pinned'] = True
        return b

    def build_items(self):
        gr, au = cfg['graphics'], cfg['audio']
        pct = [str(i * 10) + '%' for i in range(11)]
        name = self.tabs[self.tab]
        later = 'Takes effect from the next run' if self.ingame else ''
        tabs = [choice('Category', lambda: self.tab, self.set_tab, self.tabs, '')]
        if name == 'Player':
            items = tabs + [sep('Operative'), text_input('Player name', lambda: cfg['player']['name'], lambda v: cfg['player'].__setitem__('name', v), 16, 'Name of your operative in the run', 'Operative')]
            if not self.ingame:
                items += [sep(), btn('Reset statistics', self.reset_stats, 'Clears kills, deaths and best records'),
                          btn('Reset all settings', self.reset_all, 'Graphics, audio, controls and run options back to defaults')]
            return items + [self.back_btn()]
        if name == 'Graphics':
            return tabs + [
                sep('Look'),
                choice('Colors', lambda: gr['color'], self.set_term('color'), COLOR_MODES, 'Auto detects your terminal; None draws ASCII art without colour'),
                choice('Characters', lambda: CHARSET_ORDER.index(gr['charset']) if gr['charset'] in CHARSET_ORDER else UNICODE, lambda i: self.set_term('charset')(CHARSET_ORDER[i]),
                       [CHARSETS[i] for i in CHARSET_ORDER], 'Fewer symbols from left to right; Plain text and ASCII use normal letters'),
                choice('Theme', lambda: THEME_ORDER.index(gr['theme']), lambda i: gr.__setitem__('theme', THEME_ORDER[i]), [t.title() for t in THEME_ORDER], later or 'Colour palette of menus and new worlds'),
                toggle('Dynamic lighting', lambda: gr['lighting'], lambda v: gr.__setitem__('lighting', v), later or 'Glowing lights, muzzle flashes and a darker ambient'),
                toggle('Parallax backdrop', lambda: gr['parallax'], lambda v: gr.__setitem__('parallax', v), later or 'Distant background layers'),
                toggle('Bullet tracers', lambda: gr['tracers'], lambda v: gr.__setitem__('tracers', v), 'Fast projectiles drawn as lines'),
                toggle('Motion trails', lambda: gr['trails'], lambda v: gr.__setitem__('trails', v), 'Trails behind fast bodies and melee swings'),
                toggle('Screen shake', lambda: gr['shake'], lambda v: gr.__setitem__('shake', v), 'Camera shake from explosions and heavy weapons'),
                toggle('Damage numbers', lambda: gr['damage_numbers'], lambda v: gr.__setitem__('damage_numbers', v), 'Floating numbers for your hits'),
                toggle('Crosshair', lambda: gr['crosshair'], lambda v: gr.__setitem__('crosshair', v), 'Aim marker in play'),
                toggle('Minimal HUD', lambda: gr['hud_minimal'], lambda v: gr.__setitem__('hud_minimal', v), 'Hides the weapon slot line under the ammo counter'),
                sep('Detail'),
                choice('Blood and gore', lambda: gr['blood'], lambda i: gr.__setitem__('blood', i), ['Off', 'Low', 'Normal', 'Extreme'], 'Amount of blood and stains'),
                choice('Particles', lambda: gr['particles'], lambda i: gr.__setitem__('particles', i), ['Off', 'Low', 'Medium', 'High'], 'Maximum sparks, smoke and fragments on screen'),
                choice('Debris / corpse limit', lambda: gr['debris'], lambda i: gr.__setitem__('debris', i), LABELS, 'Loose debris and bodies kept in the world; lower is faster'),
                choice('Ground detail', lambda: gr['ground'], lambda i: gr.__setitem__('ground', i), ['Flat', 'Low', 'High'], later or 'Ground colour variation; Flat is fastest. Applies to newly built worlds'),
                choice('Frame rate', lambda: [20, 30, 45, 60].index(gr['fps']), lambda i: gr.__setitem__('fps', [20, 30, 45, 60][i]), ['20', '30', '45', '60'], later or 'Physics is scaled to match'),
                self.back_btn()]
        if name == 'Audio':
            m = self.app.music
            status = '%d music file(s) found' % m.count if m.count else 'No music in music/ folder'
            return tabs + [
                sep('Volume'),
                choice('Master', lambda: int(round(au['master'] * 10)), lambda i: self.vol('master', i), pct, 'Scales music and effects'),
                choice('Music', lambda: int(round(au['music'] * 10)), lambda i: self.vol('music', i), pct, 'Files from the music/ folder'),
                choice('Effects', lambda: int(round(au['sfx'] * 10)), lambda i: self.vol('sfx', i), pct, 'Shots, impacts and interface sounds'),
                sep('Music folder'),
                sep(status),
                btn('Rescan music folder', self.rescan, 'menu*, game*, combat*, sandbox*, gameover*, victory*'),
                btn('Test sound', lambda: self.sfx.play('explosion', 1.0), 'Plays an explosion at the current effects volume'),
                self.back_btn()]
        items = tabs + [sep('Game: primary, secondary')]
        for a, n in ACTION_NAMES:
            items.append(key_bind(n, a))
            if a == 'aim_right':
                items += [self.speed_choice('Aim sensitivity', 'aim', 'How fast the aim keys turn your weapon'),
                          self.speed_choice('Cursor sensitivity', 'cursor', 'How fast the aim keys move the sandbox cursor')]
        items += [sep('Sandbox')] + [key_bind(n, a) for a, n in SANDBOX_NAMES]
        items += [sep('Wheel: weapon or tool size'), btn('Reset controls', self.reset_controls, 'Restore the default keys'), self.back_btn()]
        return items

    def speed_choice(self, label, key, desc):
        return choice(label, lambda: cfg['aim'][key], lambda i: cfg['aim'].__setitem__(key, i), ['Very low', 'Low', 'Normal', 'High', 'Very high'], desc)

    def current_style(self):
        gr = cfg['graphics']
        return gr['color'], gr['charset'], gr['theme']

    def set_term(self, key):
        def fn(i):
            cfg['graphics'][key] = i
            term.apply(self.app.session)
        return fn

    def set_tab(self, i):
        self.tab = i
        self.pending_rebuild = True

    def vol(self, key, i):
        cfg['audio'][key] = i / 10.0
        self.app.music.refresh_volume()

    def rescan(self):
        self.app.music.scan()
        self.build()

    def reset_stats(self):
        from .config import DEFAULTS
        import copy
        cfg.data['stats'] = copy.deepcopy(DEFAULTS['stats'])
        cfg.save()

    def reset_all(self):
        for s in ('graphics', 'audio', 'controls', 'aim', 'gameplay', 'sandbox'):
            cfg.reset(s)
        self.build()

    def reset_controls(self):
        cfg.reset('controls')
        cfg.reset('aim')
        self.build()


class Settings(SettingsPanel):
    def __init__(self, app, tab=1, sel=None):
        self.app = app
        self.ui = app.ui
        self.sfx = app.sfx
        self.scene = app.scene
        self.tab = tab
        self.tabs = self.ALL_TABS
        self.menu = None
        self.style = self.current_style()
        self.reload = False
        sc = self.scene
        sc.bgcolor = cfg.theme['sky']
        sc.ambient = 1.0
        ft.configure(sc.view.height)
        self.header = self.ui.add('SETTINGS', 4, 1, fg=cfg.theme['accent'], z=60, font=ft.TITLE, shadow=True)
        self.note = self.ui.add('', 4, sc.view.height - 2, fg=tint('text'), z=60)
        self.build(sel)

    def build(self, sel=None):
        if self.menu is not None:
            sel = self.menu.sel if sel is None else sel
            self.menu.destroy()
        ft.configure(self.scene.view.height)
        W, H = self.scene.view.width, self.scene.view.height
        font = ft.PLAIN
        for f in (ft.TITLE, ft.M, ft.S):
            if ft.width('SETTINGS', f) <= W - 8 and ft.height(f) + 2 + 12 <= H:
                font = f
                break
        compact = H < 22
        self.header.font = font
        self.ui.text(self.header, '' if compact else 'SETTINGS')
        self.note.sy = self.scene.view.height - 2
        items = self.items()
        top = 1 if compact else ft.height(font) + 2
        self.menu = Menu(self.ui, self.sfx, items, '', z=100, on_back=self.back, on_change=self.on_change, anchor='center', margin=(top, 2 if compact else 4), uniform=self.other_tabs())
        self.menu.sel = sel if sel is not None else 0
        self.menu.ensure_visible()
        self.menu.layout()
        self.menu.refresh()
        self.ui.text(self.note, '')

    def on_change(self):
        if self.style != self.current_style():
            self.reload = True
        elif getattr(self, 'pending_rebuild', False):
            self.pending_rebuild = False
            self.build(0)

    def back(self):
        cfg.save()
        self.app.go_menu()

    def key(self, k):
        self.menu.key(k)

    def mouse(self, x, y, ev, data):
        self.menu.mouse(x, y, ev, data)

    def update(self):
        if self.reload:
            tab, sel = self.tab, self.menu.sel
            self.app.swap(lambda: Settings(self.app, tab, sel))
            return
        self.menu.tick()
        self.ui.sync()

    def destroy(self):
        self.menu.destroy()
        self.ui.clear()


# ---------------------------------------------------------------- CREDITS
class Credits:
    FADE_ROWS = 7

    def __init__(self, app):
        self.app = app
        self.ui = app.ui
        self.scene = app.scene
        self.t = 0
        th = cfg.theme
        self.scene.bgcolor = th['sky']
        self.bg = th['sky']
        self.lines = []
        W, Hh = self.scene.view.width, self.scene.view.height
        (name, tagline), sections = CREDITS[0], CREDITS[1:]
        tracks = [row for _, text in sections for row in text.split('\n') if row and not row.endswith(':') and not row.startswith(' ')]
        big = Hh >= 36 and max(ft.width(row, ft.S) for row in tracks) <= W - 6
        body = ft.S if big else ft.PLAIN
        hero = ft.L if big and ft.width(name, ft.L) <= W - 6 else ft.S if ft.width(name, ft.S) <= W - 2 else ft.PLAIN
        gap, air = (5, 1) if big else (2, 0)
        label, text_col, sub_col = th['accent'], tint('text'), mix(self.bg, tint('text'), 0.6)
        y = self.put(name, Hh, label, hero) + 1
        y = self.put(tagline, y, sub_col, ft.PLAIN) + gap
        for title, text in sections:
            y = self.put('\u2500\u2500\u2500\u2500  %s  \u2500\u2500\u2500\u2500' % ' '.join(title.upper()), y, label, ft.PLAIN) + 1
            for row in text.split('\n'):
                if not row:
                    y += 1
                elif row.startswith(' '):
                    y = self.put(row.strip(), y, sub_col, ft.PLAIN) + air
                elif row.endswith(':'):
                    y = self.put(row[:-1].upper(), y, sub_col, ft.PLAIN) + air
                else:
                    y = self.put(row, y, text_col, body) + air
            y += gap
        self.span = y - Hh
        self.foot_back = self.ui.add('\n'.join([' ' * W] * 3), 0, Hh - 3, z=68, bg=panel_color(), bgalpha=PANEL_ALPHA)
        self.foot = self.ui.add('', 0, Hh - 2, fg=tint('text'), z=70)

    def put(self, text, y, col, font):
        W = self.scene.view.width
        limit = min(W - 4, 140)
        parts = ft.wrap(text, limit, font) if ft.width(text, font) > limit else [text]
        for i, part in enumerate(parts):
            y += 1 if i and font != ft.PLAIN else 0
            o = self.ui.add(part, max(0, (W - ft.width(part, font)) // 2), y, fg=col, z=60, font=font, shadow=font == ft.L)
            self.lines.append([o, float(y), ft.height(font), col, None])
            y += ft.height(font)
        return y

    def fade(self, ln):
        Hh = self.scene.view.height
        y, h = ln[1], ln[2]
        edge = min(y + h / 2.0, Hh - 3 - (y + h / 2.0))
        k = clamp(edge / self.FADE_ROWS, 0.0, 1.0)
        k = k * k * (3.0 - 2.0 * k)
        k = round(k * 12) / 12.0
        if k != ln[4]:
            ln[4] = k
            ln[0].transform.fg = mix(self.bg, ln[3], k)

    def update(self):
        self.t += 1
        W, Hh = self.scene.view.width, self.scene.view.height
        for ln in self.lines:
            ln[1] -= 5.4 / CLK.fps
            ln[0].sy = int(ln[1])
            self.fade(ln)
        if all(ln[1] + ln[2] < 0 for ln in self.lines):
            for ln in self.lines:
                ln[1] += self.scene.view.height + self.span
        msg = 'Press any key to return'
        self.foot.sx = max(0, (W - len(msg)) // 2)
        self.ui.text(self.foot, msg)
        pulse = 0.6 + 0.4 * math.sin(self.t * 2.0 * math.pi / (CLK.fps * 2.4))
        self.foot.transform.fg = mix(tint('dim'), tint('text'), pulse)
        self.ui.sync()

    def key(self, k):
        self.app.sfx.play('ui_back', 0.6)
        self.app.go_menu()

    def mouse(self, x, y, ev, data):
        if ev == 'click':
            self.key('esc')

    def destroy(self):
        self.ui.clear()
