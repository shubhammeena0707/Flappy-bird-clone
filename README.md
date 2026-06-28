# Flappy Bird Clone

A Python recreation of the classic Flappy Bird, built with **Pygame-CE**. Features physics-based flight, procedurally generated pipes, a progressive difficulty system, and persistent high scores.

## Features

- **Physics-driven movement** — gravity, flap impulse, capped fall speed, and a tilt animation tied to velocity.
- **Procedural pipes** — each pipe pair spawns with a randomized gap position, sized and timed to the current difficulty level.
- **Progressive difficulty** — every 5 points, the level increases:
  - Pipe speed ramps up (capped at a max speed)
  - Pipe gap narrows (down to a minimum gap)
  - Spawn distance between pipes shrinks (down to a minimum)
  - A "LEVEL UP!" banner displays briefly
- **High score persistence** — best score is saved to a local `flappy_highscore.json` file and reloaded on next launch.
- **Async game loop** — uses `asyncio.sleep(0)` in the main loop so the game also runs as a browser build via [pygbag](https://github.com/pygame-web/pygbag).
- **Cross-input support** — keyboard (`SPACE` / `UP`), mouse clicks, and touch (`FINGERDOWN`) all trigger the same flap action.
- **Sound effects** — flap, score, collision, and level-up sounds, all synthesized at runtime with `numpy` (no audio asset files needed). Degrades silently if `numpy` or an audio device isn't available.
- **Parallax background** — drifting puffy clouds scroll independently of pipe speed, so the sky stays alive even on the menu/game-over screen.
- **Level-based visual themes** — the sky, ground, and pipe colors cycle through Day → Sunset → Dusk → Night (with stars) as the player levels up.
- **Configurable resolution** — `SCREEN_WIDTH` / `SCREEN_HEIGHT` are top-level constants; every layout calculation (bird position, pipe spawn points, HUD placement) derives from them.

## Controls

| Input | Action |
|---|---|
| `SPACE` / `UP` arrow | Flap |
| Mouse click / Tap | Flap (or restart if game over) |
| `R` | Restart after game over |
| `ESC` | Quit |

## Requirements

- Python 3.10+
- [pygame-ce](https://pyga.me/)
- `numpy` (optional — only needed for the synthesized sound effects; the game runs fine, just silently, without it)

## Installation

```bash
pip install pygame-ce numpy
```

## Running the Game

```bash
python flappy_bird.py
```

## How It Works

### Difficulty curve
The game tracks a `level`, derived from the score (`score // 5 + 1`). Whenever the level changes, three stats are recalculated from base values:

| Stat | Base | Step per level | Limit |
|---|---|---|---|
| Pipe speed | 3.0 | +0.4 | max 7.0 |
| Pipe gap | 170px | -6px | min 110px |
| Spawn distance | 220px | -6px | min 160px |

Each `Pipe` locks in its own gap and speed at spawn time, so pipes already on screen keep their original difficulty — only newly spawned pipes reflect the updated level.

### Scoring & high score
A pipe counts as "passed" once it scrolls behind the bird's x-position, incrementing the score by 1. The running high score updates in memory immediately and is written to disk once, right after a game-over.

### Collision detection
The bird's bounding circle (as a rect) is checked against the top and bottom pipe rects each frame, plus the ground and screen ceiling.

### Visual themes
Themes are precomputed (sky gradient + stars) and cached as a single background `Surface`, rebuilt only when the theme actually changes — not redrawn every frame. The active theme is picked by `((level - 1) // LEVELS_PER_THEME) % len(THEMES)`, so it cycles continuously the longer you survive.

### Sound
`build_sounds()` synthesizes each effect as a short frequency sweep ("chirp") directly into a NumPy waveform, then hands it to `pygame.sndarray.make_sound()` — no `.wav`/`.ogg` files in the repo. If `numpy` isn't installed or `pygame.mixer.init()` fails (e.g. no audio device), `build_sounds()` returns `{}` and `play_sound()` silently no-ops.

## Project Structure

Single-file project (`flappy_bird.py`) organized into:

- **`Bird`** — position, velocity, rotation, and rendering for the player character
- **`Cloud`** — background parallax puff, drifts at a constant speed independent of gameplay
- **`Pipe`** — a top/bottom pipe pair with its own gap, speed, and collision rects (color comes from the active theme at draw time)
- **`Game`** — owns game state (score, level, theme, pipes, clouds), the update loop, difficulty/theme recalculation, drawing/HUD, sound playback, and high score I/O
- **`build_sounds()` / `_make_chirp()`** — runtime sound synthesis
- **`main()`** — async event loop handling input and driving `update()` / `draw()`

