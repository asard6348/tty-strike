import math

from . import figtext as ft
from .config import cfg, RESERVED_KEYS, MOUSE_BUTTONS
from .keys import text_of
from .util import iround, rgb, mix, ansi_fg, RESET, CLK

# ---------------------------------------------------------------- SCREEN-SPACE OBJECTS


def shadow_color():
    return mix(cfg.theme['sky'], (0, 0, 0), 0.6)


def luminance(c):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = c
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def readable(fg, bg, ratio=4.5):
    c = tuple(fg)
    for i in range(21):
        if contrast(c, bg) >= ratio:
            return c
        c = mix(c, (255, 255, 255), 0.12)
    return c


def tint(kind):
    th = cfg.theme
    bg = th['sky']
    if kind == 'text':
        return readable(mix(th['accent'], (232, 234, 240), 0.78), bg, 9.0)
    if kind == 'dim':
        return readable(mix(th['sky2'], (170, 172, 180), 0.5), bg, 4.5)
    return readable(mix(th['accent'], (170, 172, 180), 0.55), bg, 6.0)


PANEL_ALPHA = 0.75


def panel_color():
    return mix(cfg.theme['sky'], (0, 0, 0), 0.45)


class UI:
    def __init__(self, scene):
        self.scene = scene
        self.objs = []

    @property
    def w(self):
        return self.scene.view.width

    @property
    def h(self):
        return self.scene.view.height

    def add(self, text, sx, sy, fg=None, z=100, alpha=None, font=None, shadow=False, bg=None, bgalpha=None):
        if font and text:
            text = ft.block(text, font)
        if bg is not None:
            text = text.replace(' ', '\u00a0')
        kw = dict(z=z)
        if fg is not None:
            kw['fg'] = fg
        if alpha is not None:
            kw['alpha'] = alpha
        o = self.scene.obj().create(text, 0, 0, **kw)
        o.noshare = o.unlit = True
        if bg is not None:
            o.transform.bg = bg
        if bgalpha is not None:
            o.transform.bgalpha = bgalpha
        o.sx, o.sy = sx, sy
        o.font = font
        o.sh = self.scene.obj().create(' ' if ft.plain_only() else text, 0, 0, fg=shadow_color(), z=z - 1) if shadow else None
        if o.sh is not None:
            o.sh.noshare = o.sh.unlit = True
        self.objs.append(o)
        self.place(o)
        return o

    def place(self, o):
        sc = self.scene
        x, y = iround(sc.camera.transform.x) + o.sx, iround(sc.camera.transform.y) - o.sy
        t = o.transform
        t.x, t.y = x, y
        if o.sh is not None:
            o.sh.transform.x, o.sh.transform.y = x + 1, y - 1

    def sync(self):
        sc = self.scene
        bx, by = iround(sc.camera.transform.x), iround(sc.camera.transform.y)
        for o in self.objs:
            x, y = bx + o.sx, by - o.sy
            t = o.transform
            if t.x != x or t.y != y:
                t.x, t.y = x, y
                if o.sh is not None:
                    o.sh.transform.x, o.sh.transform.y = x + 1, y - 1

    def show(self, o, flag):
        o.transform.show = flag
        if o.sh is not None:
            o.sh.transform.show = flag

    def remove(self, o):
        if o in self.objs:
            self.objs.remove(o)
        if getattr(o, 'transform', None) is not None:
            o.discard()
        if o.sh is not None and getattr(o.sh, 'transform', None) is not None:
            o.sh.discard()

    def clear(self):
        for o in list(self.objs):
            self.remove(o)
        self.objs = []

    def text(self, o, s):
        if o.font:
            s = ft.block(s, o.font) if s else ''
        if not s:
            s = ' '
        if o.transform.text != s:
            o.transform.text = s
            if o.sh is not None:
                o.sh.transform.text = ' ' if ft.plain_only() else s


# ---------------------------------------------------------------- MENU WIDGET
def btn(label, do, hint='', enabled=True):
    return dict(kind='button', label=label, do=do, hint=hint, enabled=enabled)


def slot_row(label, do, hint='', delete=None):
    return dict(kind='slot', label=label, do=do, hint=hint, delete=delete, enabled=True)


