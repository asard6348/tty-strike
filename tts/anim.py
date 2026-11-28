import math

from .util import CLK, rnd, arm_angle

PUNCH = [
    (0.00, dict(lean=0, head=0, thr=25, grd=55, fth=4, fsh=6, bth=-4, bsh=6)),
    (0.28, dict(lean=-10, head=4, thr=-42, grd=88, fth=16, fsh=24, bth=-28, bsh=36)),
    (0.45, dict(lean=24, head=9, thr=94, grd=142, fth=46, fsh=10, bth=-52, bsh=12)),
    (0.64, dict(lean=18, head=7, thr=90, grd=136, fth=40, fsh=12, bth=-46, bsh=14)),
    (1.00, dict(lean=2, head=0, thr=28, grd=58, fth=6, fsh=8, bth=-6, bsh=8)),
]

KICK = [
    (0.00, dict(lean=0, head=0, kth=4, ksh=6, pth=-4, psh=6, af=25, ab=25)),
    (0.30, dict(lean=14, head=-4, kth=-40, ksh=84, pth=10, psh=18, af=-20, ab=70)),
    (0.42, dict(lean=12, head=-3, kth=-44, ksh=92, pth=12, psh=20, af=-26, ab=76)),
    (0.58, dict(lean=-28, head=9, kth=92, ksh=4, pth=-4, psh=24, af=104, ab=-74)),
    (0.76, dict(lean=-22, head=7, kth=86, ksh=8, pth=-4, psh=26, af=96, ab=-66)),
    (1.00, dict(lean=0, head=0, kth=6, ksh=8, pth=-4, psh=8, af=28, ab=26)),
]

GETUP = [
    (0.00, dict(lean=48, head=26, lth=96, lsh=118, rth=54, rsh=96, la=-34, ra=-74)),
    (0.35, dict(lean=40, head=20, lth=100, lsh=112, rth=72, rsh=88, la=24, ra=-20)),
    (0.70, dict(lean=22, head=10, lth=58, lsh=64, rth=40, rsh=54, la=52, ra=40)),
    (1.00, dict(lean=0, head=0, lth=4, lsh=6, rth=-4, rsh=6, la=25, ra=25)),
]

SWING = [
    (0.00, dict(lean=0, head=0, arm=25, fth=4, fsh=6, bth=-4, bsh=6)),
    (0.26, dict(lean=-17, head=-6, arm=196, fth=10, fsh=22, bth=-16, bsh=28)),
    (0.45, dict(lean=22, head=10, arm=104, fth=40, fsh=10, bth=-46, bsh=12)),
    (0.64, dict(lean=30, head=12, arm=42, fth=42, fsh=10, bth=-48, bsh=14)),
    (1.00, dict(lean=3, head=0, arm=26, fth=6, fsh=8, bth=-6, bsh=8)),
]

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
    P['larm'] = -F * left
    P['rarm'] = -F * right


def set_legs(P, F, vals):
    if F >= 0:
        for k, v in vals.items():
            P[k] = v
        return
    for k, v in vals.items():
        P[('r' if k[0] == 'l' else 'l') + k[1:]] = -v


def attack_pose(f, F, P, t):
    kind = f.atk_kind
    P['follow'] = 0.85
    P['limb_w'] = 1.0
    if kind == 'punch':
        k = keyframes(PUNCH, t)
        left_throws = f.punch_side == 0
        thr, grd = k['thr'], k['grd']
        arms_fwd(P, F, thr if left_throws else grd, grd if left_throws else thr)
        front, back = ('lthigh', 'rthigh') if left_throws else ('rthigh', 'lthigh')
        fs, bs = front.replace('thigh', 'shin'), back.replace('thigh', 'shin')
        P[front], P[fs] = -F * k['fth'], F * k['fsh']
        P[back], P[bs] = -F * k['bth'], F * k['bsh']
    elif kind == 'kick':
        k = keyframes(KICK, t)
        P['lthigh'], P['lshin'] = -F * k['kth'], F * k['ksh']
        P['rthigh'], P['rshin'] = -F * k['pth'], F * k['psh']
        arms_fwd(P, F, k['af'], k['ab'])
    else:
        k = keyframes(SWING, t)
        arms_fwd(P, F, k['arm'], k['arm'])
        f.swing_ang = P['larm']
        P['lthigh'], P['lshin'] = -F * k['fth'], F * k['fsh']
        P['rthigh'], P['rshin'] = -F * k['bth'], F * k['bsh']
    P['lean'] = F * k['lean']
    P['head'] = F * k['head']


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
        d = (1 if f.cur_vx > 0 else -1) if abs(f.cur_vx) > CLK.v(0.1) else F
        rising = f.vy_est > 0.02
        flail = math.sin(tick * 0.5 + f.var) * 10
        if rising:
            set_legs(P, d, {'lthigh': -24, 'rthigh': 28, 'lshin': 50, 'rshin': 38})
            P['lean'] = d * 7
            P['head'] = -d * 4
            arms_fwd(P, d, 168, 132)
        else:
            set_legs(P, d, {'lthigh': 14 + flail, 'rthigh': -(14 - flail), 'lshin': 20 + flail, 'rshin': 20 - flail})
            P['lean'] = -d * 4
            P['head'] = -d * 5
            arms_fwd(P, d, 108 + flail * 1.4, -54 - flail)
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
    P['lthigh'] = F * (-3 * sway - 4 * shift - 14 * step)
    P['rthigh'] = F * (3 * sway + 4 * shift)
    P['lshin'] = F * (2 + 1.5 * sway + 3 * max(0.0, shift) + 10 * step)
    P['rshin'] = F * (2 - 1.5 * sway + 3 * max(0.0, -shift))
    P['lean'] = F * (1.2 + 1.8 * breath + 1.5 * shift - 7 * stretch + 3 * step)
    P['head'] = -F * (1.5 * math.sin(tick * 0.05 + f.var) + 16 * look * math.sin(2 * math.pi * r / span) - 5 * stretch)
    arms_fwd(P, F, 6 + 4 * breath + 2 * sway + 46 * stretch, 3 - 3 * breath + 38 * stretch)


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
    if f.atk_t > 0 and f.atk_kind in ('punch', 'kick', 'swing'):
        t = 1.0 - f.atk_t / float(f.atk_total)
        attack_pose(f, F, P, t)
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
        P['larm'], P['rarm'] = a, a + (8 if F > 0 else -8)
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
            P['larm'] += F * 30 * k
            P['rarm'] += F * 24 * k
        P['follow'] = 0.7
    return P


def arm_angle_of(phi):
    return arm_angle(math.cos(phi), math.sin(phi) * 0.5)
