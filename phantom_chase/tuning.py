"""Every gameplay number worth balancing, in one place.

Change a value here and the whole game follows. Units: frames are 1/60 s (the
world always steps at a fixed 60 Hz), speeds are pixels per frame, distances are
pixels (50 px is one metre on the HUD). "Level" is difficulty, which rises by one
every DIFFICULTY_STEP_PX of distance.

Before playtesting a change, run the simulated players over it: they show in
seconds what it does to run length and causes of death for every play style.
Everything here is imported into phantoms_assasin, so game code uses the names
directly.
"""


# ---- world and speed ------------------------------------------------------------------
CHUNK_WIDTH = 800
GRAVITY = 0.8
GROUND_SNAP = 2         # how far below the feet still counts as standing on something

BASE_SCROLL_SPEED = 3.5
DIFFICULTY_STEP_PX = 3000.0     # distance per difficulty level

# ---- how long the level keeps getting harder ----------------------------------------------
# A chunk's difficulty used to stop climbing at 8, which a run reaches about 1 km in, and
# every chunk past that was generated from identical odds however far the run went.  Real
# runs go much further than that ceiling was built for, so past the knee it keeps climbing,
# a quarter as fast, until LEVEL_DIFFICULTY_MAX around 4 km.  Nothing below the knee moves.
LEVEL_DIFFICULTY_KNEE = 8.0
LEVEL_DIFFICULTY_LATE = 0.25
LEVEL_DIFFICULTY_MAX = 14.0
# Only the gap ceiling rises with it.  Spike share and ground-obstacle count were tried too
# and put back: a district says what it is by adding to the base (Blackout +2 walls, Foundry
# x1.6 spikes), so lifting the base for everyone eats the margin that makes it recognisable.
# Blackout's edge over Neon Row fell from 1.50x to 1.14x that way.  Gaps are safe because
# gap_mult multiplies the cap instead of being clamped against it, so Skyway keeps its 1.8x.
GAP_CHANCE_MAX = 0.45           # was 0.35, and never reached under the old difficulty ceiling
SPEED_RAMP_MAX = 0.9            # never faster than 1.9x the starting speed
SPEED_RAMP_SCALE = 10.0         # difficulty by which ~63% of that increase has happened

# ---- the player -------------------------------------------------------------------------
# Integrity is counted in pips, not hit points: every hit costs one, so being
# caught is a failure you can point at rather than a slow drain.  Set with
# tools/sim_careers.py against the length of a first run.
PLAYER_PIPS = 6
PLAYER_JUMP_POWER = -15
DOUBLE_JUMP_MULT = 0.85         # a mid-air jump's power, as a share of a ground jump
# The runner runs at full speed with nothing held; Holdback eases it down to the street's
# pace, the speed every gap and threat was tuned against, and letting go eases it back up.
FULL_SPEED_MULT = 1.5           # full speed, as a multiple of the street's (was the sprint)
HOLDBACK_EASE_DOWN_S = 0.25     # seconds from full speed down to the street's, held
HOLDBACK_EASE_UP_S = 0.35       # ...and back up to full once let go
# Catch your breath: easing off recharges the Phase Dash and Breakthrough this many times as
# fast at full Holdback, ramping with the same eased amount the speed follows.  The blaster's
# recharge is its own and does not change, and a dash or charge in progress gets nothing.
HOLDBACK_RECHARGE_MULT = 2.0
HOVER_MAX_FRAMES = 0.6          # the hover cycle never runs faster than this many frames a tick
COYOTE_FRAMES = 6
JUMP_BUFFER_FRAMES = 6
DASH_DURATION = 14              # with DASH_SPEED_MULT: ~120px over full speed, ~150px over the street's pace
DASH_SPEED_MULT = 4.0
DASH_COOLDOWN = 180             # 3 s: at 2 s it came back too soon to be worth saving (HOLDBACK_RECHARGE_MULT)
DASH_EASE_FRAMES = 8            # out of a dash over this many frames, not in one
DASH_COOLDOWN_FAST = 108        # Phase Dash level 4: 0.6 of DASH_COOLDOWN, as it has always been
# Phase Dash level 1, the one every player starts with: slower to come back, so the first thing
# the shop sells (level 2, DASH_COOLDOWN) is a dash that is there when it is wanted.
DASH_COOLDOWN_STARTER = 300     # 5 s
DASH_AERO_LEVEL = 3             # Aero Dash from this level
DASH_WALL_BREAK_LEVEL = 4       # Wall Breaker from this level: a dash smashes a street wall it meets
# A dash takes a fresh press, and dashing again as soon as it is ready tires it:
# holding Shift re-dashed every recharge and made the Phantom all but harmless.
DASH_CHAIN_FRAMES = 60          # dashing within this long of it being ready is back-to-back...
DASH_FATIGUE_STEP = 0.5         # ...and adds this share of the cooldown to the next one
DASH_FATIGUE_MAX = 2            # (at most 1x -> 1.5x -> 2x the recharge)
DASH_REST_FRAMES = 180          # this long without dashing and it is fresh again
DASH_WINDED_FRAMES = 30         # after a tired dash, winded this long...
DASH_WINDED_SPEED = 0.6         # ...at this share of running speed: spamming gains little ground
DASH_WINDED_EASE_S = 0.35       # ...and back up to running over this long, not in a frame
# Breakthrough (experimental): a shoulder charge that smashes a bulkhead.  Its own
# recharge, separate from the dash and the blaster, so using it costs nothing else.
BREAKTHROUGH_DURATION = 15     # with the mult: ~69px over running, 40% more than 14 x 2.5
BREAKTHROUGH_SPEED_MULT = 2.8
BREAKTHROUGH_COOLDOWN = 600     # 10 s
# A bulkhead: four steps of equal rise, and off the top step a ledge that only climbing
# reaches -- 280 px is out of a double jump's reach from the street.  The ledge is where a
# reward will go (not designed yet); smashing through forfeits it.  So the choice is the
# ledge, or the stagger and the time.  Climbing four steps costs a good climber almost
# nothing in time: the reason to climb is what is up there.
BULKHEAD_STEP_RISE = 70
BULKHEAD_STEPS = 4              # 70, 140, 210, 280 px
BULKHEAD_STEP_W = 70
BULKHEAD_LEDGE_W = 160          # at the top step's height, running on from it
# About one every 8 chunks (~140 m): one every ~100 m was a wall every few seconds.
BULKHEAD_CHANCE = 0.3           # a chunk's chance of trying for one, where it fits...
BULKHEAD_EVERY_MAX = 9          # ...and after this many chunks without, the next clear one makes room
BULKHEAD_MIN_SHARE = 0.09       # of chunks, at any speed: about one every 200 m at the least
BULKHEAD_DISTRICTS = None       # None: every district, while it is being tried; ('blackout',) to confine it
# The ledge's pay: a charge cell, which puts this many points on the Reversal's meter (a
# runner with no Reversal, in the Daily Run, gets TRAP_PAYOUT_COINS for it).  So the choice is
# real: climb, and the chase turns round sooner; smash, and the Phantom trips now.
BULKHEAD_SURGE = 40
# A Phantom that runs into a smashed bulkhead's rubble trips on it, once a field.
BULKHEAD_STAGGER = 90           # as long as a blaster stun
# The perfect dash: dash as the Phantom closes in to catch you, or as it winds up close
# by, and it staggers.  A perfect dash never tires: timing is rewarded, spamming is not.
PERFECT_DASH_PX = 155           # it is this close behind...
PERFECT_DASH_DY = 85            # ...at about your height...
PERFECT_TELL_PX = 310           # ...or winding up an ability this close
PERFECT_DASH_STUN = 60          # it staggers this long (the blaster stuns 90)
# Set pieces: once in each district the Phantom does something it never otherwise does.
SETPIECE_FIRST_CHUNK = 17       # Neon Row's comes late, ~270 m in, past a new player's usual run...
SETPIECE_AT_CHUNK = 8           # ...every later district's ~130 m in
SETPIECE_WARN_FRAMES = 75       # warned this long before, like any tell
AMBUSH_AHEAD_PX = 760           # the ambush: it reappears this far ahead, coming at you
SPLIT_FRAMES = 480              # the split: a second Phantom chases for 8 s
PERFECT_READY_FRAMES = 30       # only a dash held in reserve this long: firing it the moment it recharges is spam
FIREBALL_COOLDOWN_MAX = 150     # Neural Blaster from level 2: each charge comes back in 2.5 s
FIREBALL_STUN = 90              # frames an earned shot stuns the Phantom, from level 2
# A shot stuns only when it is earned (tests/test_blaster.py): POINT BLANK, the Phantom this close
# behind the runner as it lands, or a COUNTER, landed on its wind-up from any range.  Otherwise it
# flinches.  Fired whenever it was back it landed nearly every time, and with the dash and the
# trap had the Phantom down 30% of a bot's run (measured 15 November).
BLASTER_POINT_BLANK_PX = 160
BLASTER_FLINCH_FRAMES = 12
FIREBALL_COOLDOWN_STARTER = 240     # Neural Blaster level 1: 4 s...
FIREBALL_STUN_STARTER = 60          # ...and a 1 s stun
# AMMO (Aman, 15 November: "i wanted it like ammo, shown in hud and it would be users choice to
# press x two/three times for two/three shots or make it a burst").  The blaster holds charges
# (BLASTER_CHARGES_BY_LEVEL), each coming back on the level's recharge, one at a time.  A press
# fires one shot; held past BLASTER_BURST_HOLD_FRAMES, the rest go as a burst, this far apart.
BLASTER_ROUND_GAP_FRAMES = 5        # between a burst's shots: far enough apart to be counted, one burst to the ear
BLASTER_BURST_HOLD_FRAMES = 12      # held this long, a press becomes a burst: a quick tap is held 4-8 frames
# THE STACK.  A shot that lands on a Phantom the blaster already holds (an earned stun) adds this,
# from any range, and each stack shows and sounds heavier: the stars, then a neural cage, then at
# the third a full lock.  However it is stacked it holds the Phantom no longer than the cap.
FIREBALL_STUN_BURST = 60            # each shot stacked on a blaster stun
BLASTER_STUN_CAP = 180              # 3 s: a longer hold would be a Phantom hardly ever in the chase
BLASTER_LOCK_STACK = 3              # the stack that locks it still
ARMOR_PIPS_PER_LEVEL = 1

# ---- Jet Boots: the Anti-Grav Boots' level 2 and 3 ------------------------------------------
# Once the jumps are spent, holding jump while falling hovers on a small tank of fuel, which
# refills on the ground.  Yoshi's flutter jump is the reference (docs/research/
# 2026-10-22-rework-research.md, section 6): only in the air, over when the key is let go, it
# carries a jump further and can rescue a fall -- and it never climbs, so nothing out of a
# double jump's reach (a bulkhead's ledge, the skyline, a laser gate's beam) comes into it.
# The fuel is a stat of the boots' level, so a level is a number here and nowhere else.
JET_BOOTS_LEVEL = 2             # the boots' level that hovers...
JET_FUEL_S = (0.75, 1.1)        # ...and a tank's seconds of hover at level 2, 3, ...
JET_SINK = 0.5                  # px a frame: the hover's very slow sink, against gravity's 0.8 a frame per frame
JET_BRAKE = 0.3                 # at full thrust, this share of the fall above JET_SINK goes each frame
JET_EASE_IN_S = 0.1             # the thrust eases in over this long (any longer and the fall builds first)...
JET_EASE_OUT_S = 0.15           # ...and out, let go or out of fuel: no snap either way
JET_REFILL_S = 0.3              # empty to full on the ground: quick, but a bounce does not refill it
JET_LOW = 0.3                   # under this share of a tank it sputters, and its gauge goes amber


