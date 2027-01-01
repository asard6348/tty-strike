from . import __version__
from .util import px, PX

# ---------------------------------------------------------------- WEAPONS
def _g(**kw):
    base = dict(kind='gun', slot='main', dmg=10, rate=0.2, mag=10, reload=1.2, spread=2.0, speed=2.6, pellets=1,
                life=1.6, cut=1.0, blast=0, blastdmg=0, force=1.0, pierce=0, auto=False, proj='bullet',
                color=(255, 240, 160), sfx='shot_rifle', recoil=0.3, mass=1.0, gravity=0.0, sprite='███', heavy=False)
    base.update(kw)
    return base


WEAPONS = {
    'fists': dict(name='Fists', kind='fist', slot='melee', dmg=8, rate=0.27, reach=3, cut=0, force=1.0, sprite=''),
    'knife': dict(name='Combat Knife', kind='melee', slot='melee', dmg=15, rate=0.26, reach=4, cut=1, force=0.6,
                  sfx='slash', sprite='██', color=(210, 230, 255), blade=True, stun=0),
    'baton': dict(name='Shock Baton', kind='melee', slot='melee', dmg=11, rate=0.34, reach=5, cut=0, force=1.1,
                  sfx='zap', sprite='███', color=(120, 200, 255), blade=False, stun=0.7),
    'katana': dict(name='Plasma Katana', kind='melee', slot='melee', dmg=30, rate=0.42, reach=7, cut=2, force=0.9,
                   sfx='slash', sprite='████', color=(255, 80, 200), blade=True, stun=0, deflect=True),
    'axe': dict(name='Breach Axe', kind='melee', slot='melee', dmg=36, rate=0.62, reach=6, cut=2, force=1.6,
                sfx='slash', sprite='████', color=(255, 150, 70), blade=True, stun=0, terrain=1.5),
    'maul': dict(name='Gravity Maul', kind='melee', slot='melee', dmg=46, rate=0.95, reach=6, cut=3, force=3.2,
                 sfx='maul', sprite='████', color=(180, 140, 255), blade=False, stun=0.5, terrain=3.2, shake=1.0),
    'pistol': _g(name='Ion Pistol', slot='side', dmg=16, rate=0.26, mag=12, reload=1.0, spread=1.5, sfx='shot_pistol',
                 sprite='██', color=(120, 240, 255)),
    'revolver': _g(name='Magnum', slot='side', dmg=40, rate=0.55, mag=6, reload=1.7, spread=1.0, sfx='shot_magnum',
                   force=2.2, cut=1.6, sprite='██', speed=3.2, recoil=0.7),
    'machine_pistol': _g(name='Machine Pistol', slot='side', dmg=8, rate=0.07, mag=24, reload=1.2, spread=5.5, auto=True,
                         sfx='shot_smg', sprite='███', speed=2.5),
    'smg': _g(name='SMG-7', dmg=9, rate=0.065, mag=32, reload=1.4, spread=4.5, auto=True, sfx='shot_smg', sprite='████'),
    'rifle': _g(name='AR-9 Rifle', dmg=15, rate=0.1, mag=30, reload=1.6, spread=2.4, auto=True, sfx='shot_rifle', sprite='█████'),
    'shotgun': _g(name='Pump Shotgun', dmg=9, pellets=8, rate=0.85, mag=6, reload=2.2, spread=9, speed=2.2, life=0.5,
                  force=1.0, cut=0.8, sfx='shot_shotgun', sprite='█████', recoil=0.9),
    'sawedoff': _g(name='Sawed-Off', slot='side', dmg=10, pellets=12, rate=0.5, mag=2, reload=1.6, spread=15, speed=2.0,
                   life=0.35, cut=0.8, sfx='shot_shotgun', sprite='███', recoil=1.0),
    'sniper': _g(name='Lancer Sniper', dmg=88, rate=1.3, mag=5, reload=2.2, spread=0.15, speed=8, life=2.0, pierce=1,
                 cut=1.4, force=3.0, sfx='shot_sniper', sprite='████████', recoil=1.0),
    'plasma': _g(name='Plasma Rifle', dmg=20, rate=0.14, mag=40, reload=1.8, spread=2.0, speed=1.9, life=1.3, cut=1.8,
                 blast=2, blastdmg=8, auto=True, proj='plasma', color=(255, 70, 230), sfx='shot_plasma', sprite='█████', force=0.8),
    'railgun': _g(name='Railgun', dmg=150, rate=1.6, mag=4, reload=2.6, spread=0.0, speed=16, life=1.2, pierce=6,
                  cut=2.0, force=4.0, proj='rail', color=(160, 255, 255), sfx='shot_rail', sprite='█████████', recoil=1.4,
                  tunnel=26),
    'arc': _g(name='Arc Caster', dmg=26, rate=0.5, mag=12, reload=2.0, spread=0.0, speed=20, life=0.4, pierce=99,
              cut=1.0, force=1.0, proj='beam', color=(255, 255, 120), sfx='shot_arc', sprite='████', tunnel=14),
    'rocket': _g(name='Rocket Launcher', dmg=45, rate=1.2, mag=1, reload=2.6, spread=0.5, speed=1.1, life=3.0,
                 proj='rocket', blast=7, blastdmg=95, cut=1.0, force=4.0, color=(255, 170, 60), sfx='shot_rocket',
                 sprite='████████', recoil=1.2, heavy=True),
    'launcher': _g(name='Grenade Launcher', dmg=20, rate=0.9, mag=4, reload=2.4, spread=1.0, speed=1.5, life=2.4,
                   proj='grenade', blast=5, blastdmg=70, cut=1.0, force=3.0, gravity=0.045, color=(180, 255, 120),
                   sfx='shot_launcher', sprite='█████'),
    'flamer': _g(name='Flamethrower', dmg=3.5, rate=0.045, mag=90, reload=2.4, spread=8, speed=1.0, life=0.55, cut=0.0,
                 auto=True, proj='flame', color=(255, 140, 30), sfx='shot_flame', sprite='██████', pierce=99, heavy=True),
    'minigun': _g(name='Vulcan Minigun', dmg=7, rate=0.03, mag=150, reload=3.0, spread=7, auto=True, sfx='shot_smg',
                  sprite='██████', heavy=True, speed=2.8, cut=0.8),
    'grenade': dict(name='Frag Grenade', kind='thrown', slot='throw', dmg=10, rate=0.6, fuse=2.0, blast=5, blastdmg=75,
                    cut=1.0, force=3.0, sfx='throw', sprite='█', color=(255, 220, 120), mag=1, reload=0),
    'mine': dict(name='Proximity Mine', kind='thrown', slot='throw', dmg=10, rate=0.6, fuse=-1, blast=5, blastdmg=85,
                 cut=1.0, force=3.0, sfx='throw', sprite='██', color=(255, 60, 60), mag=1, reload=0),
}
# widen weapon sprites to 2-cell pixels
for _w in WEAPONS.values():
    if _w.get('sprite'):
        _w['sprite'] = px(_w['sprite'])