def toggle(label, get, set_, hint=''):
    return dict(kind='choice', label=label, get=lambda: 1 if get() else 0, set=lambda i: set_(bool(i)), options=['OFF', 'ON'], hint=hint)


def choice(label, get, set_, options, hint=''):
    return dict(kind='choice', label=label, get=get, set=set_, options=options, hint=hint)


def sep(label=''):
    return dict(kind='sep', label=label)


def text_input(label, get, set_, maxlen=16, hint='', default=''):
    return dict(kind='text', label=label, get=get, set=set_, maxlen=maxlen, hint=hint, default=default)


def key_bind(label, action, hint=''):
    return dict(kind='key', label=label, action=action, hint=hint)


class Menu:
    PAD = 5

    def __init__(self, ui, sfx, items, title='', accent=None, z=110, on_back=None, on_change=None, anchor='center', min_inner=40, margin=(0, 0), uniform=None):
        self.scan_o, self.rule_o, self.corner_o = None, [], []
        self.ui = ui
        self.sfx = sfx
        self.items = items
        self.uniform = uniform or []
        self.title = title
        self.accent = accent or cfg.theme['accent']
        self.z = z
        self.on_back = on_back
        self.on_change = on_change
        self.anchor = anchor
        self.min_inner = min_inner
        self.margin = margin
        self.sel = 0
        self.zone = 0
        self.top = 0
        self.font = ft.S
        self.rows = []
        self.editing = None
        self.cur = 0
        self.capture = None
        self.hint_o = None
        self.hint_full = ''
        self.hint_room = 0
        self.hint_t = 0.0
        self.title_o = None
        self.cursor_o = None
        self.pos_o = None
        self.back_o = None
        self.edge_o = None
        self.foot_o = None
        self.x = self.y = 0
        self.build()
        self.move(0)

    def item_h(self, it, font=None):
        f = font or self.font
        if it['kind'] == 'sep':
            if f == ft.PLAIN or ft.plain_only():
                return 1
            return ft.height(ft.S) + 2 if it['label'] else 2
        return ft.height(f) + ft.gap(f)

    def sep_font(self, font=None):
        return ft.PLAIN if (font or self.font) == ft.PLAIN else ft.S

    def split(self):
        n = len(self.items)
        p = 0
        while p < n and self.items[n - 1 - p].get('pinned'):
            p += 1
        self.nscroll = n - p

    def clip(self, text, limit, font):
        text = str(text)
        if ft.width(text, font) <= limit:
            return text
        while len(text) > 1 and ft.width(text + '.', font) > limit:
            text = text[:-1]
        return text + '.'

    def value_options(self, it):
        k = it['kind']
        if k == 'choice':
            return ['< %s >' % o for o in it['options']]
        if k == 'text':
            return ['n' * (it['maxlen'] + 1)]
        if k == 'key':
            return ['[PRESS...] [PRESS...]']
        if k == 'slot':
            return ['[X]'] if it.get('delete') else ['']
        return ['']

    def measure(self, font):
        inner = self.min_inner
        for it in self.items:
            if it['kind'] == 'sep':
                inner = max(inner, ft.width(it['label'], self.sep_font(font)) + 4 if it['label'] else 0)
                continue
            if it['kind'] == 'slot':
                continue
            vw = max(ft.width(v, font) for v in self.value_options(it)) if it['kind'] != 'button' else 0
            inner = max(inner, ft.width(it['label'], font) + vw + 8)
        if self.title:
            inner = max(inner, ft.width(self.title.upper(), ft.S) + 4)
        return inner

    def hint_height(self, inner):
        return 2

    def title_font(self, inner):
        for f in (ft.M, ft.S, ft.PLAIN):
            if ft.width(self.title.upper(), f) <= inner:
                return f
        return ft.PLAIN

    def fixed_height(self, inner):
        head = 1 + ((ft.height(self.title_font(inner)) + 1) if self.title else 0)
        return head + self.hint_height(inner) + 1

    def pick_font(self):
        font, inner = self.pick_one()
        if not self.uniform:
            return font, inner
        rank = {ft.S: 0, ft.M: 1, ft.PLAIN: 2}
        own = self.items
        for its in self.uniform:
            self.items = its
            self.split()
            other, _ = self.pick_one()
            if rank[other] > rank[font]:
                font = other
        inner = 0
        for its in [own] + self.uniform:
            self.items = its
            inner = max(inner, self.measure(font))
        self.items = own
        self.split()
        avail_w = self.ui.w - 2
        return font, max(12, min(inner, avail_w - 2 * self.PAD))

    def pick_one(self):
        avail_w = self.ui.w - 2
        avail_h = self.ui.h - 2 - sum(self.margin)
        scroll = self.items[:self.nscroll]
        pins = self.items[self.nscroll:]
        need = min(len(scroll), 7)
        wide = []
        for font in (ft.S, ft.M, ft.PLAIN):
            inner = self.measure(font)
            if inner + 2 * self.PAD > avail_w:
                continue
            room = avail_h - self.fixed_height(inner) - sum(self.item_h(it, font) for it in pins)
            if sum(self.item_h(it, font) for it in scroll) <= room:
                return font, inner
            shown = 0
            used = 0
            for it in scroll:
                used += self.item_h(it, font)
                if used > room:
                    break
                shown += 1
            wide.append((font, inner, shown))
        for font, inner, shown in wide:
            if shown >= need:
                return font, inner
        inner = min(self.measure(ft.PLAIN), avail_w - 2 * self.PAD)
        return ft.PLAIN, max(12, inner)

    def build(self):
        ui = self.ui
        ft.configure(ui.h)
        self.destroy_objects()
        self.split()
        self.font, inner = self.pick_font()
        self.inner = inner
        self.width = inner + 2 * self.PAD
        self.heights = [self.item_h(it) for it in self.items]
        self.pin_h = sum(self.heights[self.nscroll:])
        self.hint_h = self.hint_height(inner)
        self.tfont = self.title_font(inner)
        self.head_h = 1 + ((ft.height(self.tfont) + 1) if self.title else 0)
        avail = max(6, ui.h - 2 - sum(self.margin))
        fixed = self.head_h + self.hint_h + 1 + self.pin_h
        scroll_hs = self.heights[:self.nscroll]
        self.body_h = max(min(scroll_hs) if scroll_hs else 1, min(sum(scroll_hs), avail - fixed))
        self.total = fixed + self.body_h
        if self.title:
            self.title_o = ui.add(self.title.upper(), 0, 0, fg=self.accent, z=self.z, font=self.tfont, shadow=True)
        blank = '\n'.join([' ' * self.width] * (self.total + 1))
        self.back_o = ui.add(blank, 0, 0, z=self.z - 3, bg=panel_color(), bgalpha=PANEL_ALPHA)
        self.edge_o = ui.add('\n'.join(['\u2588'] * (self.total + 1)), 0, 0, fg=rgb(self.accent, 0.55), z=self.z - 2)
        self.foot_o = ui.add('', 0, 0, fg=tint('dim'), z=self.z)
        self.pos_o = ui.add('', 0, 0, fg=rgb(self.accent, 0.8), z=self.z)
        self.cursor_o = ui.add('', 0, 0, fg=self.accent, z=self.z)
        span = max(1, self.width - 2)
        self.rule_o = [ui.add('\u2500' * span, 0, 0, fg=rgb(self.accent, 0.45), z=self.z - 1) for _ in range(2)]
        self.corner_o = [ui.add(c, 0, 0, fg=mix(self.accent, (255, 255, 255), 0.35), z=self.z)
                         for c in ('\u250f\u2501', '\u2501\u2513', '\u2517\u2501', '\u2501\u251b')]
        self.scan_o = ui.add('\u2501' * max(2, span // 6), 0, 0, fg=mix(self.accent, (255, 255, 255), 0.6), z=self.z)
        self.ticks = 0
        for i, it in enumerate(self.items):
            self.rows.append(ui.add('', 0, 0, z=self.z))
        self.hint_o = ui.add('', 0, 0, fg=mix(self.accent, (255, 255, 255), 0.25), z=self.z)
        self.top = min(self.top, max(0, self.nscroll - 1))
        self.ref_total = max([self.total] + [self.total_for(its) for its in self.uniform])
        self.x, self.y = self.home()
        self.layout()
        self.refresh()

    def total_for(self, items):
        """height this menu would have with another item set (same font and width), used to anchor sibling pages"""
        n = len(items)
        p = 0
        while p < n and items[n - 1 - p].get('pinned'):
            p += 1
        hs = [self.item_h(it) for it in items]
        scroll_hs = hs[:n - p]
        pin_h = sum(hs[n - p:])
        avail = max(6, self.ui.h - 2 - sum(self.margin))
        fixed = self.head_h + self.hint_h + 1 + pin_h
        body = max(min(scroll_hs) if scroll_hs else 1, min(sum(scroll_hs), avail - fixed))
        return fixed + body

    def home(self):
        ui = self.ui
        # the top edge is anchored to the tallest sibling page, so the category row never moves when the page changes
        y = max(1, self.margin[0] + (ui.h - sum(self.margin) - getattr(self, 'ref_total', self.total)) // 2)
        if self.anchor == 'right':
            return max(1, ui.w - self.width - 3), y
        return max(1, (ui.w - self.width) // 2), y

    def relayout(self):
        sel = self.sel
        self.build()
        self.sel = min(sel, len(self.items) - 1)
        self.ensure_visible()
        self.layout()
        self.refresh()

    def reposition(self, x, y):
        self.x, self.y = x, y
        self.layout()
        self.ui.sync()

    def window(self):
        used = 0
        last = self.top
        for i in range(self.top, self.nscroll):
            if used + self.heights[i] > self.body_h:
                break
            used += self.heights[i]
            last = i + 1
        return self.top, last

    def ensure_visible(self):
        if not self.items or self.sel >= self.nscroll:
            return
        if self.sel < self.top:
            self.top = self.sel
            if self.top > 0 and self.items[self.top - 1]['kind'] == 'sep':
                self.top -= 1
        while self.window()[1] <= self.sel and self.top < self.sel:
            self.top += 1

    def layout(self):
        if not self.rows:
            return
        x, y = self.x, self.y
        lo, hi = self.window()
        cy = y + 1
        if self.title_o:
            self.title_o.sx, self.title_o.sy = x + self.PAD, cy
            cy += ft.height(self.tfont) + 1
        self.back_o.sx, self.back_o.sy = x, y
        self.edge_o.sx, self.edge_o.sy = x, y
        self.foot_o.sx, self.foot_o.sy = x + self.PAD, y + self.total - 2
        self.pos_o.sy = y + self.total - self.hint_h - 1
        py = y + self.total - self.hint_h - 1 - self.pin_h
        for i, o in enumerate(self.rows):
            if i >= self.nscroll:
                self.ui.show(o, True)
                o.sx, o.sy = x + self.PAD, py
                py += self.heights[i]
                continue
            vis = lo <= i < hi
            self.ui.show(o, vis)
            if vis:
                o.sx, o.sy = x + self.PAD, cy
                cy += self.heights[i]
        self.hint_o.sx, self.hint_o.sy = x + self.PAD, y + self.total - self.hint_h - 1
        self.place_chrome()
        self.place_cursor()
        self.ui.sync()

    def place_chrome(self):
        x, y, bottom = self.x, self.y, self.y + self.total
        for o, row in zip(self.rule_o, (y, bottom)):
            o.sx, o.sy = x + 1, row
        right = x + self.width - 2
        for o, spot in zip(self.corner_o, ((x, y), (right, y), (x, bottom), (right, bottom))):
            o.sx, o.sy = spot
        run = max(1, self.width - 2 - max(2, (self.width - 2) // 6))
        self.scan_o.sx, self.scan_o.sy = x + 1 + (self.ticks * 2) % (run * 2) if self.ticks * 2 % (run * 2) < run else x + 1 + run * 2 - self.ticks * 2 % (run * 2), y

    def show_hint(self):
        over = len(self.hint_full) - self.hint_room
        start = 0
        if over > 0:
            pause, step = 1.2, 0.15
            travel = over * step
            t = self.hint_t % (2 * (pause + travel))
            if t > 2 * pause + travel:
                start = over - int((t - 2 * pause - travel) / step)
            elif t > pause:
                start = min(over, int((t - pause) / step))
        self.ui.text(self.hint_o, self.hint_full[start:start + self.hint_room])

    def tick(self):
        if not self.alive() or self.scan_o is None:
            return
        self.hint_t += 1.0 / CLK.fps
        self.show_hint()
        self.ticks += 30.0 / CLK.fps
        t = int(self.ticks)
        was, self.ticks = self.ticks, t
        self.place_chrome()
        self.ticks = was
        glow = (math.sin(t * 0.2) + 1) / 2
        color = mix(self.accent, (255, 255, 255), glow * 0.55)
        if self.cursor_o.transform.fg != color:
            self.cursor_o.transform.fg = color
        self.ui.sync()

    def place_cursor(self):
        if not self.items:
            return
        lo, hi = self.window()
        vis = self.sel >= self.nscroll or lo <= self.sel < hi
        self.ui.show(self.cursor_o, vis)
        if vis:
            row = self.rows[self.sel]
            self.cursor_o.sx, self.cursor_o.sy = self.x, row.sy
            self.ui.text(self.cursor_o, '\n'.join(['\u2588\u2588'] * (self.heights[self.sel] - ft.gap(self.font))))

    def destroy_objects(self):
        for o in self.rows + [self.hint_o, self.title_o, self.pos_o, self.cursor_o, self.back_o, self.edge_o, self.foot_o, self.scan_o] + self.rule_o + self.corner_o:
            if o is not None:
                self.ui.remove(o)
        self.rows = []
        self.hint_o = self.title_o = self.pos_o = self.cursor_o = None
        self.back_o = self.edge_o = self.foot_o = self.scan_o = None
        self.rule_o, self.corner_o = [], []

    def destroy(self):
        self.destroy_objects()

    def set_items(self, items):
        self.items = items
        self.sel = min(self.sel, len(items) - 1)
        self.top = 0
        self.build()
        self.move(0)

    def value_text(self, it, room=None):
        k = it['kind']
        if k == 'choice':
            opts = it['options']
            return '< %s >' % opts[it['get']() % len(opts)]
        if k == 'text':
            v = str(it['get']())
            if self.editing is not it:
                return v
            c = max(0, min(self.cur, len(v)))
            a, b = 0, len(v)
            while room is not None and ft.width(v[a:c] + '|' + v[c:b], self.font) > room and (a < c or b > c):
                if a < c and c - a >= b - c:
                    a += 1
                else:
                    b -= 1
            return v[a:c] + '|' + v[c:b]
        if k == 'key':
            return self.key_text(it, room)
        if k == 'slot':
            if not it.get('delete'):
                return ''
            return '[X]' if self.zone and self.items[self.sel] is it else ' X '
        return ''

    def key_text(self, it, room):
        selected = self.items[self.sel] is it
        col = self.zone if selected else 0
        names = ['-' if k_ == 'none' else k_.upper() for k_ in cfg.binds(it['action'])]
        if self.capture is it:
            names[col] = 'PRESS...'
        marked = ['[%s]' % n if selected and i == col else n for i, n in enumerate(names)]
        if self.inner - 4 >= 46:
            cells = [n.center(10) for n in marked]
            text = ' '.join(cells)
        else:
            cells = marked
            text = '/'.join(cells)
        it['split'] = ft.width(cells[1], self.font)
        if room is not None and ft.width(text, self.font) > room:
            text = '%d:%s' % (col + 1, names[col])
        return text

    def alive(self):
        return bool(self.rows) and all(getattr(o, 'transform', None) is not None for o in self.rows)

    def row_text(self, it):
        f = self.font
        total = self.inner - 4
        if it['kind'] == 'sep':
            sf = self.sep_font()
            return ft.block('- %s -' % self.clip(it['label'], total - 2 * ft.width('- ', sf), sf), sf) if it['label'] else ''
        label = it['label']
        gap = 2
        val = self.value_text(it, max(total - ft.width(label, f) - gap, 8))
        if not val:
            return ft.block(self.clip(label, total, f), f)
        vw = ft.width(val, f)
        if ft.width(label, f) + gap + vw > total:
            label = self.clip(label, max(total - vw - gap, total // 3), f)
            val = self.clip(val, total - ft.width(label, f) - gap, f)
        return ft.beside(label, val, total, f)

    def refresh(self):
        if not self.alive():
            return
        for i, it in enumerate(self.items):
            o = self.rows[i]
            k = it['kind']
            if k == 'sep':
                fg = rgb(self.accent, 0.7)
            elif i == self.sel:
                fg = (255, 255, 255)
            elif k == 'button' and not it.get('enabled', True):
                fg = tint('dim')
            else:
                fg = tint('text')
            if o.transform.fg != fg:
                o.transform.fg = fg
            self.ui.text(o, self.row_text(it))
        lo, hi = self.window()
        pos = '%d/%d' % (min(self.sel + 1, self.nscroll), self.nscroll) if hi - lo < self.nscroll else ''
        self.ui.text(self.pos_o, pos)
        pw = len(pos) + 2 if pos else 0
        self.pos_o.sx = self.x + self.width - self.PAD - pw + 2
        hint = self.items[self.sel].get('hint', '') if self.items else ''
        room = self.inner - 2 * self.PAD + 4 - pw
        hint = hint.translate(ft._SUBS)
        room = max(1, room)
        if (hint, room) != (self.hint_full, self.hint_room):
            self.hint_full, self.hint_room, self.hint_t = hint, room, 0.0
        self.show_hint()
        room = self.inner - 2 * self.PAD + 6
        if self.capture is not None:
            opts = ['Press a key or mouse button     Del clears     Esc cancels', 'Press key or button', 'New key?']
        elif self.editing is not None:
            opts = ['Type to edit     Enter confirms     Esc done', 'Type     Enter confirms', 'Enter confirms']
        elif self.items and self.items[self.sel]['kind'] == 'key':
            opts = ['Left/Right column     Enter rebind     Del clear     Esc back', 'Left/Right  Enter  Del  Esc', 'Enter  Del  Esc']
        else:
            opts = ['Up/Down choose     Left/Right change     Enter select     Esc back', 'Up/Down  Left/Right  Enter  Esc back', 'Arrows  Enter  Esc']
        foot = next((o for o in opts if len(o) <= room), opts[-1][:max(0, room)])
        self.ui.text(self.foot_o, foot)
        self.place_cursor()

    def move(self, d):
        n = len(self.items)
        if not n:
            return
        was = self.items[self.sel]['kind']
        for _ in range(n):
            self.sel = (self.sel + d) % n if d else self.sel
            if self.items[self.sel]['kind'] != 'sep':
                break
            if d == 0:
                d = 1
        if d and (was != 'key' or self.items[self.sel]['kind'] != 'key'):
            self.zone = 0
        self.ensure_visible()
        self.layout()
        self.refresh()

    def adjust(self, d):
        it = self.items[self.sel]
        if it['kind'] == 'choice':
            n = len(it['options'])
            it['set']((it['get']() + d) % n)
            self.sfx.play('ui_tick', 0.6)
            self.refresh()
            if self.on_change:
                self.on_change()
        elif it['kind'] == 'key' or it['kind'] == 'slot' and it.get('delete'):
            zone = 1 if d > 0 else 0
            if zone != self.zone:
                self.zone = zone
                self.sfx.play('ui_tick', 0.6)
                self.refresh()

    def activate(self, back=False):
        it = self.items[self.sel]
        k = it['kind']
        if k == 'button':
            if it.get('enabled', True):
                self.sfx.play('ui_select', 0.8)
                it['do']()
            else:
                self.sfx.play('ui_deny', 0.6)
        elif k == 'slot':
            self.sfx.play('ui_select', 0.8)
            if self.zone and it.get('delete'):
                it['delete']()
            else:
                it['do']()
        elif k == 'choice':
            self.adjust(-1 if back else 1)
        elif k == 'text':
            if self.editing is not it:
                self.editing = it
                self.cur = len(str(it['get']()))
            self.sfx.play('ui_tick', 0.6)
            self.refresh()
        elif k == 'key':
            self.capture = it
            self.sfx.play('ui_tick', 0.6)
            self.refresh()

    def key(self, k):
        if self.capture is not None:
            if k == 'esc':
                self.capture = None
                self.refresh()
            elif k in ('backspace', 'delete'):
                self.assign('none')
            elif k in RESERVED_KEYS:
                self.capture = None
                self.sfx.play('ui_deny', 0.6)
                self.refresh()
            else:
                self.assign(str(k))
            return True
        if k == 'delete' and self.editing is None and self.items and self.items[self.sel]['kind'] == 'key':
            cfg.bind(self.items[self.sel]['action'], self.zone, 'none')
            self.sfx.play('ui_select', 0.6)
            self.refresh()
            return True
        if self.editing is not None:
            it = self.editing
            v = str(it['get']())
            c = max(0, min(self.cur, len(v)))
            before = (v, c)
            if k in ('enter', 'esc'):
                self.editing = None
                if it.get('default') and not v.strip():
                    it['set'](it['default'])
            elif k == 'left':
                c -= 1
            elif k == 'right':
                c += 1
            elif k == 'home':
                c = 0
            elif k == 'end':
                c = len(v)
            elif k == 'backspace':
                if c:
                    it['set'](v[:c - 1] + v[c:])
                    c -= 1
            elif k == 'delete':
                it['set'](v[:c] + v[c + 1:])
            else:
                ch = text_of(k)
                if ch and len(v) < it['maxlen']:
                    it['set'](v[:c] + ch + v[c:])
                    c += 1
            v = str(it['get']())
            self.cur = max(0, min(c, len(v)))
            if self.editing is None or (v, self.cur) != before:
                self.sfx.play('ui_tick', 0.4)
            self.refresh()
            return True
        if k in ('up', 'w'):
            self.move(-1)
            self.sfx.play('ui_move', 0.6)
        elif k in ('down', 's'):
            self.move(1)
            self.sfx.play('ui_move', 0.6)
        elif k in ('left', 'a'):
            self.adjust(-1)
        elif k in ('right', 'd'):
            self.adjust(1)
        elif k in ('enter', 'space'):
            self.activate()
        elif k == 'esc' or k == 'backspace':
            if self.on_back:
                self.sfx.play('ui_back', 0.7)
                self.on_back()
        else:
            return False
        return True

    def assign(self, key):
        it, self.capture = self.capture, None
        cfg.bind(it['action'], self.zone, key)
        self.sfx.play('ui_select', 0.6)
        self.refresh()

    def row_at(self, x, y):
        if not (self.x <= x < self.x + self.width):
            return None
        lo, hi = self.window()
        for i in range(len(self.items)):
            if i < self.nscroll and not lo <= i < hi:
                continue
            o = self.rows[i]
            if o.sy <= y < o.sy + self.heights[i]:
                return i if self.items[i]['kind'] != 'sep' else None
        return None

    def zone_at(self, i, x):
        it = self.items[i]
        edge = self.rows[i].sx + self.inner - 4
        if it['kind'] == 'key':
            return 1 if x >= edge - it.get('split', 0) else 0
        if it['kind'] != 'slot' or not it.get('delete'):
            return 0
        return 1 if x >= edge - ft.width('[X]', self.font) - 1 else 0

    def mouse(self, x, y, ev, btn_=0):
        if self.capture is not None:
            if ev == 'click':
                name = next((n for n, b in MOUSE_BUTTONS.items() if b == btn_), None)
                if name:
                    self.assign(name)
            return True
        if ev == 'wheel':
            if self.editing is not None or not self.items or not btn_:
                return True
            self.move(-1 if btn_ > 0 else 1)
            self.sfx.play('ui_move', 0.4, gap=0.05)
            return True
        i = self.row_at(x, y)
        if i is None:
            return False
        zone = self.zone_at(i, x)
        if ev == 'move':
            if i != self.sel or zone != self.zone:
                if i != self.sel:
                    self.sfx.play('ui_move', 0.4, gap=0.05)
                self.sel = i
                self.zone = zone
                self.refresh()
            return True
        if ev == 'click':
            self.sel = i
            self.zone = zone
            self.activate(back=btn_ == 2)
            if self.alive():
                self.refresh()
            return True
        return False
