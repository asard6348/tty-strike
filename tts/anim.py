import math

from .util import CLK, rnd, arm_angle

KICK = [
    (0.00, dict(lean=0, head=0, kth=4, ksh=6, pth=-4, psh=6, af=25, ab=25)),
    (0.30, dict(lean=14, head=-4, kth=-40, ksh=84, pth=10, psh=18, af=-20, ab=70)),
    (0.42, dict(lean=12, head=-3, kth=-44, ksh=92, pth=12, psh=20, af=-26, ab=76)),
    (0.58, dict(lean=-28, head=9, kth=92, ksh=4, pth=-4, psh=24, af=104, ab=-74)),
    (0.76, dict(lean=-22, head=7, kth=86, ksh=8, pth=-4, psh=26, af=96, ab=-66)),
    (1.00, dict(lean=0, head=0, kth=6, ksh=8, pth=-4, psh=8, af=28, ab=26)),
]

KICK_UP = [
    (0.00, dict(lean=0, head=0, kth=4, ksh=6, pth=-4, psh=6, af=25, ab=25)),
    (0.30, dict(lean=16, head=-4, kth=-32, ksh=96, pth=10, psh=18, af=-20, ab=70)),
    (0.42, dict(lean=14, head=-3, kth=-36, ksh=104, pth=12, psh=20, af=-26, ab=76)),
    (0.58, dict(lean=-38, head=12, kth=135, ksh=4, pth=-4, psh=24, af=124, ab=-92)),
    (0.76, dict(lean=-30, head=10, kth=126, ksh=8, pth=-4, psh=26, af=116, ab=-84)),
    (1.00, dict(lean=0, head=0, kth=6, ksh=8, pth=-4, psh=8, af=28, ab=26)),
]

KICK_DOWN = [
    (0.00, dict(lean=0, head=0, kth=4, ksh=6, pth=-4, psh=6, af=25, ab=25)),
    (0.30, dict(lean=14, head=-4, kth=-40, ksh=84, pth=10, psh=18, af=-20, ab=70)),
    (0.42, dict(lean=12, head=-3, kth=-44, ksh=92, pth=12, psh=20, af=-26, ab=76)),
    (0.58, dict(lean=6, head=-2, kth=46, ksh=6, pth=-4, psh=24, af=70, ab=-30)),
    (0.76, dict(lean=4, head=-1, kth=42, ksh=10, pth=-4, psh=26, af=64, ab=-26)),
    (1.00, dict(lean=0, head=0, kth=6, ksh=8, pth=-4, psh=8, af=28, ab=26)),
]

KICK_MID = [
    (0.00, dict(lean=0, head=0, kth=4, ksh=6, pth=-4, psh=6, af=25, ab=25)),
    (0.30, dict(lean=2, head=0, kth=72, ksh=122, pth=-2, psh=14, af=50, ab=20)),
    (0.42, dict(lean=-4, head=1, kth=96, ksh=132, pth=-4, psh=16, af=62, ab=8)),
    (0.58, dict(lean=-18, head=6, kth=70, ksh=8, pth=-8, psh=20, af=72, ab=-40)),
    (0.76, dict(lean=-14, head=5, kth=68, ksh=12, pth=-8, psh=20, af=66, ab=-34)),
    (1.00, dict(lean=0, head=0, kth=6, ksh=8, pth=-4, psh=8, af=28, ab=26)),
]

GETUP = [
    (0.00, dict(lean=48, head=26, lth=96, lsh=118, rth=54, rsh=96, la=-34, ra=-74)),
    (0.35, dict(lean=40, head=20, lth=100, lsh=112, rth=72, rsh=88, la=24, ra=-20)),
    (0.70, dict(lean=22, head=10, lth=58, lsh=64, rth=40, rsh=54, la=52, ra=40)),
    (1.00, dict(lean=0, head=0, lth=4, lsh=6, rth=-4, rsh=6, la=25, ra=25)),
]

# Melee moves, one per weapon. Angles are in degrees, positive = forward (0 = hanging down, 180 = straight up).
# a/ae: weapon (or lead) arm and its elbow bend, b/be: the other arm, blade: where the weapon points,
# shift: how far the whole body moves toward the target (cells), f*/r*: front and rear leg (thigh, knee bend).
# Every move hits at t = 0.45, which is when the game applies damage.
_KEYS = ('t', 'lean', 'head', 'shift', 'a', 'ae', 'b', 'be', 'blade', 'fth', 'fsh', 'rth', 'rsh')