def jet_fuel_frames(level):
    """A tank's frames of hover for Anti-Grav Boots of *level*: none below JET_BOOTS_LEVEL."""
    level = int(level or 0)
    if level < JET_BOOTS_LEVEL:
        return 0
    return round(JET_FUEL_S[min(level - JET_BOOTS_LEVEL, len(JET_FUEL_S) - 1)] * 60)

# ---- the trap -----------------------------------------------------------------------------
# Held only while holding back: Holdback aims it, the shoot or dash input throws it, and letting
# go puts it away.  It flies on the game's gravity, sticks where it lands, and the Phantom (or
# its split echo) that touches it is JAMMED -- no stealth, rage, phase or shots,
# and an active one ends at once -- and EXPOSED: the next dash that meets it is a perfect one,
# whatever its timing, and pays.  docs/research/2026-10-22-rework-research.md, section 7.
# Its charge is a timer, in one place (trap.Charge), and every new combo tier refills it at once.
TRAP_COOLDOWN = 900             # 15 s from a throw to the next trap, at the most
TRAP_JAM_S = 5.0                # jammed (and exposed) this long
TRAP_JAM_FRAMES = round(TRAP_JAM_S * 60)
TRAP_COOLDOWN_STARTER = 1500    # the trap's level 1: 25 s (level 2 is TRAP_COOLDOWN)
TRAP_JAM_LONG_S = 7.0           # the trap's level 3: jammed (and exposed) this long
TRAP_JAM_LONG_FRAMES = round(TRAP_JAM_LONG_S * 60)
TRAP_PAYOUT_COINS = 10          # an exposed perfect dash pays this, and refills the dash and Breakthrough
# Sprung, it goes off (Aman, 12 November: the trap "seems quite pointless" -- its jam stopped
# tricks nobody saw not happen, while the Phantom ran on at the same pace).  The Phantom is
# thrown back and stunned as well as jammed: the biggest single gap any move opens, on the
# longest recharge.  A split's echo is burst by it; a person's Phantom is only jammed.
TRAP_BLAST_PX = 400             # thrown back this far: more than the blaster's best stun is worth
TRAP_BLAST_STUN = 60            # ...and down this long
TRAP_GRAVITY = GRAVITY          # it falls as everything else in the world does
TRAP_HAND_PX = 34               # it leaves the runner's hand this far above its feet
# The mouse: it lands on the point under the cursor, at most this far from the hand, on a lob
# that takes TRAP_LOB_FRAMES to a point at the hand and TRAP_LOB_FRAMES_PER_100PX more for every
# 100 px further: high enough to clear a ledge, never off the top of the screen.
TRAP_RANGE_PX = 480
TRAP_LOB_FRAMES = 30
TRAP_LOB_FRAMES_PER_100PX = 3
# The stick: its angle is the direction, its push the speed, from the least to the most.
TRAP_THROW_SPEED_MIN = 6.0
TRAP_THROW_SPEED_MAX = 20.0
TRAP_PREVIEW_FRAMES = 180       # the aim's arc is followed this far at most
TRAP_TRIGGER_PX = 22            # a Phantom's body this near either side of it sets it off...
TRAP_TRIGGER_H = 16             # ...over this much height above where it sits
TRAP_BLINK_HZ = 2               # armed, it blinks this often: under HUD_MAX_FLASH_HZ

# ---- every move from the first run --------------------------------------------------------
# Nothing is earned by distance any more.  A new player had nothing but a jump for the first
# runs, and those runs were over within a minute: Aman, playing as one, "would quit in 2 runs".
# So every move is the player's from run one, the dash, the blaster and the trap at a weaker
# level 1, and the shop sells the rest.  Each table is a line's numbers at level 1, 2, ...; what
# was level 1 before is level 2 now, and a save is moved up to match (Game._migrate_to_starter_levels).
# The double jump stays whole at level 1: the level generator's pits are built for it.
STARTER_LOADOUT = {'double_jump': 1, 'dash': 1, 'shoot': 1, 'trap': 1}
DASH_COOLDOWN_BY_LEVEL = (DASH_COOLDOWN_STARTER, DASH_COOLDOWN, DASH_COOLDOWN, DASH_COOLDOWN_FAST)
FIREBALL_COOLDOWN_BY_LEVEL = (FIREBALL_COOLDOWN_STARTER, FIREBALL_COOLDOWN_MAX,
                              FIREBALL_COOLDOWN_MAX, FIREBALL_COOLDOWN_MAX)
BLASTER_CHARGES_BY_LEVEL = (1, 1, 2, 3)     # the blaster's ammo: charges it holds
# What an earned shot stuns for; a full magazine stacked on it holds it blaster_stack_stun(level)
FIREBALL_STUN_BY_LEVEL = (FIREBALL_STUN_STARTER, FIREBALL_STUN, FIREBALL_STUN, FIREBALL_STUN)
TRAP_COOLDOWN_BY_LEVEL = (TRAP_COOLDOWN_STARTER, TRAP_COOLDOWN, TRAP_COOLDOWN)
TRAP_JAM_BY_LEVEL = (TRAP_JAM_FRAMES, TRAP_JAM_FRAMES, TRAP_JAM_LONG_FRAMES)


def at_level(table, level):
    """A line's number at *level* (1 is the first entry), held at the top past the last.  A save
    from before levels stored True, which reads as level 1."""
    level = max(1, min(int(level or 0), len(table)))
    return table[level - 1]


# ---- a gentler Rookie for a newcomer -------------------------------------------------------
# A first run against today's Phantom lasted about a minute.  For a player's first runs the
# Rookie Phantom eases off -- slower at the top, a longer grace, longer between its tricks, and
# its shots thinned to none -- by an amount that starts full on the first run and falls the same
# step every run to nothing by the NEWCOMER_RUNS-th: no run is a jump from the one before.  The
# Hunter, the Daily Run and the tutorial never have it.  Set with tools/sim_careers.py
# (2026-10-24, 40 scripted players): with the starter loadout a first run goes from 52 s to 78 s
# (634 m, 120 coins), easing back to 49 s by run 10, where it is the shipped Phantom.  It cannot
# carry them much further on its own: a Phantom slowed until it is off the screen most of the
# time (a 0.4 cut) still leaves a first run at ~105 s, as spikes and bombs take over.  Any bigger
# speed cut than this one drops it out of sight for half the run, and the chase is the game.
NEWCOMER_RUNS = 10
NEWCOMER_SPEED_CUT = 0.12       # its speed, top included, is this much lower at full ease...
NEWCOMER_GRACE_MULT = 2.5       # ...its slow start this many times as long (37.5 s)...
NEWCOMER_ABILITY_MULT = 2.0     # ...and the gap between its tricks this many times as long


def newcomer_ease(runs_played):
    """How much the Rookie eases off for a player with *runs_played* runs behind them: 1 on the
    first run, falling linearly to 0 on the NEWCOMER_RUNS-th.  None (no player: a measurement,
    the Daily Run) is 0."""
    if runs_played is None:
        return 0.0
    return max(0.0, 1.0 - max(0, int(runs_played)) / (NEWCOMER_RUNS - 1))


# ---- getting hit ------------------------------------------------------------------------
PHANTOM_CONTACT_DAMAGE = 1      # every hit costs one pip
SPIKE_DAMAGE = 1
SPIKE_BOUNCE_MULT = 0.55        # spikes throw the player up at this share of a jump
# A run's spike beds sink into the street and spring up again on a beat of their own, so a bed
# is something to read, not only to jump (scored 5/10: "nothing to learn but 'jump'"): down, it
# can be run over -- held back for, if it would be up when you got there -- and one that springs
# up under the Phantom staggers it.  Up for most of the beat, so they kill about as often as
# they did; the gap long enough to cross at the top pace with room to spare.
SPIKE_UP_FRAMES = 96            # 1.6 s up...
SPIKE_MOVE_FRAMES = 6           # ...sinking over this long (and springing back up as long)...
SPIKE_DOWN_FRAMES = 42          # ...0.7 s down...
SPIKE_WARN_FRAMES = 24          # ...the last 0.4 s of it with the tips creeping up: the tell
SPIKE_CYCLE_FRAMES = SPIKE_UP_FRAMES + SPIKE_DOWN_FRAMES + 2 * SPIKE_MOVE_FRAMES
SPIKE_STAGGER = 60              # a Phantom a bed springs up under is down this long: a crossfire's
PHANTOM_FIREBALL_DAMAGE = 1
CYBER_GUN_DAMAGE = 1
BOMB_DAMAGE = 1
# A fall is a hit like any other: it used to end the run whatever pips were left, and ended
# a fifth of all runs in the history that way -- half of them in Rookie.
PIT_DAMAGE = 1
PIT_FALL_PX = 60                # this far below the bottom of the screen and you have fallen...
PIT_RESPAWN_IN = 40             # ...and are put back on the street this far past the pit's far edge
HIT_INVINCIBLE_FRAMES = 90      # after the Phantom or spikes: room to recover from a catch
CATCH_PUSHBACK_PX = 90          # a catch you live through sets off a blast that throws it back this far...
CATCH_STUN_FRAMES = 30          # ...and it takes this long to come again
KNOCKBACK_SHARE = 0.3           # of the throw still to go, covered each frame: fast, then easing
ADRENALINE_FRAMES = 30          # the blast's ring runs this long...
ADRENALINE_RADIUS = 120         # ...out to this far
# Hunter mode: the learned chaser (phantom_chase/hunter.py, trained by tools/train_hunter.py).
# Rookie's sprint eases off to the runner's pace as it closes and settles ~120px behind,
# so it catches only a runner who falters -- and with that body no choice of actions beats
# the Rookie's rules: retrained on it, the network came out level with them (~60 s).  The
# Hunter's sprint closes all the way in, easing over the last HUNTER_PACE_RAMP px, and the
# network decides when to commit to it.  On a runner who cannot be caught (invincible after
# a hit) it keeps the Rookie's distance: closing in then only ran it through them, front
# and back.  Held-out test players, 150 s cap, on the 1.7.3 dash: Rookie 61 s and 4.3 catches a
# minute, the Hunter 43 s and 8.2.
HUNTER_SPRINT_MULT = 3.0
HUNTER_CATCH_STUN_FRAMES = 30
SHOT_INVINCIBLE_FRAMES = 30     # after a fireball, a Cyber Gun shot or a bomb

