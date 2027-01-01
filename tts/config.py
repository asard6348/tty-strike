import copy
import gzip
import json
import os
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------- PATHS
BASE = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE / 'config.json'
SAVE_DIR = BASE / 'saves'
MUSIC_DIR = BASE / 'music'
SLOTS = 3

# ---------------------------------------------------------------- DEFAULTS
RESERVED_KEYS = ('esc', 'enter', 'backspace', 'delete', '1', '2', '3')
MOUSE_BUTTONS = {'lmb': 0, 'mmb': 1, 'rmb': 2}
SANDBOX_ACTIONS = ('tool_fire', 'tool_alt', 'tool_next', 'tool_item', 'size_down', 'size_up', 'palette', 'camera', 'slowmo', 'god', 'cleanup')
SHARED_BINDS = ({'attack', 'tool_fire'}, {'parry', 'tool_alt'}, {'roster', 'palette'})

DEFAULTS = {
    'version': 4,
    'player': {'name': 'Operative'},
    'graphics': {
        'theme': 'ice', 'fps': 30, 'particles': 2, 'blood': 1, 'debris': 0, 'ground': 1, 'color': 0, 'charset': 0,
        'lighting': False, 'parallax': True, 'shake': True, 'tracers': True, 'trails': True,
        'damage_numbers': True, 'hud_minimal': False, 'crosshair': True,
    },
    'audio': {'master': 0.8, 'sfx': 1.0, 'music': 0.5},
    'controls': {
        'left': ['a', 'none'], 'right': ['d', 'none'], 'jump': ['w', 'space'], 'crouch': ['s', 'none'],
        'attack': ['f', 'lmb'], 'kick': ['c', 'mmb'], 'parry': ['l', 'rmb'], 'reload': ['r', 'none'],
        'use': ['e', 'none'], 'grenade': ['g', 'none'], 'drop': ['k', 'none'], 'swap': ['q', 'none'],
        'ragdoll': ['x', 'none'], 'aim_up': ['up', 'none'], 'aim_down': ['down', 'none'],
        'aim_left': ['left', 'none'], 'aim_right': ['right', 'none'],
        'tool_fire': ['f', 'lmb'], 'tool_alt': ['z', 'rmb'], 'tool_next': ['b', 'none'], 'tool_item': ['m', 'none'],
        'size_down': ['[', '-'], 'size_up': [']', '='], 'palette': ['tab', 'none'], 'roster': ['tab', 'none'], 'camera': ['v', 'none'],
        'slowmo': ['t', 'none'], 'god': ['h', 'none'], 'cleanup': ['n', 'none'],
    },
    'aim': {'aim': 2, 'cursor': 2},
    'gameplay': {
        'difficulty': 1, 'enemies': 1, 'friendly_fire': False, 'destruction': 2,
        'dismember': True, 'allies': 2, 'neutrals': 1, 'world_size': 1,
        'seed': '', 'permadeath': True, 'biome': 'random', 'fall_damage': True,
    },
    'sandbox': {'arena': 'random', 'god': False, 'seed': ''},
    'multiplayer': {'port': '7777', 'address': '127.0.0.1:7777', 'password': '', 'join_password': '', 'mode': 0},
    'singleplayer': {'mode': 'play'},
    'loadout': {'main': 'smg', 'side': 'pistol', 'melee': 'fists', 'grenades': 2},
    'records': {'waves': 0, 'tower_time': 0, 'demolition': 0, 'daily_date': '', 'daily_time': 0, 'duels': 0, 'bosses': 0},
    'stats': {
        'kills': 0, 'deaths': 0, 'levels': 0, 'best_depth': 0, 'shots': 0,
        'hits': 0, 'headshots': 0, 'limbs': 0, 'destroyed': 0, 'rescued': 0,
        'civ_killed': 0, 'playtime': 0.0, 'runs': 0, 'best_score': 0,
        'damage': 0, 'melee_kills': 0, 'explosions': 0,
    },
}

SPEEDS = [0.4, 0.65, 1.0, 1.5, 2.2]

THEMES = {
    'neon': {'accent': (0, 230, 255), 'alt': (255, 60, 200), 'sky': (6, 8, 20), 'sky2': (14, 10, 40),
             'dirt': (96, 62, 150), 'rock': (88, 100, 130), 'turf': (40, 255, 190), 'metal': (150, 170, 190),
             'hazard': (255, 200, 0), 'glass': (90, 220, 255), 'wood': (255, 140, 60), 'bed': (34, 36, 58),
             'far': (28, 26, 70)},
    'amber': {'accent': (255, 176, 0), 'alt': (255, 90, 30), 'sky': (10, 6, 2), 'sky2': (28, 14, 4),
              'dirt': (140, 86, 30), 'rock': (120, 100, 70), 'turf': (220, 190, 60), 'metal': (190, 170, 130),
              'hazard': (255, 230, 60), 'glass': (255, 210, 120), 'wood': (200, 110, 40), 'bed': (50, 34, 18),
              'far': (50, 30, 12)},
    'ice': {'accent': (160, 220, 255), 'alt': (120, 140, 255), 'sky': (4, 10, 22), 'sky2': (10, 24, 50),
            'dirt': (110, 150, 190), 'rock': (130, 150, 180), 'turf': (230, 245, 255), 'metal': (180, 200, 220),
            'hazard': (255, 220, 120), 'glass': (200, 240, 255), 'wood': (180, 150, 120), 'bed': (30, 40, 64),
            'far': (20, 36, 70)},
    'toxic': {'accent': (140, 255, 60), 'alt': (255, 230, 0), 'sky': (4, 12, 6), 'sky2': (10, 28, 12),
              'dirt': (70, 100, 50), 'rock': (90, 110, 90), 'turf': (170, 255, 60), 'metal': (150, 180, 150),
              'hazard': (255, 220, 0), 'glass': (140, 255, 160), 'wood': (170, 120, 60), 'bed': (22, 36, 24),
              'far': (18, 50, 26)},
    'crimson': {'accent': (255, 70, 80), 'alt': (255, 170, 60), 'sky': (14, 4, 6), 'sky2': (36, 8, 14),
                'dirt': (130, 50, 60), 'rock': (110, 80, 90), 'turf': (255, 100, 70), 'metal': (190, 150, 160),
                'hazard': (255, 210, 60), 'glass': (255, 150, 150), 'wood': (200, 120, 70), 'bed': (44, 18, 24),
                'far': (60, 14, 28)},
}
THEME_ORDER = list(THEMES)
BIOMES = ['random', 'neon', 'amber', 'ice', 'toxic', 'crimson']

