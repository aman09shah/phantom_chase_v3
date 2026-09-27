"""A room you can walk around, with the Phantom hunting you in it.

    python tools/probe_room.py

The cheap test before committing to an explorable mode: is free movement in a
closed space, with the Phantom loose in it, actually tense?  A week to find out
instead of six months.

It touches nothing the game ships.  Nothing here is imported by
``phantoms_assasin`` or ``phantom_chase``; it borrows their art, their physics
constants and the real ChaserEnemy, and owns its own world, camera, movement and
loop.  That is the rule the explorable mode would be built under -- a sibling of
SimCore, never a modification of it -- so the probe is built under it too.

What it is for, in order:
  1. Does moving both ways feel good, after a game that only ever ran right?
  2. Is being hunted in a room tense, or just annoying?
  3. Does the Phantom, written to chase from behind, work at all when you can
     circle it?

WASD or the arrows to move, SPACE to jump, R to reset, ESC to leave.

Known and deliberate: the room is one screen tall.  Every draw call in the game
takes cam_x and reads y straight off the world, so there is no vertical camera
anywhere in the codebase -- a taller room is real work the explorable mode would
have to do, and this probe is not the place to find that out.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame

import phantoms_assasin as g
from phantom_chase import draw as gfx

ROOM_W = 3600                   # wide enough to lose sight of it, short enough to corner you
WALK, AIR = 0.9, 0.55           # how hard you can push yourself along, on the ground and off it
MAX_WALK = 7.0
FRICTION, AIR_DRAG = 0.78, 0.94
COYOTE, BUFFER = g.COYOTE_FRAMES, g.JUMP_BUFFER_FRAMES


def build_room():
    """One hand-placed room, laid out so a walk-and-jump hunter can reach all of it.

    That constraint is a finding, not a convenience.  A jump here clears about
    140 px, so the first draft's 300 px pillars and 300 px pit sealed the room
    off: the hunter pinned itself against a pillar and stayed there.  Anything
    it cannot climb is somewhere you are simply safe, which is the opposite of
    what this is testing.  Real pathfinding would lift the constraint; until
    something has it, the level has to keep the promise the AI cannot.
    """
    p = []

    def slab(x, y, w, h=24, ceiling=False):
        plat = g.Platform(x, y, w, h)
        plat.ceiling = ceiling      # overhead: nothing has to be able to stand on it
        p.append(plat)

    floor_y = g.GROUND_Y
    # The floor, with a pit narrow enough to be jumped from either side.
    slab(0, floor_y, 1580, 120)
    slab(1730, floor_y, ROOM_W - 1730, 120)
    # Ledges in reachable steps: nothing more than ~130 px above something to stand on.
    slab(360, floor_y - 120, 300)
    slab(820, floor_y - 120, 260)
    slab(980, floor_y - 240, 240)
    slab(1450, floor_y - 130, 240)
    slab(2050, floor_y - 120, 280)
    slab(2300, floor_y - 240, 260)
    slab(2750, floor_y - 120, 300)
    slab(3150, floor_y - 240, 320)
    # Low pillars: they break the sightline without sealing the room.
    slab(1300, floor_y - 100, 40, 100)
    slab(2550, floor_y - 100, 40, 100)
    # A lid over part of it, so the top is a corridor rather than open sky.  These
    # are overhead and nothing stands on them, so they are exempt from the reach rule.
    slab(900, 120, 640, 40, ceiling=True)
    slab(2300, 120, 820, 40, ceiling=True)
    return p


class Walker:
    """You, with the auto-run taken out.

    The game's Player hardcodes `self.vx = self.scroll_speed` and says so in a
    comment -- 'No backward movement at all' -- so its update cannot be reused
    here.  Its *constants* and its *art* can, which is the whole point: this
    should feel like the same droid, moving under its own steam.
    """

    def __init__(self, x, y):
        self.sprite = g.Player(x, y)        # driven by hand; its update is never called
        self.x, self.y = float(x), float(y)
        self.vx = self.vy = 0.0
        self.on_ground = False
        self.facing = 1
        self.coyote = self.buffer = 0
        self.hits = 0
        self.invincible = 0

    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.sprite.width / 2), int(self.y - self.sprite.height),
                           self.sprite.width, self.sprite.height)

    def step(self, keys, platforms):
        left = keys[pygame.K_a] or keys[pygame.K_LEFT]
        right = keys[pygame.K_d] or keys[pygame.K_RIGHT]
        push = (right - left) * (WALK if self.on_ground else AIR)
        self.vx += push
        if not push:
            self.vx *= FRICTION if self.on_ground else AIR_DRAG
        self.vx = max(-MAX_WALK, min(MAX_WALK, self.vx))
        if push:
            self.facing = 1 if push > 0 else -1

        # Coyote time and a jump buffer, the same frame counts the game uses.
        self.coyote = COYOTE if self.on_ground else max(0, self.coyote - 1)
        held = keys[pygame.K_SPACE] or keys[pygame.K_w] or keys[pygame.K_UP]
        self.buffer = BUFFER if (held and not getattr(self, '_held', False)) else max(0, self.buffer - 1)
        self._held = held
        if self.buffer and self.coyote:
            self.vy = g.PLAYER_JUMP_POWER
            self.buffer = self.coyote = 0
        if self.vy < 0 and not held:            # let go early, rise less
            self.vy *= 0.55

        self.vy = min(self.vy + g.GRAVITY, 22)
        self._move(platforms)
        self.invincible = max(0, self.invincible - 1)

        self.sprite.world_x, self.sprite.y = self.x, self.y
        self.sprite.vy, self.sprite.on_ground = self.vy, self.on_ground
        self.sprite.state = "run" if self.on_ground else "jump"
        self.sprite.invincible = 0              # the flicker is drawn here instead

    def _move(self, platforms):
        self.x += self.vx
        r = self.rect
        for plat in platforms:
            pr = plat.get_rect()
            if not r.colliderect(pr):
                continue
            if self.vx > 0:
                self.x = pr.left - self.sprite.width / 2
            elif self.vx < 0:
                self.x = pr.right + self.sprite.width / 2
            self.vx = 0
            r = self.rect
        self.x = max(20, min(ROOM_W - 20, self.x))

        self.y += self.vy
        self.on_ground = False
        r = self.rect
        for plat in platforms:
            pr = plat.get_rect()
            if not r.colliderect(pr):
                continue
            if self.vy > 0 and r.bottom - self.vy <= pr.top + 2:
                self.y = pr.top
                self.on_ground = True
            elif self.vy < 0:
                self.y = pr.bottom + self.sprite.height
            self.vy = 0
            r = self.rect
        if self.y > g.HEIGHT + 200:             # the pit: put back on the near ledge
            self.x, self.y, self.vy = 300.0, float(g.GROUND_Y), 0.0

    def draw(self, surface, cam_x, t):
        """The game's own droid art, mirrored when walking left.

        Player.draw writes straight to the surface at world_x - cam_x, so facing
        left means drawing the frame and flipping the result.
        """
        if self.invincible and self.invincible % 6 < 3:
            return
        if self.facing >= 0:
            self.sprite.draw(surface, cam_x, t)
            return
        # Mirroring has to happen in real pixels, not game coordinates: on a screen
        # bigger than 1280x720 the frame is drawn at a scale, and a flip is about
        # where the pixels actually are.
        real = pygame.Surface.get_size(surface)
        scratch = pygame.Surface(real, pygame.SRCALPHA)
        self.sprite.draw(scratch, cam_x, t)
        flipped = pygame.transform.flip(scratch, True, False)
        sx = (self.x - cam_x) * gfx.scale
        back = int(2 * sx + self.sprite.width * gfx.scale - real[0])
        pygame.Surface.blit(surface, flipped, (back, 0))


class Stalker:
    """It hunts you through the room.

    The shipped ChaserEnemy cannot do this, which the probe established before
    this class existed: pointed at a room with pillars in it, it pinned itself
    against the first one and stayed there for the rest of the run while the
    player wandered freely.  It has no pathfinding -- it runs one way and jumps
    obstacles the level generator hands it -- and that is invisible in a runner,
    because the corridor scrolls toward it and there is nowhere to go but on.

    So this owns pursuit, and borrows only the art.  It is deliberately simple:
    walk toward, jump when something is in the way or the quarry is above.  The
    question it exists to answer is whether being hunted in a room is tense, not
    whether a good chaser can be written -- that comes after, if the answer is yes.
    """

    SPEED = 4.3              # slower than a sprint, so you can break away but never rest
    JUMP = -15.0

    def __init__(self, x, y):
        self.sprite = g.ChaserEnemy(x, y, difficulty=3)
        self.sprite.auto_traverse = False
        self.x, self.y = float(x), float(y)
        self.vx = self.vy = 0.0
        self.on_ground = False
        self.blocked = 0

    @property
    def rect(self):
        return pygame.Rect(int(self.x - 20), int(self.y - 45), 40, 45)

    def step(self, you, platforms):
        toward = 1.0 if you.x > self.x else -1.0
        self.vx = toward * self.SPEED

        was = self.x
        self.x += self.vx
        r = self.rect
        for plat in platforms:
            pr = plat.get_rect()
            if not r.colliderect(pr):
                continue
            self.x = pr.left - 20 if self.vx > 0 else pr.right + 20
            r = self.rect
        self.blocked = self.blocked + 1 if abs(self.x - was) < abs(self.vx) * 0.5 else 0

        # Jump if the way is blocked, or if you are above it and it has footing.
        wants_up = you.y < self.y - 60
        if self.on_ground and (self.blocked > 3 or (wants_up and abs(you.x - self.x) < 260)):
            self.vy = self.JUMP
            self.blocked = 0

        self.vy = min(self.vy + g.GRAVITY, 22)
        self.y += self.vy
        self.on_ground = False
        r = self.rect
        for plat in platforms:
            pr = plat.get_rect()
            if not r.colliderect(pr):
                continue
            if self.vy > 0 and r.bottom - self.vy <= pr.top + 2:
                self.y = pr.top
                self.on_ground = True
            elif self.vy < 0:
                self.y = pr.bottom + 45
            self.vy = 0
            r = self.rect
        if self.y > g.HEIGHT + 200:                     # fell in the pit: climb back out
            self.x, self.y, self.vy = float(max(60, min(ROOM_W - 60, you.x))), 0.0, 0.0
        self.x = max(20, min(ROOM_W - 20, self.x))

        self.sprite.world_x, self.sprite.y = self.x, self.y
        self.sprite._last_dx = toward
        self.sprite.on_ground = self.on_ground

    def draw(self, surface, cam_x, t):
        self.sprite.draw(surface, cam_x, t)


def main(frames=None, auto=False):
    """*frames* stops after that many, for a headless check; *auto* walks it about."""
    pygame.display.set_caption("Phantom Chase - probe room")
    screen, clock = g.screen, g.clock
    font, small = g.CachedFont(30), g.CachedFont(22)
    platforms = build_room()
    particles = g.ParticleSystem()

    def fresh():
        return Walker(300, g.GROUND_Y), Stalker(1400, g.GROUND_Y)

    you, it = fresh()
    cam_x, frame, caught_at = 0.0, 0, None

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return
                if event.key == pygame.K_r:
                    you, it = fresh()
                    caught_at = None

        keys = pygame.key.get_pressed()
        if auto:                            # a scripted wander, so a headless run exercises everything
            keys = _scripted(frame)
        t = frame / 60.0
        you.step(keys, platforms)

        it.step(you, platforms)

        gap = abs(it.x - you.x)
        if gap < 38 and abs(it.y - you.y) < 50 and not you.invincible:
            you.hits += 1
            you.invincible = 90
            caught_at = t
            particles.emit(you.x, you.y - 25, 18, g.NEON_RED, speed=(2, 6), life=(14, 28), size=(2, 5))

        particles.update()
        target = you.x - g.WIDTH / 2
        cam_x += (max(0, min(ROOM_W - g.WIDTH, target)) - cam_x) * 0.12

        screen.fill((10, 10, 20))
        for x in range(0, ROOM_W, 80):          # a plain grid, so motion is readable
            sx = x - cam_x
            if -80 < sx < g.WIDTH:
                gfx.line(screen, (26, 26, 46), (sx, 0), (sx, g.HEIGHT), 1)
        for plat in platforms:
            plat.draw(screen, cam_x, t)
        it.draw(screen, cam_x, t)
        you.draw(screen, cam_x, t)
        particles.draw(screen, cam_x)

        near = max(0.0, 1.0 - gap / 700)        # the room reddens as it closes
        if near > 0.02:
            edge = gfx.surface((g.WIDTH, g.HEIGHT), pygame.SRCALPHA)
            gfx.rect(edge, (255, 40, 60, int(70 * near)), (0, 0, g.WIDTH, 8))
            gfx.rect(edge, (255, 40, 60, int(70 * near)), (0, g.HEIGHT - 8, g.WIDTH, 8))
            screen.blit(edge, (0, 0))

        head = f"gap {int(gap):4} px    caught {you.hits}x"
        gfx.blit(screen, font.render(head, True, g.WHITE), (20, 18))
        if caught_at is not None and t - caught_at < 1.4:
            word = font.render("CAUGHT", True, g.NEON_RED)
            gfx.blit(screen, word, (g.WIDTH // 2 - word.get_width() // 2, 120))
        for i, line in enumerate((
                "WASD / arrows to move    SPACE to jump    R to reset    ESC to leave",
                "Does moving both ways feel right?  Is being hunted in here tense, or just annoying?")):
            gfx.blit(screen, small.render(line, True, (150, 150, 175)), (20, g.HEIGHT - 52 + i * 24))

        g.present()             # not display.flip(): the game draws on its own surface,
        if frames is None:      # and present() is what puts that surface on the window
            clock.tick(60)
        frame += 1
        if frames is not None and frame >= frames:
            return {'frames': frame, 'hits': you.hits, 'gap': int(gap),
                    'you': (int(you.x), int(you.y)), 'it': int(it.x)}


class _scripted(dict):
    """Keys for a headless run: walk right, turn back, jump now and then."""

    def __init__(self, frame):
        super().__init__()
        self._right = (frame // 180) % 2 == 0
        self._jump = frame % 47 == 0

    def __getitem__(self, key):
        if key in (pygame.K_d, pygame.K_RIGHT):
            return self._right
        if key in (pygame.K_a, pygame.K_LEFT):
            return not self._right
        if key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
            return self._jump
        return False


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--frames", type=int, help="stop after this many frames (a headless check)")
    ap.add_argument("--auto", action="store_true", help="drive it with a scripted wander")
    args = ap.parse_args()
    out = main(frames=args.frames, auto=args.auto)
    if out:
        print(out)