# ---- the Phantom ------------------------------------------------------------------------
PHANTOM_BASE_SPEED = 2.8
PHANTOM_GRACE_S = 15.0          # it starts slow and ramps to full speed over this long
PHANTOM_GRACE_SLOWDOWN = 0.45   # ...starting at 55% speed
PHANTOM_ATTACK_COOLDOWN = 60
# It is a body, so its speed is steered toward what it wants rather than set.  Set, the
# sprint/advance switch went 2.8 -> 8.4 -> 2.8 px a frame between single frames.
PHANTOM_ACCEL = 0.55            # px/frame it can gain each frame: a sprint in ~10 frames
PHANTOM_BRAKE = 0.8             # ...and shed: it digs in a little harder than it pushes off
PHANTOM_PACE_NEAR = 20          # a sprint is no faster than a run this close...
PHANTOM_PACE_RAMP = 200         # ...and full out this much further back: it settles ~120px behind
HUNTER_PACE_NEAR, HUNTER_PACE_RAMP = 0, 60     # the Hunter's: it settles inside the 40px catch
# ...but on EASY it eases off sooner, so it still presses closer than the Rookie and has to wait for a
# falter.  EASY's slower 'pace' alone did little: a sprint that closes all the way in catches a steady
# runner at any level.  Measured 25 December (60 runs a level, scripted players, starter kit), median
# seconds: the Hunter on NORMAL 35, on EASY 36 before and 57 with this, the Rookie on EASY 76.
HUNTER_EASY_PACE_NEAR, HUNTER_EASY_PACE_RAMP = 10, 100
# Off the screen behind the runner its sprint is this many times as fast, easing in over the ramp
# from the screen's edge (the runner is drawn SPAWN_X from it).  Measured 15 November against a
# NORMAL bot: on screen 10-43% of a run, sprinting all the time it was off it but gaining only
# ~4 px a frame on a runner doing 7, so each shot, trap or knock cost it five seconds of an empty
# street (tests/test_catch_up.py).  It was 2x (2.4x on HARD): Aman, 18 November, on HARD, "still
# feels very fast", and a Phantom twice as fast as it ever is in view is not one you believe.  At
# 1.3x it gains about twice what it did on a runner out of sight, and the street after a stun is
# empty for a while that grows with the stun.  The same on NORMAL and HARD (HARD is hard by what
# the Phantom does, not by this); EASY's 'catchup' share is less; none on a first run.
PHANTOM_CATCHUP_MULT = 1.3
PHANTOM_CATCHUP_RAMP = 450
# ...and it is never further off the screen than this: stun on stun out of sight (a gate, the Cyber
# Gun, a bomb, the Reversal's banish) or a long lock is carried along the street behind the runner.
# Further than a trap or a 1 s stun ever opens, so the room they earn is kept whole.  It used to be
# 300 px, waiting out a stun and 0.5 s after it, then carried the Phantom along: the same cheat as
# a catch-up too fast to believe, out of sight.
PHANTOM_LEASH_PX = 800
# Out of a stun of at least PHANTOM_GETUP_MIN frames it gets up: for PHANTOM_GETUP_FRAMES it runs at
# PHANTOM_GETUP_SLOW of its pace, easing back to full, with no catch-up, drawn stumbling -- only while
# it is on the screen.  Out of sight it chases at its catch-up instead: played there (critic, 19
# November) it was 22% of a NORMAL run, a stumble nobody saw, and the Phantom was on screen 33% of a
# run.  Without it there a 1 s point-blank stun still keeps it off the street ~1.6 s from the hit.
PHANTOM_GETUP_FRAMES = 90
PHANTOM_GETUP_SLOW = 0.4
PHANTOM_GETUP_MIN = 30
# Its return from out of sight, after at least this long unseen, is told: the left edge flashes
# red and the tell sounds; and while it runs at more than this share of its full sprint it trails
# speed streaks, longer up to its catch-up.  (At 2x it came onto the screen still carrying its
# catch-up and the streaks were drawn above 1.1x; at 1.3x it has eased to its sprint by the edge,
# so they are drawn for what it really is doing there: sprinting flat out.)
PHANTOM_RETURN_UNSEEN_FRAMES = 30
PHANTOM_RETURN_FLASH_FRAMES = 12
PHANTOM_STREAK_SURGE = 0.95
# A stun that starts within STUN_FATIGUE_WINDOW of the end of the last one (or while one holds it)
# is RESISTED: STUN_FATIGUE_MULT as long.  With the catch-up keeping it near, a strong HARD player
# had it stunned 37-40% of a run, stun after stun -- the stun-lock the chase rules out.  The Neural
# Blaster's stack on a Phantom it holds is one stun and is never cut; the trap's blast and a perfect
# dash, the stuns set up on purpose, are never weakened (but open the window); a catch's own stagger
# does not count.
STUN_FATIGUE_WINDOW = 180
STUN_FATIGUE_MULT = 0.5
PHANTOM_SPRINT_HYSTERESIS = 180 # the scripted chase sprints past its gap and keeps the pace until this inside it
# With the player overhead it used to turn round every frame and shiver 1.4px each way.
PHANTOM_DEADZONE = 6            # px either side of the player it treats as "there"
PHANTOM_ARRIVE = 48             # ...easing off over this much more as it closes on one overhead...
PHANTOM_OVERHEAD = 40           # (at least this far above it)
PHANTOM_ARRIVE_LEVEL = 24       # ...and this much on its level: 6 + 24 is inside the 40px catch
PHANTOM_SHADOW = 60             # a runner overhead, out of its reach, it follows from this far behind
PHANTOM_ABILITY_INTERVAL = 480
PHANTOM_ABILITY_INTERVAL_MIN = 240
PHANTOM_ABILITY_INTERVAL_PER_LEVEL = 30
PHANTOM_ABILITY_COOLDOWN = 300  # after each ability ends
PHANTOM_TELL_FRAMES = 30        # it gathers itself this long first: the tell you can read
# ...for the share of it the difficulty's 'tell' gives (HARD's is shorter: less warning), never less
# than this: about a reaction time, and the crouch and the flare still drawn over several frames
PHANTOM_TELL_MIN_FRAMES = 15
# A trick that runs its course is followed, the difficulty's 'chain' share of the time, by the next one
# in the cycle: its wind-up begins this long after, cooldown or none.  Never a third, never after a
# trick cut short, and a stun or a trap in the gap spoils it; nor out of sight, where its tell is unseen.
PHANTOM_CHAIN_GAP_FRAMES = 30
# Its dodge: the difficulty's 'dodge' share of the blaster bolts it sees fired at it, it hops, and the
# bolt passes under.  Judged once a bolt, as it is fired, and only on its feet and not winding up (a
# counter always lands); from nearer than PHANTOM_DODGE_MIN_PX it has no time to.  It leaves the ground
# PHANTOM_DODGE_LEAD_FRAMES before the bolt would reach it, and cannot dodge again for
# PHANTOM_DODGE_COOLDOWN: a burst, or a second shot as it lands, gets it.  Drawn for
# PHANTOM_DODGE_FRAMES: an afterimage where it stood and its eyes flaring white.
PHANTOM_DODGE_MIN_PX = 40
PHANTOM_DODGE_LEAD_FRAMES = 4
PHANTOM_DODGE_COOLDOWN = 60
PHANTOM_DODGE_FRAMES = 20
PHANTOM_TELL_SLOWDOWN = 0.55    # ...moving at this share of its speed while it does
PHASE_SHIFT_FROM_LEVEL = 5      # available above this level
STEALTH_FRAMES = 300
RAGE_FRAMES = 240
RAGE_SPEED_MULT = 2.5
# Phase Shift (tests/test_phase_shift.py): it drops under the street, where nothing touches it and
# it catches no one, runs ahead as a rift, and erupts where the runner will be when it does, in a
# pillar taller than a jump.  Holding back short of its mark, a dash past it, a second jump over
# it or a ledge overhead answers it, and then it comes down spent.  It used to pass through slabs
# for 3 s, which changed nothing a player could see.
PHASE_DIVE_FRAMES = 54          # the rift runs from where it was to its mark...
# The mark is a third of its lead further off for a runner holding back (1 - 1 / FULL_SPEED_MULT),
# and that has to be more than the column's reach on the street over all PHASE_ERUPT_FRAMES it rises
# (it catches on every one: at 45, catching on its first only, a runner was drawn inside a pillar that
# spared them).  On the slowest street a hold begun as the mark shows clears it from 46 frames, and each
# frame more is a frame later a hold can begin: 54 leaves 8 (catching on the first frame, 45 left 9).  The pillar is taller than
# a jump (PLAYER_JUMP_POWER**2 / 2g = 140): a runner here is in the air half the time, and at
# waist height (45) it came up under ten of a NORMAL bot's jumps in real runs and caught none.
PHASE_MARK_FRAMES = 54          # ...which flares this long, this many frames of full speed ahead of the runner...
PHASE_ERUPT_FRAMES = 6          # ...and it comes up through it for this long
PHASE_ERUPT_WIDTH = 50          # what it catches coming up: this wide...
PHASE_ERUPT_STREET_WIDTH = 70   # ...this wide round a runner on the street, the one it is aimed at...
PHASE_ERUPT_HEIGHT = 150        # ...and this far off the street: it is thrown to the top of it
PHASE_SPENT_FRAMES = 60         # missed, it is down this long: a perfect dash's worth
PHASE_THROW_VY = -12.0          # caught, the runner is thrown up with the pillar, and the hit lands as it tops out
# Its lead is the runner's own pace as the dive ends, not full speed: walls and jumps hold a runner
# up, and a full-speed lead came up far ahead of all ten a NORMAL bot met in real runs.  It was the
# pace over the whole dive, which put a runner held up early short of the mark, and two in three who
# ignored it ran past it without trying.  A runner holding back is the exception: that is the
# answer, and they are short of a full-speed mark.
PHASE_PACE_FRAMES = 12          # the pace is the runner's over the last this many frames (full speed until the dive has run this long)
PHASE_PACE_FLOOR = 0.5          # ...and is never taken for less than this share of full speed, nor for more than it
PHASE_STREET_SEARCH_PX = 600    # a mark over a pit moves to the nearest street within this
# The scripted players and the bots hold back short of a mark ahead of them, and not every time
PHASE_BOT_READ = 0.8            # a scripted player reads this share of the marks it meets
PHANTOM_SHOT_RANGE = 400
PHANTOM_SHOT_CHANCE = 0.006     # per frame, in range and off cooldown
PHANTOM_SHOT_COOLDOWN = 200
# It charges a shot before firing it, like every ability it has.  Fired on the frame it
# decided to, from ~120px behind, the ball was on the runner 0.3 s after it appeared:
# under reaction time, and a fifth of every hit the scripted players took.
PHANTOM_SHOT_TELL_FRAMES = 24
STEALTH_SHOT_RANGE = 500
STEALTH_SHOT_CHANCE = 0.008
STEALTH_SHOT_COOLDOWN = 180

