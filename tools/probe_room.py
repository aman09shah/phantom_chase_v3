"""A room you can walk around, fight your way through, and be hunted in.

    python tools/probe_room.py

The cheap test before committing to an explorable mode. A week to find out
instead of six months.

It touches nothing the game ships. Nothing here is imported by
``phantoms_assasin`` or ``phantom_chase``; it borrows their art, their physics
constants and their fireball, and owns its own world, camera, movement, enemies
and loop. That is the rule the explorable mode would be built under -- a sibling
of SimCore, never a modification of it -- so the probe is built under it too.

What it has answered so far:
  1. Moving both ways, after a game that only ever ran right: yes, it feels right.
  2. The shipped ChaserEnemy cannot hunt in a room. Pointed at one it pinned
     itself against the first pillar and stayed there, jumping on the spot, for
     the rest of the run. It has no pathfinding, and a corridor that scrolls
     toward it hides that completely. So the probe owns pursuit.
  3. A jump clears about 140 px. The first room's 300 px pillars sealed it off
     and handed the player somewhere to stand and be safe. Until something can
     path, the level has to keep the promise the AI cannot.

What it is asking now: one unkillable stalker is not Zombotron. Zombotron is a
room full of things you fight, and scenery you fight them with. So: drones you
can kill, barrels that kill them for you, and the Phantom still loose in it and
still unkillable. Is *that* the thing worth six months?

WASD or arrows to move, SPACE to jump, F to shoot, R to reset, ESC to leave.

Known and deliberate: the room is one screen tall. Every draw call in the game
takes cam_x and reads y straight off the world, so there is no vertical camera
anywhere in the codebase -- a taller room is real work the explorable mode would
have to do, and this probe is not the place to find that out.
"""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame

import phantoms_assasin as g
from phantom_chase import draw as gfx
from phantom_chase.sprites import ANCHOR_X, ANCHOR_Y, SPRITE_W, phantom_frame

ROOM_W = 3600                   # wide enough to lose sight of it, short enough to corner you
WALK, AIR = 0.9, 0.55           # how hard you can push yourself along, grounded and not
MAX_WALK = 7.0
FRICTION, AIR_DRAG = 0.78, 0.94
COYOTE, BUFFER = g.COYOTE_FRAMES, g.JUMP_BUFFER_FRAMES
SHOOT_COOLDOWN = 18
PIPS = 6
BLAST_RADIUS = 150


