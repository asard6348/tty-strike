import math
import os
import shutil
import sys
import random
import threading
import time
from array import array

from .config import cfg, MUSIC_DIR

# ---------------------------------------------------------------- SYNTH HELPERS
def sweep(f0, f1, dur, steps=7):
    return [(f0 + (f1 - f0) * i / (steps - 1), dur / steps) for i in range(steps)]


def L(notes, wave='square', vol=0.3, beat=1.0, at=0.0, fade=False, atk=0.002, rel=0.015):
    return dict(notes=notes, wave=wave, vol=vol, beat=beat, at=at, fade=fade, atk=atk, rel=rel)


def burst(dur, vol=0.4, at=0.0, fade=True):
    return L([(60, dur)], 'noise', vol, 1.0, at, fade)


def crack(dur=0.05, vol=0.4, at=0.0):
    return L([(90, dur)], 'noise', vol, 1.0, at, True, 0.001, 0.01)


# ---------------------------------------------------------------- EFFECT TABLE
SFX = {
    'ui_move': [L(sweep(1500, 2300, 0.035, 3), 'sine', 0.2), L(sweep(750, 1150, 0.035, 3), 'square', 0.05)],
    'ui_select': [L(sweep(520, 1560, 0.09, 6), 'square', 0.14), L(sweep(1040, 2090, 0.1, 6), 'sine', 0.18, at=0.05), crack(0.012, 0.1)],
    'ui_back': [L(sweep(1300, 420, 0.11, 6), 'square', 0.12), L(sweep(650, 210, 0.12, 6), 'sine', 0.18)],
    'hit_mark': [L([(2400, 0.018), (3200, 0.022)], 'sine', 0.3), crack(0.012, 0.15)],
    'kill_mark': [L(sweep(1600, 3400, 0.07, 5), 'square', 0.12), L('A6 E7', 'sine', 0.22, 0.05, at=0.05)],
    'hurt': [L(sweep(190, 55, 0.18, 6), 'triangle', 0.4), L(sweep(900, 200, 0.12, 5), 'noise', 0.18, fade=True)],
    'banner': [L(sweep(120, 980, 0.35, 14), 'saw', 0.1), L(sweep(240, 1960, 0.35, 14), 'sine', 0.14), L('D6 A6', 'triangle', 0.16, 0.09, at=0.34)],
    'ui_deny': [L('A3 F3', 'saw', 0.18, 0.07)],
    'ui_tick': [L([(1400, 0.012)], 'square', 0.1)],
    'ui_open': [L(sweep(300, 900, 0.16, 6), 'triangle', 0.18), L(sweep(600, 1800, 0.16, 6), 'square', 0.05)],
    'ui_start': [L('C4 E4 G4 C5 E5 G5 C6', 'square', 0.2, 0.06), L('C3 G3 C4', 'saw', 0.1, 0.18)],
    'shot_pistol': [crack(0.045, 0.45), L(sweep(1500, 320, 0.09, 7), 'square', 0.3)],
    'shot_magnum': [crack(0.12, 0.6), L(sweep(900, 110, 0.22, 9), 'square', 0.4), burst(0.2, 0.25, 0.01)],
    'shot_smg': [crack(0.035, 0.38), L(sweep(1300, 420, 0.06, 5), 'square', 0.22)],
    'shot_rifle': [crack(0.06, 0.45), L(sweep(1000, 240, 0.1, 7), 'saw', 0.26)],
    'shot_shotgun': [crack(0.2, 0.7), L(sweep(500, 70, 0.25, 9), 'square', 0.35), burst(0.3, 0.3, 0.02)],
    'shot_sniper': [crack(0.1, 0.65), L(sweep(2200, 90, 0.4, 12), 'saw', 0.32), burst(0.45, 0.22, 0.03)],
    'shot_plasma': [L(sweep(300, 1900, 0.1, 8), 'saw', 0.22), L(sweep(1800, 500, 0.1, 6), 'square', 0.18, at=0.04)],
    'shot_rail': [L(sweep(150, 2600, 0.18, 12), 'saw', 0.3), crack(0.14, 0.55, 0.16), L(sweep(2400, 60, 0.5, 12), 'triangle', 0.3, at=0.16)],
    'shot_arc': [L(sweep(2000, 400, 0.2, 10), 'square', 0.22), L(sweep(500, 2400, 0.2, 10), 'saw', 0.14), crack(0.2, 0.2)],
    'shot_rocket': [burst(0.5, 0.45), L(sweep(260, 70, 0.4, 8), 'saw', 0.3)],
    'shot_launcher': [L(sweep(420, 90, 0.2, 7), 'square', 0.32), burst(0.12, 0.3)],
    'shot_flame': [burst(0.12, 0.28), L(sweep(180, 110, 0.12, 4), 'saw', 0.12)],
    'throw': [L(sweep(300, 700, 0.1, 5), 'triangle', 0.18), burst(0.06, 0.1)],
    'grenade_bounce': [L(sweep(900, 400, 0.05, 3), 'triangle', 0.18), crack(0.03, 0.18)],
    'mine_arm': [L('A5 A5', 'square', 0.12, 0.08)],
    'beep': [L([(1800, 0.05)], 'square', 0.14)],
    'empty': [L([(220, 0.025), (0, 0.02), (180, 0.02)], 'square', 0.18)],
    'reload': [L([(500, 0.03), (0, 0.05), (900, 0.04), (0, 0.12), (320, 0.05)], 'square', 0.16), crack(0.02, 0.18, 0.08)],
    'reload_done': [L([(300, 0.04), (700, 0.05)], 'square', 0.16), crack(0.03, 0.2)],
    'punch': [crack(0.07, 0.5), L(sweep(240, 70, 0.1, 5), 'square', 0.28)],
    'kick': [crack(0.1, 0.55), L(sweep(180, 50, 0.14, 6), 'square', 0.3)],
    'whoosh': [L(sweep(200, 700, 0.12, 6), 'noise', 0.1, fade=True)],
    'slash': [L(sweep(1500, 3200, 0.1, 6), 'noise', 0.14, fade=True), L(sweep(2400, 900, 0.1, 5), 'saw', 0.08)],
    'maul': [L(sweep(160, 40, 0.3, 8), 'square', 0.4), burst(0.3, 0.45), L(sweep(90, 30, 0.4, 6), 'triangle', 0.4)],
    'zap': [L(sweep(1800, 600, 0.12, 8), 'saw', 0.2), crack(0.1, 0.25)],
    'hit_flesh': [crack(0.06, 0.4), L(sweep(220, 80, 0.12, 5), 'triangle', 0.3), L(sweep(120, 60, 0.15, 4), 'noise', 0.15, fade=True)],
    'hit_head': [crack(0.05, 0.55), L(sweep(520, 120, 0.1, 5), 'square', 0.28)],
    'hit_metal': [L(sweep(2600, 1800, 0.12, 4), 'triangle', 0.2, fade=True), crack(0.03, 0.3)],
    'hit_rock': [crack(0.1, 0.5), L(sweep(260, 90, 0.12, 4), 'square', 0.2)],
    'hit_dirt': [burst(0.09, 0.3)],
    'hit_glass': [L(sweep(3200, 2200, 0.1, 4), 'triangle', 0.22, fade=True), crack(0.06, 0.2)],
    'glass_break': [L(sweep(3400, 1500, 0.35, 12), 'noise', 0.3, fade=True), L('E7 C7 G6 D7', 'triangle', 0.1, 0.04)],
    'wood_break': [crack(0.12, 0.55), L(sweep(300, 120, 0.15, 5), 'saw', 0.2), burst(0.18, 0.2, 0.03)],
    'crate_break': [crack(0.15, 0.55), burst(0.25, 0.35), L(sweep(240, 90, 0.2, 5), 'square', 0.2)],
    'limb': [crack(0.08, 0.55), L(sweep(180, 40, 0.18, 6), 'square', 0.4), burst(0.2, 0.25)],
    'gib': [burst(0.35, 0.5), L(sweep(150, 30, 0.4, 8), 'square', 0.4), crack(0.1, 0.5)],
    'death': [L(sweep(520, 90, 0.5, 10), 'saw', 0.2), burst(0.2, 0.2, 0.05)],
    'death_robot': [L(sweep(1200, 60, 0.6, 14), 'saw', 0.25), burst(0.3, 0.35), L(sweep(3000, 500, 0.2, 5), 'square', 0.1)],
    'scream': [L(sweep(700, 1300, 0.25, 8), 'saw', 0.14), L(sweep(1300, 400, 0.3, 8), 'saw', 0.12, at=0.25)],
    'thud': [L(sweep(110, 40, 0.14, 5), 'triangle', 0.35), burst(0.06, 0.15)],
    'land': [L(sweep(140, 60, 0.08, 4), 'triangle', 0.22)],
    'jump': [L(sweep(250, 520, 0.09, 4), 'triangle', 0.15)],
    'slide': [L(sweep(900, 300, 0.25, 8), 'noise', 0.1, fade=True)],
    'step': [L([(120, 0.025)], 'noise', 0.07, fade=True)],
    'pickup': [L('C6 E6 G6', 'square', 0.14, 0.04)],
    'pickup_weapon': [L('G4 C5 E5 G5', 'square', 0.15, 0.04), crack(0.03, 0.15)],
    'medkit': [L('E5 G5 B5 E6', 'triangle', 0.2, 0.06), L('E4 G4 B4', 'sine', 0.12, 0.06)],
    'armor': [L('C4 G4 C5', 'saw', 0.14, 0.06)],
    'parry': [L(sweep(3000, 2000, 0.15, 5), 'triangle', 0.28, fade=True), crack(0.04, 0.4), L('E7', 'square', 0.12, 0.05)],
    'parry_perfect': [L(sweep(3600, 1800, 0.3, 8), 'triangle', 0.3, fade=True), crack(0.06, 0.5), L('C7 E7 G7 C8', 'square', 0.15, 0.04, at=0.03)],
    'block': [L(sweep(1200, 800, 0.1, 4), 'triangle', 0.22, fade=True), crack(0.03, 0.3)],
    'explosion_small': [burst(0.5, 0.65), L(sweep(180, 40, 0.5, 10), 'square', 0.4), crack(0.1, 0.5)],
    'explosion': [burst(0.9, 0.75), L(sweep(140, 28, 0.9, 14), 'square', 0.45), L(sweep(80, 25, 1.0, 10), 'triangle', 0.4), crack(0.15, 0.6)],
    'explosion_big': [burst(1.5, 0.85), L(sweep(110, 22, 1.5, 18), 'square', 0.5), L(sweep(60, 20, 1.6, 12), 'triangle', 0.5), crack(0.2, 0.7)],
    'collapse': [burst(0.7, 0.4), L(sweep(90, 35, 0.7, 8), 'triangle', 0.3)],
    'debris': [crack(0.05, 0.25), L(sweep(180, 80, 0.07, 3), 'square', 0.12)],
    'fire': [burst(0.25, 0.12), L(sweep(140, 90, 0.2, 4), 'noise', 0.1, fade=True)],
    'spark': [L(sweep(3000, 1200, 0.06, 3), 'noise', 0.08, fade=True)],
    'electric': [L(sweep(2200, 500, 0.15, 8), 'saw', 0.14), crack(0.08, 0.2)],
    'door': [L(sweep(200, 120, 0.25, 6), 'saw', 0.12), crack(0.05, 0.2, 0.2)],
    'alarm': [L('A5 E5 A5 E5', 'square', 0.14, 0.12)],
    'alert': [L('B5 E6', 'square', 0.12, 0.05)],
    'ragdoll': [L(sweep(300, 80, 0.2, 6), 'triangle', 0.18)],
    'rescue': [L('C5 E5 G5 C6 E6', 'square', 0.16, 0.06), L('C4 G4 C5', 'triangle', 0.14, 0.12)],
    'level_clear': [L('C5 E5 G5 C6 G5 C6 E6 G6', 'square', 0.18, 0.09), L('C3 C3 G3 C4', 'saw', 0.1, 0.22)],
    'game_over': [L('E4 D4 C4 B3 A3 G3 E3', 'saw', 0.2, 0.2), L('A2 E2 A1', 'triangle', 0.3, 0.5)],
    'kill': [L('G6 C7', 'square', 0.1, 0.03)],
    'crit': [L('C7 G7', 'square', 0.12, 0.03)],
    'heal_tick': [L([(900, 0.03)], 'sine', 0.1)],
    'spawn': [L(sweep(200, 1200, 0.2, 8), 'saw', 0.1), L(sweep(1200, 200, 0.2, 8), 'triangle', 0.08, at=0.2)],
    'tool': [L([(1200, 0.02), (1600, 0.02)], 'square', 0.1)],
    'save': [L('C5 G5 C6', 'triangle', 0.16, 0.07)],
}


