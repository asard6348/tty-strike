import sys
import time
import traceback

from ttyengine import Session

import random

from . import closing
from . import figtext as ft
from .config import cfg, save_slot, load_slot, delete_slot, BASE
from .data import TIPS
from .game import Game
from .keys import Keyboard
from . import term
from .netplay import ClientView
from .modes import MODES, MULTI
from .screens import MainMenu, Settings, Credits
from .sfx import Sfx, Music
from .ui import UI
from .util import CLK, glass_scene


# ---------------------------------------------------------------- LOADING SCREEN
class Loading:
    """Shown for two frames so the card is really drawn, then runs the heavy work (level generation) and hands over."""

    def __init__(self, app, label, work):
        self.app = app
        self.work = work
        self.n = 0
        self.ui = app.ui
        sc = app.scene
        th = cfg.theme
        sc.bgcolor = th['sky']
        W, H = sc.view.width, sc.view.height
        ft.configure(H)
        font = ft.BODY
        for f in (ft.TITLE, ft.BODY, ft.PLAIN):
            if ft.width(label, f) <= W - 4 and ft.height(f) + 6 <= H:
                font = f
                break
        y = max(1, H // 2 - ft.height(font) // 2 - 1)
        self.ui.add(label, max(0, (W - ft.width(label, font)) // 2), y, fg=th['accent'], z=60, font=font, shadow=True)
        tip = ('Generating the world...  ' + random.choice(TIPS).translate(ft._SUBS))[:max(0, W - 4)]
        self.ui.add(tip, max(0, (W - len(tip)) // 2), min(H - 1, y + ft.height(font) + 2), fg=(200, 210, 230), z=60)
        self.ui.sync()

    def key(self, k):
        pass

    def mouse(self, x, y, ev, data):
        pass

    def update(self):
        self.n += 1
        if self.n >= 3:
            self.work()
        else:
            self.ui.sync()

    def destroy(self):
        self.ui.clear()


# ---------------------------------------------------------------- APPLICATION
CATCH_UP_SECONDS = 2.0


class App:
    def __init__(self, session, scene, world):
        self.session = session
        self.world = world
        self.scene = scene
        glass_scene(scene)
        term.apply(session)
        self.sfx = Sfx(session)
        self.music = Music(session)
        self.ui = UI(scene)
        self.pressed = set()
        self.events = []
        self.kb = Keyboard()
        self.clicked = {}
        self.screen = None
        self.game = None
        self.error = None
        self.notice = term.STATE['notice']
        self._dims = (scene.view.width, scene.view.height)
        inp = session.inp
        inp.onkey(None, self.on_key, 'any')
        inp.onmouse('any', self.on_mouse)
        self.go_menu()

    # ------------------------------------------------------------ SCREENS
    def reset_scene(self):
        for o in list(self.scene.objs):
            o.discard()
        self.scene.camera.transform.x = self.scene.camera.transform.y = 0
        self.scene.ambient = 1.0
        self.scene.framerate = 30
        self.scene.bgcolor = cfg.theme['sky']
        self.ui = UI(self.scene)

    def swap(self, factory):
        if self.screen is not None and hasattr(self.screen, 'destroy'):
            try:
                self.screen.destroy()
            except Exception:
                pass
        if self.game is not None:
            self.game.shutdown()
            self.game = None
        self.screen = None
        self.reset_scene()
        self.screen = factory()

    def go_menu(self):
        cfg.save()
        self.swap(lambda: MainMenu(self))
        self.music.play('menu')

    def open_settings(self):
        self.swap(lambda: Settings(self))

    def open_credits(self):
        self.swap(lambda: Credits(self))

    def start_game(self, kind, slot):
        mode = 'play' if kind == 'play' else 'sandbox'
        data = load_slot(slot, 'run' if mode == 'play' else 'sbx')
        cfg.save()
        self.music.stop(0.5)
        self.sfx.play('ui_start', 0.9)

        def make():
            self.screen = None
            self.reset_scene()
            self.game = Game(self, mode, dict(cfg['gameplay']), slot=slot, data=data)
            self.screen = self.game
            cfg.save()
        label = ('LOADING RUN' if data else 'NEW RUN') if mode == 'play' else ('LOADING SANDBOX' if data else 'NEW SANDBOX')
        if self.screen is not None and hasattr(self.screen, 'destroy'):
            self.screen.destroy()
        self.screen = None
        self.reset_scene()
        self.screen = Loading(self, label, make)

    def start_mode(self, key):
        cfg.save()
        self.music.stop(0.5)
        self.sfx.play('ui_start', 0.9)

        def make():
            self.screen = None
            self.reset_scene()
            self.game = Game(self, 'match', dict(cfg['gameplay'], rules=key))
            self.screen = self.game
        if self.screen is not None and hasattr(self.screen, 'destroy'):
            self.screen.destroy()
        self.screen = None
        self.reset_scene()
        self.screen = Loading(self, MODES[key].name.upper(), make)

    def start_host(self):
        mp = cfg['multiplayer']
        try:
            port = int(str(mp['port']).strip() or 7777)
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            self.notice = 'Invalid port'
            return
        cfg.save()
        self.music.stop(0.5)
        self.sfx.play('ui_start', 0.9)

        def make():
            self.screen = None
            self.reset_scene()
            opts = dict(cfg['gameplay'])
            opts.update(mp_host=True, mp_port=port, mp_password=mp['password'])
            index = mp['mode']
            kind = 'play' if index == 0 else 'sandbox' if index == 1 else 'match'
            if index >= 2:
                opts['rules'] = MULTI[min(index - 2, len(MULTI) - 1)].key
            try:
                self.game = Game(self, kind, opts, slot=None, data=None)
            except Exception as e:
                self.game = None
                self.notice = 'Cannot host: %s' % str(e)[:70]
                self.go_menu()
                return
            self.screen = self.game
            self.game.log('Hosting on port %d' % port, (140, 255, 180), 6)
        if self.screen is not None and hasattr(self.screen, 'destroy'):
            self.screen.destroy()
        self.screen = None
        self.reset_scene()
        self.screen = Loading(self, 'HOSTING', make)

    def join_game(self):
        mp = cfg['multiplayer']
        cfg.save()
        self.music.stop(0.5)
        self.sfx.play('ui_start', 0.9)

        def make():
            self.screen = None
            self.reset_scene()
            try:
                self.screen = ClientView(self, mp['address'], mp['join_password'])
            except Exception as e:
                self.notice = 'Could not join: %s' % str(e)[:70]
                self.go_menu()
                return
            self.music.play('game')
        if self.screen is not None and hasattr(self.screen, 'destroy'):
            self.screen.destroy()
        self.screen = None
        self.reset_scene()
        self.screen = Loading(self, 'CONNECTING', make)

    def quit(self):
        cfg.save()
        self.session.running = False

    # ------------------------------------------------------------ INPUT
    def on_key(self, key, event):
        press = event == 'press'
        self.kb.track(key, press)
        if press:
            self.pressed.add(key)
            self.events.append(self.kb.make(key))

    def on_mouse(self, x, y, data, event):
        if event == 'click':
            self.clicked[data] = True
        if self.screen is not None:
            if self.screen is self.game:
                self.game.on_mouse(x, y, event, data)
            else:
                self.screen.mouse(x, y, event, data)

    # ------------------------------------------------------------ FRAME
    def on_resize(self):
        """The terminal changed size: menus are laid out once, so rebuild the current screen for the new size."""
        scr = self.screen
        if scr is None:
            return
        if scr is self.game or hasattr(scr, 'on_resize'):
            scr.on_resize()
            return
        kind = type(scr)
        if kind is MainMenu:
            sel, mode = scr.sel, scr.mode
            psel = scr.panel.sel if scr.panel is not None else None
            pk = getattr(scr, 'panel_kind', None)
            self.swap(lambda: MainMenu(self))
            new = self.screen
            new.sel = sel
            if mode != 'main' and pk:
                new.open_panel(pk)
                new.panel_x = new.panel_target
                if new.panel is not None:
                    new.panel.reposition(int(new.panel_x), new.panel.y)
                    if psel is not None:
                        new.panel.sel = min(psel, len(new.panel.items) - 1)
                        new.panel.refresh()
            new.refresh_buttons()
        elif kind is Settings:
            scr.build()
        elif kind is Credits:
            self.swap(lambda: Credits(self))

    def update(self):
        scr = self.screen
        if scr is None:
            return
        if getattr(self.world, 'substep', False):
            if scr is self.game:
                held = (self.pressed, self.events, self.clicked)
                self.pressed, self.events, self.clicked = set(), [], {}
                try:
                    scr.update()
                except Exception:
                    self.fail()
                self.pressed, self.events, self.clicked = held
            return
        g = self.game
        live = scr is g and not g.paused and g.menu is None and g.mp is None
        self.world.catchup = int(self.scene.framerate * CATCH_UP_SECONDS) if live else 0
        dims = (self.scene.view.width, self.scene.view.height)
        if dims != self._dims:
            self._dims = dims
            try:
                self.on_resize()
            except Exception:
                self.fail()
            scr = self.screen
            if scr is None:
                return
        try:
            if scr is self.game:
                scr.update()
            else:
                for k in self.events:
                    if self.screen is scr:
                        scr.key(k)
                if self.screen is scr:
                    scr.update()
        except Exception:
            self.fail()
        self.pressed = set()
        self.events = []
        self.clicked = {}
        self.kb.sync(set(self.session.inp.held() or ()))

    def final(self):
        scr = self.screen
        if scr is not None and hasattr(scr, 'final'):
            try:
                scr.final()
            except Exception:
                self.fail()

    def fail(self):
        self.error = traceback.format_exc()
        try:
            with open(BASE / 'crash.log', 'a') as f:
                f.write(time.strftime('%Y-%m-%d %H:%M:%S') + '\n' + self.error + '\n')
        except OSError:
            pass
        self.go_menu()


LIVE = []


class Handle:
    def start(self, scene, session, world):
        self.app = App(session, scene, world)
        LIVE[:] = [self.app]

    def update(self, scene, session):
        self.app.update()

    def final(self, scene):
        self.app.final()


def run():
    fps = cfg['graphics']['fps']
    session = Session(sound=True, autofps=False)
    term.check_symbols(session.term)
    world = session.World()
    world.launch(Handle)
    world.scene.framerate = fps
    closing.watch(session)
    try:
        session.run()
    except SystemExit:
        if not closing.hung_up():
            raise
    finally:
        for app in LIVE:
            if app.game is not None and app.screen is app.game:
                try:
                    app.game.exit_save()
                except Exception:
                    pass
        cfg.save()
        closing.saved()