def build_room():
    """One hand-placed room, laid out so a walk-and-jump hunter can reach all of it.

    That constraint is a finding, not a convenience. A jump here clears about
    140 px, so the first draft's 300 px pillars and 300 px pit sealed the room
    off: the hunter pinned itself against a pillar and stayed there. Anything it
    cannot climb is somewhere you are simply safe, which is the opposite of what
    this is testing. Real pathfinding would lift the constraint; until something
    has it, the level has to keep the promise the AI cannot.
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
    # A lid over part of it, so the top is a corridor rather than open sky. These
    # are overhead and nothing stands on them, so they are exempt from the reach rule.
    slab(900, 120, 640, 40, ceiling=True)
    slab(2300, 120, 820, 40, ceiling=True)
    return p


DRONE_POSTS = ((700, 0), (1150, 240), (1900, 0), (2400, 240), (2900, 0), (3300, 240))
BARREL_POSTS = (1180, 1500, 2180, 2680, 3020)


def _land_on(platforms, x, y):
    """Drop a thing at x from y until it finds something to stand on."""
    best = float(g.GROUND_Y)
    for plat in platforms:
        if getattr(plat, "ceiling", False):
            continue
        r = plat.get_rect()
        if r.left - 10 <= x <= r.right + 10 and r.top >= y:
            best = min(best, float(r.top))
    return best


class Body:
    """Gravity, platform collision and a pit. Shared by everything that walks here."""

    W, H = 40, 45

    def __init__(self, x, y):
        self.x, self.y = float(x), float(y)
        self.vx = self.vy = 0.0
        self.on_ground = False
        self.blocked = False
        self.dead = False

    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.W / 2), int(self.y - self.H), self.W, self.H)

    def move(self, platforms):
        was = self.x
        self.x += self.vx
        r = self.rect
        for plat in platforms:
            pr = plat.get_rect()
            if not r.colliderect(pr):
                continue
            self.x = pr.left - self.W / 2 if self.vx > 0 else pr.right + self.W / 2
            r = self.rect
        self.blocked = abs(self.x - was) < abs(self.vx) * 0.5
        self.x = max(20, min(ROOM_W - 20, self.x))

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
                self.y = pr.bottom + self.H
            self.vy = 0
            r = self.rect


class Walker(Body):
    """You, with the auto-run taken out.

    The game's Player hardcodes ``self.vx = self.scroll_speed`` and says so in a
    comment -- 'No backward movement at all' -- so its update cannot be reused
    here. Its *constants* and its *art* can, which is the point: the same droid,
    moving under its own steam.
    """

    W, H = 30, 50

    def __init__(self, x, y):
        super().__init__(x, y)
        self.sprite = g.Player(x, y)        # driven by hand; its update is never called
        self.facing = 1
        self.coyote = self.buffer = 0
        self.pips = PIPS
        self.invincible = 0
        self.cooldown = 0
        self._held = False

    def step(self, keys, platforms, shots):
        left = keys[pygame.K_a] or keys[pygame.K_LEFT]
        right = keys[pygame.K_d] or keys[pygame.K_RIGHT]
        push = (right - left) * (WALK if self.on_ground else AIR)
        self.vx += push
        if not push:
            self.vx *= FRICTION if self.on_ground else AIR_DRAG
        self.vx = max(-MAX_WALK, min(MAX_WALK, self.vx))
        if push:
            self.facing = 1 if push > 0 else -1

        # Coyote time and a jump buffer, the frame counts the game itself uses.
        self.coyote = COYOTE if self.on_ground else max(0, self.coyote - 1)
        held = keys[pygame.K_SPACE] or keys[pygame.K_w] or keys[pygame.K_UP]
        self.buffer = BUFFER if (held and not self._held) else max(0, self.buffer - 1)
        self._held = held
        if self.buffer and self.coyote:
            self.vy = g.PLAYER_JUMP_POWER
            self.buffer = self.coyote = 0
        if self.vy < 0 and not held:            # let go early, rise less
            self.vy *= 0.55

        self.move(platforms)
        if self.y > g.HEIGHT + 200:             # the pit
            self.hurt(1)
            self.x, self.y, self.vy = 300.0, float(g.GROUND_Y), 0.0

        self.cooldown = max(0, self.cooldown - 1)
        if keys[pygame.K_f] and not self.cooldown:
            # The runner only ever shoots backwards. Here it goes where you face.
            shots.append(g.Fireball(self.x, self.y - self.H / 2, self.facing, is_player=True))
            self.cooldown = SHOOT_COOLDOWN

        self.invincible = max(0, self.invincible - 1)
        self.sprite.world_x, self.sprite.y = self.x, self.y
        self.sprite.vy, self.sprite.on_ground = self.vy, self.on_ground
        self.sprite.state = "run" if self.on_ground else "jump"
        self.sprite.invincible = 0              # the flicker is drawn here instead

    def hurt(self, n=1):
        if self.invincible:
            return False
        self.pips -= n
        self.invincible = 70
        self.dead = self.pips <= 0
        return True

    def draw(self, surface, cam_x, t):
        """The game's own droid, mirrored when walking left."""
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
        pygame.Surface.blit(surface, flipped, (int(2 * sx + self.W * gfx.scale - real[0]), 0))


class Hunter(Body):
    """Walks toward you, jumps what is in the way, borrows the Phantom's silhouette.

    Deliberately simple. The question is whether a room full of these is worth
    fighting, not whether a good chaser can be written -- that comes after, if
    the answer is yes.
    """

    SPEED = 4.3
    JUMP = -15.0
    FILL, EDGE = (150, 30, 45), g.NEON_RED
    CROUCH = 0
    HP = 0                      # 0 means it cannot be killed

    def __init__(self, x, y):
        super().__init__(x, y)
        self.hp = self.HP
        self.facing = -1.0
        self.stuck = 0
        self.stunned = 0

    def step(self, you, platforms):
        if self.stunned > 0:
            self.stunned -= 1
            self.vx *= 0.4
            self.move(platforms)
            return
        self.facing = 1.0 if you.x > self.x else -1.0
        self.vx = self.facing * self.SPEED
        self.move(platforms)
        self.stuck = self.stuck + 1 if self.blocked else 0
        wants_up = you.y < self.y - 60
        if self.on_ground and (self.stuck > 3 or (wants_up and abs(you.x - self.x) < 260)):
            self.vy = self.JUMP
            self.stuck = 0
        if self.y > g.HEIGHT + 200:             # fell in the pit: climb back out near you
            self.x = float(max(60, min(ROOM_W - 60, you.x)))
            self.y, self.vy = 0.0, 0.0

    def hit(self, damage=1, stun=0):
        """Returns True if this killed it."""
        self.stunned = max(self.stunned, stun)
        if not self.HP:
            return False
        self.hp -= damage
        self.dead = self.hp <= 0
        return self.dead

    def draw(self, surface, cam_x, t):
        sx = self.x - cam_x
        if not -120 < sx < g.WIDTH + 120:
            return
        flip = self.facing < 0
        frame = int(t * 10) % 8
        fill = (90, 90, 110) if self.stunned else self.FILL
        sprite = phantom_frame(fill, self.EDGE, frame, self.CROUCH, 0, flip)
        anchor = SPRITE_W - ANCHOR_X if flip else ANCHOR_X
        gfx.blit(surface, sprite, (sx - anchor, self.y - ANCHOR_Y))