LOUD = {
    'explosion_big': 1.0, 'explosion': 0.95, 'explosion_small': 0.82, 'shot_rail': 0.8, 'shot_sniper': 0.8, 'shot_shotgun': 0.78,
    'shot_rocket': 0.75, 'shot_magnum': 0.72, 'maul': 0.75, 'gib': 0.7, 'collapse': 0.68, 'limb': 0.62, 'parry_perfect': 0.68,
    'shot_rifle': 0.56, 'shot_pistol': 0.52, 'shot_smg': 0.46, 'shot_plasma': 0.5, 'shot_arc': 0.52, 'shot_launcher': 0.6,
    'shot_flame': 0.3, 'crate_break': 0.62, 'wood_break': 0.6, 'glass_break': 0.55, 'thud': 0.52, 'kick': 0.55, 'punch': 0.5,
    'hit_flesh': 0.48, 'hit_head': 0.55, 'hit_metal': 0.45, 'hit_rock': 0.42, 'hit_dirt': 0.3, 'hit_glass': 0.38, 'death': 0.45,
    'death_robot': 0.55, 'scream': 0.32, 'hurt': 0.6, 'level_clear': 0.6, 'game_over': 0.65, 'rescue': 0.5, 'medkit': 0.45,
    'pickup': 0.34, 'pickup_weapon': 0.4, 'armor': 0.42, 'reload': 0.34, 'reload_done': 0.36, 'empty': 0.3, 'jump': 0.2,
    'land': 0.26, 'step': 0.1, 'slide': 0.2, 'whoosh': 0.2, 'slash': 0.32, 'debris': 0.24, 'fire': 0.16, 'spark': 0.12,
    'ui_move': 0.22, 'ui_tick': 0.18, 'ui_select': 0.36, 'ui_back': 0.3, 'ui_deny': 0.34, 'ui_open': 0.3, 'ui_start': 0.46,
    'hit_mark': 0.3, 'kill_mark': 0.4, 'kill': 0.3, 'crit': 0.32, 'banner': 0.42, 'alarm': 0.4, 'alert': 0.32, 'beep': 0.24,
    'throw': 0.28, 'grenade_bounce': 0.26, 'mine_arm': 0.26, 'zap': 0.45, 'parry': 0.55, 'block': 0.42, 'electric': 0.34, 'door': 0.36,
    'ragdoll': 0.26, 'heal_tick': 0.16, 'spawn': 0.3, 'tool': 0.18, 'save': 0.34,
}
TAIL = {'explosion_big': 0.13, 'explosion': 0.11, 'explosion_small': 0.085, 'shot_rail': 0.09, 'shot_sniper': 0.11, 'shot_shotgun': 0.075,
        'shot_magnum': 0.075, 'shot_rocket': 0.09, 'maul': 0.08, 'collapse': 0.12, 'parry_perfect': 0.07, 'kill_mark': 0.06,
        'ui_start': 0.09, 'ui_select': 0.045, 'banner': 0.12, 'level_clear': 0.11}


