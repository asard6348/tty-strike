import os
import re
import sys

from ttyengine import ansi
from ttyengine.compositor import Compositor

from . import figtext as ft
from .config import cfg

COLOR_MODES = ['Auto', 'True color', '256 colors', '16 colors', 'None (ASCII art)']
CHARSETS = ['Unicode', 'Basic', 'ASCII', 'Blocks', 'Plain text']
UNICODE, BASIC, ASCII, BLOCKS, PLAIN = range(5)
CHARSET_ORDER = [UNICODE, BASIC, BLOCKS, PLAIN, ASCII]
RANK = {UNICODE: 3, BASIC: 2, PLAIN: 2, BLOCKS: 1, ASCII: 0}
BY_RANK = [ASCII, BLOCKS, BASIC, UNICODE]
PROBES = ('█▀▄▌▐', '─│┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬░▒▓·', '━┃┏┓╋╭╮╱╲▖▗▘▝▚▞▁▂▃■•●○◆◇▲⚑')
TRUE, C256, C16, NONE = 1, 2, 3, 4
RAMP = '@%#*+=-:.'
ART = {'glass': ':', 'strut': '+'}
RGB_RE = re.compile(r'(38|48);2;(\d+);(\d+);(\d+)')
NON_ASCII = re.compile('[^\x00-\x7f]')
PALETTE = [(0, 0, 0), (170, 0, 0), (0, 170, 0), (170, 85, 0), (0, 0, 170), (170, 0, 170), (0, 170, 170), (170, 170, 170),
           (85, 85, 85), (255, 85, 85), (85, 255, 85), (255, 255, 85), (85, 85, 255), (255, 85, 255), (85, 255, 255), (255, 255, 255)]

STATE = dict(color=TRUE, table=None, loose=None, installed=False, cache={}, notice='')
_orig_collapse = ansi.collapse_color
_orig_compose = Compositor.compose


def detect():
    ct = os.environ.get('COLORTERM', '').lower()
    term = os.environ.get('TERM', '').lower()
    if ct in ('truecolor', '24bit'):
        return TRUE
    if '256color' in term:
        return C256
    if term in ('linux', 'vt100', 'vt220', 'ansi', 'xterm', 'screen', 'cygwin', 'rxvt'):
        return C16
    return TRUE


def resolved_color():
    i = cfg['graphics'].get('color', 0)
    return detect() if i == 0 else i


def charset():
    if resolved_color() == NONE:
        return ASCII
    level = cfg['graphics'].get('charset', UNICODE)
    return level if level in RANK else UNICODE


def ascii_art():
    return charset() == ASCII


def legacy_console():
    if sys.platform != 'win32':
        return False
    try:
        import ctypes
        name = ctypes.create_unicode_buffer(64)
        ctypes.windll.user32.GetClassNameW(ctypes.windll.kernel32.GetConsoleWindow(), name, 64)
        return name.value == 'ConsoleWindowClass'
    except Exception:
        return False


def measure(terminal, text):
    try:
        terminal.stream.write('\r' + text)
        terminal.stream.flush()
        found = terminal.get_cursor(0.5)
    except Exception:
        return None
    return None if found is None else found[1]


def shows(terminal, symbols):
    try:
        symbols.encode(getattr(terminal.stream, 'encoding', None) or 'utf-8')
    except (UnicodeError, LookupError):
        return False
    if not terminal.is_a_tty:
        return True
    step = max(1, min(16, terminal.width - 1))
    for i in range(0, len(symbols), step):
        part = symbols[i:i + step]
        column = measure(terminal, part)
        if column is None:
            break
        if column != len(part):
            return False
    return True


def supported(terminal):
    name = os.environ.get('TERM', '').lower()
    limit = 3
    if name == 'dumb' or name.startswith('vt'):
        limit = 0
    elif name in ('linux', 'cons25') or legacy_console():
        limit = 2
    rank = 0
    with terminal.cbreak():
        while rank < limit and shows(terminal, PROBES[rank]):
            rank += 1
        if terminal.is_a_tty:
            terminal.stream.write('\r\x1b[2K')
            terminal.stream.flush()
    return rank


def check_symbols(terminal):
    try:
        rank = supported(terminal)
    except Exception:
        return
    if RANK[charset()] <= rank:
        return
    cfg['graphics']['charset'] = BY_RANK[rank]
    cfg.save()
    STATE['notice'] = 'Characters set to %s to suit this terminal (Settings > Graphics)' % CHARSETS[BY_RANK[rank]]


def ramp(f):
    return RAMP[max(0, min(len(RAMP) - 1, int((1.0 - f) * len(RAMP) / 0.75)))]


