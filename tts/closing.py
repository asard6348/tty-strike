import os
import signal
import sys
import threading

WAIT_SECONDS = 4.5
CLOSE_EVENTS = (2, 5, 6)

_saved = threading.Event()
_hung_up = threading.Event()
_handlers = []


def watch(session):
    if sys.platform == 'win32':
        _watch_console(session)
    else:
        _watch_signals(session)


def saved():
    _saved.set()


def hung_up():
    return _hung_up.is_set()


def _mute():
    null = os.open(os.devnull, os.O_WRONLY)
    for stream in (sys.stdout, sys.stderr):
        try:
            os.dup2(null, stream.fileno())
        except (AttributeError, OSError, ValueError):
            pass
    os.close(null)


def _watch_signals(session):
    def close(number, frame):
        if number == signal.SIGHUP:
            _hung_up.set()
            _mute()
        session.stop()

    for number in (signal.SIGHUP, signal.SIGTERM):
        if signal.getsignal(number) != signal.SIG_IGN:
            signal.signal(number, close)


def _watch_console(session):
    import ctypes
    from ctypes import wintypes

    def close(event):
        if event not in CLOSE_EVENTS:
            return False
        session.stop()
        _saved.wait(WAIT_SECONDS)
        return True

    handler = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)(close)
    if ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True):
        _handlers.append(handler)
