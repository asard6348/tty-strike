import atexit
import collections
import gc
import linecache
import os
import platform
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

LOG = os.environ.get('STRIKE_PROFILE_LOG') or os.path.join(HERE, 'strike_profile.log')
HZ = max(20.0, min(1000.0, float(os.environ.get('STRIKE_PROFILE_HZ', '200'))))
WINDOW = 1.0
FLUSH = 5.0

_lock = threading.Lock()
_state = {
    'start': time.perf_counter(),
    'frames': 0,
    'last_frame': None,
    'tick': 0.0,
    'compose': 0.0,
    'write': 0.0,
    'wait': 0.0,
    'gc_frame': 0.0,
    'gc_start': None,
    'stalls': [],
    'scene': None,
    'scenes': {},
    'win': None,
    'windows': [],
    'samples': collections.Counter(),
    'incl': collections.Counter(),
    'bucket': collections.Counter(),
    'slow_samples': collections.Counter(),
    'slow_incl': collections.Counter(),
    'slow_bucket': collections.Counter(),
    'idle': 0,
    'threads': collections.Counter(),
    'sampler_ticks': 0,
}


def _new_window(now):
    return {
        't': now, 'frames': 0, 'wall': [], 'tick': 0.0, 'compose': 0.0, 'write': 0.0, 'wait': 0.0, 'busy_n': 0, 'gc': 0.0, 'gc_max': 0.0, 'gc_n': 0,
        'cpu0': time.process_time(), 'samples': collections.Counter(), 'incl': collections.Counter(),
        'bucket': collections.Counter(), 'idle': 0,
    }


def _census(scene):
    info = {}
    try:
        objs = list(scene.objs)
        info['objects'] = len(objs)
        bodies = jointed = capable = lit = 0
        for o in objs:
            p = getattr(o, 'physics', None)
            if p is None or not getattr(p, 'dynamic', False):
                continue
            bodies += 1
            if getattr(o, 'joint', None) is not None:
                jointed += 1
            try:
                if p._nat_capable():
                    capable += 1
            except Exception:
                pass
        info['dynamic_bodies'] = bodies
        info['jointed_bodies'] = jointed
        info['native_capable_bodies'] = capable
    except Exception:
        pass
    for key, getter in (
        ('lights', lambda: len(scene.lights)),
        ('solids', lambda: len(scene.physics.solids)),
        ('ambient', lambda: scene.ambient),
        ('target_fps', lambda: scene.framerate),
    ):
        try:
            info[key] = getter()
        except Exception:
            pass
    return info


def _close_window(now):
    win = _state['win']
    if win is None or win['frames'] == 0:
        _state['win'] = _new_window(now)
        return
    scene = _state['scene']
    info = _census(scene) if scene is not None else {}
    frames = win['frames']
    cpu = time.process_time() - win['cpu0']
    wall = sorted(win['wall'])
    target = info.get('target_fps') or 60
    seen = win['busy_n'] + win['idle']
    share = win['busy_n'] / seen if seen else 1.0
    row = {
        't': round(win['t'] - _state['start'], 1),
        'frames': frames,
        'fps': round(frames / max(1e-9, now - win['t']), 1),
        'busy_ms': round(sum(wall) / frames * 1000 * share, 2),
        'cpu_ms': round(cpu / frames * 1000, 2),
        'wall_mean': round(sum(wall) / frames * 1000, 2),
        'wall_p95': round(wall[min(frames - 1, int(frames * 0.95))] * 1000, 2),
        'wall_max': round(wall[-1] * 1000, 2),
        'tick_ms': round(win['tick'] / frames * 1000, 2),
        'compose_ms': round(win['compose'] / frames * 1000, 2),
        'wait_ms': round(win['wait'] / frames * 1000, 2),
        'other_ms': round(max(0.0, sum(wall) - win['tick'] - win['compose'] - win['wait'] - win['write']) / frames * 1000, 2),
        'gc_ms': round(win['gc'] / frames * 1000, 2),
        'gc_max': round(win['gc_max'] * 1000, 1),
        'gc_runs': win['gc_n'],
        'write_ms': round(win['write'] / frames * 1000, 2),
        'target': target,
    }
    row.update(info)
    budget = 1000.0 / target
    row['slow'] = bool(row['fps'] < target * 0.85 or row['busy_ms'] > budget * 0.85)
    _state['windows'].append(row)
    if len(_state['windows']) > 1800:
        del _state['windows'][:300]
    for name in ('samples', 'incl', 'bucket'):
        _state[name].update(win[name])
        if row['slow']:
            _state['slow_' + name].update(win[name])
    _state['idle'] += win['idle']
    _state['win'] = _new_window(now)