def _move(*rows):
    return [(r[0], dict(zip(_KEYS[1:], r[1:]))) for r in rows]


#        t    lean head shift    a   ae     b   be  blade   fth fsh   rth rsh
JAB = _move(
    (0.00,   4,  0,  0.0,       35, 100,   25, 115,    0,    16, 14,  -16, 14),
    (0.22,   2,  0,  0.0,       20, 125,   28, 118,    0,    16, 18,  -18, 18),
    (0.45,  12,  2,  1.0,       92,   0,   20, 125,    0,    26, 20,  -26,  8),
    (0.62,  10,  2,  1.0,       80,  22,   22, 122,    0,    24, 18,  -24, 10),
    (1.00,   4,  0,  0.0,       35, 100,   25, 115,    0,    16, 14,  -16, 14))
CROSS = _move(
    (0.00,   4,  0,  0.0,       35, 100,   25, 115,    0,    16, 14,  -16, 14),
    (0.25,  -8,  2,  0.0,       45, 100,  -30, 120,    0,    14, 16,  -14, 30),
    (0.45,  22,  4,  1.0,       10, 130,   96,   0,    0,    34, 34,  -36,  4),
    (0.64,  18,  4,  1.0,       14, 126,   84,  18,    0,    32, 30,  -34,  8),
    (1.00,   4,  0,  0.0,       35, 100,   25, 115,    0,    16, 14,  -16, 14))
KNIFE = _move(   # low, fast lunging stab
    (0.00,   8,  0,  0.0,       30,  70,   40,  90,   95,    20, 24,  -18, 22),
    (0.24,   0,  2,  0.0,      -35, 110,   65,  60,   90,    18, 28,  -16, 28),
    (0.45,  28,  6,  1.0,       88,   0,  -20,  60,   90,    44, 40,  -40,  6),
    (0.62,  24,  5,  1.0,       78,  14,  -12,  60,   88,    40, 36,  -38,  8),
    (1.00,   8,  0,  0.0,       30,  70,   40,  90,   95,    20, 24,  -18, 22))
BATON = _move(   # one-handed overhand crack, free arm counterbalances
    (0.00,   4,  0,  0.0,       30,  40,   15,  45,  110,    14, 12,  -14, 12),
    (0.27, -12, -2,  0.0,      150,  60,   70,  30,  215,    10, 10,  -14, 30),
    (0.45,  20,  5,  1.0,       88,   8,  -35,  35,   80,    34, 30,  -30,  6),
    (0.62,  24,  6,  1.0,       45,  12,  -40,  35,   20,    34, 34,  -30,  8),
    (1.00,   4,  0,  0.0,       30,  40,   15,  45,  110,    14, 12,  -14, 12))
KATANA = _move(  # two-handed diagonal cut from over the shoulder, followed through past the hip
    (0.00,   5,  0,  0.0,       45,  45,   35,  60,  130,    18, 16,  -18, 16),
    (0.28, -10, -3,  0.0,      165,  45,  150,  70,  230,    14, 14,  -18, 30),
    (0.45,  18,  4,  1.0,       92,   6,   78,  22,   95,    38, 32,  -36,  4),
    (0.66,  28,  8,  1.0,       20,  10,   10,  30,   -5,    40, 40,  -36,  8),
    (1.00,   5,  0,  0.0,       45,  45,   35,  60,  130,    18, 16,  -18, 16))
KATANA_UP = _move(  # the return cut, rising from the hip
    (0.00,   5,  0,  0.0,       45,  45,   35,  60,  130,    18, 16,  -18, 16),
    (0.28,  24,  6,  0.0,      -40,  20,  -20,  50,  -60,    30, 46,  -22, 36),
    (0.45,  12,  2,  1.0,       88,   4,   72,  24,   92,    34, 28,  -32,  8),
    (0.66,  -6, -4,  1.0,      155,  20,  130,  50,  175,    24, 14,  -26,  6),
    (1.00,   5,  0,  0.0,       45,  45,   35,  60,  130,    18, 16,  -18, 16))
