import importlib
import os
import re
import sys

MIN_PYTHON = (3, 9)
MIN_ENGINE = (0, 2, 4)
NEEDED = (
    ('ttyengine', 'Session'),
    ('ttyengine.camera', 'Camera'),
    ('ttyengine.ansi', 'collapse_color'),
    ('ttyengine.compositor', 'Compositor'),
    ('ttyengine.components.physics', 'physics.unghost'),
    ('ttyengine.figlet', 'Figlet'),
    ('ttyengine.net', None),
)


def dotted(version):
    return '.'.join(str(n) for n in version)


def parse(version):
    numbers = [int(n) for n in re.findall(r'\d+', str(version))[:3]]
    return tuple(numbers + [0] * (3 - len(numbers)))


def fix_command():
    python = sys.executable if sys.executable and ' ' not in sys.executable else 'python'
    requirements = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'requirements.txt')
    return '%s -m pip install --upgrade --force-reinstall -r "%s"' % (python, requirements)


def advice(problem, detail=''):
    lines = [problem, '', 'To fix it, run this command (Git must be installed: https://git-scm.com):', '', '    ' + fix_command()]
    if detail:
        lines += ['', 'Technical details: ' + detail]
    return '\n'.join(lines)


def problem():
    if sys.version_info[:2] < MIN_PYTHON:
        return 'TTY Strike needs Python %s or newer, but you are running Python %s.\nInstall a newer Python from https://www.python.org/downloads/' % (
            dotted(MIN_PYTHON), dotted(sys.version_info[:3]))
    try:
        engine = importlib.import_module('ttyengine')
    except Exception as error:
        if isinstance(error, ImportError) and getattr(error, 'name', None) == 'ttyengine':
            return advice('TTY Strike needs TTY Engine to run, and it is not installed.')
        return advice('TTY Engine is installed, but it could not be loaded.', str(error))
    found = getattr(engine, '__version__', None)
    if found is None or parse(found) < MIN_ENGINE:
        return advice('Your TTY Engine is too old for this game.\nInstalled: %s    Needed: %s or newer' % (found or 'unknown', dotted(MIN_ENGINE)))
    for module, attribute in NEEDED:
        try:
            target = importlib.import_module(module)
            for part in attribute.split('.') if attribute else ():
                target = getattr(target, part)
        except Exception as error:
            return advice('Your TTY Engine (version %s) does not work with this version of TTY Strike.\n'
                          'Reinstall it with the command below. If that does not help, update the game too.' % found, str(error))
    return None


def require():
    message = problem()
    if message is None:
        return
    sys.stderr.write('\nTTY Strike cannot start.\n\n' + message + '\n\n')
    sys.stderr.flush()
    if sys.stdin is not None and sys.stdin.isatty():
        try:
            input('Press Enter to close...')
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(1)
