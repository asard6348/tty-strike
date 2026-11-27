# TTY STRIKE

A perma-death, futuristic pixel-art shooter for the terminal, built on [TTY Engine](https://github.com/asard6348/tty-engine).

## Run

```
pip install -r requirements.txt
python tty_strike.py
```

Needs Python 3.9+, a terminal with mouse reporting and a font that has block and box-drawing glyphs
(Windows Terminal, iTerm2, kitty, WezTerm, Alacritty, GNOME Terminal all work). 120x36 or larger is recommended;
it runs down to 80x24. Set `TTS_DEBUG=1` to see FPS and player coordinates in the top bar.

Terminal compatibility lives in Settings > Graphics: **Colors** (Auto, True color, 256, 16 or None) and **Characters**
(Unicode, Basic for terminals with a limited font, ASCII). *None* turns colour off and draws the world as ASCII art,
shading the ground with a character ramp instead of colour.

## Menus

- **Singleplayer** opens the side menu. Its first row, **Mode**, switches between **Campaign** (three save slots, each
  with an X button to delete it, then difficulty, enemy density, squad size, civilians, world size, biome, seed,
  perma-death, friendly fire, destruction power, dismemberment, fall damage) and **Sandbox** (arena, seed, god mode,
  its own three slots).
- **Multiplayer** hosts or joins a co-op run over the network (see below).
- **Settings** has Player (name, resets), Graphics, Audio and Controls (every action is rebindable). Graphics options never
  change gameplay. Everything, plus player name and lifetime stats, is saved in `config.json`.
- **Credits**, **Quit**.

## Multiplayer (co-op)

One player hosts: **Multiplayer > Host game** (port, optional password, the usual mission options). Everyone else uses
**Join game** with `host` or `host:port`. The host runs the whole game; guests send their controls and see the world
the host streams to them over the engine's `net` module (TCP, default port 7777). Everybody shares the sector, the score
and the enemies. A downed player respawns next to a living teammate after a few seconds; when everyone is down the run
ends. The pause menu does not stop the game for others. There are no saves in multiplayer.

The **Mode** row switches the hosted game between **Campaign** and **Sandbox**. In a multiplayer sandbox every player
has their own tool set: **B** cycles tools, **M** the material or item, **[ ]** or the wheel the size, left and right
click use the tool, **H** toggles god mode for yourself and **N** cleans up. The palette, free camera and slow motion
(**Tab**, **V**, **T**) stay with the host. Downed players respawn after two seconds and the game never ends.

## Controls (defaults)

| Action | Key |
|---|---|
| Move / jump / climb up | A D / W or Space |
| Crouch, slide (crouch while running), climb down | S |
| Ledge climb | jump at an edge while holding A or D toward it: both hands grab the edge and pull the body up (S lets go) |
| Drop held item | K (one grenade at a time; guns keep their ammo) |
| Wall jump | press jump in the air while touching a wall: you kick off it and away |
| Attack / fire | LMB or G |
| Kick | C or MMB |
| Parry / block (tap right before a melee hit for a perfect parry) | RMB or L |
| Reload / use, pick up, rescue, extract | R / E |
| Grenade / drop weapon | G / K |
| Switch weapon | wheel, Q, 1 2 3 |
| Go limp (ragdoll) | X |
| Aim without a mouse (real TTY) | Up / Down tilt the aim, Left / Right turn it (F / L / C still fire, parry, kick) |
| Pause (Resume, How to play, Settings, Save & quit) | Esc |

Keys 1 2 3, Esc, Tab, Enter, Backspace and the sandbox keys (B M T F H V [ ] - =) are reserved and cannot be rebound, so no binding ever conflicts with them. Rebinding a key that another action uses moves it to the new action.

Sandbox: **B** cycle tool, **M** cycle material/item, **Tab** palette, **[ ]** or wheel size, **T** slow motion,
**H** god mode, **V** free camera (WASD), **N** clean up corpses and debris. Tools: draw (RMB erases), spawn (RMB removes),
blast, grab and throw, teleport.

## How it plays

- Run left to right through procedurally generated sectors (terrain, caves, crashed ships,
  bunkers, towers, platforms, bridges, barricades, crates, barrels, lamps). Reach the beacon and press E to extract.
- Death is permanent: the slot is deleted, lifetime stats stay. Saving happens at the start of each sector and on
  "Save & quit".
- Enemies: troopers, gunners, marksmen, rocketeers, cyborgs, brutes, hunter drones, sentry turrets, wardens.
  Allies (marines) follow you. Civilians can be rescued (or not).
- Fists, kick, slide kick, melee (knife, baton, plasma katana, axe, gravity maul) and 15 guns (pistols, SMGs, rifles,
  shotguns, sniper, plasma, railgun, arc caster, rocket and grenade launchers, flamethrower, minigun), grenades and mines.
- Each limb has its own hit points. Shot-off limbs and heads are real objects; losing a leg means bleeding out.

## Destruction

Terrain and structures are chunks of cells. Bullets, blades and explosions cut craters, disconnected pieces split off, and any
piece that is no longer connected to bedrock collapses as rigid debris and settles back into the world. Props, crates,
barrels, glass and fighters (cell by cell) are cut the same way. It is rigid-body chunk physics, not a per-pixel
cellular simulation: Python cannot afford that at terminal frame rates.

## Music

Drop files into `music/` (see `music/README.txt`). Sound effects are synthesised at runtime from `sound.melody` layers.

## Files

```
tty_strike.py     entry point
tts/config.py     settings, themes, stats, save slots
tts/data.py       weapons, fighters, materials, tips
tts/sfx.py        melody sound effects and music manager
tts/gen.py        procedural level generator
tts/world.py      terrain objects, cutting, collapse, props, items
tts/fighters.py   humanoid fighters, movement, damage, dismemberment
tts/ai.py         enemy, ally and civilian behaviour
tts/combat.py     projectiles, beams, grenades, explosions, melee, parry
tts/fx.py         particles, blood, light flashes, shake
tts/game.py       game loop, camera, HUD, pickups, saving, pause
tts/editor.py     sandbox tools
tts/screens.py    main menu, side panel, settings, credits
tts/ui.py         screen-space UI toolkit
tts/app.py        application and screen switching
```


## Pixel / aspect redesign
- A terminal cell is ~1:2, so the game now draws on square "pixels" that are two columns wide (`██`). Every texture
  (humanoids, drones/turrets, weapons, props, terrain, ladders, particles, projectiles, backdrop, brush) is built
  from whole pixels via `util.px()`; terrain cuts never leave half a pixel.
- Camera is snapped to whole cells (`scene.follow` + integer camera) and the HUD is synced after it moves.
- Humanoid limbs are re-attached to the body every tick, upper limbs no longer collide with terrain, horizontal speed is
  doubled and input has no hold-delay, so movement is fast and precise.
- Menus rebuild when the terminal is resized.
- Saves made before this version are ignored (their texture/coordinate format is incompatible).

## Hitbox model (Noita-style)
- Every humanoid collides through one invisible hitbox of fixed size. Its visible parts are weightless ghosts glued to it,
  so animations (legs, crouch, jump) never change collision, and limbs can't be torn off by terrain or spikes.
- Parts become real physical objects only when the humanoid ragdolls, dies or is dismembered; bullets and melee still hit
  every individual part.
- The "game over" menu ignores clicks/keys for 0.8 s so spamming input can't hit "Main menu" by accident.

## Display scale

- Levels are generated at design resolution and then scaled up by `SCALE` (see `tts/gen.py`), so terrain, structures, props and textures are larger relative to the characters; terrain is smoothed after scaling.
- All text is rendered with the engine's figlet fonts (`tts/figtext.py`): thick solid fonts in three sizes (`delta_corps_priest_1`, `ansi_regular`, `pagga`). Text is drawn transparently with a small drop shadow, never on an opaque background. Menus, the title, the buttons and the HUD pick the largest size that fits the terminal and scroll when needed.
- The game adapts to any terminal size: scale the terminal font down to see more of the world and bigger menus at once.
- Saves from older versions use the previous world scale; start a new run.

## Combat feel

- Bullets are about 2.4 times faster and drawn as streaks (toggle: Bullet tracers). Fast movement leaves translucent afterimages and melee weapons leave a translucent swing trail (toggle: Motion trails).
- Punches and kicks use the whole body, alternate arms, and have a large sector-shaped hitbox drawn as a white translucent slash. Weapon swings use the same kind of hitbox but only the weapon trail is drawn.
- Blood stays solid for one second, then fades away; it is slightly translucent.


## Latest changes

- Dead players are never written to a save slot (autosave, pause menu and save-and-quit all refuse), and Esc is ignored on the death screen. The save-game button is gone from the pause menu (Save & quit stays; sandbox keeps "Save to slot...").
- Death menu has **Restart run** (fresh sector 1, same options) next to Respawn / Main menu.
- Settings pages are anchored to one top edge, so the Category row never moves when you change category.
- Movement: coyote time 0.22 s, jump buffer 0.18 s, no re-arming while rising, and a step-down snap (up to 3 rows) so walking off a tiny step no longer turns into a fall.
- Spawning/teleporting: no fall damage until the first landing; enemies do not notice you until you have landed.
- Enemies deal 60 % damage, fire 1.5x slower in shorter bursts with longer pauses, spread 1.9x wider, hold a persistent aim error, react slower and shoot slower bullets.
- New players: control signs on the back wall of the starter station, an `EXIT >> n` pointer, a How to play page in the pause menu, loading screens for new runs, respawn and sector changes.
- The mouse button that started the game / closed a menu no longer fires the weapon on load.
- Sandbox crash on respawn with the grab tool fixed (stale destroyed parts).
- HUD is rebuilt after a sector change.