class Stalker(Hunter):
    """The Phantom. It cannot be killed, only knocked off you."""

    SPEED = 4.3
    HP = 0


class Drone(Hunter):
    """A lesser unit the city can afford to lose. Two shots and it is scrap."""

    SPEED = 3.1
    JUMP = -13.5
    FILL, EDGE = (20, 90, 90), (0, 230, 200)
    CROUCH = 2                  # hunched, so it reads as a smaller thing at a glance
    HP = 2


class Barrel:
    """Scenery that fights for you, which is the whole Zombotron idea.

    Rigid-body crates that fall and crush are the version that needs a physics
    engine. This is the cheap half of the same fantasy: shoot it, it goes off,
    and whatever was standing near it is gone.
    """

    W, H = 34, 44

    def __init__(self, x, y):
        self.x, self.y = float(x), float(y)
        self.dead = False
        self.fuse = 0

    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.W / 2), int(self.y - self.H), self.W, self.H)

    def light(self):
        if not self.fuse and not self.dead:
            self.fuse = 22

    def step(self):
        """True on the frame it goes off."""
        if not self.fuse:
            return False
        self.fuse -= 1
        if self.fuse:
            return False
        self.dead = True
        return True

    def draw(self, surface, cam_x, t):
        sx = self.x - cam_x
        if not -60 < sx < g.WIDTH + 60:
            return
        lit = self.fuse and (self.fuse // 3) % 2 == 0
        body = (255, 170, 40) if lit else (150, 70, 20)
        edge = g.WHITE if lit else (255, 140, 40)
        gfx.rect(surface, body, (sx - self.W / 2, self.y - self.H, self.W, self.H), border_radius=5)
        gfx.rect(surface, edge, (sx - self.W / 2, self.y - self.H, self.W, self.H), 2, border_radius=5)
        gfx.line(surface, edge, (sx - self.W / 2, self.y - self.H * 0.62),
                 (sx + self.W / 2, self.y - self.H * 0.62), 2)


def spawn(platforms):
    you = Walker(300, g.GROUND_Y)
    it = Stalker(1400, _land_on(platforms, 1400, 0))
    drones = [Drone(x, _land_on(platforms, x, y)) for x, y in DRONE_POSTS]
    barrels = [Barrel(x, _land_on(platforms, x, 0)) for x in BARREL_POSTS]
    return you, it, drones, barrels


def main(frames=None, auto=False):
    """*frames* stops after that many, for a headless check; *auto* plays it badly."""
    pygame.display.set_caption("Phantom Chase - probe room")
    screen, clock = g.screen, g.clock
    font, small = g.CachedFont(30), g.CachedFont(22)
    platforms = build_room()
    particles = g.ParticleSystem()

    you, it, drones, barrels = spawn(platforms)
    shots, blasts = [], []
    cam_x, frame, hit_at, killed = 0.0, 0, None, 0

    def boom(bx, by):
        nonlocal killed
        blasts.append([bx, by, 0])
        particles.emit(bx, by, 26, g.NEON_ORANGE, speed=(3, 9), life=(14, 30), size=(2, 6))
        for other in barrels:
            if not other.dead and math.hypot(other.x - bx, other.y - by) < BLAST_RADIUS:
                other.light()               # one barrel sets off the next
        for d in drones:
            if not d.dead and math.hypot(d.x - bx, d.y - by) < BLAST_RADIUS:
                d.dead = True
                killed += 1
                particles.emit(d.x, d.y - 20, 14, d.EDGE, speed=(2, 6), life=(12, 26), size=(2, 4))
        if math.hypot(you.x - bx, you.y - by) < BLAST_RADIUS:
            you.hurt(1)                     # it does not care whose side you are on
        it.hit(stun=90)

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return None
                if event.key == pygame.K_r:
                    you, it, drones, barrels = spawn(platforms)
                    shots, blasts, hit_at, killed = [], [], None, 0

        keys = _scripted(frame) if auto else pygame.key.get_pressed()
        t = frame / 60.0
        you.step(keys, platforms, shots)
        it.step(you, platforms)
        for d in drones:
            if not d.dead:
                d.step(you, platforms)

        for shot in shots:
            shot.update()
            for d in drones:
                if not d.dead and d.rect.collidepoint(shot.x, shot.y):
                    shot.active = False
                    if d.hit(1, stun=12):
                        killed += 1
                        particles.emit(d.x, d.y - 20, 14, d.EDGE, speed=(2, 6), life=(12, 26), size=(2, 4))
            for b in barrels:
                if not b.dead and b.rect.collidepoint(shot.x, shot.y):
                    shot.active = False
                    b.light()
            if it.rect.collidepoint(shot.x, shot.y):
                shot.active = False
                it.hit(stun=g.FIREBALL_STUN)
        shots = [s for s in shots if s.active and 0 < s.x < ROOM_W]

        for b in barrels:
            if b.step():
                boom(b.x, b.y - b.H / 2)
        barrels = [b for b in barrels if not b.dead]
        for blast in blasts:
            blast[2] += 1
        blasts = [b for b in blasts if b[2] < 18]

        touching = [e for e in [it, *drones] if not e.dead and e.rect.colliderect(you.rect)]
        if touching and you.hurt(1):
            hit_at = t
            particles.emit(you.x, you.y - 25, 18, g.NEON_RED, speed=(2, 6), life=(14, 28), size=(2, 5))
        if you.dead:
            you, it, drones, barrels = spawn(platforms)
            shots, blasts, killed = [], [], 0

        particles.update()
        cam_x += (max(0, min(ROOM_W - g.WIDTH, you.x - g.WIDTH / 2)) - cam_x) * 0.12

        screen.fill((10, 10, 20))
        for x in range(0, ROOM_W, 80):          # a plain grid, so motion is readable
            sx = x - cam_x
            if -80 < sx < g.WIDTH:
                gfx.line(screen, (26, 26, 46), (sx, 0), (sx, g.HEIGHT), 1)
        for plat in platforms:
            plat.draw(screen, cam_x, t)
        for b in barrels:
            b.draw(screen, cam_x, t)
        for d in drones:
            if not d.dead:
                d.draw(screen, cam_x, t)
        it.draw(screen, cam_x, t)
        for shot in shots:
            shot.draw(screen, cam_x)
        you.draw(screen, cam_x, t)
        for bx, by, age in blasts:
            gfx.circle(screen, (255, 180, 60), (int(bx - cam_x), int(by)),
                       int(BLAST_RADIUS * (age / 18)), 3)
        particles.draw(screen, cam_x)

        gap = abs(it.x - you.x)
        near = max(0.0, 1.0 - gap / 700)        # the room reddens as it closes
        if near > 0.02:
            edge = gfx.surface((g.WIDTH, g.HEIGHT), pygame.SRCALPHA)
            gfx.rect(edge, (255, 40, 60, int(70 * near)), (0, 0, g.WIDTH, 8))
            gfx.rect(edge, (255, 40, 60, int(70 * near)), (0, g.HEIGHT - 8, g.WIDTH, 8))
            screen.blit(edge, (0, 0))

        for i in range(PIPS):                   # integrity, as the game shows it
            box = (20 + i * 26, 18, 20, 16)
            gfx.rect(screen, g.NEON_GREEN if i < you.pips else (50, 18, 26), box, border_radius=3)
            gfx.rect(screen, g.WHITE, box, 2, border_radius=3)
        left = sum(not d.dead for d in drones)
        head = f"drones {left}    killed {killed}    phantom {int(gap)} px"
        gfx.blit(screen, font.render(head, True, g.WHITE), (20, 44))
        if it.stunned:
            word = small.render("PHANTOM STAGGERED", True, g.NEON_CYAN)
            gfx.blit(screen, word, (g.WIDTH // 2 - word.get_width() // 2, 44))
        if hit_at is not None and t - hit_at < 1.2:
            word = font.render("HIT", True, g.NEON_RED)
            gfx.blit(screen, word, (g.WIDTH // 2 - word.get_width() // 2, 110))
        for i, line in enumerate((
                "WASD / arrows move    SPACE jump    F shoot    R reset    ESC leave",
                "Drones die in two. Barrels go off and take whatever is near them with it.",
                "The Phantom cannot be killed, only knocked off you. Is a room of this the thing?")):
            gfx.blit(screen, small.render(line, True, (150, 150, 175)), (20, g.HEIGHT - 76 + i * 24))

        g.present()             # not display.flip(): the game draws on its own surface,
        if frames is None:      # and present() is what puts that surface on the window
            clock.tick(60)
        frame += 1
        if frames is not None and frame >= frames:
            return {'frames': frame, 'pips': you.pips, 'killed': killed,
                    'drones_left': sum(not d.dead for d in drones),
                    'barrels_left': len(barrels), 'gap': int(gap)}


class _scripted(dict):
    """Keys for a headless run: walk about, jump now and then, shoot a lot."""

    def __init__(self, frame):
        super().__init__()
        self._right = (frame // 180) % 2 == 0
        self._jump = frame % 47 == 0
        self._shoot = frame % 20 < 6

    def __getitem__(self, key):
        if key in (pygame.K_d, pygame.K_RIGHT):
            return self._right
        if key in (pygame.K_a, pygame.K_LEFT):
            return not self._right
        if key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
            return self._jump
        if key == pygame.K_f:
            return self._shoot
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