def to256(r, g, b):
    ri, gi, bi = (round(v / 255.0 * 5) for v in (r, g, b))
    cube = (16 + 36 * ri + 6 * gi + bi, tuple(0 if v == 0 else 55 + 40 * v for v in (ri, gi, bi)))
    lvl = round((r + g + b) / 3.0)
    gi2 = max(0, min(23, round((lvl - 8) / 10.0)))
    gray = (232 + gi2, (8 + 10 * gi2,) * 3)
    dist = lambda c: sum((a - b_) ** 2 for a, b_ in zip(c[1], (r, g, b)))
    return (cube if dist(cube) <= dist(gray) else gray)[0]


def to16(r, g, b, background):
    best, idx = None, 0
    top = 8 if background else 16
    for i in range(top):
        p = PALETTE[i]
        d = (p[0] - r) ** 2 + (p[1] - g) ** 2 + (p[2] - b) ** 2
        if best is None or d < best:
            best, idx = d, i
    return idx


def convert_rgb(m):
    kind, r, g, b = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
    key = (kind, r, g, b, STATE['color'])
    found = STATE['cache'].get(key)
    if found is None:
        if len(STATE['cache']) > 60000:
            STATE['cache'].clear()
        if STATE['color'] == C256:
            found = '%s;5;%d' % (kind, to256(r, g, b))
        else:
            i = to16(r, g, b, kind == '48')
            base = 30 if kind == '38' else 40
            found = str(base + i if i < 8 else base + 60 + i - 8)
        STATE['cache'][key] = found
    return found


def collapse(text):
    text = _orig_collapse(text)
    if STATE['color'] in (C256, C16) and '2;' in text:
        text = RGB_RE.sub(convert_rgb, text)
    return text


def table(level):
    t = {}
    heavy = {'━': '─', '┃': '│', '┏': '┌', '┓': '┐', '┗': '└', '┛': '┘', '┣': '├', '┫': '┤', '┳': '┬', '┻': '┴', '╋': '┼',
             '╭': '┌', '╮': '┐', '╯': '┘', '╰': '└', '╌': '─', '╍': '─', '┄': '─', '┅': '─', '┆': '│', '┇': '│',
             '▖': '▄', '▗': '▄', '▘': '▀', '▝': '▀', '▙': '█', '▛': '█', '▜': '█', '▟': '█', '▚': '▒', '▞': '▒',
             '▁': '_', '▂': '▄', '▃': '▄', '▅': '█', '▆': '█', '▇': '█', '▉': '█', '▊': '█', '▋': '▌', '▍': '▌', '▎': '▌', '▏': '▌',
             '\U0001f7a5': '+', '╱': '/', '╲': '\\', '▲': '^', '⚑': 'F', '■': '█', '▪': '·', '•': '·', '●': '█', '○': 'o', '◆': '+', '◇': '+'}
    if level in (BASIC, PLAIN):
        for k, v in heavy.items():
            t[ord(k)] = v
        return t
    ascii_map = {'█': '#', '▓': '%', '▒': '+', '░': '.', '▀': '"', '▄': '_', '▌': '[', '▐': ']', '·': '.', '─': '-', '│': '|', '═': '=', '║': '|',
                 '┌': '+', '┐': '+', '└': '+', '┘': '+', '├': '+', '┤': '+', '┬': '+', '┴': '+', '┼': '+',
                 '╔': '+', '╗': '+', '╚': '+', '╝': '+', '╠': '+', '╣': '+', '╦': '+', '╩': '+', '╬': '+'}
    if level == BLOCKS:
        for k in '█▀▄▌▐':
            del ascii_map[k]
    for k, v in heavy.items():
        t[ord(k)] = ascii_map.get(v, v)
    for k, v in ascii_map.items():
        t[ord(k)] = v
    t[0xa0] = ' '
    return t


def convert_chars(frame):
    t = STATE['table']
    if t is None:
        return frame
    frame = frame.translate(t)
    if STATE['loose'] and NON_ASCII.search(frame):
        frame = NON_ASCII.sub('?', frame)
    return frame


def compose(self, *args, **kwargs):
    frame = _orig_compose(self, *args, **kwargs)
    if frame and STATE['table'] is not None:
        return convert_chars(frame)
    return frame


def install():
    if STATE['installed']:
        return
    STATE['installed'] = True
    ansi.collapse_color = collapse
    Compositor.compose = compose


def apply(session):
    install()
    mode = resolved_color()
    STATE['color'] = mode
    level = charset()
    STATE['table'] = table(level) if level else None
    STATE['loose'] = level == ASCII
    ft.set_plain(level in (ASCII, PLAIN))
    STATE['cache'].clear()
    try:
        session.no_color = True if mode == NONE else None
        comp = session._compositor
        for name in ('emitted', 'coloring', 'stepped'):
            getattr(comp, name).clear()
        comp.invalidate()
    except Exception:
        pass