# ---------------------------------------------------------------- CONFIG IO
def _merge(base, extra):
    for k, v in extra.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _merge(base[k], v)
        elif k in base:
            base[k] = v
    return base


def may_share(a, b):
    return {a, b} in SHARED_BINDS


def _upgrade_controls(saved):
    old = saved.get('controls')
    if not isinstance(old, dict):
        return
    mouse = {'attack': 'lmb', 'kick': 'mmb', 'parry': 'rmb'}
    for action, binds in old.items():
        binds = (list(binds) + ['none', 'none'])[:2]
        if binds[1] == 'none':
            binds[1] = mouse.get(action, 'none')
        old[action] = binds
    for action, binds in DEFAULTS['controls'].items():
        if action not in old:
            taken = {k for a, lst in old.items() if not may_share(a, action) for k in lst}
            old[action] = ['none' if k in taken else k for k in binds]


class Config:
    def __init__(self):
        self.data = copy.deepcopy(DEFAULTS)
        self.loaded = False
        self.load()

    def load(self):
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                saved = json.load(f)
            version = saved.get('version', 1)
            if version < 3:
                saved.pop('controls', None)
            elif version < 4:
                _upgrade_controls(saved)
            saved['version'] = DEFAULTS['version']
            _merge(self.data, saved)
            self.loaded = True
        except (OSError, ValueError):
            self.loaded = False

    def save(self):
        try:
            tmp = str(CONFIG_PATH) + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, indent=2)
            os.replace(tmp, CONFIG_PATH)
            return True
        except OSError:
            return False

    def __getitem__(self, key):
        return self.data[key]

    def binds(self, action):
        return (list(self.data['controls'][action]) + ['none', 'none'])[:2]

    def label(self, action):
        return '/'.join(k.upper() for k in self.binds(action) if k != 'none') or 'NONE'

    def bind(self, action, slot, key):
        controls = self.data['controls']
        if key != 'none':
            for other, lst in controls.items():
                if other != action and not may_share(action, other):
                    lst[:] = ['none' if k == key else k for k in lst]
        binds = self.binds(action)
        binds = ['none' if k == key else k for k in binds]
        binds[slot] = key
        controls[action][:] = binds

    def held(self, inp, action, mouse=True, skip=()):
        return any(mouse and inp.mouseheld(MOUSE_BUTTONS[k]) if k in MOUSE_BUTTONS else inp.held(k)
                   for k in self.binds(action) if k != 'none' and k not in skip)

    def pressed(self, keys, clicked, action, mouse=True, skip=()):
        return any(mouse and clicked.get(MOUSE_BUTTONS[k], False) if k in MOUSE_BUTTONS else k in keys
                   for k in self.binds(action) if k != 'none' and k not in skip)

    def reset(self, section):
        self.data[section] = copy.deepcopy(DEFAULTS[section])

    def stat(self, key, amount=1):
        s = self.data['stats']
        s[key] = s.get(key, 0) + amount

    @property
    def theme(self):
        return THEMES.get(self.data['graphics']['theme'], THEMES['ice'])


cfg = Config()

# ---------------------------------------------------------------- SAVE SLOTS
def slot_path(index, kind='run'):
    return SAVE_DIR / ('%s%d.json.gz' % (kind, index))


def save_slot(index, payload, kind='run'):
    try:
        SAVE_DIR.mkdir(parents=True, exist_ok=True)
        payload = dict(payload)
        payload['saved_at'] = time.time()
        tmp = str(slot_path(index, kind)) + '.tmp'
        with gzip.open(tmp, 'wt', encoding='utf-8') as f:
            json.dump(payload, f, separators=(',', ':'))
        os.replace(tmp, slot_path(index, kind))
        return True
    except OSError:
        return False


def load_slot(index, kind='run'):
    try:
        with gzip.open(slot_path(index, kind), 'rt', encoding='utf-8') as f:
            d = json.load(f)
        # saves from before the 2-cell-pixel redesign used another texture/coordinate format
        if not isinstance(d, dict) or d.get('version', 1) < 2:
            return None
        return d
    except (OSError, ValueError, EOFError):
        return None


def delete_slot(index, kind='run'):
    try:
        os.remove(slot_path(index, kind))
    except OSError:
        pass


def slot_meta(index, kind='run'):
    data = load_slot(index, kind)
    if not data:
        return None
    return {**data.get('meta', {'depth': 1, 'name': '?'}), 'saved_at': data.get('saved_at', 0)}