class Sfx:
    def __init__(self, session):
        self.mixer = getattr(session, 'sound', None)
        self.cache = {}
        self.last = {}
        self.tap = None
        self.enabled = self.mixer is not None

    def _build(self, name):
        layers = SFX.get(name)
        if not layers or not self.mixer:
            return None
        rate = self.mixer.rate
        total = max(int((lay['at'] + sum(d for _, d in self._notes(lay)) * lay['beat']) * rate) for lay in layers) + 8
        out = array('i', bytes(4 * total))
        for lay in layers:
            snd = self.mixer.melody(lay['notes'], lay['wave'], lay['vol'], lay['beat'], lay['atk'], lay['rel'], progressive=False)
            data = snd.left
            n = len(data)
            off = int(lay['at'] * rate)
            if lay['fade']:
                for i in range(n):
                    out[off + i] += int(data[i] * (1.0 - i / n))
            else:
                for i in range(n):
                    out[off + i] += data[i]
        delay = TAIL.get(name)
        if delay:
            step = int(delay * rate)
            dry = out
            out = array('i', dry) + array('i', bytes(4 * step * 3))
            for echo, gain in ((1, 0.3), (2, 0.14), (3, 0.06)):
                off = step * echo
                for i in range(len(dry)):
                    out[off + i] += int(dry[i] * gain)
        peak = max(1, max(max(out), -min(out)))
        drive = 1.5 / peak
        top = LOUD.get(name, 0.45) * 31000.0 / math.tanh(1.5)
        mixed = array('h', (int(math.tanh(v * drive) * top) for v in out))
        from ttyengine.sound import Sound
        return Sound(mixed, None, rate)

    @staticmethod
    def _notes(lay):
        notes = lay['notes']
        if isinstance(notes, str):
            return [(n, 1.0) for n in notes.split()]
        return notes

    def get(self, name):
        snd = self.cache.get(name)
        if snd is None and name not in self.cache:
            try:
                snd = self.cache[name] = self._build(name)
            except Exception:
                snd = self.cache[name] = None
        return snd

    def play(self, name, volume=1.0, pan=0.0, at=None, pitch=None, gap=0.03):
        if not self.enabled:
            return None
        now = time.perf_counter()
        if now - self.last.get(name, 0) < gap:
            return None
        self.last[name] = now
        if self.tap is not None:
            self.tap(name, volume, at)
        snd = self.get(name)
        if snd is None:
            return None
        vol = cfg['audio']['master'] * cfg['audio']['sfx'] * volume
        if vol <= 0.001:
            return None
        if pitch is None:
            pitch = random.uniform(-0.6, 0.6)
        try:
            return self.mixer.play(snd, volume=vol, pan=pan, at=at, pitch=pitch)
        except Exception:
            return None

    def warm(self, names):
        for n in names:
            self.get(n)