MELEE_IDS = [k for k, v in WEAPONS.items() if v['kind'] == 'melee']
SIDE_IDS = [k for k, v in WEAPONS.items() if v['kind'] == 'gun' and v['slot'] == 'side']
MAIN_IDS = [k for k, v in WEAPONS.items() if v['kind'] == 'gun' and v['slot'] == 'main']
GUN_IDS = SIDE_IDS + MAIN_IDS
THROW_IDS = ['grenade', 'mine']
LOOT_COMMON = ['pistol', 'smg', 'rifle', 'shotgun', 'knife', 'baton', 'machine_pistol', 'sawedoff']
LOOT_RARE = ['revolver', 'sniper', 'plasma', 'launcher', 'axe', 'katana', 'arc']
LOOT_EPIC = ['railgun', 'rocket', 'minigun', 'flamer', 'maul']

# ---------------------------------------------------------------- FIGHTERS
BASE_PART_HP = {'head': 42, 'torso': 120, 'arm': 40, 'forearm': 30, 'thigh': 55, 'shin': 45}
PART_DMG_MULT = {'head': 2.2, 'torso': 1.0, 'arm': 0.75, 'forearm': 0.75, 'thigh': 0.8, 'shin': 0.7}

FIGHTERS = {
    'player': dict(look='player', name='Operative', team=0, hp=1.0, speed=1.0, size='normal', armor=(70, 190, 230), skin=(255, 214, 170),
                   visor=(0, 255, 255), blood=(200, 20, 30), weapons=['pistol', 'smg'], melee='fists', ai='player', score=0),
    'marine': dict(look='marine', name='Marine', team=0, hp=1.1, speed=0.95, size='normal', armor=(70, 200, 110), skin=(240, 200, 160),
                   visor=(120, 255, 160), blood=(200, 20, 30), weapons=['rifle', 'pistol'], melee='knife', ai='ally',
                   aim=0.8, score=0),
    'trooper': dict(look='trooper', name='Trooper', team=1, hp=1.0, speed=0.9, size='normal', armor=(210, 70, 60), skin=(230, 190, 150),
                    visor=(255, 90, 40), blood=(190, 20, 30), weapons=['rifle', 'smg', 'pistol'], melee='fists',
                    ai='soldier', aim=0.55, sight=70, score=100),
    'gunner': dict(look='gunner', name='Gunner', team=1, hp=1.2, speed=0.85, size='normal', armor=(200, 120, 50), skin=(230, 190, 150),
                   visor=(255, 200, 60), blood=(190, 20, 30), weapons=['shotgun', 'sawedoff', 'smg'], melee='baton',
                   ai='soldier', aim=0.5, sight=55, score=120),
    'sniper': dict(look='sniper', name='Marksman', team=1, hp=0.8, speed=0.8, size='normal', armor=(150, 70, 190), skin=(230, 190, 150),
                   visor=(255, 60, 255), blood=(190, 20, 30), weapons=['sniper'], melee='knife', ai='sniper',
                   aim=0.9, sight=110, score=160),
    'rocketeer': dict(look='rocketeer', name='Rocketeer', team=1, hp=1.1, speed=0.8, size='normal', armor=(230, 140, 40), skin=(230, 190, 150),
                      visor=(255, 220, 0), blood=(190, 20, 30), weapons=['rocket', 'launcher'], melee='fists',
                      ai='soldier', aim=0.5, sight=75, score=200),
    'cyborg': dict(look='cyborg', name='Cyborg', team=1, hp=1.6, speed=1.0, size='normal', armor=(120, 130, 150), skin=(170, 180, 200),
                   visor=(255, 30, 60), blood=(60, 190, 255), weapons=['plasma', 'arc', 'rifle'], melee='katana',
                   ai='soldier', aim=0.75, sight=85, robot=True, score=260),
    'brute': dict(look='brute', name='Brute', team=1, hp=3.0, speed=0.8, size='heavy', armor=(140, 40, 40), skin=(200, 150, 120),
                  visor=(255, 40, 40), blood=(150, 10, 20), weapons=['minigun', 'flamer'], melee='maul', ai='brute',
                  aim=0.4, sight=60, score=400),
    'warden': dict(look='warden', name='Warden', team=1, hp=6.0, speed=0.7, size='heavy', armor=(60, 60, 80), skin=(150, 160, 180),
                   visor=(255, 0, 90), blood=(60, 190, 255), weapons=['minigun', 'rocket', 'railgun'], melee='maul',
                   ai='brute', aim=0.6, sight=100, robot=True, score=1200),
    'civilian': dict(look='civilian', name='Civilian', team=2, hp=0.7, speed=0.85, size='normal', armor=(190, 190, 160), skin=(240, 200, 170),
                     visor=(240, 200, 170), blood=(200, 20, 30), weapons=[], melee='fists', ai='civilian', score=-50),
    'scientist': dict(look='scientist', name='Scientist', team=2, hp=0.7, speed=0.85, size='normal', armor=(235, 235, 245), skin=(240, 200, 170),
                      visor=(120, 200, 255), blood=(200, 20, 30), weapons=['pistol'], melee='fists', ai='civilian',
                      score=-50),
    'drone': dict(name='Hunter Drone', team=1, hp=0.5, speed=1.2, size='drone', armor=(160, 40, 60), skin=(255, 40, 80),
                  visor=(255, 40, 80), blood=(255, 160, 40), weapons=['machine_pistol'], melee='fists', ai='drone',
                  aim=0.5, sight=70, robot=True, score=140),
    'turret': dict(name='Sentry Turret', team=1, hp=1.0, speed=0, size='turret', armor=(150, 80, 80), skin=(255, 60, 60),
                   visor=(255, 60, 60), blood=(255, 160, 40), weapons=['rifle'], melee='fists', ai='turret',
                   aim=0.65, sight=80, robot=True, score=150),
}
def _look(helmet, trim, pack, boots, emblem=None, face=None):
    return dict(helmet=helmet, trim=trim, pack=pack, boots=boots, emblem=emblem or trim, face=face)


