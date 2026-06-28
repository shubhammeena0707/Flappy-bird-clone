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

## Installation

```bash
pip install pygame-ce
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

## Project Structure

Single-file project (`flappy_bird.py`) organized into:

- **`Bird`** — position, velocity, rotation, and rendering for the player character
- **`Pipe`** — a top/bottom pipe pair with its own gap, speed, and collision rects
- **`Game`** — owns game state (score, level, pipes list), the update loop, difficulty recalculation, drawing/HUD, and high score I/O
- **`main()`** — async event loop handling input and driving `update()` / `draw()`

## Possible Improvements

- Sound effects (flap, score, collision)
- Background parallax / clouds
- Difficulty-based visual themes per level
- Configurable screen size

## License

This project is for personal/educational use.
