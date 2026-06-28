import asyncio
import json
import os
import random
import sys

import pygame

try:
    import numpy as np
    _NUMPY_AVAILABLE = True
except ImportError:
    _NUMPY_AVAILABLE = False

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
SCREEN_WIDTH = 400      # <- change these two lines to resize the window;
SCREEN_HEIGHT = 600     #    every layout calculation below scales off them
FPS = 60

GROUND_HEIGHT = 100

GRAVITY = 0.45
FLAP_STRENGTH = -8.5
MAX_FALL_SPEED = 11

PIPE_WIDTH = 70
BIRD_RADIUS = 14

# --- Difficulty curve (Level 1 = base values) ---
BASE_PIPE_GAP = 170
BASE_PIPE_SPEED = 3.0
BASE_SPAWN_DISTANCE = 220

MIN_PIPE_GAP = 110          # gap never shrinks below this
MAX_PIPE_SPEED = 7.0        # speed never goes above this
MIN_SPAWN_DISTANCE = 160    # pipes never spawn closer together than this

POINTS_PER_LEVEL = 5        # score needed to advance one level
SPEED_STEP = 0.4            # speed added per level
GAP_STEP = 6                # gap shrink (px) per level
SPAWN_STEP = 6              # spawn distance shrink (px) per level

LEVELS_PER_THEME = 2        # how many levels before the sky/ground re-theme

LEVEL_UP_DISPLAY_FRAMES = FPS * 2  # how long the "LEVEL UP!" banner shows

# --- Background parallax (clouds) ---
CLOUD_COUNT = 5
CLOUD_SPEED = 0.6           # constant drift speed -- independent of pipe speed
                            # so the sky still feels alive on the menu screen

WHITE = (255, 255, 255)
BLACK = (20, 20, 20)
RED = (200, 30, 30)
GOLD = (255, 200, 40)
BIRD_YELLOW = (255, 204, 0)
BIRD_ORANGE = (235, 140, 0)

# ---------------------------------------------------------------------------
# Visual themes -- the active theme is picked from the player's level, so
# the sky/ground/pipes gradually shift as the game gets harder.
# ---------------------------------------------------------------------------
THEMES = [
    {
        "name": "Day",
        "sky_top": (110, 210, 220),
        "sky_bottom": (205, 240, 235),
        "ground": (222, 184, 102),
        "ground_dark": (180, 140, 70),
        "pipe": (76, 175, 80),
        "pipe_dark": (56, 142, 60),
        "cloud": (255, 255, 255),
        "stars": 0,
    },
    {
        "name": "Sunset",
        "sky_top": (255, 145, 90),
        "sky_bottom": (255, 205, 140),
        "ground": (196, 138, 90),
        "ground_dark": (150, 100, 60),
        "pipe": (220, 150, 60),
        "pipe_dark": (170, 105, 35),
        "cloud": (255, 222, 202),
        "stars": 0,
    },
    {
        "name": "Dusk",
        "sky_top": (75, 65, 130),
        "sky_bottom": (150, 120, 170),
        "ground": (90, 75, 95),
        "ground_dark": (60, 50, 65),
        "pipe": (90, 120, 170),
        "pipe_dark": (60, 85, 130),
        "cloud": (190, 175, 210),
        "stars": 25,
    },
    {
        "name": "Night",
        "sky_top": (10, 12, 35),
        "sky_bottom": (35, 40, 70),
        "ground": (45, 45, 55),
        "ground_dark": (25, 25, 32),
        "pipe": (60, 90, 75),
        "pipe_dark": (35, 60, 50),
        "cloud": (70, 75, 95),
        "stars": 70,
    },
]

HIGH_SCORE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "flappy_highscore.json"
)

# ---------------- Settings ----------------
MUSIC_ENABLED = False  # Set True after adding background_music.mp3
SFX_ENABLED = True
START_THEME_INDEX = 0
THEME_FADE_FRAMES = FPS


def load_high_score():
    """Read the saved best score from disk. Returns 0 if missing/corrupt/unwritable."""
    try:
        with open(HIGH_SCORE_FILE, "r") as f:
            data = json.load(f)
            return int(data.get("high_score", 0))
    except (FileNotFoundError, json.JSONDecodeError, ValueError, OSError):
        return 0