AXE = _move(     # heave overhead, then chop down with bending knees
    (0.00,   6,  0,  0.0,       40,  40,   30,  60,  125,    18, 16,  -18, 16),
    (0.30, -18, -5,  0.0,      185,  50,  172,  70,  240,    12,  8,  -16, 22),
    (0.45,  28,  6,  1.0,       80,   4,   66,  20,   75,    46, 54,  -30, 30),
    (0.70,  36,  8,  1.0,       35,   8,   22,  24,   20,    52, 70,  -28, 44),
    (1.00,   6,  0,  0.0,       40,  40,   30,  60,  125,    18, 16,  -18, 16))
MAUL = _move(    # drag it up and back, hang, drop the whole body on it, haul it up again
    (0.00,   8,  0,  0.0,       25,  25,   15,  40,   30,    22, 22,  -22, 22),
    (0.18,  12,  4,  0.0,      -35,  20,  -20,  40,  -45,    28, 50,  -20, 46),
    (0.34, -22, -6,  0.0,      182,  40,  168,  60,  245,    10,  6,  -18, 18),
    (0.45,  36,  8,  1.0,       70,   0,   58,  12,   55,    60, 80,  -36, 36),
    (0.72,  40, 10,  1.0,       40,   6,   28,  20,   15,    62, 90,  -34, 48),
    (1.00,   8,  0,  0.0,       25,  25,   15,  40,   30,    22, 22,  -22, 22))

SWINGS = {'knife': KNIFE, 'baton': BATON, 'katana': KATANA, 'axe': AXE, 'maul': MAUL}

LEDGE = [
    (0.00, dict(lean=3, head=12, arm=176, bend=4, lth=-8, lsh=16, rth=-3, rsh=24)),
    (0.20, dict(lean=5, head=14, arm=172, bend=8, lth=-22, lsh=34, rth=-12, rsh=44)),
    (0.45, dict(lean=12, head=8, arm=138, bend=62, lth=-70, lsh=88, rth=-18, rsh=36)),
    (0.68, dict(lean=22, head=0, arm=70, bend=48, lth=-84, lsh=96, rth=-22, rsh=40)),
    (0.84, dict(lean=18, head=-4, arm=34, bend=22, lth=-46, lsh=60, rth=-10, rsh=26)),
    (1.00, dict(lean=2, head=0, arm=12, bend=8, lth=-4, lsh=6, rth=3, rsh=6)),
]


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def keyframes(frames, t):
    t = max(0.0, min(1.0, t))
    for i in range(1, len(frames)):
        t0, a = frames[i - 1]
        t1, b = frames[i]
        if t <= t1:
            k = ease((t - t0) / (t1 - t0))
            return {key: a[key] + (b[key] - a[key]) * k for key in a}
    return dict(frames[-1][1])


def blank():
    return {'lthigh': 0.0, 'rthigh': 0.0, 'lshin': 0.0, 'rshin': 0.0, 'larm': 0.0, 'rarm': 0.0, 'lean': 0.0, 'head': 0.0, 'follow': 0.35, 'limb_w': 0.62}


def arms_fwd(P, F, left, right):
    if F < 0:
        left, right = right, left
    P['larm'] = -F * left
    P['rarm'] = -F * right


def set_legs(P, F, vals):
    if F >= 0:
        for k, v in vals.items():
            P[k] = v
        return
    for k, v in vals.items():
        P[('r' if k[0] == 'l' else 'l') + k[1:]] = -v


def attack_pose(f, F, P, t, planted):
    """Overlay the attack on P. The legs are only taken over when the feet are planted: a fighter that is running,
    jumping or crouching keeps those legs and attacks with the upper body."""
    kind = f.atk_kind
    P['follow'] = 0.85
    P['limb_w'] = 1.0
    if kind == 'kick':
        k = keyframes({1: KICK_UP, 0: KICK_MID, -1: KICK_DOWN}[f.kick_dir], t)
        set_legs(P, F, {'lthigh': -k['kth'], 'lshin': k['ksh'], 'rthigh': -k['pth'], 'rshin': k['psh']})
        arms_fwd(P, F, k['af'], k['ab'])
        P['lean'] = F * k['lean']
        P['head'] = F * k['head']
        return
    # the arm on the side being faced holds the weapon; that leg leads and stays in front
    lead, rear = ('r', 'l') if F > 0 else ('l', 'r')
    if kind == 'punch':
        k = keyframes(JAB if f.punch_side else CROSS, t)
    else:
        move = SWINGS.get(f.wid, KATANA)
        if move is KATANA and f.punch_side:
            move = KATANA_UP
        k = keyframes(move, t)
    turn = (f.atk_aim - 90.0) * aim_weight(t)
    a = k['a'] + turn
    b = k['b'] + turn * clampf((k['b'] - 30.0) / 60.0, 0.0, 1.0)
    if kind != 'punch':
        f.swing_ang = -F * (k['blade'] + turn)
    P[lead + 'arm'], P[rear + 'arm'] = -F * a, -F * b
    P[lead + 'bend'], P[rear + 'bend'] = k['ae'], k['be']
    P['lean'] = F * k['lean'] - F * 0.22 * turn
    P['head'] = F * k['head'] - F * 0.1 * turn
    if planted:
        P[lead + 'thigh'], P[lead + 'shin'] = -F * k['fth'], F * k['fsh']
        P[rear + 'thigh'], P[rear + 'shin'] = -F * k['rth'], F * k['rsh']
        f.atk_shift = F * int(round(k['shift']))