# ---- threats ------------------------------------------------------------------------------
# The threat calendar: what a run adds, district by district (tests/test_calendar.py).
# Every threat used to arrive on a clock -- walls at 10-20 s, spikes at 26 s, the Cyber Gun
# at 30 s, the Heli Bomber at 34 s -- so the whole roster was on screen inside the first
# district whoever was playing: a first run took 2.7 hits in the 20 s after that, and a
# good run met nothing new for the rest of its length.  Now the city brings them, one new
# thing a district the first time through, each after the district's clear opening street:
#   Neon Row      walls, then spikes, and the Phantom's stealth and rage
#   The Stacks    laser gates (LASER_GATE_FROM_DISTRICT) and the Cyber Gun
#   The Foundry   the Phantom starts shooting
#   Skyway        the Heli Bomber
#   Blackout      all of it, in the dark
# A threat that has arrived stays for the rest of the run.
DISTRICT_CHUNKS = 19            # ~300 m at 50 px a metre and 800 px a chunk
WALLS_FROM_CHUNK = 6            # ~100 m: the opening runway is a jump, a gap and the Phantom
SPIKES_FROM_CHUNK = 11          # ~180 m
CYBER_GUN_FROM_DISTRICT = 1
PHANTOM_SHOOTS_FROM_DISTRICT = 2
HELI_FROM_DISTRICT = 3
# The difficulty level (DIFFICULTY_STEP_PX each) the Foundry opens on
# ---- the super: the Reversal ------------------------------------------------------------------
# For a few seconds the chase turns round (tests/test_super.py).  The sticky bomb it replaces was
# a bigger stun on a three-press key, where the blaster, the perfect dash, a bulkhead's rubble
# and a laser gate already stun; this is the one thing nothing else in the run does.  Pac-Man's
# power pellet is the reference: prey for most of the round, predator for a few seconds of it.
# It charges from play -- every point the combo is fed is a point of charge, and a hit takes
# none of it.  Its key, full, starts it at once: the Phantom is thrown out ahead and flees about as
# fast as the hunter runs, so it is the dash and Breakthrough that run it down.
# Touching it is a STRIKE, which pays and knocks it further ahead; the last one banishes it far
# behind and hands the kit back ready.  Nothing hurts the hunter while it lasts.
SUPER_LOADOUT = {'super': 1}    # carried into every ordinary run, on top of what the save holds: not a shop line yet
# Measured with the kit bots (a normal bot, every move maxed, 6 seeds): at 60 points and a pip
# back for a banishing a run fed on itself, 180 s before the Reversal and 346 s with it.  At
# 100 and with no pip it is 225 s, and the chase is turned round about every 50 s.
SUPER_CHARGE = 100              # points to fill it: a district and a half of coins, fewer with style
REVERSAL_S = 6.0                # the hunt lasts this long at the most (the power pellet's is about that)
REVERSAL_FRAMES = round(REVERSAL_S * 60)
REVERSAL_AHEAD_PX = 300         # the Phantom is put this far ahead of the hunter...
# ...and running flat out gains this much a frame on it (less, held up); whatever the hunter makes
# over that pace -- a dash, Breakthrough -- it gains in full, and the hunt starts with both ready and
# a strike readies the dash again.  It fled at 55% of whatever pace the hunter made: running alone
# gained 2-3 px a frame and a dash only 45% of its burst, and a kit bot that never chased it struck it
# 2.1 times a hunt (Aman: "dont even have to do anything").  At this, running alone strikes it once at
# the most, and dashing at it once settled banishes it in two hunts of three (rev_measure, 26 hunts).
REVERSAL_GAIN_PX = 1.2
# It flees on its feet, as it chases: on whatever is under it, hopping up onto anything as high as
# this and dropping off the far side.  It floated at the runner's height, through bulkheads and
# steps, and rode a wave (Aman, twice: messy; "random floating ... out of character").
REVERSAL_CLIMB_PX = 170
REVERSAL_HOP_CLEAR_PX = 20      # a hop clears the top by this much
REVERSAL_SPRINT_PX = 7          # a strike's knock or a slip ahead is paid out no faster than this a
                                # frame (its chase pace is PHANTOM_BASE_SPEED): it sprints away.  A share of
                                # what was left, it leapt 130 px in a frame
REVERSAL_REACH_PX = 14          # a strike lands from this far outside its body
REVERSAL_STRIKE_FRAMES = 20     # struck, it cannot be struck again for this long
REVERSAL_KNOCK_PX = 180         # a strike knocks it this much further ahead: a dash and a little running
REVERSAL_SLIP_PX = 60           # run this far past it without a strike and it slips ahead again...
REVERSAL_SLIP_AHEAD_PX = 200    # ...to here
REVERSAL_STRIKES = 3            # the strike that banishes it and ends the hunt
REVERSAL_STRIKE_COINS = (10, 20, 30)    # what the first, second and last strike pay
# Banishing it hands back what was spent getting there: the trap, the dash and Breakthrough
# are ready at once.  Not a pip (see SUPER_CHARGE).
REVERSAL_BANISH_PX = 500        # banished, it is put this far behind the hunter...
REVERSAL_BANISH_STUN = 90       # ...and stunned this long (as the blaster stuns)
REVERSAL_ESCAPE_PX = 350        # out of time, it slips back to this far behind...
REVERSAL_ESCAPE_STUN = 60       # ...with only this long before it comes again
# Each of those moves is made at a stroke in the sim, and was drawn as one: a teleport across the
# screen (Aman: "very messy").  It is drawn flying there over this many frames, arcing this high
# at the middle -- thrown out over the runner's head, flung back past them, slipping back low.
REVERSAL_FLIGHT_FRAMES = 24
REVERSAL_THROW_ARC_PX = 150
REVERSAL_BANISH_ARC_PX = 130
REVERSAL_ESCAPE_ARC_PX = 50
REVERSAL_HOLD_AT = 300 + 300   # while it flees the camera keeps it here on the screen (SPAWN_X + the
                                # throw): the hunter visibly runs up on it.  Following the hunter, it slid
                                # back at them facing away, as if reeled in (Aman: messy)
COMBO_STYLE_STRIKE = 5         # a strike, on the combo: as a perfect dash

# A district reached is worth something: coins, more the deeper it is.  A run was six pips
# draining with nothing to aim for between its start and its end; the next district is now
# somewhere to get to, and a long run out-earns the same distance in short ones.  (It gave a
# pip back as well, until Aman had that taken out: the pips you lose stay lost.)
DISTRICT_COINS = 25             # for the second district, and this much more for each after it...
DISTRICT_COINS_MAX = 250        # ...up to this


def district_coins(n):
    """What reaching the run's *n*-th district pays (0 is Neon Row, where a run starts)."""
    return min(DISTRICT_COINS_MAX, DISTRICT_COINS * max(0, n))


PHANTOM_SHOOTS_FROM_LEVEL = PHANTOM_SHOOTS_FROM_DISTRICT * DISTRICT_CHUNKS * CHUNK_WIDTH // int(DIFFICULTY_STEP_PX)
CYBER_GUN_THRESHOLD_S = 20.0    # untouched this long and it charges a shot
CYBER_GUN_THRESHOLD_MIN_S = 10.0
CYBER_GUN_THRESHOLD_PER_LEVEL = 1.25
CYBER_GUN_CHARGE_FRAMES = 45
# It locks the height it fires along as its charge begins, and shows it as a sight line: the answer
# is to be off the line when the shot comes.  It used to follow the runner until the frame it
# fired, which left one answer, a jump at the last moment (tests/test_cyber_gun.py).
CYBER_GUN_LOCK_EASE = 0.3       # locked, the gun itself closes on its line by this share a frame
CYBER_GUN_VOLLEY_FROM_LEVEL = 20    # from this level (about 100 s in) it fires two...
CYBER_GUN_VOLLEY_GAP_FRAMES = 30    # ...the second this long after the first, locked afresh
CYBER_GUN_SHOT_SPEED = 9
HELI_DROP_INTERVAL_S = 20.0
HELI_DROP_INTERVAL_MIN_S = 6.0
HELI_DROP_FASTER_PER_LEVEL = 1.25   # up to level 8
HELI_DROP_LATE_PER_LEVEL = 0.25     # beyond level 8
# Where it flies: a place on the screen, ahead of you, drifting slowly either side of it.  It
# chased a point ahead of your speed, so every dash threw it forward and back again.
HELI_SCREEN_X = 860           # clear of the distance and score at the top centre
HELI_DRIFT_PX = 40
HELI_DRIFT_PERIOD_S = 12
# Crossfire: the city's guns hit whoever is in the way (tests/test_crossfire.py).  A shot the
# runner jumps flies on into the Phantom behind them, and a bomb outrun goes off on it: the
# two threats that were only ever dodged are something to line the Phantom up for, as a laser
# gate and a bulkhead's rubble already were.
CROSSFIRE_STUN = 60             # it is down this long: a perfect dash's worth
BOMB_FALL_FRAMES = 60
BOMB_BLAST_RADIUS = 70

# ---- the laser gate --------------------------------------------------------------------------
# Holdback had nothing that asked for it.  A laser gate is two pylons across the street with a
# beam between them, too tall to jump.  It is ARMED -- live, and flickering to say so -- from the
# moment it comes on screen, and a runner who reaches it armed meets a live beam every time: a
# pip, unless the dash goes through it or a shield takes it.  Holding back in the trigger zone,
# a strip lit on the street before it, powers it down until the runner is past; then it re-arms,
# and zaps the Phantom behind if it runs into it.  No rhythm and no timing: no luck either way.
LASER_GATE_TRIGGER = 0.9        # Holdback eased in this far (Player.holdback, 0-1) counts as held...
LASER_GATE_POWER_DOWN_FRAMES = 18   # ...and the beams power down over this long, 0.3 s
LASER_GATE_REACT_S = 0.5        # the zone starts this long after the gate comes on screen, at top pace
# The fastest a run's full speed gets, the speed power-up aside: the zone is laid out against it,
# so it is generous at every slower pace.
LASER_GATE_TOP_PACE = BASE_SCROLL_SPEED * (1 + SPEED_RAMP_MAX) * FULL_SPEED_MULT
# The zone ends this far before the beam, so a power-down started at its last pixel has played
# out before even the top pace reaches the beam.  Where it starts depends on the screen's width
# and where the camera keeps the runner: LASER_ZONE_FAR, beside LaserGate in the game.
LASER_GATE_ZONE_NEAR = LASER_GATE_TOP_PACE * LASER_GATE_POWER_DOWN_FRAMES
LASER_GATE_REARM_PX = 12        # re-armed once the runner's back is this far past the beam
LASER_GATE_REARM_FRAMES = 12    # ...with a surge of light over this long
# Too tall to jump: the beam stands higher than a jump with a double jump on top of it reaches.
LASER_GATE_HEIGHT = int((PLAYER_JUMP_POWER ** 2 + (PLAYER_JUMP_POWER * DOUBLE_JUMP_MULT) ** 2)
                        / (2 * GRAVITY)) + 60
LASER_GATE_FROM_DISTRICT = 1    # from the second district, The Stacks (a run's 0 is Neon Row)
# A chunk's chance of one, where its run-up fits (a gate is only planned where it does); its
# spot is picked from every LASER_GATE_SPOT_STEP px that fits.  Set to keep the gates as frequent
# (~9% of eligible chunks, tests/test_laser_gate.py) as they were before the trigger zone.
LASER_GATE_CHANCE = 0.2
LASER_GATE_SPOT_STEP = 10
LASER_GATE_DAMAGE = 1
LASER_GATE_STAGGER = 75         # a Phantom that runs into a live beam is zapped this long

# ---- the HUD (phantom_chase/hud.py) ---------------------------------------------------------
# The heli bomber's rotors reach ~110 px either side of where it hovers: the HUD's right side
# keeps this far right of the furthest it drifts, above HUD_HELI_BOTTOM_PX, so it never covers it.
HUD_HELI_MARGIN_PX = 120
HUD_HELI_BOTTOM_PX = 100
# A gauge is a row of blocks, each this much of the plain recharge, so a glance reads how long
HUD_DASH_BLOCK_S = 0.5
HUD_BREAKTHROUGH_BLOCK_S = 1.0
# Flashing stays under the accessibility limit of three a second
HUD_MAX_FLASH_HZ = 3
HUD_THREAT_WARN_S = 5.0         # a bomb or the Cyber Gun is announced this long before it fires...
HUD_THREAT_BLINK_S = 2.0        # ...and its chip blinks only through the last of it...
HUD_THREAT_BLINK_HZ = 2         # ...this many times a second