LOOKS = {
    'player': _look((35, 105, 150), (190, 250, 255), (30, 75, 105), (45, 65, 90), (255, 255, 255)),
    'marine': _look((45, 115, 70), (200, 255, 190), (75, 100, 50), (50, 70, 45), (255, 240, 150)),
    'trooper': _look((120, 35, 35), (255, 180, 100), (90, 40, 35), (60, 30, 30)),
    'gunner': _look((105, 65, 30), (255, 220, 90), None, (70, 45, 25), (255, 240, 160)),
    'sniper': _look((85, 35, 120), (225, 160, 255), (60, 30, 90), (45, 25, 65), face=(85, 35, 120)),
    'rocketeer': _look((95, 75, 40), (255, 235, 0), (110, 120, 70), (70, 55, 30), (255, 90, 40)),
    'cyborg': _look((185, 195, 215), (90, 100, 125), (70, 75, 95), (60, 65, 85), (255, 40, 70), face=(120, 130, 150)),
    'brute': _look((85, 25, 25), (225, 205, 180), (70, 60, 60), (55, 30, 30), (255, 140, 40)),
    'warden': _look((35, 35, 50), (255, 0, 90), (110, 0, 55), (30, 30, 45), (255, 210, 60), face=(60, 60, 80)),
    'civilian': _look((105, 70, 40), (120, 110, 90), None, (80, 60, 45), (150, 140, 110)),
    'scientist': _look((205, 205, 215), (90, 160, 255), None, (70, 70, 85), (90, 160, 255)),
}