def aim_weight(t):
    if t < 0.35:
        return ease(t / 0.35)
    if t <= 0.65:
        return 1.0
    return 1.0 - ease((t - 0.65) / 0.35)


def aim_arm(phi):
    F = 1 if math.cos(phi) >= 0 else -1
    return clampf(-F * arm_angle_of(phi), 0.0, 180.0)


def getup_pose(f, F, P):
    k = keyframes(GETUP, 1.0 - f.getup_t / float(f.getup_total))
    set_legs(P, F, {'lthigh': -k['lth'], 'rthigh': -k['rth'], 'lshin': k['lsh'], 'rshin': k['rsh']})
    arms_fwd(P, F, k['la'], k['ra'])
    P['lean'] = F * k['lean']
    P['head'] = F * k['head']
    P['follow'] = 0.5
    P['limb_w'] = 1.0


def locomotion(f, F, phi, P, crouched, airborne, stunned):
    fig = f.fig
    tick = f.game.tick
    breath = math.sin(tick * 0.09 + f.var * 1.7)
    sway = math.sin(tick * 0.031 + f.var)
    M = f.move_dir
    armed_aim = f.w['kind'] in ('gun', 'thrown') and not stunned
    moving = abs(f.walk_v) > 0.02 or (f.gnd_t <= 4 and f.walk_v)
    if f.slide_t > 0:
        sd = f.slide_dir
        set_legs(P, sd, {'lthigh': -88, 'rthigh': -80, 'lshin': 10, 'rshin': 25})
        P['lean'] = -sd * 38
        P['head'] = sd * 22
        if not armed_aim:
            arms_fwd(P, sd, -64, 52)
        return
    if f.ledge is not None:
        k = keyframes(LEDGE, f.ledge['t'] / float(f.ledge['total']))
        set_legs(P, F, {'lthigh': k['lth'], 'rthigh': k['rth'], 'lshin': k['lsh'], 'rshin': k['rsh']})
        arms_fwd(P, F, k['arm'], k['arm'] - 4)
        P['lean'] = F * k['lean']
        P['head'] = -F * k['head']
        P['bend'] = k['bend']
        P['follow'] = 0.7
        P['limb_w'] = 1.0
        return
    if f.scaling:
        legs = fig.sample('climb', f.phase)
        for k, v in legs.items():
            P[k] = v * (1 if F >= 0 else -1)
        P['lean'] = F * (6 + 4 * math.sin(f.phase))
        P['head'] = -F * 12 + F * 4 * math.sin(f.phase + 1.0)
        P['larm'], P['rarm'] = f.climb_arms()
        P['limb_w'] = 1.0
        return
    if airborne:
        air_pose(f, F, P, tick)
        return
    if f.land_t > 0:
        d = ease(f.land_t / float(f.land_total))
        set_legs(P, F, {'lthigh': -58 * d, 'rthigh': -42 * d, 'lshin': 102 * d, 'rshin': 88 * d})
        P['lean'] = F * 22 * d
        P['head'] = -F * 8 * d
        arms_fwd(P, F, 40 * d, 30 * d)
        P['limb_w'] = 1.0
        return
    if crouched:
        if moving:
            s, c = math.sin(f.phase * 1.3), math.cos(f.phase * 1.3)
            set_legs(P, F, {'lthigh': -62 + 26 * s, 'rthigh': -62 - 26 * s, 'lshin': 125 + 16 * c, 'rshin': 125 - 16 * c})
        else:
            set_legs(P, F, {'lthigh': -80, 'rthigh': -80, 'lshin': 130, 'rshin': 120})
        P['lean'] = F * (24 + 1.6 * breath)
        P['head'] = -F * 5
        arms_fwd(P, F, 28 + 4 * breath, 18)
        return
    if moving:
        run = abs(f.walk_v) > CLK.v(1.2)
        legs = fig.sample('run' if run else 'walk', f.phase)
        for k, v in legs.items():
            P[k] = v * (1 if M >= 0 else -1)
        bob = math.sin(f.phase * 2 - 0.6)
        P['lean'] = M * ((11 + 2.5 * bob) if run else (3.5 + 1.2 * bob))
        P['head'] = -P['lean'] * 0.7
        amp = 52 if run else 26
        swing = math.sin(f.phase) * amp * M
        s = -F
        P['larm'] = -swing - 6 * s - (s * 10 if run else 0)
        P['rarm'] = swing + 6 * s + (s * 10 if run else 0)
        return
    idle_pose(f, F, P, tick, breath, sway)