# ---- feeling the Phantom behind you -------------------------------------------------------
# The chase should be read off the gap, not off a health bar: the screen's left
# edge burns, a marker names the gap once it is off-screen, and the heartbeat
# quickens.
PROXIMITY_NEAR_PX = 420         # the glow and the heartbeat start here
PROXIMITY_CLOSE_PX = 120        # ...and are at full strength from here in
PROXIMITY_GLOW_PX = 260         # how far the glow reaches in from the edge
PROXIMITY_GLOW_ALPHA = 165      # how strong it gets
HEARTBEAT_SLOW_S = 1.05         # seconds between beats as it comes into range
HEARTBEAT_FAST_S = 0.34         # ...and when it is on your heels

# ---- pickups ----------------------------------------------------------------------------
# The power-ups, each part of the chase (tests/test_powerups.py).  The shield takes ONE hit and
# breaks -- on the Phantom's catch it goes off in its face like a trap's blast -- where it used to
# make the runner untouchable for 10 s; so it is kept until it is needed, and lasts longer.
# The speed boost is OVERDRIVE: the dash never tires while it runs, so it can be chained.  (It
# also recharged twice as fast at first: the scripted players, who dash the moment it is ready,
# lasted 59 s against the Rookie with that and 69 s without.)  The magnet counts each coin more
# than once on the combo, and so on the Reversal's meter.
SHIELD_FRAMES = 1800
SHIELD_BLAST_PX = 400           # caught on the shield, the Phantom is thrown back this far: a trap's blast...
SHIELD_BLAST_STUN = 60          # ...and is down this long
MAGNET_COMBO_MULT = 2           # what a coin counts on the combo with the magnet running
SPEED_BOOST_FRAMES = 480
SPEED_BOOST_MULT = 1.5
SPEED_BOOST_EASE_S = 1.0        # the boost eases in and out over this long: at 0.3 s it was abruptly fast (Aman)
MAGNET_FRAMES = 720
HEAL_PIPS = 1                   # a heal pickup gives one pip back
# It turns up once the runner is a pip down: one in the street every this many chunks while they
# are hurt (about 25 s at the opening pace, less as it speeds up).  It used to need the runner
# under half health, and then came one chunk in 25: Aman never saw one in a run, not even after
# a revive, which puts the runner back to full.  Counted, not drawn: no random draw, so the
# street a seed makes is the same however hurt the runner is.
HEAL_EVERY_CHUNKS = 14
COIN_PICKUP_RADIUS = 40
COIN_PICKUP_RADIUS_UPGRADED = 50    # Coin Magnet+
MAGNET_PULL_RADIUS = 150
MAGNET_PULL_RADIUS_UPGRADED = 200   # Coin Magnet+

# ---- score ------------------------------------------------------------------------------
PX_PER_M = 50
# Route choices.  Now and then a run of rooftops over clear street: a dense line of coins
# up top, with gaps to fall through (and lose the combo); nothing on the street below.
ROOFTOP_CHANCE = 0.2           # a chunk's chance of a rooftop run...
ROOFTOP_CHANCE_STACKS = 0.45    # ...in a district of rooftops
# ---- the way up -------------------------------------------------------------------------
# A jump clears about 140 px, so every platform the generator makes has to sit within
# ~98 px of the last one: the whole level lived in a 196 px band of a 720 px screen and
# the run felt flat because three quarters of the picture was scenery.  Launch pads are
# the way into the rest of it -- step on one and you are thrown to the rooftops.
#
# A launch rises LAUNCH_POWER**2 / (2 * GRAVITY) px: 26.5 gives ~439, enough to carry
# the player from the street to the skyline tier with room to land.
LAUNCH_POWER = -26.5
LAUNCH_LOCK_FRAMES = 20         # the jump key does not cut a launch short this long
PAD_FROM_CHUNK = 4              # no pads in the opening runway
PAD_CHANCE = 0.42               # a chunk's chance of a launch pad on its street...
PAD_CHANCE_STACKS = 0.7         # ...more where the district is built upwards
PAD_W, PAD_H = 64, 14
# The skyline: platforms only a launch can reach.  The top is kept clear of the HUD,
# and the floor is far enough above a normal platform that a jump alone never gets there.
SKYLINE_TOP = 210
SKYLINE_FLOOR = 310
SKYLINE_RUN = (2, 4)            # platforms in a skyline run
SKYLINE_W = (120, 190)
SKYLINE_GAP = (70, 110)
SKYLINE_LEAD = (130, 240)       # the first platform sits this far past the pad it serves
PAD_COLUMN = 64                 # a launch rises through this much air either side of the pad
# The Phantom cannot use a pad -- it has no feet to speak of -- so if the skyline were
# reachable only by launching, going up would simply end the chase.  It rises instead,
# which is what a ghost would do and keeps the top of the screen as dangerous as the
# bottom: height buys you coins and speed, never safety.
# Updraft vents: the other way up, and the opposite bargain.  A pad throws you a
# fixed distance the moment you touch it; a vent gives you the height you ask for,
# for as long as you hold the jump key and stay in the column.  That fills the band
# between the ledges and the skyline, which a pad flies straight through, and gives
# a fall off the skyline somewhere to be caught rather than dropping to the street.
# The column has to be wide enough to hold the player for the whole climb, and there
# is no steering in this game -- you cross it at whatever speed you are running.  So
# its width is set from the speed the chunk will be played at, the way the skyline's
# lead is: fixed in pixels, a vent reached the rooftops at the start of a run and
# barely cleared the ledges by the end of one.
UPDRAFT_W = 230                 # at 1x speed; the generator scales it
UPDRAFT_THRUST = 2.2            # upward pull a frame while the key is held...
UPDRAFT_MAX_RISE = 11.0         # ...up to this climb rate
UPDRAFT_DRAG = 0.55             # falling through one without holding is slowed to this
# The draught fades over the last of the column rather than stopping dead at the top.
# Cut off sharply, a climb at full rate coasted another 75px on momentum -- out of the
# column, up among the HUD, and then back down into the lift again, bobbing.
UPDRAFT_TAPER = 110             # it eases off over this much of the top of the column
UPDRAFT_FROM_CHUNK = 6
UPDRAFT_CHANCE = 0.3            # ...in a chunk that has no pad of its own
# A vent ridden turns into a downdraft behind its rider (tests/test_vents.py).  Scored 5/10, "bots
# spend 0.07 s a run in them": met about twice a run with the Phantom 130-600 px behind, it was
# scenery.  Ridden out, it turns for a moment and slams the Phantom following you up it back down
# to the street -- so it pays with the Phantom close enough to follow you in, and only then.
DOWNDRAFT_RIDE_FRAMES = 20      # lifted in it this long is a ride; a street jump's hold (10) is not
DOWNDRAFT_FRAMES = 24           # turned this long after its rider leaves it: a Phantom at the runner's
                                # pace is in it then only if it was within the column's width and this
                                # much running behind -- close, not anywhere on the screen
DOWNDRAFT_STAGGER = 60          # a Phantom it catches is down this long: a crossfire's
DOWNDRAFT_SLAM_VY = 14.0        # ...thrown down at this speed at least, so it is seen to fall

POINTS_PER_M = 10
# ---- where coins and power-ups go -------------------------------------------------------
# One rhythm for every line of coins -- street, rooftop, skyline, vent, the arcs over gaps --
# where there were five (400, 100, 90, 70 and 50 px apart).
COIN_LINE_SPACING = 80
COIN_EDGE_INSET = 22            # a line on a platform starts this far in from either edge
STREET_LINE_COINS = 4           # the street's coins come in lines of this many...
STREET_LINE_EVERY = 900         # ...one to a slot this far apart: a run pays what it did (5.7 coins a chunk)
STREET_LINE_SHIFTS = (0, 200, 400)   # how far along its slot a line may move to find level ground
COIN_MIN_GAP = 40               # no coin nearer another than this
POWERUP_COIN_GAP = 45           # ...or a power-up
POWERUP_CLEAR_PX = 60           # a power-up stands this far clear of walls, spikes and gaps
COIN_POINTS = 25
# The combo: coins in a row.  It never broke -- a 4.5 s clock after a miss, coins too dense for
# it to run out, no hit touching it, and x3 from 20 coins on, so a 1,000-coin combo paid what a
# 20-coin one did (docs/research/2026-10-22-rework-research.md, sections 1 and 3).  Now a hit
# that costs a pip ends it (a shield's or a dash's does not), the clock is short, the tiers
# climb, and a few deliberate moves feed it more than a coin.
COMBO_TIERS = (25, 75, 150, 300)    # x2 from 25 in a row, x3 from 75, x4 from 150, x5 from 300
COMBO_MAX_MULT = 1 + len(COMBO_TIERS)
# The coin's sound climbs a scale along a run of coins (audio.COIN_SCALE): each coin taken within
# this long of the last is a step higher, and a longer gap starts the scale over.  A line of
# coins is 8 to 15 frames from one to the next at a run's paces.
COIN_CHAIN_FRAMES = 30
COMBO_MISS_PX = 120             # a coin this far behind the player was missed...
COMBO_GRACE_S = 1.75            # ...and starts this clock: a coin before it runs out keeps the combo.
COMBO_GRACE_FRAMES = round(COMBO_GRACE_S * 60)
# Sized for full speed, which the runner is at by itself: miss a street line's last coin at the
# slowest full speed (the run's start) and the next line is still in reach.  Drift back to the
# street's pace after a miss and it is not -- the old 4.5 s was sized for that pace.
# Style: what a few deliberate moves add to the combo, where a coin adds 1.
COMBO_STYLE_AIR = 2             # a coin taken in the air over a gap, or in the flight off a launch pad
COMBO_STYLE_PERFECT = 5         # a perfect dash
COMBO_STYLE_JAM = 5             # a trap that jams the Phantom or its echo
COMBO_STYLE_GATE = 3            # a laser gate got through by holding back
COMBO_STYLE_CROSSFIRE = 3       # a Cyber Gun shot or a bomb got out of the way of, that lands on the Phantom
COMBO_STYLE_COUNTER = 5         # a blaster shot landed on the Phantom's wind-up: as a perfect dash
COMBO_STYLE_POINT_BLANK = 3     # ...or with it right behind
COMBO_STYLE_SLIP = 3            # a Phase Shift's eruption got out of the way of
COMBO_STYLE_DOWNDRAFT = 3       # a vent ridden out that slams the Phantom following you up it
# Each new tier also refills the trap at once (SimCore._feed_combo); TRAP_COOLDOWN stays the floor.

# ---- continues --------------------------------------------------------------------------
# A continue costs a revive token, never coins: continues used to take 100, then 200,
# then 400 from savings, at the moment the player had just failed.  Tokens come only
# from the shop: each Revival Potion level starts a run with one.
# The Daily Run: one level a day, the same for every attempt, on ranked rules --
# everyone runs with the same moves, nothing that changes the score, and one life.
# The levels that play as the moves did before the starter levels: dash and blaster level 2.
# With the starter trap and the Reversal, the same for everyone: it had neither while they were
# being tried out, which left it without the two moves the chase is built round.
DAILY_LOADOUT = {'double_jump': 1, 'dash': 2, 'shoot': 2, 'trap': 1, 'super': 1}
DAILY_HISTORY_DAYS = 14
# The streak was counted and shown and paid nothing, so the only reason to come back the
# next day was the number itself.  It pays per day kept, which is worth coming back for now
# that there is a shelf to spend it on, and stops climbing after a week so a broken streak
# costs a day's coins rather than a fortnight's.  Paid once, on the first run of a new day.
DAILY_STREAK_COINS = 100
DAILY_STREAK_CAP_DAYS = 7

