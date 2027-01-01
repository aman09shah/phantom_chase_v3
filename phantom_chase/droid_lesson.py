"""The picture the droid's tutorial stops on: PLAY > TUTORIAL, whose course and rules are tutorial.py's and TutorialSim's.

It is one run.  Where a move is the answer the street stops, the bars come in (cinema.py) and a ghost of the droid does
it, over and over, until the button is pressed; then the bars go and the run goes on.  A button that has to be held
keeps the bars until it has done its work.

    Stage       the bars, the camera, and the cut from one street to another, for a Game (phantoms_assasin)
    _show_*     what the ghost does, for each thing the course stops for

Nothing here changes the run: the simulation stops itself (TutorialSim.frozen) and this draws what it stopped on.
"""

import math

import pygame

from phantom_chase import cinema, hud, looks, movelist
from phantom_chase import draw as gfx
from phantom_chase import trap as traps
from phantom_chase import tutorial as tut
from phantom_chase.render import text_surface
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import DOUBLE_JUMP_MULT, GRAVITY, PLAYER_JUMP_POWER

WHITE, CYAN, GOLD, RED, MINT = (255, 255, 255), (0, 240, 255), (255, 205, 60), (255, 60, 90), (70, 255, 190)
ORANGE = (255, 160, 60)
COLOURS = {'jump': WHITE, 'holdback': MINT, 'dash': CYAN, 'breakthrough': ORANGE, 'shoot': GOLD, 'trap': traps.COLOUR}
CUT_FRAMES, TITLE_FRAMES = 22, 100      # the bars shut, or open, over this many, and the title is up for this many between
FRAME_EASE = 0.25                       # the camera goes this share of the way to what the next stop is about, a frame
CLOSEST = {'strip': 1.2, 'bomb': 1.0, 'mark': 1.0, 'apex': 1.3}      # how far in, where there is height or street to see
FEET = (170, 120)                       # a ghost's feet on its own surface
BOMBER_DOWN_PX = 85                     # the Heli Bomber is drawn this much lower while its bomb is stopped for
REST = 0.72                             # of a showing: the rest of it holds on how it ended


