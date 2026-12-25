Drop music files in this folder. TTY Strike picks them up automatically (Settings > Audio > Rescan).

File name prefix decides where a track plays:

  menu*       main menu and settings
  game*       campaign levels (also used for sandbox when nothing more specific exists)
  combat*     while enemies are fighting you; without any, the level track keeps playing
  sandbox*    sandbox mode; falls back to game*
  gameover*   death screen
  victory*    reserved
  anything else  plays as a generic playlist if no category file exists

Examples: menu_theme.wav, game_ambient_01.ogg, game_ambient_02.ogg, gameover.mp3
Several files in one category are played one after another; a single file loops.

.wav files always work. mp3 / ogg / flac / m4a / opus / aac need ffmpeg installed and on PATH.