# Feel: the world holds still for a few frames when something lands
TENSION_RISE = 0.04               # the tension layer swells this much a frame towards its level...
TENSION_FALL = 0.012              # ...and ebbs away slower, so it lingers after an escape
HITSTOP_HURT = 6                 # you are hit
HITSTOP_STUN = 4                 # you stun the Phantom
HITSTOP_PERFECT = 8              # a perfect dash
HITSTOP_SMASH = 5                # you smash a bulkhead
BLASTER_STACK_HITSTOP = (HITSTOP_STUN, 8, 13)   # a blaster stun, then each stack on it: the lock holds longest
DEATH_MOMENT_FRAMES = 36         # the death moment, before the result card (0.6 s)
GHOST_EVERY = 2                  # a ghost keeps the runner's position every this many frames
GHOST_MAX_POINTS = 18_000        # ...for up to 10 minutes
CONTINUE_TIMER_SECONDS = 10
# The key hint along the bottom, on AUTO: shown for a new player's first few runs, and in each
# of them only for the run's opening.  It used to stay for the whole run, nine bindings across
# the bottom of the screen four minutes in; the tips name each key where it is needed after that.
HINT_AUTO_RUNS = 3
HINT_AUTO_S = 20.0              # gone this long into the run...
HINT_FADE_S = 2.0               # ...fading over the last of it
REVIVE_INVINCIBLE_FRAMES = 120
REVIVE_PHANTOM_GAP = 350        # the Phantom is put back this far behind a revived player
REVIVE_PHANTOM_STUN = 120

# ---- shop ---------------------------------------------------------------------------------
# (save key, name, category, levels). Each level is (price, what it adds). The save
# stores the level reached under the key; saves from before levels stored True,
# which reads as level 1.  A level that names a number names it from the constant: these
# were hand-typed ("2 s -> 1.2 s") and would have kept saying so after a retune.


def seconds_text(frames):
    """A duration as the shop's words give it: 3 s, 1.8 s."""
    return f"{round(frames / 60, 1):g} s"


def blaster_stack_stun(level):
    """The longest the blaster at *level* holds the Phantom: an earned stun with every other
    charge of a full magazine stacked on it."""
    return min(BLASTER_STUN_CAP, at_level(FIREBALL_STUN_BY_LEVEL, level)
               + (at_level(BLASTER_CHARGES_BY_LEVEL, level) - 1) * FIREBALL_STUN_BURST)


def _charge_level_text(level):
    """The shop's line for a level that adds a charge to the magazine."""
    charges = at_level(BLASTER_CHARGES_BY_LEVEL, level)
    return (f'Ammo: {charges} charges, stacked stun '
            f'{seconds_text(blaster_stack_stun(level - 1))} -> {seconds_text(blaster_stack_stun(level))}')


# The price list.  Half the shop went in two or three good runs: levels at 75-480 against a
# median run of 667 coins (docs/research/2026-10-22-rework-research.md), so on 23 October the first
# paid level of each line was set at about one run and each level after it at twice the last.
# Then district rewards (now half of all coins banked) and bigger mission sets took a run to some
# 2.6 times that, and the whole kit went in about 16 of Aman's runs.  The price review of 19
# November (phantom_chase_iterations/11-shop-prices/proposal.md) measured a run under today's rules:
#   Aman's median run, 10-17 November, maxed kit            1,744 (3.5 min, ~610 a minute)
#   the NORMAL bot, starter kit, its first five runs (mean)    460, missions included
# It proposed x2.5 (a first level of 1,500); Aman chose x2 (1,200), so that a new player can still
# afford a first level in about three runs.  That is two thirds of one of Aman's runs, and every
# upgrade comes to about 30 of them.
SHOP_REFERENCE_RUN_COINS = 1744  # Aman's median run: what "a run" means here
NEW_PLAYER_RUN_COINS = 460       # the NORMAL bot's first five runs, missions included
SHOP_FIRST_PRICE = 1200          # the first paid level of every line (600 until 19 November)
SHOP_PRICE_GROWTH = 2            # and each level after it, twice the one before


def level_prices(n):
    """The prices of a line's *n* paid levels: SHOP_FIRST_PRICE, then each SHOP_PRICE_GROWTH times the last."""
    return tuple(SHOP_FIRST_PRICE * SHOP_PRICE_GROWTH ** i for i in range(n))


# The Score Multiplier is out of the shop (Aman, 19 November).  It doubled the score and did
# nothing else, so it was a must-buy for anyone chasing a best, and every best set before it was
# bought counted half.  A save that owns it is refunded what it paid, once (Game._retire_score_mult):
# 200 if the run history shows it owned before the price went up (571739d), otherwise 10,000.
SCORE_MULT_REFUND = 10_000                          # its price from 23 October
SCORE_MULT_OLD_PRICE = 200                          # ...and before then
SCORE_MULT_REPRICED_AT = '2026-10-23T12:17:09+05:30'


SHOP_ITEMS = (
    # A price of None is a level every player starts with (STARTER_LOADOUT), not bought.  Each
    # level's figures come from the same tables the run reads (at_level), so they cannot drift.
    ('shoot', 'Neural Blaster', 'ability', (
        (None, 'Shoot fireballs backward (F)'),
        *zip(level_prices(3), (
            f'Recharge {seconds_text(at_level(FIREBALL_COOLDOWN_BY_LEVEL, 1))} -> '
            f'{seconds_text(at_level(FIREBALL_COOLDOWN_BY_LEVEL, 2))}, stun '
            f'{seconds_text(at_level(FIREBALL_STUN_BY_LEVEL, 1))} -> {seconds_text(at_level(FIREBALL_STUN_BY_LEVEL, 2))}',
            _charge_level_text(3), _charge_level_text(4))))),
    ('dash', 'Phase Dash', 'ability', (
        (None, 'SHIFT: a burst of speed, invincible'),
        *zip(level_prices(3), (
            f'Faster recharge: {seconds_text(at_level(DASH_COOLDOWN_BY_LEVEL, 1))} -> '
            f'{seconds_text(at_level(DASH_COOLDOWN_BY_LEVEL, 2))}',
            'Aero Dash: a mid-air dash holds your height',
            f'Dash smashes walls, recharge {seconds_text(at_level(DASH_COOLDOWN_BY_LEVEL, 3))} -> '
            f'{seconds_text(at_level(DASH_COOLDOWN_BY_LEVEL, 4))}')))),
    ('double_jump', 'Anti-Grav Boots', 'ability', (
        (None, 'Jump again in mid-air'),
        *zip(level_prices(2), (
            f'Jet Boots: hold jump in the air, {seconds_text(jet_fuel_frames(2))} of hover',
            f'More fuel: {seconds_text(jet_fuel_frames(2))} -> {seconds_text(jet_fuel_frames(3))} of hover')))),
    ('trap', 'Trap', 'ability', (
        (None, f'Hold Holdback, aim, throw: a {TRAP_BLAST_PX // PX_PER_M} m blast'),
        *zip(level_prices(2), (
            f'Faster recharge: {seconds_text(at_level(TRAP_COOLDOWN_BY_LEVEL, 1))} -> '
            f'{seconds_text(at_level(TRAP_COOLDOWN_BY_LEVEL, 2))}',
            f'Longer jam: {seconds_text(at_level(TRAP_JAM_BY_LEVEL, 2))} -> '
            f'{seconds_text(at_level(TRAP_JAM_BY_LEVEL, 3))}')))),
    ('armor_level', 'Reinforced Armor', 'upgrade',
     tuple((price, f'+{ARMOR_PIPS_PER_LEVEL} integrity pip') for price in level_prices(4))),
    ('revival_potion', 'Revival Potion', 'upgrade',
     tuple((price, '+1 revive token at the start of every run') for price in level_prices(3))),
    ('magnet_upgrade', 'Coin Magnet+', 'upgrade', (
        (level_prices(1)[0], 'Wider coin collection range'),)),
)
# Perks -- Overclock, Featherweight and Ironclad, each a trade of one thing for another --
# are out of the game for now, and may come back with the economy rework (their tables and
# the code that read them are in git, at 3d28796).  A save that bought or equipped one keeps
# those keys as they are, unrefunded, and nothing in a run reads them.  These are the keys,
# kept only so a save from when they were skins can still be sorted (Game._migrate_trait_skins).
RETIRED_PERKS = ('overclock', 'featherweight', 'ironclad')

# Skins are long goals (real characters will take their place): x2.5 in the review of 19 November, the
# factor a run's earnings rose by, so each is some 2-10 of Aman's runs and all of them about 44.
SKINS = (  # (skin, name, description, price)
    ('pink', 'Neon Pink', 'Vibrant pink cyberpunk look', 3750),
    ('green', 'Toxic Green', 'Radioactive green glow', 3750),
    ('gold', 'Golden Elite', 'Prestigious golden finish', 10000),
    ('crimson', 'Crimson Red', 'Blood-red phantom hunter', 5000),
    ('ice', 'Ice Blue', 'Frozen crystal aesthetic', 5000),
    ('shadow', 'Shadow Purple', 'Dark void energy', 6250),
    ('acid', 'Acid Lime', 'Corrosive lime burn', 11250),
    ('cobalt', 'Cobalt Surge', 'Deep electric blue', 13750),
    ('chrome', 'Chrome Finish', 'Polished steel, lit by the city', 17500),
)

# Blaster skins: how the Neural Blaster's shot looks -- the shot, its trail, the flash as it leaves
# and what it does where it lands -- and nothing else (the cage, the lock and the words over a held
# Phantom are every skin's).  The first is every player's from the start.  Another skin is a row
# here and its art function in phantom_chase/blaster_art.py (ART), under the same key.  Priced in
# the colours' range: x2.5 with them in the review of 19 November.
BLASTER_SKINS = (  # (skin, name, description, price, colour: its sparks, and its mark in the LOCKER)
    ('plasma', 'Plasma Fireball', 'A ball of orange plasma with a comet tail', 0, (255, 150, 40)),
    ('neural', 'Neural Bolt', 'A crackling lens of cyan in a magenta sheath', 7500, (40, 235, 255)),
)
DEFAULT_BLASTER_SKIN = BLASTER_SKINS[0][0]

# ---- the shelf that never empties ---------------------------------------------------------
# Everything above is bought once and owned for good, so the shop closes behind a player who
# keeps at it: all of it comes to some 135,000 coins, ~78 of Aman's runs (19 November), but it does close.  Coins drive the combo and the combo drives the score, so the scoring verb was
# left with nowhere to spend.  A consumable is bought again for every run, which is the only
# shape of spend that cannot run out.
#
# Each is more of something the game already has, for one run only, and is carried in the
# run's loadout -- so the pips and the tokens are read by the code that already reads them
# and nothing downstream can tell a consumable from a purchase.  None of them reach the Daily
# Run, which swaps the whole loadout for DAILY_LOADOUT.
CONSUMABLE_MAX_STOCK = 3   # hoarding 65 runs' worth of pips is not spending, it is shopping once
CONSUMABLES = (  # (save key, name, what it does, price, (loadout key, what it adds))
    # Each is on sale only once the line it adds to is at its top level (Aman, 19 November): before
    # then, that line's next level was the better buy -- a revive for one run cost 83% of a revive
    # every run for good (the price review).  Priced x2 with the shop: worth it on a run that
    # matters, not on every one.
    ('spare_pip', 'Spare Pip', 'One more integrity pip, for one run', 700, ('armor_level', 1)),
    ('spare_revive', 'Spare Revive', 'One more revive token, for one run', 1000, ('revival_potion', 1)),
)