def _gc_event(phase, info):
    now = time.perf_counter()
    if phase == 'start':
        _state['gc_start'] = now
        return
    began = _state['gc_start']
    if began is None:
        return
    spent = now - began
    _state['gc_start'] = None
    _state['gc_frame'] += spent
    win = _state['win']
    if win is not None:
        win['gc'] += spent
        win['gc_n'] += 1
        if spent > win['gc_max']:
            win['gc_max'] = spent


def _frame_mark():
    now = time.perf_counter()
    with _lock:
        win = _state['win']
        if win is None:
            _state['win'] = win = _new_window(now)
        last = _state['last_frame']
        _state['last_frame'] = now
        if last is not None:
            win['wall'].append(now - last)
            win['frames'] += 1
            win['tick'] += _state['tick']
            win['compose'] += _state['compose']
            win['write'] += _state['write']
            win['wait'] += _state['wait']
            if now - last > 0.1:
                _state['stalls'].append({
                    't': round(last - _state['start'], 1), 'wall': round((now - last) * 1000), 'tick': round(_state['tick'] * 1000),
                    'compose': round(_state['compose'] * 1000), 'write': round(_state['write'] * 1000),
                    'gc': round(_state['gc_frame'] * 1000), 'objects': len(_state['scene'].objs) if _state['scene'] is not None else 0,
                })
                if len(_state['stalls']) > 400:
                    del _state['stalls'][:100]
            _state['gc_frame'] = 0.0
            _state['frames'] += 1
        _state['tick'] = _state['compose'] = _state['write'] = _state['wait'] = 0.0
        if now - win['t'] >= WINDOW:
            _close_window(now)


def _wrap_engine():
    from ttyengine import compositor as comp_mod
    from ttyengine import scene as scene_mod

    tick = scene_mod.Scene.tick

    def timed_tick(self, *args, **kwargs):
        start = time.perf_counter()
        try:
            return tick(self, *args, **kwargs)
        finally:
            elapsed = time.perf_counter() - start
            _state['tick'] += elapsed
            count = _state['scenes'].get(id(self))
            size = len(self.objs) if hasattr(self, 'objs') else 0
            _state['scenes'][id(self)] = size
            if _state['scene'] is None or size >= _state['scenes'].get(id(_state['scene']), 0):
                _state['scene'] = self

    scene_mod.Scene.tick = timed_tick

    compose = comp_mod.Compositor.compose

    def timed_compose(self, *args, **kwargs):
        _frame_mark()
        start = time.perf_counter()
        try:
            return compose(self, *args, **kwargs)
        finally:
            _state['compose'] += time.perf_counter() - start

    comp_mod.Compositor.compose = timed_compose

    vblank = comp_mod.Compositor.vblank

    def timed_vblank(self, *args, **kwargs):
        start = time.perf_counter()
        try:
            return vblank(self, *args, **kwargs)
        finally:
            _state['wait'] += time.perf_counter() - start

    comp_mod.Compositor.vblank = timed_vblank


class _Out:
    def __init__(self, inner):
        object.__setattr__(self, '_inner', inner)

    def write(self, data):
        return self.terminal_output_write(data)

    def terminal_output_write(self, data):
        start = time.perf_counter()
        try:
            return self._inner.write(data)
        finally:
            _state['write'] += time.perf_counter() - start

    def flush(self):
        return self.terminal_output_flush()

    def terminal_output_flush(self):
        start = time.perf_counter()
        try:
            return self._inner.flush()
        finally:
            _state['write'] += time.perf_counter() - start

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def __setattr__(self, name, value):
        setattr(self._inner, name, value)


def _short(path):
    path = path.replace('\\', '/')
    for marker in ('/ttyengine/', '/tts/'):
        if marker in path:
            return path.split(marker, 1)[1] if marker == '/ttyengine/' else 'tts/' + path.split(marker, 1)[1]
    return os.path.basename(path)


def _bucket(frame):
    f = frame
    while f is not None:
        path = f.f_code.co_filename.replace('\\', '/')
        if '/ttyengine/' in path:
            return 'engine/' + os.path.basename(path)
        if '/tts/' in path:
            return 'game/' + os.path.basename(path)
        f = f.f_back
    return 'other'


