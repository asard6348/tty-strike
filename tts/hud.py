import math

from . import figtext as ft
from .config import cfg
from .ui import panel_color
from .util import CLK, clamp, mix, rgb, fmt_time

RED = (255, 90, 110)
BLUE = (120, 200, 255)
GOLD = (255, 236, 150)
CYAN = (130, 220, 255)
DIM = (150, 166, 190)
WHITE = (255, 255, 255)
GREEN = (130, 255, 160)


class Hud:
    def __init__(self, ui, scene):
        self.ui = ui
        self.scene = scene
        self.objs = {}
        self.used = set()
        self.height = 0
        self.t = 0.0
        self.hp = None
        self.who = None
        self.hp_show = 0.0
        self.ghost = 0.0
        self.ghost_wait = 0.0
        self.flash = 0.0
        self.heal = 0.0
        self.weapon = None
        self.mag = 0
        self.shot = 0.0
        self.slide = 0.0
        self.reload_total = 0
        self.score = None
        self.score_show = 0.0
        self.gain = 0
        self.gain_t = 0.0
        self.kills = 0
        self.kill_t = 0.0
        self.zone = None
        self.intro = 0.0

    def destroy(self):
        for o in self.objs.values():
            self.ui.remove(o)
        self.objs = {}

    def put(self, key, text, x, y, color, font=None, z=120):
        o = self.objs.get(key)
        if o is None:
            o = self.objs[key] = self.ui.add(' ', 0, 0, fg=color, z=z, font=font)
        o.sx, o.sy = int(x), int(y)
        if o.transform.fg != color:
            o.transform.fg = color
        self.ui.text(o, text)
        self.ui.show(o, bool(text))
        self.used.add(key)

    def panel(self, key, x, w, h, edge_x):
        o = self.objs.get(key)
        if o is None:
            o = self.objs[key] = self.ui.add('\u00a0', 0, 0, z=115, bg=panel_color(), bgalpha=0.62)
        o.sx, o.sy = x, 0
        self.ui.text(o, '\n'.join(['\u00a0' * w] * h))
        self.ui.show(o, True)
        self.used.add(key)
        self.put(key + 'edge', '\n'.join(['\u2588'] * h), edge_x, 0, rgb(cfg.theme['accent'], 0.75), z=116)

    def meter(self, key, x, y, width, value, color, trail=None):
        width = max(1, width)
        cells = clamp(value, 0, 1) * width
        n = int(cells)
        fill = '\u2588' * n
        if cells - n >= 0.5 and not ft.plain_only():
            fill += '\u258c'
        elif cells > 0 and not fill:
            fill = '\u258c' if not ft.plain_only() else '\u2588'
        lost = 0
        if trail is not None:
            lost = max(0, int(round(clamp(trail, 0, 1) * width)) - len(fill))
        self.put(key, fill, x, y, color)
        self.put(key + 'lost', '\u2593' * lost, x + len(fill), y, (255, 214, 170))
        self.put(key + 'rest', '\u2591' * (width - len(fill) - lost), x + len(fill) + lost, y, rgb(color, 0.32))

    def animate(self, s, dt):
        self.t += dt
        hp, top = max(0, s['hp']), max(1, s['hpmax'])
        if s.get('who') != self.who:
            self.who = s.get('who')
            self.hp = self.weapon = None
            self.flash = self.heal = self.shot = self.ghost_wait = 0.0
        if self.hp is None:
            self.hp_show = self.ghost = hp
        elif hp < self.hp:
            self.flash = 9.0
            self.ghost = max(self.ghost, self.hp)
            self.ghost_wait = 14.0
        elif hp > self.hp + 0.5:
            self.heal = 14.0
        self.hp = hp
        self.hp_show += (hp - self.hp_show) * min(1.0, 0.35 * dt)
        if self.ghost_wait > 0:
            self.ghost_wait -= dt
        else:
            self.ghost -= max(top * 0.01, (self.ghost - self.hp_show) * 0.15) * dt
        self.ghost = max(self.ghost, self.hp_show)

        if s['weapon'] != self.weapon:
            self.weapon = s['weapon']
            self.slide = 8.0
            self.reload_total = 0
        elif s['ammo'] < self.mag:
            self.shot = 4.0
        self.mag = s['ammo']
        if s['reload'] > 0:
            self.reload_total = max(self.reload_total, s['reload'])
        else:
            self.reload_total = 0

        score = s['score']
        if self.score is None or score < self.score:
            self.score_show = score
            self.gain_t = 0.0
        elif score > self.score:
            self.gain = score - self.score + (self.gain if self.gain_t > 0 else 0)
            self.gain_t = 45.0
        self.score = score
        if score > self.score_show:
            self.score_show = min(score, self.score_show + max(2.0, (score - self.score_show) * 0.18) * dt)

        if s['kills'] > self.kills:
            self.kill_t = 20.0
        self.kills = s['kills']
        zone = (s['zone'], s['depth'])
        if zone != self.zone:
            self.zone = zone
            self.intro = 90.0
        for name in ('flash', 'heal', 'shot', 'slide', 'gain_t', 'kill_t', 'intro'):
            setattr(self, name, max(0.0, getattr(self, name) - dt))

    def update(self, s, steps=1):
        sc = self.scene
        W = sc.view.width
        ft.configure(sc.view.height)
        dt = 30.0 / CLK.fps * steps
        self.used = set()
        self.animate(s, dt)
        minimal = cfg['graphics']['hud_minimal']
        width = max(18, min(38, (W - 3) // 2))
        big = W >= 80 and sc.view.height >= 20 and not ft.plain_only() and width >= 34
        lx, rx = 0, W - width
        left = self.vitals(s, lx + 2, width - 3, big, minimal)
        right = self.mission(s, rx + 1, width - 3, big, minimal)
        self.height = max(left, right)
        if not minimal:
            self.panel('left', lx, width, self.height, lx)
            self.panel('right', rx, width, self.height, W - 1)
        for key, o in self.objs.items():
            if key not in self.used:
                self.ui.show(o, False)
        return self.height

    def vitals(self, s, x, w, big, minimal):
        hp, top = max(0, s['hp']), max(1, s['hpmax'])
        frac = hp / float(top)
        color = RED
        if frac < 0.3 and hp > 0:
            color = mix((200, 30, 50), (255, 190, 190), (math.sin(self.t * 0.35) + 1) / 2)
        if self.heal > 0:
            color = mix(color, GREEN, self.heal / 14.0)
        number = WHITE if self.flash > 4 else color
        if self.flash > 5 and cfg['graphics']['shake']:
            x += 1 if int(self.t) % 2 else -1
        nw = ft.width('100', ft.BODY) + 1 if big else 7
        bar_w = w - nw - 1
        if big:
            self.put('hpnum', '%d' % hp, x, 0, number, ft.BODY)
        else:
            self.put('hptext', 'HP %3d' % hp, x, 0, number)
        self.meter('hp', x + nw, 0, bar_w, self.hp_show / top, color, self.ghost / top)
        blink = int(self.t / 8) % 2
        row = 3 if big else 2
        if s['ar'] > 0:
            if not big:
                self.put('artext', 'AR %3d' % s['ar'], x, 1, BLUE)
            self.meter('ar', x + nw, 1, bar_w, s['ar'] / 100.0, BLUE)
        elif not s['bleeding']:
            self.put('health', 'HEALTH' if big else '', x + nw, 1, DIM)
        if s['bleeding']:
            line = 2 if s['ar'] > 0 else 1
            self.put('bleed', 'BLEEDING  blood %d' % s['blood'], x + nw, line, (255, 70, 70) if blink else (170, 40, 40))
            if not big:
                row = max(row, line + 1)

        gun = s['gun'] and not s['armless']
        low = gun and s['ammo'] <= max(1, s['mag'] // 4)
        acolor = GOLD
        if low and s['reload'] <= 0:
            acolor = RED if blink else (255, 170, 150)
        if self.shot > 0:
            acolor = WHITE
        name = 'NO ARMS - KICK ONLY' if s['armless'] else s['weapon']
        name = name[:int(math.ceil(len(name) * (1.0 - self.slide / 8.0))) or 1]
        ncolor = mix(GOLD, WHITE, self.slide / 8.0)
        if big:
            self.put('ammonum', '%d' % s['ammo'] if gun else '-', x, row, acolor, ft.BODY)
            self.put('wname', name[:w - nw], x + nw, row, ncolor)
        else:
            count = '  %d/%d' % (s['ammo'], s['reserve']) if gun else ''
            self.put('wname', name[:max(1, w - len(count))], x, row, ncolor)
            self.put('count', count, x + min(len(name), max(1, w - len(count))), row, acolor)
        sx, sw, sy = (x + nw, bar_w, row + 1) if big else (x, w, row + 1)
        if gun and s['reload'] > 0:
            done = 1.0 - s['reload'] / float(max(1, self.reload_total))
            self.put('rtext', 'RELOAD', sx, sy, CYAN)
            self.meter('reload', sx + 7, sy, sw - 7, done, CYAN)
        elif low and s['ammo'] + s['reserve'] == 0:
            self.put('rtext', 'OUT OF AMMO', sx, sy, acolor)
        elif gun and big:
            self.put('rtext', 'reserve %d' % s['reserve'], sx, sy, DIM)
        row += 2
        if not minimal:
            slots = ''.join('[%s]' % ('M', 'S', 'P')[i] if has else '[ ]' for i, has in enumerate(s['slots']))
            if s['nades']:
                slots += '  G x%d' % s['nades']
            self.put('slots', slots, x, row, CYAN)
            if s['cur']:
                self.put('cur', ('< %s' % s['cur'].upper())[:max(0, w - len(slots) - 2)], x + len(slots) + 2, row, DIM)
            row += 1
        return row

    def mission(self, s, x, w, big, minimal):
        def right(key, text, y, color, font=None):
            text = text[:w] if font is None else text
            size = ft.width(text, font) if font and text else len(text)
            self.put(key, text, x + w - size, y, color, font)

        sandbox = s.get('sandbox')
        if sandbox is not None:
            right('title', 'SANDBOX', 0, cfg.theme['accent'])
            words, lines = sandbox.split(), ['']
            for word in words:
                if lines[-1] and len(lines[-1]) + len(word) + 1 > w:
                    lines.append('')
                lines[-1] = (lines[-1] + ' ' + word).strip()
            for i, line in enumerate(lines[:4]):
                right('tool%d' % i, line, 1 + i, CYAN)
            row = 1 + len(lines[:4])
        else:
            score = int(self.score_show)
            counting = score != s['score']
            color = WHITE if counting and int(self.t / 3) % 2 else GOLD
            gain = '+%d' % self.gain if self.gain_t > 0 else ''
            fade = mix(DIM, GREEN, min(1.0, self.gain_t / 25.0))
            if big:
                right('scorenum', '%d' % score, 0, color, ft.BODY)
                self.put('slabel', 'SCORE', x, 0, DIM)
                self.put('gain', gain, x, 1, fade)
                row = 3
            else:
                text = 'SCORE %d' % score
                right('score', text, 0, color)
                self.put('gain', gain if len(gain) + len(text) + 1 < w else '', x + w - len(text) - len(gain) - 1, 0, fade)
                row = 1
            if not minimal:
                flare = self.intro > 0 and int(self.t / 6) % 2
                right('zone', s['zone'], row, WHITE if flare else cfg.theme['accent'])
                kcolor = GOLD if self.kill_t > 0 else CYAN
                right('kills', 'SECTOR %d   KILLS %d' % (s['depth'], s['kills']), row + 1, kcolor)
                right('time', fmt_time(s['time']), row + 2, DIM)
                row += 3
        for i, (text, color) in enumerate(s.get('extra') or ()):
            right('extra%d' % i, text, row, color)
            row += 1
        return row


class Roster:
    def __init__(self, ui):
        self.ui = ui
        self.rows = []
        self.open = False

    def draw(self, lines, width, height):
        room = max(1, height - 6)
        if len(lines) > room:
            lines = lines[:room - 1] + ['+%d more' % (len(lines) - room + 1)]
        wide = min(width - 2, max((len(line) for line in lines), default=0))
        while len(self.rows) > len(lines):
            self.ui.remove(self.rows.pop())
        for i, line in enumerate(lines):
            if i == len(self.rows):
                self.rows.append(self.ui.add(' ', 0, 0, fg=(230, 240, 255), z=130, bg=panel_color()))
            row = self.rows[i]
            row.sx, row.sy = max(0, (width - wide - 2) // 2), 3 + i
            self.ui.text(row, (' %s ' % line[:wide].ljust(wide)).replace(' ', '\u00a0'))

    def reset(self):
        self.rows = []


class Notices:
    def __init__(self, ui):
        self.ui = ui
        self.rows = []

    def draw(self, lines, width):
        while len(self.rows) > len(lines):
            self.ui.remove(self.rows.pop())
        for i, line in enumerate(lines):
            if i == len(self.rows):
                self.rows.append(self.ui.add(' ', 0, 0, fg=(165, 150, 125), z=120))
            row = self.rows[i]
            row.sx, row.sy = max(0, (width - len(line)) // 2), 6 + i
            self.ui.text(row, line)

    def reset(self):
        self.rows = []
