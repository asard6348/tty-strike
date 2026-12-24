from functools import lru_cache

from ttyengine.figlet import Figlet

XL = 'delta_corps_priest_1'
L = 'ansi_regular'
M = 'pagga'
S = 'mini'
PLAIN = 'plain'
TIERS = (XL, L, M, S)
TITLE = L
BODY = M
COMPACT = S
FILLER = {M: '\u2591'}
UPPER = (XL,)


def configure(rows):
    global TITLE, BODY, COMPACT
    TITLE = L if rows >= 75 else M
    BODY = S
    COMPACT = S


_SUBS = str.maketrans({'\u25c0': '<', '\u25b6': '>', '\u00b7': '.', '\u25c6': '*', '\u2665': '', '\u2014': '-', '\u2013': '-',
                       '\u2026': '...', '\u25cf': 'o', '\u258c': '', '\u2588': '', '\u2591': '', '\u2692': '', '\u2713': 'v',
                       '\u2699': '*', '\u2691': 'F', '\u25b2': '^', '\u25a0': '#', '\u25ba': '>', '\u25c4': '<', '\u2022': '*',
                       '\u00a0': ' ', '\t': ' '})
_figs = {}
_plain_only = False


def plain_only():
    return _plain_only


def set_plain(flag):
    global _plain_only
    if flag != _plain_only:
        _plain_only = flag
        height.cache_clear()
        rows.cache_clear()


def _fig(font):
    f = _figs.get(font)
    if f is None:
        f = _figs[font] = Figlet(font=font, width=100000)
    return f


@lru_cache(maxsize=None)
def height(font=None):
    return len(_raw('Ag', font or BODY))


_G = {
    'A': '.#.|#.#|###|#.#', 'B': '##.|###|#.#|###', 'C': '.##|#..|#..|.##', 'D': '##.|#.#|#.#|##.',
    'E': '###|##.|#..|###', 'F': '###|##.|#..|#..', 'G': '.##|#..|#.#|.##', 'H': '#.#|###|#.#|#.#',
    'I': '###|.#.|.#.|###', 'J': '..#|..#|#.#|.#.', 'K': '#.#|##.|#.#|#.#', 'L': '#..|#..|#..|###',
    'M': '###|###|#.#|#.#', 'N': '##.|#.#|#.#|#.#', 'O': '.#.|#.#|#.#|.#.', 'P': '##.|#.#|##.|#..',
    'Q': '.#.|#.#|###|..#', 'R': '##.|#.#|##.|#.#', 'S': '.##|##.|.##|##.', 'T': '###|.#.|.#.|.#.',
    'U': '#.#|#.#|#.#|###', 'V': '#.#|#.#|#.#|.#.', 'W': '#.#|#.#|###|###', 'X': '#.#|.#.|.#.|#.#',
    'Y': '#.#|.#.|.#.|.#.', 'Z': '###|..#|#..|###',
    '0': '###|#.#|#.#|###', '1': '.#.|##.|.#.|###', '2': '##.|..#|.#.|###', '3': '##.|.##|..#|##.',
    '4': '#.#|###|..#|..#', '5': '###|##.|..#|##.', '6': '.##|##.|#.#|.#.', '7': '###|..#|.#.|.#.',
    '8': '###|#.#|###|###', '9': '###|###|..#|##.',
    '.': '.|.|.|#', ',': '.|.|#|#', ':': '.|#|.|#', ';': '#|.|#|#', '!': '#|#|.|#', "'": '#|#|.|.',
    '"': '#.#|#.#|...|...', '-': '...|###|...|...', '+': '...|.#.|###|.#.', '=': '###|...|###|...',
    '/': '..#|..#|#..|#..', '\\': '#..|#..|..#|..#', '%': '#.#|..#|#..|#.#', '[': '##|#.|#.|##', ']': '##|.#|.#|##',
    '(': '.#|#.|#.|.#', ')': '#.|.#|.#|#.', '*': '#.#|.#.|#.#|...', '<': '.#|#.|#.|.#', '>': '#.|.#|.#|#.',
    '_': '...|...|...|###', '#': '#.#|###|#.#|###', '?': '##.|..#|.#.|.#.', '^': '.#.|#.#|...|...',
    '|': '#|#|#|#', '~': '...|.##|##.|...', '&': '.#.|##.|#.#|.##', '@': '###|#.#|##.|.##', '$': '.##|##.|.##|##.',
    '{': '.##|.#.|##.|.##', '}': '##.|.#.|.##|##.', '`': '#.|.#|..|..',
    ' ': '..|..|..|..',
}
_GLY = {k: [r.replace('.', ' ') for r in v.split('|')] for k, v in _G.items()}
_HALF = {(0, 0): ' ', (1, 0): '\u2580', (0, 1): '\u2584', (1, 1): '\u2588'}


def _mini(line):
    cols = []
    for ch in line:
        g = _GLY.get(ch.upper()) or _GLY['?']
        cols.append(g)
    out = ['', '']
    for g in cols:
        for r in range(2):
            top, bot = g[r * 2], g[r * 2 + 1]
            out[r] += ''.join(_HALF[(1 if a == '#' else 0, 1 if b == '#' else 0)] for a, b in zip(top, bot)) + ' '
    return [o.rstrip() for o in out]


def _raw(line, font):
    if font == PLAIN or _plain_only:
        return [line]
    if font == S:
        return _mini(line)
    if font in UPPER:
        line = line.upper()
    out = _fig(font).renderText(line).split('\n')
    fill = FILLER.get(font)
    if fill:
        out = [r.replace(fill, ' ') for r in out]
    while len(out) > 1 and not out[-1].strip():
        out.pop()
    return out


@lru_cache(maxsize=8192)
def rows(text, font=None):
    font = font or BODY
    text = str(text).translate(_SUBS)
    h = None
    blocks = []
    for line in text.split('\n'):
        r = _raw(line, font) if line.strip() else []
        if h is None:
            h = len(_raw('Ag', font))
        r = (r + [''] * h)[:h] if r else [''] * h
        blocks.append(r)
    out = []
    for i, b in enumerate(blocks):
        if i:
            out.append('')
        out.extend(b)
    w = max((len(r) for r in out), default=0)
    return tuple(r.ljust(w) for r in out)


def gap(font=None):
    font = font or BODY
    if font == PLAIN or _plain_only:
        return 0
    return 2 if font in (XL, L) else 1


def block(text, font=None):
    return '\n'.join(rows(text, font))


def width(text, font=None):
    r = rows(text, font)
    return len(r[0]) if r else 0


def beside(left, right, total, font=None, gap=2):
    font = font or BODY
    a, b = rows(left, font), rows(right, font)
    mid = max(gap, total - len(a[0]) - len(b[0]))
    return '\n'.join(x + ' ' * mid + y for x, y in zip(a, b))


def wrap(text, limit, font=None):
    font = font or BODY
    words = str(text).split()
    lines, cur = [], ''
    for w in words:
        trial = (cur + ' ' + w).strip()
        if cur and width(trial, font) > limit:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines or ['']


def fit(text, limit, fonts=TIERS):
    for f in fonts:
        if width(text, f) <= limit:
            return f
    return fonts[-1]
