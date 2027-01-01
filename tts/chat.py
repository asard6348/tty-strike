from .config import cfg
from .data import FIGHTERS, WEAPONS
from .keys import text_of

LIMIT = 70
KINDS = [k for k in FIGHTERS if k != 'player']
HELP = ('/god  /heal  /ammo  /give <weapon>  /spawn <kind> [count]',
        '/killall  /tp <right> <up>  /revive  /cheats on|off (host)',
        'Weapons and kinds use their short names, such as rocket or brute')


def clean(text):
    return ''.join(c for c in str(text) if c.isprintable()).strip()[:LIMIT]


class ChatBox:
    def __init__(self):
        self.active = False
        self.text = ''

    def feed(self, events):
        sent = None
        for k in events:
            if not self.active:
                if k == 'enter' or text_of(k) == '/':
                    self.active = True
                    self.text = '/' if k != 'enter' else ''
            elif k == 'enter':
                sent = clean(self.text) or None
                self.active = False
            elif k == 'esc':
                self.active = False
            elif k == 'backspace':
                self.text = self.text[:-1]
            elif len(self.text) < LIMIT:
                self.text += text_of(k)
        return sent

    def line(self, width):
        return ('> %s_' % self.text)[-max(1, width):] if self.active else ''


def submit(game, text, rem=None):
    text = clean(text)
    if not text:
        return
    name = cfg['player']['name'] if rem is None else rem.peer.name
    if not text.startswith('/'):
        game.log('%s: %s' % (name, text), (160, 220, 255), 8)
        return

    def reply(msg):
        if rem is None:
            game.log(msg, (200, 200, 140), 8)
        else:
            rem.peer.send('reply', msg)

    parts = text[1:].lower().split()
    if not parts:
        return
    cmd, args = parts[0], parts[1:]
    if cmd == 'help':
        for line in HELP:
            reply(line)
        return
    if cmd == 'cheats':
        if rem is not None:
            return reply('Only the host can change this')
        game.guest_cheats = args[:1] == ['on']
        return game.log('Guest cheats %s' % ('enabled' if game.guest_cheats else 'disabled'), (255, 200, 120), 6)
    if rem is not None and not game.guest_cheats:
        return reply('Cheats are off. The host can type /cheats on')
    f = game.player if rem is None else rem.fighter
    if f is None:
        return
    run = COMMANDS.get(cmd)
    if run is None:
        return reply('Unknown command. Type /help')
    if f.dead and cmd not in ('revive', 'killall'):
        return reply('You are down')
    error = run(game, f, args)
    if error:
        return reply(error)
    game.run['cheated'] = True
    game.log('%s used %s' % (name, text), (255, 200, 120), 6)


def god(game, f, args):
    f.god = not f.god


def heal(game, f, args):
    f.hp, f.blood, f.bleed = f.hp_max, 100, 0


def ammo(game, f, args):
    for slot in f.inv.values():
        w = WEAPONS[slot['id']]
        if w['kind'] == 'gun':
            slot['ammo'], slot['reserve'] = w.get('mag', 0), w.get('mag', 0) * 5
    f.inv['throw'] = dict(id='grenade', ammo=5, reserve=0)


def give(game, f, args):
    wid = '_'.join(args)
    if wid not in WEAPONS:
        return 'No such weapon. Try: rocket, railgun, minigun, katana'
    f.pick_weapon(wid, silent=True)
    if WEAPONS[wid]['kind'] != 'thrown':
        f.cur = WEAPONS[wid]['slot']
    f.refresh_gun()


def spawn(game, f, args):
    if not args or args[0] not in KINDS:
        return 'Kinds: %s' % ' '.join(KINDS)
    count = int(args[1]) if len(args) > 1 and args[1].isdigit() else 1
    x, y = f.center()
    for i in range(max(1, min(10, count))):
        game.spawn(args[0], x + f.face * (20 + i * 6), y + 4)


def killall(game, f, args):
    for other in list(game.fighters):
        if other.team == 1 and not other.dead and not game.is_human(other):
            other.die('cheated', f)


def teleport(game, f, args):
    try:
        dx, dy = (max(-500, min(500, int(a))) for a in args)
    except ValueError:
        return 'Use /tp <right> <up>'
    x, y = f.center()
    f.teleport(x + dx, y + dy)


def revive(game, f, args):
    if game.mp is None:
        return 'Only for multiplayer'
    down = [h for h in game.humans() if h.dead]
    if not down:
        return 'Nobody is down'
    for h in down:
        game.mp.respawn(h)


COMMANDS = dict(god=god, heal=heal, ammo=ammo, give=give, spawn=spawn, killall=killall, tp=teleport, revive=revive)
