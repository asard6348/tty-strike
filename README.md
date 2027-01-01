# TTY STRIKE

A roguelite terminal shooter with fully destructible, procedurally generated worlds, built on [TTY Engine](https://github.com/asard6348/tty-engine).

## Installation

Download the file for your system from the [latest release](https://github.com/asard6348/tty-strike/releases/latest).
No Python is needed. Put it in its own folder, because saves, settings and `music/` live next to it.

- **Windows:** run the `.exe`. If SmartScreen appears, choose **More info**, then **Run anyway**.
- **Linux:** `chmod +x tty-strike-*-linux-x64` (`*-linux-arm64` on ARM, not Android), then run it or double-click it to open it in a terminal.
- **macOS (Apple silicon):** `chmod +x tty-strike-*-macos-arm64`, then
  `xattr -d com.apple.quarantine tty-strike-*-macos-arm64` if macOS blocks it, then run it or double-click it.

To update, replace the executable and keep the rest of the folder.

### Run from source

Install [Python](https://www.python.org/downloads/) 3.9 or newer and [Git](https://git-scm.com), download the source
code from the release page, unpack it and run in that folder:

```
python -m pip install --upgrade -r requirements.txt
python tty_strike.py
```

If `python` is not found, use `py` on Windows or `python3` on macOS and Linux.

The game needs a terminal with mouse reporting and a font that has block and box-drawing glyphs
(Windows Terminal, iTerm2, kitty, WezTerm, Alacritty, GNOME Terminal all work). 120x36 or larger is recommended;
it runs down to 80x24. Set `TTS_DEBUG=1` to see FPS and player coordinates in the top bar.

Terminal compatibility lives in Settings > Graphics: **Colors** (Auto, True color, 256, 16 or None) and **Characters**:

| Characters | Symbols | Menu and HUD text |
| --- | --- | --- |
| Unicode | everything | block letters |
| Basic | common box, shade and block symbols | block letters |
| Blocks | full and half blocks, lines drawn with ASCII | block letters |
| Plain text | as Basic | normal letters |
| ASCII | ASCII only | normal letters |

On start the game checks what the terminal can show and lowers **Characters** if needed. A terminal cannot report
a glyph missing from its font, so lower it by hand if you still see boxes or question marks. *None* turns colour off
and draws the world as ASCII art, shading the ground with a character ramp instead of colour.

Settings > Controls has **Aim sensitivity** and **Cursor sensitivity** for keyboard play.

## Menus

- **Singleplayer** opens the side menu. Its first row, **Mode**, switches between **Campaign** (three save slots, each
  with an X button to delete it, then difficulty, enemy density, allied squad, civilians, world size, biome, seed,
  friendly fire, destruction, dismemberment, fall damage and perma-death) and **Sandbox** (arena, world size, biome,
  seed, god mode and the same toggles, with its own three slots).
- **Multiplayer** hosts or joins a co-op run over the network (see below).
- **Settings** has Player (name, resets), Graphics, Audio and Controls (every action is rebindable). Graphics options never
  change gameplay. Everything, plus player name and lifetime stats, is saved in `config.json`.
- **Credits**, **Quit**.
- Every menu shows its controls in a footer line. The main menu background drifts with the mouse (a gentle sway when it
  has not moved), and the Difficulty row also scales how well enemies aim and react, not only the damage you take.

## How it plays

- Each run is a chain of procedurally generated sectors: terrain, caves, crashed ships, bunkers, towers, platforms,
  bridges, barricades, crates, barrels and lamps, in five biomes (neon, amber, ice, toxic, crimson). Reach the beacon and
  press **E** to extract to the next sector. Enemy tiers get tougher the deeper you go.
- A run is a roguelite loop. With **Perma-death** on (the default) dying deletes the save slot and ends the run, while
  lifetime stats, best depth and best score carry over. With it off you respawn instead. The game saves at the start of
  each sector and on **Save & quit**, and the death screen offers **Restart run** (fresh sector 1, same options).
- Enemies: troopers, gunners, marksmen, rocketeers, cyborgs, brutes, hunter drones, sentry turrets and wardens.
  Ground enemies move the way you do: they jump, climb ladders, take off from them, find a ladder to reach you above or
  below, shoot or kick their way through obstacles, lead moving targets, switch to fists or melee up close and crouch
  under fire. From Standard up they also pull levers to open doors that block them. Difficulty scales their aim,
  lead, reaction time and crouching. Every weapon a fighter carries drops when it dies. Allied marines follow you. Civilians and scientists can be rescued (or not) and pay back in medkits.
- Fists, kick, slide kick, five melee weapons (knife, baton, plasma katana, breach axe, gravity maul) and 15 guns
  (pistols, SMGs, rifles, shotguns, sniper, plasma, railgun, arc caster, rocket and grenade launchers, flamethrower,
  minigun), plus grenades and mines. Loot comes in common, rare and epic tiers.
- Each limb has its own hit points. Shot-off limbs and heads are real objects; losing a leg means bleeding out.
  A living fighter's head comes off only with the killing blow or a broken neck.
  A fighter with no legs falls and can still punch and shoot but not kick. A fighter with no arms puts weapons away and
  can only kick. Knocked-out fighters (ragdolled by a blast or a hit) can do nothing until they recover. Corpses are
  phantom: you walk through them, bullets still hit them and tear them apart, and they pile up on each other.
- Structures are meant to be passable. Towers have walk-through legs, an inner ladder and a solid sniper platform
  that can still be toppled. Bunkers have a roof ladder. The crashed ship has open ends, and its blast door is opened
  and closed with the levers on either side (**E**).
- New players get control signs on the back wall of the starter station, an `EXIT >> n` pointer and a **How to play**
  page in the pause menu.

## Controls (defaults)

Every action has a primary and a secondary bind (Settings, Controls).

| Action | Key |
|---|---|
| Move / jump / climb up (ladders are climbed fast) | A D / W or Space |
| Leave a ladder | hold A or D while climbing, jump toward it holding a direction |
| Crouch, slide (crouch while running), climb down | S |
| Ledge climb | jump at an edge while holding A or D toward it; S lets go; keep holding jump to jump again at the top |
| Wall jump | press jump in the air while touching a wall |
| Attack / fire (hold to throw rapid punches with fists) | F or LMB |
| Kick (the leg winds back before it strikes, and the recovery is slow) | C or MMB |
| Parry / block (tap right before a melee hit for a perfect parry) | L or RMB |
| Reload | R |
| Use, pick up, rescue, extract, pull levers | E |
| Throw grenade | G |
| Drop held item | K (one grenade at a time; guns keep their ammo) |
| Switch weapon | wheel, Q, 1 2 3 |
| Go limp (ragdoll), keeping your momentum | X |
| Team roster: players, allies and rescued people with their health and condition | Tab |
| Chat / type a command | Enter / `/` |
| Aim without a mouse (real TTY) | Up / Down turn the aim around a circle, Left / Right switch sides |
| Pause (Resume, How to play, Settings, Save & quit) | Esc |

Keys 1 2 3, Esc, Enter, Backspace and Delete are reserved. A key or mouse button can be bound to one action only,
except that Attack and Tool fire, Parry and Tool erase, and Team roster and Palette may share a bind. In the controls list, Left / Right picks
the column, Enter rebinds it and Delete clears it.

You cannot shoot, kick or throw while moving on a ladder and the weapon is hidden; stop and hang still to fight.
Movement is forgiving: coyote time, a jump buffer and a step-down snap keep small steps from turning into falls.
Fall damage only starts after the first landing, and enemies do not notice you until then.

## Loadout

The **Loadout** rows in the menus set your primary weapon, sidearm, melee weapon and grenades for new runs and respawns.
A continued save keeps the gear it was saved with, and each player in multiplayer uses their own choice. Modes that hand
out their own gear (the versus modes, Demolition Job, Blade Duels and Boss Hunt) and the Daily Speedrun ignore it.

## Chat and cheats

Press **Enter** to type a message, or **/** to type a command. Esc cancels. Singleplayer pauses while you type;
multiplayer does not.

| Command | Effect |
|---|---|
| `/help` | list the commands |
| `/god` | toggle invulnerability |
| `/heal` | restore health and blood, stop bleeding |
| `/ammo` | refill ammunition and grenades |
| `/give <weapon>` | take a weapon, such as `rocket`, `railgun` or `machine_pistol` |
| `/spawn <kind> [count]` | spawn up to 10 fighters in front of you, such as `brute` or `civilian` |
| `/killall` | kill every enemy |
| `/tp <right> <up>` | move by that many cells (negative numbers go left or down) |
| `/revive` | bring back everyone who is down (multiplayer) |
| `/cheats on` or `off` | host only: allow guests to use commands |

Commands used are announced to everyone. After one, the run sets no new records or best score until it is restarted.

## HUD and feedback

Two panels at the top show an animated health bar, reload progress, low-ammo and low-health warnings and a score that
counts up. Hits and kills get markers, the screen edges flash red when you are hurt, each new sector opens with a banner
and a hint shows how to rescue a civilian. Quiet warnings tell you when the run has ended, or when a teammate is down,
dying or too far away. The crosshair sits on the wall or enemy in the way of your aim.

## Squad

Your marine squad is brought back to full strength in each new sector, and every surviving marine comes with you.
Rescued civilians come only if you do not leave them behind. Allies left far behind fight on their own and look for a
way back instead of teleporting to you.

## Sandbox

| Action | Key |
|---|---|
| Tool fire | F or LMB |
| Tool erase / remove / big blast | Z or RMB |
| Next tool | B |
| Next material or item | M |
| Tool size | [ ] or - =, wheel |
| Palette (while a tool other than fight is selected; with fight, Tab shows the team roster) | Tab |
| Free camera (moves with the movement keys) | V |
| Slow motion, god mode, clean up corpses and debris | T, H, N |

Tools: draw, spawn, blast, grab and throw, teleport. Without a mouse, the aim keys move a cursor that the tools act on. While a tool
other than fight is selected, binds shared with Tool fire or Tool erase drive the tool instead of your weapon.

## Multiplayer (co-op)

One player hosts: **Multiplayer > Host game** (port, optional password, the usual mission options). Everyone else uses
**Join game** with `host` or `host:port`. The host runs the whole game; guests send their controls and see the world
the host streams to them over the engine's `net` module (TCP, default port 7777). Everybody shares the sector, the score
and the enemies. Guests join at the starter station. A downed player respawns after a few seconds, guests at the station
and the host next to a living teammate. When everyone is down the run ends and nobody comes back until the host
restarts it. The pause menu does not stop the game for others, and neither does dying: the world keeps running behind the death screen. There are no saves in multiplayer.

The **Mode** row switches the hosted game between **Campaign** and **Sandbox**. In a multiplayer sandbox every player
has their own tool set: **B** cycles tools, **M** the material or item, **[ ]** or the wheel the size, left and right
click use the tool, **H** toggles god mode for yourself and **N** cleans up. The palette, free camera and slow motion
(**Tab**, **V**, **T**) stay with the host. Downed players respawn after two seconds, guests at the station, and the game never ends.

## Destruction

Terrain and structures are chunks of cells. Bullets, blades and explosions cut craters, disconnected pieces split off, and any
piece that is no longer connected to bedrock collapses as rigid debris and settles back into the world. Props, crates,
barrels, glass and fighters (cell by cell) are cut the same way. It is rigid-body chunk physics, not a per-pixel
cellular simulation: Python cannot afford that at terminal frame rates.

Anything left without support falls, whatever was holding it up, and structures that are already falling can still be
broken. Hard impacts break crates and rubble according to their material and hurt fighters who are knocked out or
unable to stand. Stairs, rubble and slopes are walked smoothly, and you can pull yourself up onto jagged ledges.

## Combat

- Every fighter collides through one invisible hitbox of fixed size. Its visible parts are weightless ghosts glued to it,
  so animations never change collision. Parts become real physical objects only when a fighter ragdolls, dies or is
  dismembered; bullets and melee still hit every individual part, and headshots deal more than double damage,
  though one hit to a player's head takes at most 75% of maximum health.
- Bullets are fast and drawn as streaks, fast movement leaves translucent afterimages and melee weapons leave a swing
  trail (toggles: Bullet tracers, Motion trails). Punches and kicks use the whole body and a sector-shaped hitbox.
- Explosives are easy to spot: a frag grenade's fuse light blinks faster as it burns down, a mine flashes amber while
  arming and then pulses red, and rockets and launcher rounds leave trails.
- Enemies fire in bursts with a persistent aim error, so they can be outplayed. Pausing with Esc freezes all physics
  in singleplayer; the death screen does not.

## Display

- The game draws on square "pixels" that are two terminal columns wide, because a terminal cell is about 1:2. Levels are
  generated at design resolution and scaled up (`SCALE` in `tts/gen.py`), then smoothed.
- All text uses the engine's figlet fonts (`tts/figtext.py`) in several sizes. Menus, the title, the buttons and the HUD
  pick the largest size that fits the terminal, scroll when needed, and rebuild when the terminal is resized.
- Scale the terminal font down to see more of the world and bigger menus at once.
- Saves from older versions use an incompatible world format and are ignored; start a new run.

## Music

Drop files into `music/` (see `music/README.txt`). The executables create this folder with the bundled tracks on
first start (track licenses are in `music/CREDITS.txt`); after that it is yours to edit, and deleting it restores the bundled tracks on the next start. Sound effects are synthesised at runtime from `sound.melody` layers. Each extraction starts a new track.

## License

The code is licensed under the [Mozilla Public License 2.0](LICENSE). The bundled music is not covered by it: each
track keeps its own license, listed in [music/CREDITS.txt](music/CREDITS.txt).

## Files

```
tty_strike.py     entry point
tts/app.py        application and screen switching
tts/config.py     settings, themes, stats, save slots
tts/data.py       weapons, fighters, materials, tips, credits
tts/sfx.py        melody sound effects and music manager
tts/gen.py        procedural level generator
tts/world.py      terrain objects, cutting, collapse, props, items
tts/fighters.py   humanoid fighters, movement, damage, dismemberment
tts/anim.py       fighter animation keyframes
tts/ai.py         enemy, ally and civilian behaviour
tts/combat.py     projectiles, beams, grenades, explosions, melee, parry
tts/fx.py         particles, blood, light flashes, shake
tts/game.py       game loop, camera, HUD, pickups, saving, pause
tts/editor.py     sandbox tools
tts/netplay.py    co-op hosting and joining
tts/screens.py    main menu, side panel, settings, credits
tts/ui.py         screen-space UI toolkit
tts/figtext.py    figlet text rendering
tts/term.py       colour modes and character sets
tts/util.py       clock, pixel helpers, colour and math utilities
```

## Game modes

Pick them from the **Mode** row in the Singleplayer and Multiplayer menus.

Singleplayer:

- **Wave Survival**: Hold the arena against endless, ever tougher waves
- **Tower Escape**: Climb to the flag before demolition charges reach you
- **Demolition Job**: Bring the marked tower down with limited explosives
- **Daily Speedrun**: Same level for everyone today: reach the flag, fastest time wins
- **Blade Duels**: One-on-one melee ladder: time your parries
- **Boss Hunt**: Take apart bigger and bigger Wardens, limb by limb

Multiplayer:

- **Wave Survival** (co-op): Hold the arena against endless, ever tougher waves
- **Cargo Escort** (co-op): Haul the cargo across. The carrier cannot fight
- **Revive or Die** (co-op): Waves with no respawns: stand by fallen teammates to revive them
- **Free-for-All Deathmatch** (versus): Everyone for themselves. First to 10 kills
- **Team Deathmatch** (versus): Blue against Red. First team to 20 kills
- **King of the Hill** (versus): Hold the centre platform. It can be shot out from under you
- **Gun Game** (versus): Each kill swaps your weapon. Finish with fists to win
- **One vs All** (versus): One juggernaut against everybody. Kill it to become it
- **Zombie Infection** (versus): Survivors vs melee-only infected. Last 3 minutes to win
- **Base Siege** (versus): Build a fort for 45 s, then destroy the enemy core
