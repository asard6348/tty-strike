import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if getattr(sys, 'frozen', False) and sys.platform.startswith('linux'):
    original = os.environ.pop('LD_LIBRARY_PATH_ORIG', None)
    if original is None:
        os.environ.pop('LD_LIBRARY_PATH', None)
    else:
        os.environ['LD_LIBRARY_PATH'] = original

from tts.engine import require

TERMINALS = (
    ('xdg-terminal-exec',),
    ('x-terminal-emulator', '-e'),
    ('gnome-terminal', '--'),
    ('ptyxis', '--'),
    ('kgx', '--'),
    ('konsole', '-e'),
    ('xfce4-terminal', '-x'),
    ('mate-terminal', '-x'),
    ('kitty',),
    ('alacritty', '-e'),
    ('foot',),
    ('wezterm', 'start', '--'),
    ('xterm', '-u8', '-geometry', '120x36', '-e'),
)


def open_terminal():
    if not (getattr(sys, 'frozen', False) and sys.platform.startswith('linux')):
        return False
    if any(stream is not None and stream.isatty() for stream in (sys.stdin, sys.stdout)):
        return False
    if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        return False
    if os.environ.get('TTS_TERMINAL'):
        return False
    command = ['env', 'PYINSTALLER_RESET_ENVIRONMENT=1', 'TTS_TERMINAL=1', sys.executable, *sys.argv[1:]]
    for name, *options in TERMINALS:
        path = shutil.which(name)
        if path:
            try:
                subprocess.Popen([path, *options, *command], start_new_session=True)
            except OSError:
                continue
            return True
    return False


if __name__ == '__main__':
    if open_terminal():
        sys.exit()
    require()
    from tts.app import run
    run()