# ---- difficulty (single player) ------------------------------------------------------------------
# Aman, 11 November.  The Phantom's: its pace, how long between its tricks, and how often it
# fires, each a share of what NORMAL has, which is the game as it was.  Ordinary runs only: the
# Daily Run, challenges and the tutorial are NORMAL for everyone.  'score' (Aman, 15 November):
# the share of a run's score it is worth, so a best on HARD is worth more than one on EASY.
# Measured 16 November (28 runs a level, starter kit + the Reversal, 300 s cap, raw score): the
# HARD bot's expected best of ten is 64.6k on NORMAL and 53.8k on HARD (x1.20 to even it), and
# the NORMAL bot's is 27.3k on NORMAL and 33.2k on EASY (x0.82).  The x1.5 / x0.75 these replace
# put a best on HARD 25-35% ahead for everyone.  Changing them means raising SCORE_VERSION.
# Re-measured 18 November for HARD's smarter Phantom (200 runs a level, seeds 1000-1199, the same
# method): HARD's share came out 1.03 before it and 1.15 after, within 5% of the x1.2 kept here; EASY's
# came out 1.03 before and 0.99 after, so this change did not move it, but the NORMAL bot no longer
# scores more on EASY than on NORMAL as it did on the 16th.  Left at x0.8 for Aman to decide on.
# 'tell' is the share of PHANTOM_TELL_FRAMES its tricks wind up for (never under PHANTOM_TELL_MIN_FRAMES):
# HARD's Phantom gives less warning, still a tell you can see and hear.
# 'chain' is the chance a trick that runs its course is followed by the next (PHANTOM_CHAIN_GAP_FRAMES):
# HARD's chains one in two.
# 'stun' is the share of every stun it is given that it serves -- the blaster's, its stack and its cap,
# the trap's, a perfect dash's, the street's: HARD's shakes them off sooner.  The trap's throw and its
# jam are whole, so the trap is still the trap, and getting up takes as long.  Not much less: at 0.75 a
# 1 s point-blank stun left the street empty for 0.75 s against NORMAL's 1.85, back as Aman found it.
# 'dodge' is the chance it hops a blaster bolt fired at it (PHANTOM_DODGE_*), and only one it can: on its
# feet, not winding up (a counter always lands), not from too near, never two in a row.  HARD's is about
# one in three of those, which over a run is about one bolt in twelve of all fired at it (8.6% against
# the NORMAL bot over 200 runs, 19 November): the rest reach it off its feet, winding up, too near, or
# just after a dodge.
# 'catchup' is the share of PHANTOM_CATCHUP_MULT's extra it makes out of sight.  HARD's was 1.5 and
# then 1.2 (Aman: "it shouldnt be just the very unrealistic catchup speed to make the hard mode
# hard"): it is NORMAL's now, and only EASY's is less.
DIFFICULTIES = ('easy', 'normal', 'hard')
DIFFICULTY = {
    'easy':   {'pace': 0.92, 'tricks': 1.4, 'shots': 0.5, 'catchup': 0.5, 'tell': 1.0, 'chain': 0.0, 'stun': 1.0, 'dodge': 0.0, 'score': 0.8},
    'normal': {'pace': 1.0, 'tricks': 1.0, 'shots': 1.0, 'catchup': 1.0, 'tell': 1.0, 'chain': 0.0, 'stun': 1.0, 'dodge': 0.0, 'score': 1.0},
    'hard':   {'pace': 1.06, 'tricks': 0.7, 'shots': 1.5, 'catchup': 1.0, 'tell': 0.6, 'chain': 0.5, 'stun': 0.85, 'dodge': 0.35, 'score': 1.2},
}

# ---- multiplayer -------------------------------------------------------------------------------
# Everyone in a room, and both sides of a friend challenge, plays maxed out (Aman, 22 October):
# every move and the armour at the shop's top level, read from the shop's own table so a new
# level is in the moment it is in the shop, and the Reversal.
MAXED_LINES = ('shoot', 'dash', 'double_jump', 'trap', 'armor_level', 'magnet_upgrade')


def maxed_loadout():
    out = {key: len(levels) for key, _, _, levels in SHOP_ITEMS if key in MAXED_LINES}
    out.update(SUPER_LOADOUT)
    return out


VERSUS_SPAWN_GAP = 60           # px between runners at the start of a run with more than one
VERSUS_LEAD_AT = 760            # px from the screen's left where the runner furthest on is held
VERSUS_EDGE_PX = 0              # a runner wholly past the left edge by this much is caught
VERSUS_PHANTOM_EDGE_PX = 70     # the Phantom is never further back than this from the left edge: all of it on screen
VERSUS_ROUND_S = 75.0           # a round the runners last this long is theirs
VERSUS_COOP_ROUNDS = 3          # rounds against the room's bot Phantom, everyone running in each
VERSUS_SNARE_FRAMES = 60        # a runner hit by another's shot or dash is slowed this long...
VERSUS_SNARE_PACE = 0.6         # ...to this share of their pace
VERSUS_SPRINT_S = 3.0           # a person's Phantom sprints this long on a full tank...
VERSUS_SPRINT_RECHARGE_S = 6.0  # ...which fills from empty in this long, not sprinting
# A person's Phantom has moves of its own (Aman, 11 November: playing it was boring).
VERSUS_POUNCE_TELL_FRAMES = 8   # a tap of DASH: it crouches this long (the tell a runner reads)...
VERSUS_POUNCE_FRAMES = 14       # ...then lunges this long...
VERSUS_POUNCE_MULT = 3.0        # ...at this many times its pace...
VERSUS_POUNCE_HOP = -6.0        # ...with a little hop off the ground...
VERSUS_POUNCE_COOLDOWN_S = 2.5  # ...and can again this long after it lands
VERSUS_PHANTOM_AIR_JUMPS = 1    # jumps it has in the air: a double jump
# Its EYE: a reticle the player moves over the street ahead (right stick, mouse, or I J K L),
# where its powers are cast.  They are paid for from DREAD, which fills by itself and when a
# strike lands.  (The rethink of 11 November: Rage, Stealth and Phase are gone from a person's
# Phantom, and so are its shot and the Heli it called in; these take their buttons.)
VERSUS_EYE_SPEED = 16           # px a frame the Eye moves while it is pushed
VERSUS_EYE_MARGIN = 30          # ...and how near the screen's edges it goes
VERSUS_EYE_TOP = 110            # ...and its top, under the cards
VERSUS_DREAD_MAX = 100
VERSUS_DREAD_START = 50
VERSUS_DREAD_PER_S = 10         # filled by itself: a wall every 2.5 s, if nothing else is bought
VERSUS_DREAD_HIT = 20           # ...and by a strike that lands on a runner
# WALL (SHOOT): a wall raised where the Eye is, on whatever ground is under it
VERSUS_WALL_COST = 25
VERSUS_WALL_TELL_FRAMES = 36    # its outline rises this long first: what a runner reads
VERSUS_WALL_W = 50
VERSUS_WALL_H = 80              # taller than a street wall: a good jump, or a second one
VERSUS_WALL_CLEAR_PX = 120      # never this near a runner when it is asked for
# STRIKE (B): a bolt from the sky where the Eye is; who is under it loses a pip and is slowed
VERSUS_STRIKE_COST = 35
VERSUS_STRIKE_TELL_FRAMES = 42  # its ring closes this long first
VERSUS_STRIKE_RADIUS = 85
VERSUS_STRIKE_DAMAGE = 1
VERSUS_STRIKE_SNARE_FRAMES = 60
# BLINK (SUPER): the body goes to where the Eye was when it was asked for
VERSUS_BLINK_COST = 50
VERSUS_BLINK_TELL_FRAMES = 30   # its outline stands there this long first: where it will be
VERSUS_BLINK_COOLDOWN_S = 4.0
VERSUS_BLINK_ARRIVE_FRAMES = 30 # arrived, it catches no one for this long: the blink sets a catch up
# A runner's trap on a person's Phantom: what it is casting is spoiled, it loses Dread, and it
# cannot cast for this long (the scripted Phantom's jam, whole seconds, locked a player out)
VERSUS_JAM_FRAMES = 90
VERSUS_JAM_DREAD = 25
VERSUS_REVERSAL_DREAD = 20      # a strike in a runner's Reversal takes this much Dread from a person's Phantom

