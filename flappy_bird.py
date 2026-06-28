import asyncio
import json
import os
import random
import sys

import pygame

# Config
SCREEN_HEIGHT = 600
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

LEVEL_UP_DISPLAY_FRAMES = FPS * 2  # how long the "LEVEL UP!" banner shows

# Colors
SKY_BLUE = (78, 192, 202)
GROUND_BROWN = (222, 184, 102)
GROUND_DARK = (180, 140, 70)
PIPE_GREEN = (76, 175, 80)
PIPE_GREEN_DARK = (56, 142, 60)
BIRD_YELLOW = (255, 204, 0)
BIRD_ORANGE = (235, 140, 0)
WHITE = (255, 255, 255)
BLACK = (20, 20, 20)
RED = (200, 30, 30)
GOLD = (255, 200, 40)

HIGH_SCORE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "flappy_highscore.json"
)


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


class Pipe:
    """A pipe pair. Gap size and travel speed are fixed at spawn time, so each
    new pipe reflects the *current* difficulty level when it's created."""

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

    def draw(self, screen):
        top_rect, bottom_rect = self.get_rects()

        pygame.draw.rect(screen, PIPE_GREEN, top_rect)
        pygame.draw.rect(screen, PIPE_GREEN_DARK, top_rect, 3)
        lip_top = pygame.Rect(self.x - 4, self.top_height - 24, self.width + 8, 24)
        pygame.draw.rect(screen, PIPE_GREEN, lip_top)
        pygame.draw.rect(screen, PIPE_GREEN_DARK, lip_top, 3)

        pygame.draw.rect(screen, PIPE_GREEN, bottom_rect)
        pygame.draw.rect(screen, PIPE_GREEN_DARK, bottom_rect, 3)
        lip_bottom = pygame.Rect(self.x - 4, self.bottom_y, self.width + 8, 24)
        pygame.draw.rect(screen, PIPE_GREEN, lip_bottom)
        pygame.draw.rect(screen, PIPE_GREEN_DARK, lip_bottom, 3)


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
        self.reset()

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
        """Recompute level + pipe stats from the current score."""
        new_level = self.score // POINTS_PER_LEVEL + 1
        if new_level != self.level:
            self.level = new_level
            self.pipe_speed = min(BASE_PIPE_SPEED + (self.level - 1) * SPEED_STEP, MAX_PIPE_SPEED)
            self.pipe_gap = max(BASE_PIPE_GAP - (self.level - 1) * GAP_STEP, MIN_PIPE_GAP)
            self.spawn_distance = max(BASE_SPAWN_DISTANCE - (self.level - 1) * SPAWN_STEP, MIN_SPAWN_DISTANCE)
            self.level_up_timer = LEVEL_UP_DISPLAY_FRAMES

    def update_score(self):
        for pipe in self.pipes:
            if not pipe.passed and pipe.x + pipe.width < self.bird.x:
                pipe.passed = True
                self.score += 1
                if self.score > self.high_score:
                    self.high_score = self.score
                self.update_difficulty()

    def update(self):
        if self.level_up_timer > 0:
            self.level_up_timer -= 1

        if not self.started or self.game_over:
            return

        self.bird.update()
        for pipe in self.pipes:
            pipe.update()
        self.pipes = [p for p in self.pipes if not p.off_screen()]
        self.spawn_pipes_if_needed()
        self.update_score()
        self.handle_collisions()

        self.ground_scroll = (self.ground_scroll - self.pipe_speed) % 40

        if self.game_over and not self.score_saved:
            save_high_score(self.high_score)
            self.score_saved = True

    def draw_ground(self):
        ground_rect = pygame.Rect(0, SCREEN_HEIGHT - GROUND_HEIGHT, SCREEN_WIDTH, GROUND_HEIGHT)
        pygame.draw.rect(self.screen, GROUND_BROWN, ground_rect)
        pygame.draw.rect(self.screen, GROUND_DARK, (0, SCREEN_HEIGHT - GROUND_HEIGHT, SCREEN_WIDTH, 6))
        for x in range(-40, SCREEN_WIDTH + 40, 40):
            pygame.draw.line(
                self.screen, GROUND_DARK,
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
        self.screen.fill(SKY_BLUE)

        for pipe in self.pipes:
            pipe.draw(self.screen)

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