_IDLE_FUNCS = {'sleep', 'wait', 'select', 'poll', 'acquire', 'get', 'read', 'recv', 'wait_for'}


def _sampler():
    me = threading.get_ident()
    interval = 1.0 / HZ
    names = {}
    while True:
        time.sleep(interval)
        frames = sys._current_frames()
        for tid, frame in frames.items():
            if tid == me:
                continue
            name = names.get(tid)
            if name is None:
                for t in threading.enumerate():
                    names[t.ident] = t.name
                name = names.get(tid, str(tid))
            code = frame.f_code
            idle = False
            if code.co_name in _IDLE_FUNCS and not code.co_filename.endswith(('physics.py', 'transform.py')):
                idle = True
            elif code.co_name == 'timed_vblank' or code.co_name == 'vblank':
                idle = True
            else:
                line = linecache.getline(code.co_filename, frame.f_lineno)
                if 'time.sleep(' in line or ('perf_counter()' in line and '<' in line and 'while' in line):
                    idle = True
            leaf = '%s:%s' % (_short(code.co_filename), code.co_name)
            stack = set()
            f = frame
            depth = 0
            while f is not None and depth < 80:
                c = f.f_code
                stack.add('%s:%s' % (_short(c.co_filename), c.co_name))
                f = f.f_back
                depth += 1
            bucket = _bucket(frame)
            with _lock:
                _state['sampler_ticks'] += 1
                _state['threads'][name] += 1
                win = _state['win']
                if win is None:
                    continue
                if name == 'MainThread':
                    if idle:
                        win['idle'] += 1
                    else:
                        win['busy_n'] += 1
                if idle:
                    continue
                if name != 'MainThread' and not any(s.startswith(('launcher.py', 'scene.py', 'compositor.py')) for s in stack):
                    continue
                win['samples'][leaf] += 1
                win['bucket'][bucket] += 1
                for s in stack:
                    win['incl'][s] += 1


def _pct(counter, total, limit):
    lines = []
    for key, count in counter.most_common(limit):
        lines.append('%5.1f%%  %s' % (count * 100.0 / max(1, total), key))
    return lines