def idle_pose(f, F, P, tick, breath, sway):
    f.idle_t = f.idle_t + (tick - f.idle_last) if 0 < tick - f.idle_last <= 2 else 0
    f.idle_last = tick
    t = f.idle_t
    shift = math.sin(t * 0.021 + f.var * 2.3)
    cycle = CLK.sec(6.5)
    span = CLK.sec(1.8)
    n, r = divmod(t + int(f.var * 997) % cycle, cycle)
    env = math.sin(math.pi * r / span) ** 2 if r < span else 0.0
    kind = (n + int(f.var * 13)) % 3
    look = stretch = step = 0.0
    if t > CLK.sec(1.5):
        if kind == 0:
            look = env
        elif kind == 1:
            stretch = env
        else:
            step = env
    set_legs(P, F, {'lthigh': -3 * sway - 4 * shift - 14 * step, 'rthigh': 3 * sway + 4 * shift,
                    'lshin': 2 + 1.5 * sway + 3 * max(0.0, shift) + 10 * step, 'rshin': 2 - 1.5 * sway + 3 * max(0.0, -shift)})
    P['lean'] = F * (1.2 + 1.8 * breath + 1.5 * shift - 7 * stretch + 3 * step)
    P['head'] = -F * (1.5 * math.sin(tick * 0.05 + f.var) + 16 * look * math.sin(2 * math.pi * r / span) - 5 * stretch)
    arms_fwd(P, F, 6 + 4 * breath + 2 * sway + 46 * stretch, 3 - 3 * breath + 38 * stretch)


AIR = (
    dict(lth=-18, lsh=26, rth=10, rsh=34, la=104, ra=-46, lean=-3, head=-5),
    dict(lth=-56, lsh=84, rth=-18, rsh=66, la=82, ra=18, lean=5, head=0),
    dict(lth=-44, lsh=64, rth=16, rsh=30, la=74, ra=-34, lean=8, head=-4),
)


def air_pose(f, F, P, tick):
    """one continuous arc: drive off with a raised knee, tuck over the top, then open the legs for the landing"""
    goal = clampf(f.vy_est / CLK.v(0.6), -1.0, 1.0)
    if tick - f.air_last > 2:
        f.air_k = goal
    f.air_last = tick
    f.air_k += (goal - f.air_k) * 0.22
    u = f.air_k
    mid, end = AIR[1], AIR[2] if u > 0 else AIR[0]
    w = ease(abs(u))
    k = {n: mid[n] + (end[n] - mid[n]) * w for n in mid}
    travel = f.cur_vx * F
    stride = clampf(travel / CLK.v(1.4), -1.0, 1.0)
    k['lth'] -= 14 * stride
    k['rth'] += 14 * stride
    sway = math.sin(tick * 0.22 + f.var) * 14 * clampf((-f.vy_est / CLK.v(1.0)) - 0.8, 0.0, 1.0)
    set_legs(P, F, {'lthigh': k['lth'], 'rthigh': k['rth'], 'lshin': k['lsh'], 'rshin': k['rsh']})
    arms_fwd(P, F, k['la'] + sway, k['ra'] - sway)
    P['lean'] = F * (k['lean'] + 3 * stride)
    P['head'] = F * k['head']
    P['follow'] = 0.45


