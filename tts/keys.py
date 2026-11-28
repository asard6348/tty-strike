import ctypes
import glob
import os
import sys

SHIFT = frozenset(('shift', 'left shift', 'right shift'))
BLOCK = frozenset(('ctrl', 'left ctrl', 'right ctrl', 'alt', 'left alt', 'right alt', 'alt gr',
                   'windows', 'left windows', 'right windows'))
SHIFTED = dict(zip('`1234567890-=[]\\;\',./', '~!@#$%^&*()_+{}|:"<>?'))


class Key(str):
    char = ''


def make_probe():
    if sys.platform == 'win32':
        get = ctypes.windll.user32.GetKeyState
        return lambda: bool(get(0x14) & 1)
    if sys.platform == 'darwin':
        lib = ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
        lib.CGEventSourceFlagsState.restype = ctypes.c_uint64
        lib.CGEventSourceFlagsState.argtypes = [ctypes.c_int32]
        return lambda: bool(lib.CGEventSourceFlagsState(0) & 0x10000)
    paths = glob.glob('/sys/class/leds/*capslock/brightness')
    if not paths:
        return None

    def read():
        for path in paths:
            with open(path) as f:
                if f.read().strip() not in ('', '0'):
                    return True
        return False
    return read


PROBE = []


def os_caps():
    if not PROBE:
        try:
            remote = os.environ.get('SSH_CONNECTION') or os.environ.get('SSH_TTY')
            PROBE.append(None if remote else make_probe())
        except Exception:
            PROBE.append(None)
    if PROBE[0] is None:
        return None
    try:
        return PROBE[0]()
    except Exception:
        return None


def text_of(k):
    ch = getattr(k, 'char', None)
    if ch is not None:
        return ch
    if k == 'space':
        return ' '
    return k if len(k) == 1 and k.isprintable() else ''


class Keyboard:
    def __init__(self):
        self.shift = 0
        self.block = 0
        self.toggle = False

    def track(self, name, press):
        step = 1 if press else -1
        if name in SHIFT:
            self.shift = max(0, self.shift + step)
        elif name in BLOCK:
            self.block = max(0, self.block + step)
        elif name == 'caps lock' and press:
            self.toggle = not self.toggle

    def sync(self, held):
        if not SHIFT & held:
            self.shift = 0
        if not BLOCK & held:
            self.block = 0

    def caps(self):
        state = os_caps()
        return self.toggle if state is None else state

    def char(self, name):
        if self.block:
            return ''
        if name == 'space':
            return ' '
        if len(name) != 1 or not name.isprintable():
            return ''
        if name.isalpha():
            out = name.upper() if (self.shift > 0) != self.caps() else name.lower()
            return out if len(out) == 1 else name
        return SHIFTED.get(name, name) if self.shift else name

    def make(self, name):
        key = Key(name)
        key.char = self.char(name)
        return key
