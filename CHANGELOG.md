# Changelog

## Unreleased

- Choose your starting primary weapon, sidearm, melee weapon and grenades under Loadout in the menus.
- Press Enter to chat, in singleplayer and multiplayer.
- Cheat commands typed in the chat, such as `/god`, `/give` and `/spawn`. In multiplayer, guests need the host to allow them.
- Runs where a cheat was used set no new records.
- New singleplayer modes: Wave Survival, Tower Escape, Demolition Job, Daily Speedrun, Blade Duels and Boss Hunt.
- New co-op modes: Wave Survival, Cargo Escort and Revive or Die.
- New versus modes: Free-for-All Deathmatch, Team Deathmatch, King of the Hill, Gun Game, One vs All, Zombie Infection and Base Siege.
- You now start with an SMG in the main slot, next to the pistol.
- In Wave Survival, the number of regular enemies with automatic guns is limited and grows with the waves.
- The singleplayer menu remembers the last selected mode.
- Menu descriptions are tinted, and those too long for a panel scroll back and forth instead of being cut off.
- Large pieces of falling structures no longer vanish when there is too much debris.
- Corpse parts no longer stay frozen in mid-air.
- A living fighter's head no longer comes off just because the head took too much damage: it takes the killing blow or a broken neck.
- One hit to a player's head takes at most 75% of their maximum health.
- A surviving fighter is no longer finished off by the knockdown right after a headshot.
- Necks of living fighters are harder to cut through, and their heads and chests lose less to each hit.
- Corpses break apart much more easily, while severing their limbs and heads takes more damage.

## 0.1.2

- Frag grenades, mines, rockets and launcher rounds are more detailed and easier to see, with blinking lights and trails.
- Explosions have a fireball and embers.
- Going limp keeps your momentum instead of sometimes stopping you in mid-air.
- Enemies notice every player who comes near, not only the host.
- After a ledge climb, you jump again only if you are still holding jump.
- In multiplayer, the HUD of a downed player shows the status of the teammate being watched.

## 0.1.1

- Multiplayer hosting runs faster: less is sent to players and unchanged objects are checked more quickly.
- Joining a game no longer risks arriving in an empty or incomplete world.
- Players who join a game appear and respawn at the starter station.
- Once the whole team is down, nobody comes back until the host restarts the run.
- Tab opens a team roster with players, allies and rescued people. In the sandbox the palette opens on Tab only while a tool is selected.
- Quiet warnings on screen when the run has ended, or a teammate is down, dying or too far away.
- Synthesized sounds such as the game over melody are no longer cut short.

## 0.1.0

- Roguelite campaign across procedurally generated, fully destructible sectors in five biomes.
- Sandbox mode and network co-op.
- Explosives, bullets and melee also break structures that are already falling.
- Heavy debris rotates as it falls.
- Your marine squad is brought back to full strength in each new sector.
- Severed limbs no longer restart bleeding when you enter a new sector.
- With perma-death off, quitting on the death screen no longer gives back your position and gear.
- A clear message explains how to fix a missing or outdated TTY Engine.
- Ready-to-run downloads for Windows, Linux and macOS.
- Primary and secondary binds for every action, mouse buttons included, and a sandbox section in the controls.
- Sandbox tools work from the keyboard, aimed with the aim keys.
- The executables include the music and create an editable `music/` folder next to themselves on first start.
- Allies left far behind no longer teleport to you: they fight on their own and look for a way back.
- Every surviving marine comes with you to the next sector; rescued civilians come only if they are not left behind.
- Pickups can no longer be taken through walls.
- The main menu footer uses the full screen width, so the stats are no longer cut off early.
- Menus, credits and the in-game HUD adapt their fonts and layout to the terminal size, also while it is being resized.
- Menu, footer and credits backgrounds are translucent, so the scene shows through behind the text.
- With the biome set to Random, every extraction leads to a different biome.
- On start the game checks which symbols the terminal can show and lowers the Characters setting if needed.
- New Blocks and Plain text character sets; ASCII now writes all text in normal letters.
- Changing Colors, Characters or Theme rebuilds the screen at once, fixing garbled menus.
- A hint shows how to rescue a civilian.
- Aim keys turn the aim around a circle, up to straight up and down; the crosshair sits on the wall or enemy in the way and turns slower the farther it is.
- In sandbox tools the aim keys move a free cursor.
- Aim and cursor sensitivity settings.
- New top HUD: two matching panels with an animated health bar, reload progress, low-ammo and low-health warnings and a counting score.
- Fixed combat music never playing and game over tracks being filed as level music.
- Music ends with the sector: each extraction starts a new track.
- Anything left without support falls, whatever was holding it up, and collapsed structures split into their connected pieces.
- Stairs, rubble and slopes are walked smoothly, and you can pull yourself up onto jagged ledges.
- Hard impacts break crates and rubble according to their material, and hurt fighters who are knocked out or unable to stand.
- Jumping and falling are one smooth arc, and poses mirror correctly when facing left.
- Every character type has its own helmet, visor, gear and boots, turned to the side it faces.
- Hit and kill markers, a red flash at the screen edges when you are hurt, and a sector banner on arrival.
- Menus got framed panels with a scanning accent line and a pulsing selection.
- New sounds and reworked volume levels, with echo on explosions and heavy weapons.
- Fixed: dynamic lighting no longer darkens or tints the HUD, menus and overlays; only the world is lit.
- Faster scenes with dynamic lighting. Lamps and muzzle flashes no longer tint the distant background.