def adapt_legs(f, F, P, crouched, airborne, stunned):
    f.foot_drop = 0
    if (airborne or stunned or crouched or f.scaling or f.slide_t > 0 or f.land_t > 0 or f.parry_t > 0
            or abs(f.walk_v) > 0.02 or not f.grounded or not f.box_on or f.cut):
        return
    world = f.game.world
    base = f.foot_y
    gaps = []
    for n in ('lshin', 'rshin'):
        part = f.fig.parts.get(n)
        if part is None or n in f.severed or n in f.fig._detached:
            return
        x0 = int(part.transform.x)
        gap = 9
        for xx in (x0, x0 + 1):
            for k in range(0, 9):
                if world.terrain_at(xx, base - 1 - k):
                    gap = min(gap, k)
                    break
        gaps.append(gap)
    reachable = [g for g in gaps if g <= 3]
    drop = min(3, max(reachable)) if reachable and max(gaps) <= 3 else 0
    if max(gaps) > 3:
        drop = 0
    full = 4.0 if f.spec['size'] == 'normal' else 4.0
    f.foot_drop = drop
    if not drop and max(gaps) <= 3:
        return
    for n, e in zip(('lthigh', 'rthigh'), gaps):
        side = 'l' if n == 'lthigh' else 'r'
        if e > 3:
            P[n] = F * 10.0
            P[side + 'shin'] = F * 24.0
            continue
        reach = clampf(full - drop + min(e, drop), 1.3, full)
        t = math.degrees(math.acos(min(1.0, reach / full)))
        P[n] = -F * t
        P[side + 'shin'] = F * 2.0 * t
    if drop or max(gaps) > 3:
        P['limb_w'] = 1.0


def clampf(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


DIMS_LEG = {'normal': 2.0, 'heavy': 2.0}


def compute(f, phi, F, stunned, crouched, airborne):
    P = blank()
    tick = f.game.tick
    w = f.w
    kind = w['kind']
    f.atk_shift = 0
    if f.atk_t > 0 and f.atk_kind in ('punch', 'kick', 'swing'):
        t = 1.0 - f.atk_t / float(f.atk_total)
        planted = not (airborne or crouched or f.scaling or f.slide_t > 0 or abs(f.walk_v) > 0.02)
        if f.atk_kind != 'kick':
            locomotion(f, F, phi, P, crouched, airborne, stunned)
        attack_pose(f, F, P, t, planted)
        return P
    if f.getup_t > 0 and not f.scaling:
        getup_pose(f, F, P)
        return P
    locomotion(f, F, phi, P, crouched, airborne, stunned)
    adapt_legs(f, F, P, crouched, airborne, stunned)
    if f.parry_t > 0:
        up = -150 if F > 0 else 150
        P['larm'] = P['rarm'] = up
        set_legs(P, F, {'lthigh': -26, 'rthigh': 14, 'lshin': 38, 'rshin': 22})
        P['lean'] = -F * 8
        P['head'] = F * 7
        P['limb_w'] = 1.0
        return P
    if stunned:
        P['larm'], P['rarm'] = rnd(-40, 40), rnd(-40, 40)
        P['lthigh'], P['rthigh'] = 8 * math.sin(tick * 0.6), -8 * math.sin(tick * 0.6)
        P['lshin'] = P['rshin'] = F * 26
        P['lean'] = 10 * math.sin(tick * 0.35 + f.var)
        P['head'] = 28 * math.sin(tick * 0.5 + 1.0 + f.var)
        P['follow'] = 0.5
        return P
    if kind in ('gun', 'thrown') and not f.scaling:
        a = arm_angle_of(phi)
        P['larm'], P['rarm'] = (a, a + 8) if F > 0 else (a - 8, a)
        s = math.sin(phi)
        P['lean'] += -F * 9 * s
        P['head'] += -F * 9 * s
        if f.reload_t > 0:
            P['head'] += F * 10
            P['lean'] += F * 3
        P['lean'] += -F * f.recoil
        P['head'] += -F * f.recoil * 0.6
        P['limb_w'] = 1.0
    age = tick - f.last_hit_t
    if 0 <= age < 9:
        k = 1.0 - age / 9.0
        P['lean'] += -F * 17 * k
        P['head'] += -F * 24 * k
        if kind not in ('gun', 'thrown'):
            P['larm'] += F * (30 if F > 0 else 24) * k
            P['rarm'] += F * (24 if F > 0 else 30) * k
        P['follow'] = 0.7
    return P


def arm_angle_of(phi):
    return arm_angle(math.cos(phi), math.sin(phi) * 0.5)