# ---------------------------------------------------------------- MUSIC
AUDIO_EXT = ('.wav', '.mp3', '.ogg', '.flac', '.m4a', '.opus', '.aac')
CATEGORIES = ('menu', 'game', 'combat', 'sandbox', 'gameover', 'victory')


def unpack_music():
    bundle = getattr(sys, '_MEIPASS', None)
    if bundle is None or MUSIC_DIR.exists():
        return
    part = MUSIC_DIR.with_name('music.part')
    try:
        shutil.rmtree(part, ignore_errors=True)
        shutil.copytree(os.path.join(bundle, 'music'), part)
        part.rename(MUSIC_DIR)
    except OSError:
        shutil.rmtree(part, ignore_errors=True)


class Music:
    def __init__(self, session):
        self.mixer = getattr(session, 'sound', None)
        self.voice = None
        self.want = None
        self.playing = None
        self.files = {}
        self.error = ''
        self.token = 0
        self.scan()

    def scan(self):
        self.files = {c: [] for c in CATEGORIES}
        self.files['misc'] = []
        unpack_music()
        try:
            MUSIC_DIR.mkdir(parents=True, exist_ok=True)
            names = sorted(p for p in MUSIC_DIR.iterdir() if p.suffix.lower() in AUDIO_EXT)
        except OSError:
            names = []
        for p in names:
            stem = p.stem.lower()
            for c in sorted(CATEGORIES, key=len, reverse=True):
                if stem.startswith(c):
                    self.files[c].append(p)
                    break
            else:
                self.files['misc'].append(p)
        return self.count

    @property
    def count(self):
        return sum(len(v) for v in self.files.values())

    def decoders(self):
        try:
            from ttyengine import sound as s
            return s.decoders()
        except Exception:
            return ()

    def pick(self, kind):
        pool = self.files.get(kind) or []
        if not pool and kind in ('combat', 'sandbox'):
            pool = self.files.get('game') or []
        if not pool and kind in ('gameover', 'victory'):
            return None
        if not pool:
            pool = self.files['misc']
        if not pool:
            return None
        if self.playing in pool and len(pool) > 1:
            pool = [p for p in pool if p != self.playing]
        return random.choice(pool)

    def volume(self):
        return cfg['audio']['master'] * cfg['audio']['music']

    def play(self, kind, fade=1.2):
        if not self.mixer or kind == self.want:
            return
        self.want = kind
        path = self.pick(kind)
        self.token += 1
        token = self.token
        old, self.voice = self.voice, None
        if old is not None:
            try:
                old.kill(fade=fade)
            except Exception:
                pass
        self.playing = None
        if path is None:
            return
        def work():
            try:
                snd = self.mixer.load(path)
            except Exception as e:
                self.error = '%s: %s' % (path.name, str(e)[:60])
                return
            if token != self.token:
                return
            try:
                several = len(self.files.get(kind) or []) > 1
                self.voice = self.mixer.play(snd, volume=self.volume(), loop=not several, fade=fade,
                                             on_end=(lambda: self._next(kind, token)) if several else None)
                self.playing = path
                self.error = ''
            except Exception as e:
                self.error = str(e)[:60]
        threading.Thread(target=work, daemon=True).start()

    def _next(self, kind, token):
        if token == self.token and self.want == kind:
            self.want = None
            self.play(kind, 0.5)

    def restart(self, kind):
        self.want = None
        self.play(kind)

    def refresh_volume(self):
        if self.voice is not None:
            try:
                self.voice.volume = self.volume()
            except Exception:
                pass

    def stop(self, fade=0.8):
        self.token += 1
        self.want = None
        if self.voice is not None:
            try:
                self.voice.kill(fade=fade)
            except Exception:
                pass
            self.voice = None