# ---- the HUNT: the chase from the other side (PLAY > HUNT, phantom_chase/hunt.py) ---------------
# You are the Phantom and one droid runs from you.  How both move, jump, catch, stun and fall is the
# chase's own, from the constants above: only what the hunt adds is here.
HUNT_CLOCK_S = 45.0             # on the clock as a hunt begins...
HUNT_CLOCK_MAX_S = 60.0         # ...and the most it ever holds
HUNT_CLEAN_S = 2.0              # ...given back for a CLEAN HIT (a plain hit gives none)...
HUNT_CHAIN_S = 1.0              # ...this much more for each clean hit in a row...
HUNT_CHAIN_MAX = 5              # ...up to this many...
HUNT_CLEAN_STEP_S = 0.25        # ...and this much less for each droid already down...
HUNT_CLEAN_MIN_S = 1.0          # ...down to this
HUNT_DODGED_S = 6.0             # ...and lost to a droid that dashes out of your DASH
HUNT_WHIFF_S = 3.0              # ...and to a DASH that meets no one
HUNT_TAKEDOWN_S = 7.0          # ...and for the first takedown...
HUNT_TAKEDOWN_STEP_S = 1.0      # ...this much less for each after it...
HUNT_TAKEDOWN_MIN_S = 2.0       # ...down to this
HUNT_PIPS = 3                   # what a droid can take
HUNT_NEXT_PX = 420              # the next droid is this far ahead of you
HUNT_DROID_AT = 700             # px from the screen's left the droid is held...
HUNT_YOU_AT = 110               # ...unless you would be nearer the edge than this
# Your DASH is the droid's own (DASH_DURATION, DASH_SPEED_MULT, DASH_COOLDOWN), and starts as you press it
HUNT_BLINK_LEFT = 5             # a droid still blinking from a hit this much longer is hit by a DASH begun now, as it gets there
HUNT_TRICK_TELL_FRAMES = 1      # a trick begins this long after the press
HUNT_LET_PAST_PACE = 0.7        # a droid behind you, you ease to this share of the street's pace until it is past
HUNT_KEPT_FRAMES = 10           # a move pressed this soon before it can be made is made as soon as it can
HUNT_DASH_COOLDOWN = DASH_COOLDOWN
HUNT_DASH_REACH_Y = 62          # the dash takes hold this far above or below you: more than a running catch
HUNT_DASH_REACH_PX = 150        # ...and from this far behind: what it gains, and the catch at its end
HUNT_VERDICT_FRAMES = 24        # a DASH has met no one at the latest this long after it ends...
HUNT_PAST_PX = 12               # ...or as soon as what it came nearest to is this much further off again
HUNT_NEAR_MISS_PX = 90          # ...and nearer than this it was only just short
HUNT_DASH_AFTER_FRAMES = 10     # ...and what you run into this soon after it, the dash still hit
HUNT_DASH_LIFT = 18.0           # px a frame it rises or drops after a droid open to it...
HUNT_DASH_CLIMB_PX = 200        # ...from up to this far below or above it
HUNT_CLEAN_PIPS = 2             # a DASH on a droid that has spent its dash, or that cannot see you, and a PHASE SHIFT
HUNT_STREAK = 3                 # from this many clean hits in a row each takes HUNT_STREAK_PIPS
HUNT_STREAK_PIPS = 3
HUNT_PRESS_FRAMES = 18          # a person reads NOW and presses this long after: it is said only if that lands
HUNT_STUMBLE_FRAMES = 26        # on its last pip a droid stumbles as it lands: held back this long
HUNT_GUN_S = 10.0               # from the district it comes in, the Cyber Gun fires at a droid you have not touched for this long
HUNT_GUN_DODGE_FRAMES = 14      # ...and the droid dashes through the shot this long before it lands, if its dash is back
HUNT_HELI_FROM_DISTRICT = 2     # the Heli Bomber comes in from this one: its bombs are for the droid, and catch you too
HUNT_COINS = 15                 # paid for each droid, and as many times over as...
HUNT_COINS_QUARRY = 2
HUNT_COINS_ACE = 4
HUNT_CLOSE_PX = 120             # this near behind it, on its level and seen by it, your DASH comes back...
HUNT_CLOSE_REFILL = 2           # ...this many times as fast: nerve, against the shot it takes at who hangs on its tail
HUNT_AGAIN = 2                  # the same mistake on the same droid costs this many times as much
HUNT_WISE_S = 2.0               # lost to a SHOOT at a droid that knows your shot
HUNT_NOW_FRAMES = 44            # the marks round it say NOW only with this long left to act on them
HUNT_SOON_PX = 300              # ...and are dim from this far behind an open one
HUNT_QUARRY_EVERY = 3           # every third droid is a QUARRY: worth double time, and neither STEALTH nor a shot fools it
HUNT_RAGE_PIPS = 2              # what a hit in a RAGE takes, whether or not it could have dodged
HUNT_SETTLE_FRAMES = 15         # a DASH pressed this soon after a takedown was meant for the last one: it is not spent
HUNT_DOWN_FRAMES = 30           # shot down, it is this long before it can jump again
HUNT_MISS_FRAMES = 45           # a dash that met no one: this long getting your breath back (PHANTOM_GETUP_SLOW)
# Its run is the chase's, eased the same way as it closes; only its top is higher, for the ground a hit or
# a stagger costs.  Measured 28 December: at the chase's 3x it was over 450 px behind for a third of a hunt.
HUNT_SPRINT_MULT = 3.8
# ...and it is up again sooner: held as long as the chase's, you had no control for a quarter of a hunt
HUNT_STUN_SHARE = 0.5           # of every stun, as DIFFICULTY's 'stun' is
HUNT_STAGGER_MAX = 26           # ...and never longer than this: the seconds it costs are the price, not the street you lose
HUNT_CATCH_STUN_FRAMES = 14     # of your own catch's recoil (CATCH_STUN_FRAMES)
HUNT_TRICK_FRAMES = PHANTOM_ABILITY_INTERVAL_MIN    # a trick is ready this often: the chase's Phantom at its best
HUNT_READ_PX = PERFECT_TELL_PX  # a droid answers your coil or your wind-up from this near...
HUNT_REACT_FRAMES = {'easy': 6, 'normal': 4, 'hard': 3}         # ...this long after it begins: from right behind it, too late
HUNT_RISE_REACT_FRAMES = {'easy': 12, 'normal': 11, 'hard': 10}        # ...and this long after you start up out of a PHASE SHIFT
HUNT_SHOT_DODGE_FRAMES = 12     # it dashes from your shot this long before it lands
HUNT_TAIL_PX = 170              # ...or once you have hung this near behind it...
HUNT_TAIL_FRAMES = 75           # ...for this long
HUNT_DROUGHT_S = 8.0            # each time nothing has landed for this long it TRIPS: its dash is spent...
HUNT_TRIP_FRAMES = 40           # ...and it is held back this long...
HUNT_TRIP_PX = 450              # ...once you are this near behind it and could get to its height
HUNT_BLINK_FRAMES = 60          # it cannot be hit again for this long after a hit (HIT_INVINCIBLE_FRAMES)
HUNT_LASER_GATE_CHANCE = LASER_GATE_CHANCE / 3     # fewer of them: you meet every one the droid does
HUNT_CAMERA_PX = 22             # the camera moves no faster than this a frame, about the chase's most...
HUNT_CAMERA_EASE_PX = 1.5       # ...and its pace changes by no more than this from one frame to the next
HUNT_PIT_DROP_PX = 260          # ...and one that fell in a pit, from this far
HUNT_DROP_PX = 700              # the next droid drops in from this far up: over the top of the screen
# The droids, in the order they come: what is new about each (shown), how well it is played
# (bots.RUNNER), what it carries (the shop's levels), its pips and the colour it wears (the shop's
# skins).  None is faster than the last.
HUNT_DROIDS = (
    {'new': None, 'plays': 'easy', 'skin': 'cyan', 'kit': {'double_jump': 1}, 'pips': HUNT_PIPS},
    {'new': 'DASH', 'plays': 'easy', 'skin': 'green', 'kit': {'double_jump': 1, 'dash': 1}, 'pips': HUNT_PIPS + 1},
    {'new': 'BLASTER', 'plays': 'normal', 'skin': 'gold', 'kit': {'double_jump': 1, 'dash': 1, 'shoot': 1}, 'pips': HUNT_PIPS + 1},
    {'new': 'FASTER DASH', 'plays': 'normal', 'skin': 'ice', 'kit': {'double_jump': 1, 'dash': 2, 'shoot': 1}, 'pips': HUNT_PIPS + 1},
    {'new': 'TRAP', 'plays': 'normal', 'skin': 'pink', 'kit': {'double_jump': 1, 'dash': 2, 'shoot': 2, 'trap': 1}, 'pips': HUNT_PIPS + 1},
    {'new': 'EXPERT', 'plays': 'hard', 'skin': 'shadow', 'kit': {'double_jump': 1, 'dash': 2, 'shoot': 2, 'trap': 1}, 'pips': HUNT_PIPS + 1},
    {'new': 'ARMOUR', 'plays': 'hard', 'skin': 'chrome', 'kit': {'double_jump': 1, 'dash': 3, 'shoot': 3, 'trap': 2}, 'pips': HUNT_PIPS + 2},
)
# From this many into the list each has a habit as well, dealt from the hunt's seed: 'cool', which never spends its dash on a shot; 'quick', which hits back this soon on its tail;
# 'jumpy' and 'hopper', below
HUNT_HABITS = ('cool', 'quick', 'jumpy', 'hopper')
HUNT_HABITS_FROM = 2
HUNT_TWO_HABITS_FROM = {'easy': 6, 'normal': 6, 'hard': 4}     # ...and which has two at once: on HARD all but the first
HUNT_PANIC_PX = 110             # on its last pip a droid PANICS, whatever its habit: it spends its dash on you coming this near, and hits back as soon as a quick one does
HUNT_LEDGE_DROP_PX = 16         # knocked off a ledge by your shot, it comes down through it this fast
HUNT_JUMPY_PX = 200             # a jumpy one spends its dash with you this near, whatever you are doing
HUNT_SPOOKED_PX = 60            # ...as any in an EASY hunt does with you this near
HUNT_HOP_RESTS = (8, 8, 44)     # frames a hopper's feet are down between hops, round and round: two quick, and a rest to time
HUNT_RIFT_PACE = 1.55           # under the street in a PHASE SHIFT you run at this many times a droid's full pace...
HUNT_RIFT_PAST_PX = 180         # ...never more than this far past the droid: from there you keep its pace...
HUNT_RIFT_BACK = 0.9            # ...or this many with HOLDBACK held, to hang beneath it...
HUNT_RIFT_BOLT_PX = 60          # a droid that feels you run this near under it, its dash lit, bolts and spends it (not a cool one)
HUNT_RIFT_FRAMES = 150          # ...for this long at most, or until TRICK again...
HUNT_RISE_FRAMES = 16           # ...and it hears you coming up this long before you do, as it sees a DASH's coil
HUNT_CLEAR_S = 2.0              # lost to a PHASE SHIFT that comes up under no one
HUNT_COIN_PX = 48               # a coin this near you is yours: the droid leaves them...
HUNT_COIN_FRAMES = 10           # ...and each brings every move back this much sooner
HUNT_SAID_TIMES = 2             # what a hit or a miss was is said in words this many times, and after that only its seconds
HUNT_REFUND = 0.5               # a clean hit with a DASH gives this share of it back
HUNT_LOW_PX, HUNT_LOW_TAP = 64, 7       # what stands this high it hops with a tap this long, not a whole jump
HUNT_STEP_OFF_PX = 160          # off a ledge with street this far on below, it runs: it jumps only what it must
HUNT_PASSED_PX = 40             # what it saw ahead that is this much farther off now is behind it: not jumped at
HUNT_QUICK_TAIL_FRAMES = 40
HUNT_AIM_FRAMES = 28             # hung on, it turns and takes aim this long, seen, before it shoots: time to jump it
HUNT_PINNED_FRAMES = 10         # a droid hung in the air against a wall this long is put up on it
HUNT_WEDGED_FRAMES = 8          # stopped against a ledge's side with no room to hop, you climb onto it after this long...
HUNT_CLIMB_FRAMES = 14          # ...in this long, as it is drawn
HUNT_THROW_PX = 12.0            # a clean hit throws the droid on this far a frame, easing off (KNOCKBACK_SHARE)...
HUNT_THROW_FRAMES = 14          # ...for this long, and leaves you where you are
HUNT_MARKED_DROIDS = 3          # the marks round it show for the first few of a hunt, to learn by: after that, read its lights
HUNT_LATE_FRAMES = 14           # its dash back this little before you press DASH, it is too late for it to use on you
HUNT_BOLT_CLIMB_PX = 9.0        # your shot climbs or drops this fast a frame after a droid in the air, or as fast as meets it...
HUNT_BOLT_SEEK_PX = 320         # ...from this near...
HUNT_SHOT_DOWN_VY = 16.0        # ...and knocks it down to the street...
HUNT_SHOT_DOWN_BLINK = 18       # ...open to a DASH this soon after
HUNT_BAIT_FRAMES = 120          # a clean DASH this soon after you drew its dash out, or shot it down, ...
HUNT_BAIT_PIPS = 1              # ...takes this many pips more
HUNT_SHOT_COOLDOWN = 170        # your shot is back this soon...
HUNT_JUMP_SHOT_FRAMES = 10      # with no dash to spend on it, a droid that sees your shot jumps it this long before it lands
HUNT_LAST_S = 8.0               # the clock out with a droid hurt, you have this long, and no miss, to finish it
HUNT_EASY_MARKED_DROIDS = 5     # ...and for this many of an EASY one
HUNT_HARD_PIPS = 1              # every droid of a HARD hunt can take this many more
HUNT_ACE_EVERY = 10             # every tenth droid is the ACE: a new habit with each hit you land, worth double time...
HUNT_ACE_PIPS = 3               # ...and this many pips tougher
HUNT_ACE_SKIN = 'acid'          # the colour no other droid wears
HUNT_PACE_STEP = 0.05           # each quarry down, the street runs this much faster for you both...
HUNT_PACE_STEPS = 4             # ...this many times
HUNT_RISE_PULL_PX = 6.0         # coming up out of a PHASE SHIFT you drift this fast a frame towards an open droid...
HUNT_RISE_PULL_FROM_PX = 110    # ...that would be this near
HUNT_FIRST_DROID = {'easy': 0, 'normal': 1, 'hard': 3}      # which of them a hunt at each level begins with
HUNT_RANKS = ((0, 'D'), (3, 'C'), (5, 'B'), (7, 'A'), (10, 'S'), (15, 'S+'))     # the droids each rank takes