def save_high_score(value):
    """Write the best score to disk. Fails silently (e.g. read-only web sandbox)."""
    try:
        with open(HIGH_SCORE_FILE, "w") as f:
            json.dump({"high_score": value}, f)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Sound -- effects are synthesized at runtime (no .wav/.ogg asset files
# needed). If numpy isn't installed, or the machine has no audio device,
# everything degrades gracefully to silence instead of crashing.
# ---------------------------------------------------------------------------
def _make_chirp(f_start, f_end, duration, volume=0.5, wave="sine", sample_rate=44100):
    n = int(sample_rate * duration)
    t = np.linspace(0, duration, n, False)
    phase = 2 * np.pi * (f_start * t + (f_end - f_start) / (2 * duration) * t ** 2)
    tone = np.sign(np.sin(phase)) if wave == "square" else np.sin(phase)

    fade = max(1, int(n * 0.25))
    envelope = np.ones(n)
    envelope[-fade:] = np.linspace(1, 0, fade)

    samples = (tone * envelope * volume * 32767).astype(np.int16)
    stereo = np.ascontiguousarray(np.column_stack([samples, samples]))
    return pygame.sndarray.make_sound(stereo)


def build_sounds():
    """Returns a dict of synthesized Sound effects, or {} if unavailable."""
    if not _NUMPY_AVAILABLE:
        return {}
    try:
        pygame.mixer.init(frequency=44100, size=-16, channels=2)
    except pygame.error:
        return {}
    try:
        return {
            "flap": _make_chirp(500, 750, 0.09, volume=0.35),
            "score": _make_chirp(700, 1100, 0.14, volume=0.40),
            "collision": _make_chirp(220, 80, 0.30, volume=0.50, wave="square"),
            "level_up": _make_chirp(500, 1300, 0.35, volume=0.40),
        }
    except Exception:
        return {}


class Bird:
    def __init__(self):
        self.x = SCREEN_WIDTH // 3
        self.y = SCREEN_HEIGHT // 2
        self.velocity = 0
        self.radius = BIRD_RADIUS
        self.angle = 0

    def flap(self):
        self.velocity = FLAP_STRENGTH

    def update(self):
        self.velocity += GRAVITY
        if self.velocity > MAX_FALL_SPEED:
            self.velocity = MAX_FALL_SPEED
        self.y += self.velocity
        self.angle = max(-30, min(70, self.velocity * 4))

    def get_rect(self):
        return pygame.Rect(
            self.x - self.radius, self.y - self.radius,
            self.radius * 2, self.radius * 2
        )

    def draw(self, screen):
        bird_surf = pygame.Surface((self.radius * 2 + 4, self.radius * 2 + 4), pygame.SRCALPHA)
        center = (self.radius + 2, self.radius + 2)
        pygame.draw.circle(bird_surf, BIRD_YELLOW, center, self.radius)
        pygame.draw.circle(bird_surf, BIRD_ORANGE, center, self.radius, 2)
        pygame.draw.ellipse(
            bird_surf, BIRD_ORANGE,
            (center[0] - self.radius + 2, center[1] - 4, self.radius, self.radius // 2)
        )
        eye_x = center[0] + self.radius // 2
        pygame.draw.circle(bird_surf, WHITE, (eye_x, center[1] - 4), 4)
        pygame.draw.circle(bird_surf, BLACK, (eye_x + 1, center[1] - 4), 2)
        pygame.draw.polygon(
            bird_surf, (255, 120, 0),
            [
                (center[0] + self.radius, center[1] - 2),
                (center[0] + self.radius + 8, center[1] + 2),
                (center[0] + self.radius, center[1] + 6),
            ],
        )
        rotated = pygame.transform.rotate(bird_surf, -self.angle)
        rect = rotated.get_rect(center=(self.x, self.y))
        screen.blit(rotated, rect.topleft)


class Cloud:
    """A simple puffy cloud made of overlapping ellipses, used for background
    parallax. Drifts at a constant speed independent of pipe/game speed."""

    def __init__(self, x, y, scale):
        self.x = x
        self.y = y
        self.scale = scale

    def update(self):
        self.x -= CLOUD_SPEED

    def off_screen(self):
        return self.x < -90 * self.scale

    def draw(self, screen, color):
        s = self.scale
        x, y = self.x, self.y
        pygame.draw.ellipse(screen, color, (x, y, 70 * s, 32 * s))
        pygame.draw.ellipse(screen, color, (x + 18 * s, y - 14 * s, 48 * s, 34 * s))
        pygame.draw.ellipse(screen, color, (x + 42 * s, y, 50 * s, 28 * s))


class Pipe:
    """A pipe pair. Gap size and travel speed are fixed at spawn time, so each
    new pipe reflects the *current* difficulty level when it's created.
    Color comes from the active theme and is supplied at draw time, so pipes
    already on screen smoothly pick up a new theme rather than only new ones."""

    def __init__(self, x, gap, speed):
        self.x = x
        self.width = PIPE_WIDTH
        self.gap = gap
        self.speed = speed
        margin = 60
        playable = SCREEN_HEIGHT - GROUND_HEIGHT
        self.gap_y = random.randint(margin + gap // 2, playable - margin - gap // 2)
        self.passed = False

    @property
    def top_height(self):
        return self.gap_y - self.gap // 2

    @property
    def bottom_y(self):
        return self.gap_y + self.gap // 2

    def update(self):
        self.x -= self.speed

    def off_screen(self):
        return self.x + self.width < 0

    def get_rects(self):
        top_rect = pygame.Rect(self.x, 0, self.width, self.top_height)
        bottom_rect = pygame.Rect(
            self.x, self.bottom_y, self.width,
            SCREEN_HEIGHT - GROUND_HEIGHT - self.bottom_y
        )
        return top_rect, bottom_rect

    def draw(self, screen, color, dark_color):
        top_rect, bottom_rect = self.get_rects()

        pygame.draw.rect(screen, color, top_rect)
        pygame.draw.rect(screen, dark_color, top_rect, 3)
        lip_top = pygame.Rect(self.x - 4, self.top_height - 24, self.width + 8, 24)
        pygame.draw.rect(screen, color, lip_top)
        pygame.draw.rect(screen, dark_color, lip_top, 3)

        pygame.draw.rect(screen, color, bottom_rect)
        pygame.draw.rect(screen, dark_color, bottom_rect, 3)
        lip_bottom = pygame.Rect(self.x - 4, self.bottom_y, self.width + 8, 24)
        pygame.draw.rect(screen, color, lip_bottom)
        pygame.draw.rect(screen, dark_color, lip_bottom, 3)


class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("Flappy Bird")
        self.clock = pygame.time.Clock()
        self.font_big = pygame.font.SysFont("arial", 48, bold=True)
        self.font_med = pygame.font.SysFont("arial", 28, bold=True)
        self.font_small = pygame.font.SysFont("arial", 18, bold=True)
        self.ground_scroll = 0
        self.high_score = load_high_score()  # loaded once, persists across resets
        self.sounds = build_sounds()
        if MUSIC_ENABLED:
            try:
                pygame.mixer.music.load("background_music.mp3")
                pygame.mixer.music.set_volume(0.4)
                pygame.mixer.music.play(-1)
            except Exception:
                pass

        self.clouds = [self._spawn_cloud(random.uniform(0, SCREEN_WIDTH)) for _ in range(CLOUD_COUNT)]
        self.theme = THEMES[START_THEME_INDEX]
        self.bg_surface = None
        self.stars = []
        self._build_background()
        self.fade_surface=None
        self.fade_timer=0
        self._old_bg_surface=None

        self.reset()

    # -- background / theme helpers -----------------------------------
    def _spawn_cloud(self, x=None):
        if x is None:
            x = SCREEN_WIDTH + random.uniform(20, 150)
        y = random.uniform(30, SCREEN_HEIGHT - GROUND_HEIGHT - 220)
        scale = random.uniform(0.6, 1.3)
        return Cloud(x, y, scale)

    def _build_background(self):
        """Pre-render the vertical sky gradient (+ stars) for the current
        theme once, instead of recomputing a gradient every frame."""
        surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        top = self.theme["sky_top"]
        bottom = self.theme["sky_bottom"]
        sky_height = SCREEN_HEIGHT - GROUND_HEIGHT

        for y in range(sky_height):
            ratio = y / sky_height
            color = tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3))
            pygame.draw.line(surf, color, (0, y), (SCREEN_WIDTH, y))
        pygame.draw.rect(surf, bottom, (0, sky_height, SCREEN_WIDTH, GROUND_HEIGHT))

        for _ in range(self.theme["stars"]):
            sx = random.uniform(0, SCREEN_WIDTH)
            sy = random.uniform(0, sky_height - 20)
            radius = random.choice([1, 1, 2])
            pygame.draw.circle(surf, WHITE, (int(sx), int(sy)), radius)

        self.bg_surface = surf

    def play_sound(self, name):
        if not SFX_ENABLED:
            return
        sound = self.sounds.get(name)
        if sound:
            sound.play()

    def reset(self):
        self.bird = Bird()
        self.score = 0
        self.level = 1
        self.pipe_speed = BASE_PIPE_SPEED
        self.pipe_gap = BASE_PIPE_GAP
        self.spawn_distance = BASE_SPAWN_DISTANCE
        self.pipes = [Pipe(SCREEN_WIDTH + 100, self.pipe_gap, self.pipe_speed)]
        self.game_over = False
        self.started = False
        self.score_saved = False
        self.level_up_timer = 0
        self.theme = THEMES[START_THEME_INDEX]
        self._build_background()

    def spawn_pipes_if_needed(self):
        if self.pipes[-1].x < SCREEN_WIDTH - self.spawn_distance:
            self.pipes.append(Pipe(self.pipes[-1].x + self.spawn_distance, self.pipe_gap, self.pipe_speed))

    def handle_collisions(self):
        bird_rect = self.bird.get_rect()

        if self.bird.y + self.bird.radius >= SCREEN_HEIGHT - GROUND_HEIGHT:
            self.bird.y = SCREEN_HEIGHT - GROUND_HEIGHT - self.bird.radius
            self.game_over = True
        if self.bird.y - self.bird.radius <= 0:
            self.bird.y = self.bird.radius
            self.bird.velocity = 0

        for pipe in self.pipes:
            top_rect, bottom_rect = pipe.get_rects()
            if bird_rect.colliderect(top_rect) or bird_rect.colliderect(bottom_rect):
                self.game_over = True

    def update_difficulty(self):
        """Recompute level + pipe stats from the current score, and swap the
        visual theme if enough levels have passed."""
        new_level = self.score // POINTS_PER_LEVEL + 1
        if new_level != self.level:
            self.level = new_level
            self.pipe_speed = min(BASE_PIPE_SPEED + (self.level - 1) * SPEED_STEP, MAX_PIPE_SPEED)
            self.pipe_gap = max(BASE_PIPE_GAP - (self.level - 1) * GAP_STEP, MIN_PIPE_GAP)
            self.spawn_distance = max(BASE_SPAWN_DISTANCE - (self.level - 1) * SPAWN_STEP, MIN_SPAWN_DISTANCE)
            self.level_up_timer = LEVEL_UP_DISPLAY_FRAMES
            self.play_sound("level_up")

            theme_index = ((self.level - 1) // LEVELS_PER_THEME) % len(THEMES)
            new_theme = THEMES[theme_index]
            if new_theme is not self.theme:
                self._old_bg_surface = self.bg_surface.copy()
                self.theme = new_theme
                self._build_background()
                self.fade_surface = self.bg_surface.copy()
                self.bg_surface = self._old_bg_surface
                self.fade_timer = THEME_FADE_FRAMES

    def update_score(self):
        for pipe in self.pipes:
            if not pipe.passed and pipe.x + pipe.width < self.bird.x:
                pipe.passed = True
                self.score += 1
                self.play_sound("score")
                if self.score > self.high_score:
                    self.high_score = self.score
                self.update_difficulty()

    def update(self):
        # Background clouds drift continuously, even on the menu/game-over
        # screen, so the world never feels frozen.
        for cloud in self.clouds:
            cloud.update()
        self.clouds = [c for c in self.clouds if not c.off_screen()]
        while len(self.clouds) < CLOUD_COUNT:
            self.clouds.append(self._spawn_cloud())

        if self.level_up_timer > 0:
            self.level_up_timer -= 1

        if self.fade_timer>0 and self.fade_surface is not None:
            self.fade_timer-=1
            alpha=int(255*(1-self.fade_timer/max(1,THEME_FADE_FRAMES)))
            self.bg_surface=self._old_bg_surface.copy()
            overlay=self.fade_surface.copy()
            overlay.set_alpha(alpha)
            self.bg_surface.blit(overlay,(0,0))


        if not self.started or self.game_over:
            return

        self.bird.update()
        for pipe in self.pipes:
            pipe.update()
        self.pipes = [p for p in self.pipes if not p.off_screen()]
        self.spawn_pipes_if_needed()
        self.update_score()

        was_game_over = self.game_over
        self.handle_collisions()
        if self.game_over and not was_game_over:
            self.play_sound("collision")

        self.ground_scroll = (self.ground_scroll - self.pipe_speed) % 40

        if self.game_over and not self.score_saved:
            save_high_score(self.high_score)
            self.score_saved = True

    def draw_ground(self):
        ground_color = self.theme["ground"]
        dark_color = self.theme["ground_dark"]
        ground_rect = pygame.Rect(0, SCREEN_HEIGHT - GROUND_HEIGHT, SCREEN_WIDTH, GROUND_HEIGHT)
        pygame.draw.rect(self.screen, ground_color, ground_rect)
        pygame.draw.rect(self.screen, dark_color, (0, SCREEN_HEIGHT - GROUND_HEIGHT, SCREEN_WIDTH, 6))
        for x in range(-40, SCREEN_WIDTH + 40, 40):
            pygame.draw.line(
                self.screen, dark_color,
                (x + self.ground_scroll, SCREEN_HEIGHT - GROUND_HEIGHT + 20),
                (x + self.ground_scroll - 15, SCREEN_HEIGHT - 10),
                3
            )

    def draw_text_center(self, text, font, color, y, outline=BLACK):
        surf_outline = font.render(text, True, outline)
        surf = font.render(text, True, color)
        x = SCREEN_WIDTH // 2 - surf.get_width() // 2
        for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2)]:
            self.screen.blit(surf_outline, (x + dx, y + dy))
        self.screen.blit(surf, (x, y))

    def draw_text_topleft(self, text, font, color, x, y, outline=BLACK):
        surf_outline = font.render(text, True, outline)
        surf = font.render(text, True, color)
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            self.screen.blit(surf_outline, (x + dx, y + dy))
        self.screen.blit(surf, (x, y))

    def draw(self):
        self.screen.blit(self.bg_surface, (0, 0))

        for cloud in self.clouds:
            cloud.draw(self.screen, self.theme["cloud"])

        for pipe in self.pipes:
            pipe.draw(self.screen, self.theme["pipe"], self.theme["pipe_dark"])

        self.draw_ground()
        self.bird.draw(self.screen)

        # HUD
        self.draw_text_center(str(self.score), self.font_big, WHITE, 40)
        self.draw_text_topleft(f"Best: {self.high_score}", self.font_small, GOLD, 10, 10)
        level_text = f"Lv {self.level}"
        level_surf = self.font_small.render(level_text, True, WHITE)
        self.draw_text_topleft(level_text, self.font_small, WHITE, SCREEN_WIDTH - level_surf.get_width() - 10, 10)

        if self.level_up_timer > 0 and self.started and not self.game_over:
            self.draw_text_center("LEVEL UP!", self.font_med, GOLD, SCREEN_HEIGHT // 2 - 120)

        if not self.started:
            self.draw_text_center("FLAPPY BIRD", self.font_med, WHITE, SCREEN_HEIGHT // 2 - 80)
            self.draw_text_center("Tap / Click / SPACE", self.font_small, WHITE, SCREEN_HEIGHT // 2 - 20)
            self.draw_text_center("to start", self.font_small, WHITE, SCREEN_HEIGHT // 2 + 5)

        if self.game_over:
            self.draw_text_center("GAME OVER", self.font_med, RED, SCREEN_HEIGHT // 2 - 80)
            self.draw_text_center(f"Score: {self.score}", self.font_small, WHITE, SCREEN_HEIGHT // 2 - 30)
            self.draw_text_center(f"Best:  {self.high_score}", self.font_small, GOLD, SCREEN_HEIGHT // 2 - 5)
            self.draw_text_center("Tap / Click / R to restart", self.font_small, WHITE, SCREEN_HEIGHT // 2 + 30)

        pygame.display.flip()

    def handle_flap_input(self):
        if self.game_over:
            return
        if not self.started:
            self.started = True
        self.bird.flap()
        self.play_sound("flap")

    def handle_tap_or_click(self):
        if self.game_over:
            self.reset()
        else:
            self.handle_flap_input()


async def main():
    game = Game()
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                if event.key in (pygame.K_SPACE, pygame.K_UP):
                    game.handle_flap_input()
                if event.key == pygame.K_r and game.game_over:
                    game.reset()

            elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                # FINGERDOWN covers real touch devices; most browsers also
                # synthesize a MOUSEBUTTONDOWN for taps, which is why this
                # already works for mobile/web without extra code.
                game.handle_tap_or_click()

        game.update()
        game.draw()
        game.clock.tick(FPS)
        await asyncio.sleep(0)  # yield control -- required for pygbag/web builds


if __name__ == "__main__":
    asyncio.run(main())