ENEMY_TIERS = [
    ['trooper', 'trooper', 'gunner'],
    ['trooper', 'gunner', 'sniper', 'drone'],
    ['trooper', 'gunner', 'sniper', 'rocketeer', 'drone', 'cyborg'],
    ['gunner', 'rocketeer', 'cyborg', 'cyborg', 'brute', 'drone'],
    ['cyborg', 'brute', 'rocketeer', 'drone', 'sniper'],
]

# ---------------------------------------------------------------- MATERIALS
MATERIALS = {
    'bed': dict(tough=0.0, chars='█', color='bed', name='Bedrock'),
    'rock': dict(tough=0.55, chars='█', color='rock', name='Rock'),
    'dirt': dict(tough=1.0, chars='█', color='dirt', name='Soil'),
    'turf': dict(tough=1.0, chars='█', color='turf', name='Turf'),
    'metal': dict(tough=0.4, chars='█', color='metal', name='Steel'),
    'hazard': dict(tough=0.45, chars='█', color='hazard', name='Hazard plate'),
    'glass': dict(tough=3.0, chars='█', color='glass', name='Glass', alpha=0.4),
    'wood': dict(tough=1.4, chars='█', color='wood', name='Wood'),
    'strut': dict(tough=0.5, chars='█', color='metal', name='Strut', alpha=0.6),
    'hull': dict(tough=0.5, chars='█', color='metal', name='Hull'),
    'door': dict(tough=0.0, chars='█', color='hazard', name='Blast door'),
}
BRUSH_MATS = ['dirt', 'rock', 'metal', 'glass', 'wood', 'hazard', 'turf']

# ---------------------------------------------------------------- MISC
TIPS = [
    'Everything breaks. Dig your own tunnels with explosives.',
    'Perfect parries deflect melee strikes and stun the attacker.',
    'Headshots deal more than double damage.',
    'Unsupported terrain collapses. Cut the ground out from under them.',
    'Lose a limb and you will bleed out. Medkits restore blood.',
    'Railguns punch through walls and everyone behind them.',
    'Crates hold loot. Barrels hold regret.',
    'Slide kicks knock enemies off their feet.',
    'Rescued civilians pay back in medkits.',
    'Use ragdoll [X] to dodge under fire and fall off ledges safely.',
    'Maul the ground to open shortcuts.',
    'Allies follow you. They also trip over mines.',
]
CREDITS = [
    ('TTY STRIKE', 'roguelite terminal shooter'),
    ('Version', __version__),
    ('Design and code', 'asard6348'),
    ('Engine', 'TTY Engine by asard6348'),
    ('Language', 'Python (+ Rust)'),
    ('Sound', 'Synthesised live from sound.melody'),
    ('Music', 'Menu:\nSpace Shooter (Loop)\nAlex McCulloch\n CC0 1.0\n\nGame:\nOrbital Colossus\n from Space Boss Battle Theme\nThrust Sequence\nn-Dimensions\nMusic by Matthew Pablo\n www.matthewpablo.com\n CC BY 3.0\n\nGameover:\nV Ozhidanii Tepla\nshiru8bit\n CC BY 3.0\n\nSandbox:\nAgent 6\nTrevor Lentz\n CC BY-SA 3.0\n\nLicenses:\n creativecommons.org/publicdomain/zero/1.0\n creativecommons.org/licenses/by/3.0\n creativecommons.org/licenses/by-sa/3.0\n Source links: music/CREDITS.txt'),
    ('Thanks', 'for playing'),
]