class Stage:
    def __init__(self, game, pa):
        self.g, self.pa = game, pa
        self.title = ("", "")
        self.shutting = self.cut = 0
        self.clear()

    def clear(self):
        """No stop, no bars: a street begun again."""
        self.cue, self.bars, self.zoom, self.frames = None, 0.0, 0.0, 0
        self.photo = self.after = None              # the street as it stopped, and as the move leaves it
        self.framed = None                          # (left, right) on the screen, what the camera is in on
        self._path = None

    # ---- one street to another ----------------------------------------------------------------------
    def open_on(self, title, under=""):
        """Black, the title, and the bars open."""
        self.title, self.shutting, self.cut = (title, under), 0, CUT_FRAMES + TITLE_FRAMES

    def cut_to(self, title, under=""):
        """The bars open on the next street from black: the last one is gone already."""
        self.clear()
        self.open_on(title, under)

    def cutting(self):
        """A frame of the cut, if there is one: the street waits for it."""
        if self.cut <= 0:
            return False
        self.cut -= 1
        return True

    # ---- each frame ---------------------------------------------------------------------------------
    @property
    def up(self):
        """Are the bars in, or on their way, or the screen black?  The HUD is not drawn, then."""
        return self.bars > 0 or self.cut > 0

    def holding(self):
        """A button being held for the stop just made: it keeps the bars until it has done its work."""
        return self.cue is not None and self.cue.action == 'holdback' and self.g.sim.holding is not None

    def tick(self):
        sim = self.g.sim
        cue = sim.frozen
        if cue is not None:
            if cue is not self.cue:
                self.cue, self.frames = cue, 0
            self.frames += 1
            self.bars = min(1.0, self.bars + 1 / cinema.IN_FRAMES)
            self.zoom = min(1.0, self.zoom + 1 / cinema.IN_FRAMES)
            want = self._frame_of(cue)
            self.framed = want if self.framed is None else tuple(a + (b - a) * FRAME_EASE for a, b in zip(self.framed, want))
            return
        self.photo = self.after = self._path = None
        self.zoom = max(0.0, self.zoom - 1 / cinema.OUT_FRAMES)
        if self.holding():
            self.frames += 1
            return
        self.bars = max(0.0, self.bars - 1 / cinema.OUT_FRAMES)
        if self.bars <= 0:
            self.cue = self.framed = None
            self.zoom = 0.0

    def _frame_of(self, cue):
        """From where to where on the screen the stop is about: the droid, what the move is for, and where it goes."""
        cam_x, p = self.g.camera.get_x(), self.g.player
        x = p.world_x - cam_x
        at = [x - 60, x + 90]
        target = self.g.sim.cue_target()
        if target is not None:
            at += [target.left - cam_x, target.right - cam_x + (60 if cue.action in ('jump', 'dash', 'breakthrough') else 0)]
        if cue.when in ('here', 'apex') and cue.action == 'jump':
            at.append(self._jump_path()[-1][0] + 40)
        return max(0, min(at)), min(WIDTH, max(at))

    # ---- what is asked --------------------------------------------------------------------------------
    def asked(self):
        """(the button as glyphs.py's tokens, the verb, what it does) for the stop, as the player stands with it: a trap
        is two buttons, asked for one at a time."""
        g, pa, cue = self.g, self.pa, self.cue
        act = lambda action: movelist.resolve(g, pa, ('act', action))
        if cue.action == 'trap' or cue.when == 'held':
            hold, throw = self._trap_tokens(act)
            held = bool(g._tut_keys[pygame.K_LEFT])
            if cue.when == 'held':
                return (hold, "LET GO", "HELD, YOUR DASH THROWS A TRAP") if held else (act('dash'), cue.verb, cue.does)
            if not held:
                return hold, "HOLD", "TO AIM A TRAP"
            return ([*act('aim'), "AIM", *throw] if cue.when == 'mark' else throw), cue.verb, cue.does
        return act(cue.action), cue.verb, cue.does

    def _trap_tokens(self, act):
        """The two buttons a trap is thrown with: LB holds back for it on a pad while it is Holdback's, and the dash throws."""
        g, pa = self.g, self.pa
        if not movelist.on_pad(g):
            return act('holdback'), act('shoot')
        lb = 'lb' in pa.pad.controls_for(g.input.pad_bindings, 'holdback')
        return [('pad', 'lb', g.input.pad_family())] if lb else act('holdback'), act('dash')

    # ---- the picture -----------------------------------------------------------------------------------
    def still(self):
        """Is there a picture of the street as it stopped, to draw in place of the street?"""
        return self.photo is not None and pygame.Surface.get_size(self.photo) == pygame.Surface.get_size(self.pa.screen)

    def draw(self, cam_x):
        """Over the street just drawn, or its picture: the ghost, the bars and what they say, or the title."""
        pa, screen, sim = self.pa, self.pa.screen, self.g.sim
        if self._taking:
            return
        stopped = sim.frozen is not None and sim.frozen is self.cue
        if stopped:
            if not self.still():
                self._take()
            k, fade = self._showing()
            pygame.Surface.blit(screen, self.after if self.after is not None and k > 0.55 else self.photo, (0, 0))
            if self.cue.when != 'held' or self.g._tut_keys[pygame.K_LEFT]:      # let go of, there is no throw to show
                self.g._draw_trap_aim(cam_x, staged=True)
            if self.bars > 0.5:
                self._draw_demo(screen, cam_x, k, fade)
        if self.bars > 0 and self.cue is not None:
            colour = COLOURS[self.cue.action]
            cinema.push_in(screen, self.zoom, *self.framed, pa.GROUND_Y + 2, CLOSEST.get(self.cue.when, cinema.ZOOM), self.bars)
            cinema.bars(screen, self.bars)
            cinema.told(screen, self.cue.told, colour, self.bars)
            tokens, verb, does = self.asked()
            hold = None
            if self.cue.action == 'holdback':       # it fills as it does its work; the ghost's, until it is held
                hold = self._showing()[0] if stopped else sim.hold_progress() if self.holding() else 1.0
            elif verb == "HOLD":
                hold = 0.0
            cinema.ask(pa, screen, tokens, verb, does, colour, self.bars, self.frames, hold)
        if self.cut > 0:
            self._draw_title(screen)

    _taking = False

    def _take(self):
        """The street as it stopped; and, for a laser, the street with it off too, which is what slowing down is for."""
        screen = self.pa.screen
        photo, sim = screen.copy(), self.g.sim
        gate, heli = sim._gate_in_zone() if self.cue.when == 'strip' else None, sim.heli_bomber
        if gate is not None:
            self.after = self._again(gate, opened_at=gate.now - 600)
        elif self.cue.when == 'bomb':               # it flies where the top bar is: brought down under it
            photo = self._again(heli, y=heli.y + BOMBER_DOWN_PX, appear_anim=1.0)
        self.photo = photo

    def _again(self, thing, **as_if):
        """The street drawn once more, with *thing* as it is not."""
        was = {name: getattr(thing, name) for name in as_if}
        self._taking = True
        try:
            for name, value in as_if.items():
                setattr(thing, name, value)
            self.g._draw_game()
            return self.pa.screen.copy()
        finally:
            self._taking = False
            for name, value in was.items():
                setattr(thing, name, value)

    def _showing(self):
        """How far through the ghost's showing it is, 0 to 1, and how much of the ghost there is: it fades to begin again."""
        f = self.frames % cinema.DEMO_FRAMES
        return min(1.0, f / (cinema.DEMO_FRAMES * REST)), 1.0 if f < cinema.DEMO_FRAMES - 12 else (cinema.DEMO_FRAMES - f) / 12

    def _draw_title(self, screen):
        cinema.shut(screen, self.cut / CUT_FRAMES)
        k = (CUT_FRAMES + TITLE_FRAMES - self.cut) / TITLE_FRAMES
        if k >= 1:
            return
        alpha = int(255 * max(0.0, min(1.0, k * 6, (1 - k) * 5)))
        for words, size, colour, y in ((self.title[0], 72, CYAN, HEIGHT // 2 - 96), (self.title[1], 34, WHITE, HEIGHT // 2 - 22)):
            if words:
                said = text_surface(words, size, colour).copy()
                said.set_alpha(alpha)
                gfx.blit(screen, said, (WIDTH // 2 - said.get_width() // 2, y))
        run = 24 * k                                # the two of them: you, and what is behind you
        self.ghost(screen, WIDTH // 2 + 60 + run, HEIGHT // 2 + 150, alpha=alpha)
        self._phantom(screen, WIDTH // 2 - 70 + run * 1.4, HEIGHT // 2 + 150, alpha)

    def _phantom(self, screen, x, feet, alpha):
        e = self.g.sim.enemy
        body = gfx.surface((240, 160), pygame.SRCALPHA)
        was = {n: getattr(e, n) for n in ('world_x', 'y', 'facing', 'stealth_alpha', 'stunned', 'active')}
        e.world_x, e.y, e.facing, e.stealth_alpha, e.stunned, e.active = 120.0, 120.0, 1, 255, 0, True
        e.shown_running = 1.6
        try:
            e.draw(body, 0, pygame.time.get_ticks() / 1000)
        finally:
            e.shown_running = None
            for n, v in was.items():
                setattr(e, n, v)
        body.set_alpha(alpha)
        gfx.blit(screen, body, (round(x - 120), round(feet - 120)))

    # ---- the ghost --------------------------------------------------------------------------------------
    def ghost(self, screen, x, feet, vy=None, dash=False, alpha=190):
        """The droid, its feet at (x, feet): running, in the air at *vy*, or in a dash."""
        p = self.g.player
        body = gfx.surface((250, 160), pygame.SRCALPHA)
        now = dict(y=FEET[1], vy=vy or 0.0, on_ground=vy is None and not dash, dash_timer=8 if dash else 0, dash_ease=1.0 if dash else 0.0,
                   state="dash" if dash else "run" if vy is None else "jump" if vy < 0 else "fall", land_squash=0, invincible=0, shield_timer=0,
                   fireballs=[], muzzle=0, jet=0.0, aiming=0, recoil=0, somersault=0, vx=max(5.0, p.vx),
                   hover_phase=p.hover_phase + self.frames / 6,
                   stride=p.stride + self.frames * looks.RUNNER_FPS / 60)
        was = {n: getattr(p, n) for n in now if hasattr(p, n)}
        for n in was:
            setattr(p, n, now[n])
        try:
            p.draw(body, p.world_x - FEET[0], self.frames / 60, blink=False)
        finally:
            for n, v in was.items():
                setattr(p, n, v)
        body.set_alpha(int(max(0, min(255, alpha))))
        gfx.blit(screen, body, (round(x - FEET[0]), round(feet - FEET[1])))

    def _burst(self, screen, x, y, k, colour):
        """What it was for: it landed."""
        if 0 < k < 1:
            gfx.circle(screen, colour, (round(x), round(y)), round(18 + 50 * k), max(1, round(8 * (1 - k))))

    def _streaks(self, screen, start, x, feet, colour):
        for i in range(5):
            gfx.line(screen, colour, (max(start, x - 90 - 14 * (i % 3)), feet - 50 + 10 * i), (max(start, x - 26), feet - 50 + 10 * i), 3)

    def _jump_path(self):
        """The ghost's jump as [(x, feet, vy, or None on something)], on the screen: the droid's own, at its pace now,
        off the street where it stands and over what is in front of it -- and jumped again at its top where that is what
        is being taught."""
        if self._path is None:
            g, p, cam_x = self.g, self.g.player, self.g.camera.get_x()
            speed = max(p.vx, p.running_speed())
            x, y, vy = p.world_x, float(p.y), PLAYER_JUMP_POWER
            again = tut.COURSE[g.sim.section].key == 'double_jump'
            if self.cue.when == 'apex':
                vy, again = PLAYER_JUMP_POWER * DOUBLE_JUMP_MULT, False
            half = p.width / 2
            walls = [o.get_rect() for o in g.world.obstacles if o.active and o.get_rect().right > x]
            points, landed = [(x - cam_x, y, vy)], None
            for i in range(110):
                x, vy = x + speed, vy + GRAVITY
                if again and vy >= -2:
                    vy, again = PLAYER_JUMP_POWER * DOUBLE_JUMP_MULT, False
                floor = min([self.pa.GROUND_Y] + [r.top for r in walls if r.left < x + half and x - half < r.right and y <= r.top + 1])
                y = min(float(floor), y + vy)
                standing = y >= floor
                if standing:
                    vy = 0.0
                points.append((x - cam_x, y, None if standing else vy))
                if standing and floor == self.pa.GROUND_Y:
                    landed = landed or i
                    if i > landed + 6:
                        break
            self._path = points
        return self._path

    def _draw_demo(self, screen, cam_x, k, fade):
        """What the button does, in the street as it stopped."""
        sim, p, cue = self.g.sim, self.g.player, self.cue
        target = sim.cue_target()
        if target is not None:
            cinema.corners(screen, target.move(-round(cam_x), 0), COLOURS[cue.action], self.frames)
        show = {'jump': self._show_jump, 'dash': self._show_dash, 'breakthrough': self._show_smash, 'shoot': self._show_shoot,
                'holdback': self._show_slow, 'trap': self._show_trap}[cue.action]
        show(screen, p.world_x - cam_x, p.y, target.move(-round(cam_x), 0) if target is not None else None, k, fade)

    def _show_jump(self, screen, you, feet, target, k, fade):
        if self.cue.when == 'shot':                 # up, and the shot goes by under it
            n = -2 * PLAYER_JUMP_POWER / GRAVITY
            i = n * k
            if target is not None:
                gfx.circle(screen, RED, (round(target.centerx - 330 * k), target.centery), 10)
            self.ghost(screen, you, feet + PLAYER_JUMP_POWER * i + GRAVITY * i * i / 2, PLAYER_JUMP_POWER + GRAVITY * i, alpha=200 * fade)
            return
        path = self._jump_path()
        for x, y, vy in path[3::4]:
            if vy is not None:
                gfx.circle(screen, WHITE, (round(x), round(y - 30)), 3)
        x, y, vy = path[min(len(path) - 1, int(k * len(path)))]
        self.ghost(screen, x, y, vy, alpha=200 * fade)

    def _through(self, screen, you, feet, target, k, fade, colour):
        """Straight through what is in front of it, and out of the far side."""
        end = (target.right if target is not None else you + 200) + 70
        x = you + (end - you) * cinema.ease(min(1.0, k * 1.5))
        if k < 0.66:
            self._streaks(screen, you, x, feet, colour)
        self.ghost(screen, x, feet, dash=k < 0.66, alpha=210 * fade)
        return x

    def _show_dash(self, screen, you, feet, target, k, fade):
        if self.cue.when == 'tell':                 # off, as it lunges: it hits nothing, and reels
            x = you + 260 * cinema.ease(min(1.0, k * 1.5))
            if k < 0.66:
                self._streaks(screen, you, x, feet, CYAN)
            self.ghost(screen, x, feet, dash=k < 0.66, alpha=210 * fade)
            if target is not None:
                self._burst(screen, target.centerx, target.centery, k * 2 - 0.4, GOLD)
            return
        self._through(screen, you, feet, target, k, fade, CYAN)

    def _show_smash(self, screen, you, feet, target, k, fade):
        x = self._through(screen, you, feet, target, k, fade, ORANGE)
        if target is not None and x > target.left:
            self._burst(screen, min(x, target.right), feet - 40, (x - target.left) / max(1, target.w + 70), GOLD)

    def _show_shoot(self, screen, you, feet, target, k, fade):
        if target is None:
            e = self.g.sim.enemy
            target = pygame.Rect(int(e.world_x - self.g.camera.get_x()) - 20, int(e.y) - 70, 40, 70)
        t = min(1.0, k * 1.8)
        x, y = you - 24 + (target.centerx - you + 24) * t, feet - 36
        if t < 1:
            for i in range(5):
                gfx.circle(screen, GOLD, (round(min(you - 24, x + 15 * i)), round(y)), 10 - 2 * i)
        self._burst(screen, target.centerx, y, k * 2 - 1.1, GOLD)
        if t >= 1:                                  # stunned: what it sees
            for i in range(3):
                a = self.frames / 9 + i * math.tau / 3
                gfx.circle(screen, GOLD, (round(target.centerx + 26 * math.cos(a)), round(target.top - 12 + 7 * math.sin(a))), 5)

    def _show_slow(self, screen, you, feet, target, k, fade):
        """Slower and slower: and the laser is off, the bomb lands in front of it, or the dash is back."""
        far = {'strip': 150, 'bomb': 250}.get(self.cue.when, 200)
        slow = 1 - (1 - k) ** 2
        for i in range(3):                          # where it was: closer and closer together
            back = 1 - (1 - max(0.0, k - 0.13 * (i + 1))) ** 2
            self.ghost(screen, you + far * back, feet, alpha=(80 - 22 * i) * fade)
        x = you + far * slow
        if self.cue.when == 'bomb':
            if target is not None:
                heli, t = self.g.sim.heli_bomber, min(1.0, k * 1.5)
                x0, y0 = heli.world_x - self.g.camera.get_x(), heli.y + BOMBER_DOWN_PX + 40
                if t < 1:
                    gfx.circle(screen, RED, (round(x0 + (target.centerx - x0) * t), round(y0 + (feet - 20 - y0) * t * t)), 12)
                self._burst(screen, target.centerx, feet - 20, k * 3 - 2, RED)
        elif self.cue.when == 'here':               # the dash, coming back: a ring that fills
            mid = round(x), round(feet - 104)
            gfx.circle(screen, (20, 30, 50), mid, 25)
            points = [(mid[0] + 19 * math.sin(a), mid[1] - 19 * math.cos(a)) for a in (math.tau * k * i / 40 for i in range(41))]
            if k >= 1:
                hud.blit_centred(screen, hud.badge('dash', 58, CYAN, True), mid)
            elif k > 0.03:
                gfx.lines(screen, CYAN, False, points, 7)
        self.ghost(screen, x, feet, alpha=210 * fade)

    def _show_trap(self, screen, you, feet, target, k, fade):
        """The trap, along the way it will go, and the Phantom into it as you run on."""
        sim, cam_x = self.g.sim, self.g.camera.get_x()
        points, _ = sim.trap_preview()
        x, y = points[min(len(points) - 1, int(min(1.0, k * 2.2) * len(points)))]
        x, it, on = x - cam_x, sim.enemy.world_x - cam_x, max(0.0, k - 0.45) / 0.55
        gfx.circle(screen, traps.COLOUR, (round(x), round(y)), 9)
        gfx.circle(screen, WHITE, (round(x), round(y)), 9, 2)
        if self.cue.when == 'phantom' and on > 0:
            self.ghost(screen, you + (it - you) * -1.2 * on, feet, alpha=200 * fade)
            self._phantom(screen, it + (x - it) * min(1.0, on * 1.4), feet, 150 * fade)
            self._burst(screen, x, feet - 30, (on - 0.7) * 3.3, traps.COLOUR)