def _write_log(final=False):
    with _lock:
        windows = list(_state['windows'])
        samples = _state['samples'].copy()
        incl = _state['incl'].copy()
        bucket = _state['bucket'].copy()
        s_samples = _state['slow_samples'].copy()
        s_incl = _state['slow_incl'].copy()
        s_bucket = _state['slow_bucket'].copy()
        idle = _state['idle']
        frames = _state['frames']
        threads = _state['threads'].copy()
    try:
        import ttyengine
        version = ttyengine.__version__
    except Exception:
        version = '?'
    native = '?'
    try:
        import importlib
        native = 'on' if importlib.import_module('ttyengine.components.physics')._nat_mod is not None else 'OFF'
    except Exception:
        pass
    out = []
    out.append('strike_profile log  (%s)' % ('final' if final else 'running'))
    out.append('python %s on %s, ttyengine %s, native core: %s, TTYENGINE_PURE=%s' % (
        platform.python_version(), platform.platform(), version, native, os.environ.get('TTYENGINE_PURE', '')))
    try:
        size = os.get_terminal_size()
        out.append('terminal: %dx%d' % (size.columns, size.lines))
    except OSError:
        pass
    out.append('run time %.0fs, frames %d, sampler %d Hz' % (time.perf_counter() - _state['start'], frames, HZ))
    out.append('')
    if windows:
        slow = [w for w in windows if w['slow']]
        tot_frames = sum(w['frames'] for w in windows)
        def avg(key, rows):
            n = sum(w['frames'] for w in rows)
            return sum(w[key] * w['frames'] for w in rows) / max(1, n)
        out.append('SUMMARY (1-second windows, %d total, %d slow = below 85%% of target fps or busy over 85%% of the frame budget)' % (len(windows), len(slow)))
        out.append('average fps %.1f, busy per frame %.2f ms (cpu incl. spin-wait %.2f ms), wall per frame %.2f ms' % (
            tot_frames / max(1e-9, sum(w['frames'] / max(1e-9, w['fps']) for w in windows)), avg('busy_ms', windows), avg('cpu_ms', windows), avg('wall_mean', windows)))
        out.append('per frame: scene tick (physics, joints, callbacks) %.2f ms, compose %.2f ms, terminal write %.2f ms, other (game update, input) %.2f ms, vsync wait %.2f ms, garbage collection %.2f ms' % (
            avg('tick_ms', windows), avg('compose_ms', windows), avg('write_ms', windows), avg('other_ms', windows), avg('wait_ms', windows), avg('gc_ms', windows)))
        if slow:
            out.append('in slow windows: fps %.1f, busy %.2f ms, tick %.2f ms, compose %.2f ms, write %.2f ms, worst frame %.1f ms' % (
                tot_frames and sum(w['frames'] for w in slow) / max(1e-9, sum(w['frames'] / max(1e-9, w['fps']) for w in slow)),
                avg('busy_ms', slow), avg('tick_ms', slow), avg('compose_ms', slow), avg('write_ms', slow), max(w['wall_max'] for w in slow)))
        out.append('')
    busy = sum(samples.values())
    if busy:
        out.append('WHERE THE TIME GOES (all windows; %d busy samples, %d idle samples)' % (busy, idle))
        out.append('by module:')
        out.extend('  ' + l for l in _pct(bucket, busy, 14))
        out.append('top functions by own time:')
        out.extend('  ' + l for l in _pct(samples, busy, 28))
        out.append('top functions including callees:')
        out.extend('  ' + l for l in _pct(incl, busy, 28))
        out.append('')
    s_busy = sum(s_samples.values())
    if s_busy:
        out.append('WHERE THE TIME GOES IN SLOW WINDOWS (%d busy samples)' % s_busy)
        out.append('by module:')
        out.extend('  ' + l for l in _pct(s_bucket, s_busy, 14))
        out.append('top functions by own time:')
        out.extend('  ' + l for l in _pct(s_samples, s_busy, 28))
        out.append('top functions including callees:')
        out.extend('  ' + l for l in _pct(s_incl, s_busy, 28))
        out.append('')
    if threads:
        out.append('threads sampled: ' + ', '.join('%s=%d' % kv for kv in threads.most_common(8)))
        out.append('')
    if windows:
        keys = ['t', 'fps', 'busy_ms', 'cpu_ms', 'wall_mean', 'wall_p95', 'wall_max', 'tick_ms', 'compose_ms', 'other_ms', 'wait_ms', 'write_ms', 'gc_ms', 'gc_max',
                'objects', 'dynamic_bodies', 'jointed_bodies', 'native_capable_bodies', 'lights', 'solids', 'target', 'slow']
        out.append('WORST 12 WINDOWS BY BUSY TIME PER FRAME')
        out.append(' '.join(keys))
        for w in sorted(windows, key=lambda w: -w['busy_ms'])[:12]:
            out.append(' '.join(str(w.get(k, '')) for k in keys))
        out.append('')
        with _lock:
            stalls = list(_state['stalls'])
        if stalls:
            out.append('FRAMES OVER 100 ms: %d  (t = seconds into the run; all times in ms; gc = garbage collection inside that frame)' % len(stalls))
            out.append('t wall tick compose write gc objects')
            for st in sorted(stalls, key=lambda x: -x['wall'])[:25]:
                out.append('%s %s %s %s %s %s %s' % (st['t'], st['wall'], st['tick'], st['compose'], st['write'], st['gc'], st['objects']))
            out.append('')
        out.append('ALL WINDOWS (csv)')
        out.append(','.join(keys))
        step = max(1, len(windows) // 400)
        for w in windows[::step]:
            out.append(','.join(str(w.get(k, '')) for k in keys))
    tmp = LOG + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write('\n'.join(out) + '\n')
        os.replace(tmp, LOG)
    except OSError:
        pass


def _flusher():
    while True:
        time.sleep(FLUSH)
        try:
            _write_log()
        except Exception:
            pass


def main(before_run=None):
    _wrap_engine()
    sys.stdout = _Out(sys.stdout)
    threading.Thread(target=_sampler, name='strike_profile_sampler', daemon=True).start()
    threading.Thread(target=_flusher, name='strike_profile_flush', daemon=True).start()
    gc.callbacks.append(_gc_event)
    gc.set_threshold(50000, 20, 100)
    atexit.register(lambda: _write_log(True))
    from tts.app import run
    if before_run is not None:
        before_run()
    try:
        run()
    finally:
        _write_log(True)


if __name__ == '__main__':
    main()
