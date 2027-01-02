"""Sound effects and music: loaded from the baked OGG files, synthesised when any is missing."""

import os
import random

import pygame

try:
    import numpy as np  # only to synthesise audio when the baked files are missing
except ImportError:         # a build without numpy plays the baked files instead
    np = None


# ============================================================================
# SOUND MANAGER
# ============================================================================

# How loud a music track is allowed to get, as a peak.  Both sit well below full
# scale on purpose: a track, the tension layer and a sound effect all play at once,
# and the mixer sums them before it clamps.  Without this headroom the sum clips --
# and worse, the tracks were being clipped on their own way in, np.clip flat-topping
# the mix at full scale.  That is what made the music burst rather than play: the
# chase track had 210 runs of samples pinned at the rails, the longest 83 samples
# long -- nearly two milliseconds of square wave, over and over, under everything.
MUSIC_PEAK = 0.40           # -8 dBFS
TENSION_PEAK = 0.25         # -12 dBFS, since it lays on top of a track


def _level(wave, ceiling, gain=None):
    """A track scaled to *ceiling* (or by a shared *gain*), never clipped to it.

    Turning a mix down keeps its shape; clipping it squares off every peak.  Pass
    *gain* to level several tracks together, so the quiet ones stay quieter.
    """
    import numpy as np
    if gain is None:
        gain = ceiling / (float(np.abs(wave).max()) or 1.0)
    out = wave * gain
    peak = float(np.abs(out).max())
    if peak > 0.95:                     # a shared gain can still overshoot: never clip
        out *= 0.95 / peak
    return (out * 32767).astype(np.int16)

# The chase is arranged rather than looped: CHASE_BARS in four 8-bar phrases.  The tension
# layer under it is a quarter of that, which divides it exactly, so the two never drift.
CHASE_BARS = 32
TENSION_BARS = 8
LOOP_TAIL_S = 0.6           # what rings on past the end of a loop is folded back onto its start


def chase_phrase(bar):
    """Which part of the chase a bar is in: the groove, its variation, the breakdown's
    'drop' and 'build', and 'D', the groove an octave wider."""
    part = (bar % CHASE_BARS) // 8
    if part == 2:
        return 'drop' if bar % 8 < 4 else 'build'
    return ('A', 'B', None, 'D')[part]


def _fold_loop(wave, length):
    """A loop *length* samples long, with whatever rang past its end added back onto its start.

    The music is written sample-exactly to the beat, so the end of a loop runs straight
    into its start.  The tracks used to fade out over their last 0.1 s and in over their
    first instead: a dip every time round, with the downbeat kick swallowed in it.
    """
    out = wave[:length].copy()
    tail = wave[length:]
    out[:len(tail)] += tail
    return out


CHASE_CEILING = 0.75        # the chase's hits are held to this much of its loudest
LIMIT_BLOCK = 128           # samples the limiter decides a gain for at a time (~3 ms)
LIMIT_REACH = 8             # blocks it looks either side: the gain is down before a hit lands


def _limit(wave, ceiling):
    """*wave* with its peaks held to *ceiling* by a gain that moves smoothly, not by clipping.

    For a loop: it reads round the seam, so the end leans on the start and nothing steps
    there.  Each block's gain is the least any block within LIMIT_REACH needs, then
    averaged over that same reach, which keeps it at or under what every block needs while
    turning it into a curve; samples take it interpolated between block centres.
    """
    import numpy as np
    n = len(wave)
    if float(np.abs(wave).max()) <= ceiling:
        return wave
    blocks = -(-n // LIMIT_BLOCK)
    padded = np.resize(wave, blocks * LIMIT_BLOCK)                  # wraps: the loop goes round
    peak = np.abs(padded).reshape(blocks, LIMIT_BLOCK).max(axis=1)
    need = np.minimum(1.0, ceiling / np.maximum(peak, 1e-12))
    shifts = range(-LIMIT_REACH, LIMIT_REACH + 1)
    held = np.min([np.roll(need, k) for k in shifts], axis=0)
    gain = np.mean([np.roll(held, k) for k in shifts], axis=0)
    centres = (np.arange(blocks) + 0.5) * LIMIT_BLOCK
    xs = np.concatenate((centres[-1:] - blocks * LIMIT_BLOCK, centres, centres[:1] + blocks * LIMIT_BLOCK))
    ys = np.concatenate((gain[-1:], gain, gain[:1]))
    out = wave * np.interp(np.arange(n), xs, ys)
    # the last partial block wrapped onto the start: hold anything that still pokes over
    over = np.abs(out) > ceiling
    out[over] = np.sign(out[over]) * ceiling
    return out


# Audio baked from the synthesis below by tools/bake_audio.py. Loading the files is
# faster than synthesising at start-up, and needs no numpy. If any file is missing
# the game synthesises instead.
AUDIO_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'audio')
SFX_NAMES = ('jump', 'land', 'coin', 'shoot', 'damage', 'enemy_hit', 'dash', 'level_up', 'death',
             'click', 'powerup', 'double_jump', 'beep_high', 'beep_go', 'static_click', 'stealth',
             'phantom_near', 'explosion', 'heartbeat', 'phantom_tell', 'perfect', 'launch',
             'phantom_charge', 'smash', 'stun_stack', 'stun_lock', 'purchase')
# Variation.  Every effect was one sample, and the most repeated of them, the coin, was heard
# seventy times a run at one pitch.  The coin has a scale: a step for each note, climbed along a
# run of coins (SimCore plays the step).  What else is heard most has more than one take, a
# little lower and a little higher, and never the same one twice running.  Each is a file of its
# own beside the effect it varies, <name>_<i>.ogg, baked with everything else.
COIN_SCALE = (0, 2, 4, 5, 7, 9, 11, 12)         # semitones over the coin: a major scale, to its octave
SFX_TAKES = {'jump': (0.94, 1.06), 'double_jump': (0.95, 1.05), 'land': (0.92, 1.08),
             'dash': (0.94, 1.06), 'shoot': (0.95, 1.05)}       # each take's pitch, as a ratio
SFX_VARIANTS = {'coin': len(COIN_SCALE) - 1, **{name: len(r) for name, r in SFX_TAKES.items()}}
SFX_VARIANT_NAMES = tuple(f'{name}_{i}' for name, n in SFX_VARIANTS.items() for i in range(1, n + 1))
# Ducking.  The music, the tension layer and the effects were summed and nothing made room for
# anything: a hit, and the tells a player has to hear to answer, came through the track at its
# full level.  Each of DUCKERS turns the music (the tension layer with it) down by DUCK_DB at
# once, holds it there for the body of the sound, and lets it back up over DUCK_RELEASE_S.
DUCKERS = ('damage', 'death', 'explosion', 'enemy_hit', 'stun_stack', 'stun_lock', 'perfect', 'phantom_tell', 'phantom_charge',
           'smash')
DUCK_DB = -6.0
DUCK_GAIN = 10 ** (DUCK_DB / 20)
DUCK_HOLD_S = 0.15
DUCK_RELEASE_S = 0.45
# The chase track, and the chase with each district's layer over it
MUSIC_NAMES = ('menu', 'game', 'game_stacks', 'game_foundry', 'game_skyway', 'game_blackout', 'tension')
# The intro's: phantom_chase/intro_sound.py makes them, assets/audio/intro/ holds them
INTRO_SOUND_NAMES = ('ambience', 'eyes', 'sight', 'tick', 'deny', 'lock', 'zoom', 'notice', 'bolt', 'heart',
                     'swish', 'riser', 'windup', 'slash', 'tear', 'suck', 'slam', 'tag')


# The music keeps channels of its own.  It used to take whichever was free, and at the
# intro's slam its rain, riser, heartbeat, tear and slam held all eight the mixer had: the
# menu's music got none and never started.  Two for the music, so a crossfade has
# somewhere to go, and one for the tension layer; the effects get the rest of many more.
MIXER_CHANNELS = 32
MUSIC_SLOTS = 2


def load_baked_sounds(folder, names):
    """{name: Sound} from *folder*/<name>.ogg, or None if the folder or any file is missing."""
    if not folder:
        return None
    paths = {name: os.path.join(folder, name + '.ogg') for name in names}
    if not all(os.path.exists(path) for path in paths.values()):
        return None
    return {name: pygame.mixer.Sound(path) for name, path in paths.items()}


class SoundManager:
    def __init__(self, audio_dir=AUDIO_DIR):
        self.enabled = True
        self.sounds = {}
        self.variants = {}      # name -> [the effect itself, then its other steps or takes] (SFX_VARIANTS)
        self._last_take = {}
        self._rng = random.Random(0)    # its own: the world's stream is never drawn from for a sound
        self._duck, self._duck_hold = 1.0, 0.0      # the music's gain under a DUCKERS sound, and how long it is held
        self.menu_music = None
        self.began = None               # when the track playing began, in seconds: None with none
        self.game_music = None
        self.music = {}         # every track by name (MUSIC_NAMES)
        self.music_channel = None
        self.tension_channel = None     # the layer that rises as the Phantom closes in
        self._music_slots = []          # the channels kept for the music (MUSIC_SLOTS)...
        self._tension_slot = None       # ...and for the tension layer
        self.tension = 0.0
        self._current_track = None
        self.available = True
        self.music_volume = self.sfx_volume = 1.0
        self.source = None      # 'baked' or 'synthesised'
        try:
            sfx = load_baked_sounds(audio_dir and os.path.join(audio_dir, 'sfx'), SFX_NAMES + SFX_VARIANT_NAMES)
            music = load_baked_sounds(audio_dir and os.path.join(audio_dir, 'music'), MUSIC_NAMES)
            if sfx is not None and music is not None:
                self.sounds = {name: sfx[name] for name in SFX_NAMES}
                self.variants = {name: [sfx[name]] + [sfx[f'{name}_{i}'] for i in range(1, n + 1)]
                                 for name, n in SFX_VARIANTS.items()}
                self.music = music
                self.menu_music, self.game_music = music['menu'], music['game']
                self.source = 'baked'
            else:
                self._gen()
                self._gen_variants()
                self._generate_music()
                self.source = 'synthesised'
            self._keep_channels()
        except Exception:  # noqa: BLE001  (a broken audio device must never stop the game)
            self.enabled = False
            self.available = False

    def _keep_channels(self):
        pygame.mixer.set_num_channels(max(MIXER_CHANNELS, pygame.mixer.get_num_channels()))
        pygame.mixer.set_reserved(MUSIC_SLOTS + 1)
        self._music_slots = [pygame.mixer.Channel(i) for i in range(MUSIC_SLOTS)]
        self._tension_slot = pygame.mixer.Channel(MUSIC_SLOTS)

    def _mk(self, w, v=0.25):
        w = np.clip(w * v, -1, 1)
        s = (w * 32767).astype(np.int16)
        return pygame.sndarray.make_sound(np.column_stack((s, s)))

    def _ev(self, n, a=0.01, r=0.05):
        sr = 44100; e = np.ones(n)
        aa = min(int(a*sr), n-1); rr = min(int(r*sr), n-1)
        if aa > 0: e[:aa] = np.linspace(0, 1, aa)
        if rr > 0: e[-rr:] = np.linspace(1, 0, rr)
        return e

    def _coin(self, semitones):
        """The coin's two notes, *semitones* up its scale: as long as it always was, only higher."""
        sr = 44100; k = 2 ** (semitones / 12)
        n = int(sr*0.18); h = n//2; t = np.linspace(0,0.18,n,False); w = np.zeros(n)
        w[:h] = np.sin(2*np.pi*880*k*t[:h]); w[h:] = np.sin(2*np.pi*1320*k*t[h:])
        return self._mk(w*self._ev(n), 0.2)

    def _gen_variants(self):
        """The coin's scale, and the other takes of what is heard most (SFX_TAKES): each the
        effect itself played a little slower or faster, which is a little lower or higher."""
        self.variants = {'coin': [self.sounds['coin']] + [self._coin(st) for st in COIN_SCALE[1:]]}
        for name, ratios in SFX_TAKES.items():
            mono = pygame.sndarray.array(self.sounds[name])[:, 0].astype(float)
            takes = [self.sounds[name]]
            for ratio in ratios:
                at = np.arange(0, len(mono) - 1, ratio)
                s = np.interp(at, np.arange(len(mono)), mono).astype(np.int16)
                takes.append(pygame.sndarray.make_sound(np.column_stack((s, s))))
            self.variants[name] = takes

    def _gen(self):
        sr = 44100
        n = int(sr*0.12); f = np.linspace(400,900,n)
        self.sounds['jump'] = self._mk(np.sin(2*np.pi*np.cumsum(f/sr))*self._ev(n))
        n = int(sr*0.08); t = np.linspace(0,0.08,n,False)
        self.sounds['land'] = self._mk(np.sin(2*np.pi*80*t)*self._ev(n,r=0.06), 0.15)
        self.sounds['coin'] = self._coin(0)
        n = int(sr*0.2); f = np.linspace(1200,200,n)
        self.sounds['shoot'] = self._mk(np.sin(2*np.pi*np.cumsum(f/sr))*self._ev(n), 0.2)
        n = int(sr*0.25); t = np.linspace(0,0.25,n,False)
        self.sounds['damage'] = self._mk((np.sin(2*np.pi*120*t)+np.random.uniform(-0.3,0.3,n))*self._ev(n), 0.25)
        n = int(sr*0.15); t = np.linspace(0,0.15,n,False)
        self.sounds['enemy_hit'] = self._mk((np.sin(2*np.pi*300*t)*0.6+np.random.uniform(-0.4,0.4,n))*self._ev(n), 0.2)
        n = int(sr*0.2)
        self.sounds['dash'] = self._mk(np.convolve(np.random.uniform(-1,1,n),np.ones(20)/20,'same')*self._ev(n,0.02,0.15), 0.25)
        parts = []
        for freq in [523,659,784,1047]:
            nn = int(sr*0.1); t = np.linspace(0,0.1,nn,False)
            parts.append(np.sin(2*np.pi*freq*t)*self._ev(nn))
        self.sounds['level_up'] = self._mk(np.concatenate(parts), 0.25)
        n = int(sr*0.5); f = np.linspace(500,80,n)
        self.sounds['death'] = self._mk(np.sin(2*np.pi*np.cumsum(f/sr))*self._ev(n,r=0.3), 0.3)
        n = int(sr*0.05); t = np.linspace(0,0.05,n,False)
        self.sounds['click'] = self._mk(np.sin(2*np.pi*1000*t)*self._ev(n), 0.15)
        n = int(sr*0.3); f = np.linspace(600,1800,n)
        self.sounds['powerup'] = self._mk(np.sin(2*np.pi*np.cumsum(f/sr))*self._ev(n,r=0.2), 0.2)
        n = int(sr*0.1); t = np.linspace(0,0.1,n,False)
        self.sounds['double_jump'] = self._mk(np.sin(2*np.pi*600*t)*self._ev(n), 0.2)
        # The launch pad: a thump you feel, with the air rushing up over it.  Longer
        # and lower than the jump, because it throws you three times as far.
        n = int(sr*0.45); t = np.linspace(0,0.45,n,False); f = np.linspace(180,1500,n)
        air = np.convolve(np.random.uniform(-1,1,n), np.ones(30)/30, 'same')
        self.sounds['launch'] = self._mk(
            (np.sin(2*np.pi*np.cumsum(f/sr))*0.7 + air*np.linspace(0.6,0.05,n)
             + np.sin(2*np.pi*70*t)*np.linspace(1.0,0.0,n)*0.8)*self._ev(n, a=0.004, r=0.3), 0.3)
        # Countdown beep sounds
        n = int(sr*0.15); t = np.linspace(0,0.15,n,False)
        self.sounds['beep_high'] = self._mk(np.sin(2*np.pi*880*t)*self._ev(n, a=0.005, r=0.08), 0.35)
        n = int(sr*0.25); t = np.linspace(0,0.25,n,False)
        w = np.sin(2*np.pi*1200*t) + 0.5*np.sin(2*np.pi*1800*t)
        self.sounds['beep_go'] = self._mk(w*self._ev(n, a=0.005, r=0.12), 0.4)
        # Static/noise click for menu buttons — soft, subtle crackle
        n = int(sr*0.05)
        t_sc = np.linspace(0, 0.05, n, False)
        # Gentle blend: soft tone + very quiet noise
        tone = np.sin(2*np.pi*600*t_sc) * 0.3
        noise = np.random.uniform(-1, 1, n) * 0.15
        static = (tone + noise) * self._ev(n, a=0.002, r=0.03)
        self.sounds['static_click'] = self._mk(static, 0.08)
        # The Phantom going stealth: a falling, wavering tone, heard when it can't be seen
        n = int(sr*0.45); f = np.linspace(900, 250, n)
        wobble = 0.6 + 0.4*np.sin(2*np.pi*14*np.linspace(0, 0.45, n))
        self.sounds['stealth'] = self._mk(np.sin(2*np.pi*np.cumsum(f/sr))*wobble*self._ev(n, a=0.02, r=0.3), 0.22)
        # A low pulse while a stealthed Phantom is close
        n = int(sr*0.12); t = np.linspace(0, 0.12, n, False)
        self.sounds['phantom_near'] = self._mk(np.sin(2*np.pi*55*t)*np.exp(-t*30), 0.35)
        # The Phantom gathering itself before an ability: a rising, breathy hiss
        n = int(sr*0.45); t = np.linspace(0, 0.45, n, False)
        rise = np.linspace(180, 520, n)
        hiss = np.convolve(np.random.uniform(-1, 1, n), np.ones(12)/12, 'same')
        self.sounds['phantom_tell'] = self._mk(
            (np.sin(2*np.pi*np.cumsum(rise/sr))*0.5 + hiss*0.6)*np.linspace(0.1, 1.0, n)**2, 0.3)
        # The Phantom charging a shot: an electric whine climbing over the wind-up
        # (PHANTOM_SHOT_TELL_FRAMES, 0.4 s) and quickening, so it peaks as the ball leaves.
        # Higher and buzzier than the ability tell's breathy hiss, so the two are not confused.
        n = int(sr*0.4); t = np.linspace(0, 0.4, n, False)
        climb = np.cumsum(np.linspace(320, 1400, n)) / sr
        buzz = np.sign(np.sin(2*np.pi*climb)) * 0.35 + np.sin(2*np.pi*climb*2) * 0.5
        flutter = 0.65 + 0.35*np.sin(2*np.pi*np.cumsum(np.linspace(12, 40, n))/sr)
        self.sounds['phantom_charge'] = self._mk(buzz*flutter*np.linspace(0.15, 1.0, n)**1.5
                                                 * self._ev(n, a=0.01, r=0.02), 0.22)
        # A perfect dash: a bright rising sweep over a shimmer (baked from a designed
        # sound; this is the fallback when the baked files are missing)
        n = int(sr*0.35); t = np.linspace(0, 0.35, n, False)
        sweep = np.sin(2*np.pi*np.cumsum(np.linspace(500, 1600, n))/sr)
        shimmer = np.sin(2*np.pi*2400*t) * np.sin(2*np.pi*23*t)
        self.sounds['perfect'] = self._mk((sweep*0.6 + shimmer*0.3)*np.exp(-t*7), 0.35)
        # The player's own heartbeat, quickening as the Phantom closes in
        n = int(sr*0.30); t = np.linspace(0, 0.30, n, False)
        beat = np.zeros(n)
        for start, freq, amp in ((0.0, 64, 1.0), (0.15, 54, 0.7)):
            i = int(start*sr); m = int(sr*0.13); tt = t[:m]
            beat[i:i+m] += np.sin(2*np.pi*freq*tt)*np.exp(-tt*17)*amp
        self.sounds['heartbeat'] = self._mk(beat, 0.33)
        # Bomb impact (a hit on the player still plays 'damage')
        n = int(sr*0.35); t = np.linspace(0, 0.35, n, False)
        boom = (np.random.uniform(-1, 1, n)*0.8 + np.sin(2*np.pi*60*t))*np.exp(-t*9)
        self.sounds['explosion'] = self._mk(boom, 0.3)
        # A bulkhead smashed (it used to play 'damage', the sound of the runner being hurt): a thud
        # falling from 95 Hz to 45, the crack of the wall going, and its debris rattling down after.
        # Its noise is from a stream of its own, so no sound made after it is changed by it.
        rng = np.random.RandomState(5)
        n = int(sr*0.45); t = np.linspace(0, 0.45, n, False)
        thud = np.sin(2*np.pi*np.cumsum(np.linspace(95, 45, n)/sr))*np.exp(-t*8)
        crack = rng.uniform(-1, 1, n)*np.exp(-t*28)*0.8
        debris = np.diff(rng.uniform(-1, 1, n + 1))*(rng.uniform(0, 1, n) > 0.6)*np.exp(-t*7)*0.3
        self.sounds['smash'] = self._mk((thud*1.2 + crack + debris)*self._ev(n, a=0.002), 0.3)
        # A blaster shot stacked on a stun: heavier than the hit it lands on.  The cage closing is a
        # low thump under an electric buzz that crackles (square-ish 110 Hz with bursts of static);
        # the lock is a deep boom with an overload whine climbing over it and a long crackle out.
        # Each from a stream of its own, so no sound made after them is changed.
        rng = np.random.RandomState(11)
        n = int(sr*0.32); t = np.linspace(0, 0.32, n, False)
        thump = np.sin(2*np.pi*np.cumsum(np.linspace(140, 60, n)/sr))*np.exp(-t*14)
        buzz = np.tanh(4*np.sin(2*np.pi*110*t))*0.35*np.exp(-t*6)
        crackle = rng.uniform(-1, 1, n)*(rng.uniform(0, 1, n) > 0.85)*np.exp(-t*9)*0.35
        self.sounds['stun_stack'] = self._mk((thump*1.1 + buzz + crackle)*self._ev(n, a=0.002, r=0.08), 0.3)
        rng = np.random.RandomState(12)
        n = int(sr*0.7); t = np.linspace(0, 0.7, n, False)
        boom = np.sin(2*np.pi*np.cumsum(np.linspace(90, 38, n)/sr))*np.exp(-t*5)
        whine = np.sin(2*np.pi*np.cumsum(np.linspace(600, 2400, n)/sr))*np.minimum(1, t*6)*np.exp(-t*3.5)*0.3
        buzz = np.tanh(5*np.sin(2*np.pi*82*t))*0.35*np.exp(-t*3)
        crackle = rng.uniform(-1, 1, n)*(rng.uniform(0, 1, n) > 0.8)*np.exp(-t*4)*0.35
        self.sounds['stun_lock'] = self._mk((boom*1.3 + whine + buzz + crackle)*self._ev(n, a=0.002, r=0.2), 0.32)
        # A purchase in the shop: a till's ka-CHING (Aman asked for one).  The ka is the drawer's
        # lever, a clack of filtered noise on a low knock with coins rattling in it; the CHING is a
        # small bell struck twice, the second higher and softer, ringing out.  Its own stream.
        rng = np.random.RandomState(21)
        n = int(sr*0.9); t = np.linspace(0, 0.9, n, False)
        clack = np.convolve(rng.uniform(-1, 1, n), np.ones(6)/6, 'same')*np.exp(-t*90)*0.9
        knock = np.sin(2*np.pi*170*t)*np.exp(-t*60)*0.7
        rattle = np.diff(rng.uniform(-1, 1, n + 1))*(rng.uniform(0, 1, n) > 0.93)*np.exp(-np.abs(t - 0.05)*60)*0.5

        def bell(f0, at, amp):
            s = np.clip(t - at, 0, None)
            on = (t >= at).astype(float)
            ring = sum(a*np.sin(2*np.pi*f0*r*s)*np.exp(-s*d)
                       for r, a, d in ((1.0, 1.0, 5.0), (2.01, 0.45, 7.0), (3.03, 0.25, 10.0), (4.2, 0.12, 14.0)))
            return ring*on*np.minimum(1, s*800)*amp

        ching = bell(1975, 0.085, 0.8) + bell(2637, 0.165, 0.5)
        self.sounds['purchase'] = self._mk((clack + knock + rattle + ching)*self._ev(n, a=0.001, r=0.25), 0.3)

    def _generate_music(self):
        """Generate procedural music tracks for menu and gameplay."""
        self._generate_menu_music()
        self._generate_game_music()
        self.music = {'menu': self.menu_music, 'game': self.game_music}
        self._generate_district_music()

    MENU_BEAT_S = 0.575             # four to a bar, and ten bars to the menu's visions (visions.LOOP_S): each changes on a bar
    MENU_MUSIC_S = 80 * MENU_BEAT_S # twice round them, the second time with an answer over the tune

    def _generate_menu_music(self):
        """The menu's: a place with something in it.  A low hum, a clock, a short cold tune that will not settle, steel
        dropped somewhere off, and a heart that quickens as the Phantom comes near (Aman, 1 January, in
        place of a synthwave score).  Every sound begins at once and ends clean, with little room round it: the first
        one had soft edges and a 4 s echo, and was a blur.  All of it is laid round the loop, so it has no seam."""
        sr, n = 44100, int(44100 * self.MENU_MUSIC_S)
        t, rng = np.arange(n) / sr, np.random.default_rng(11)
        whole = lambda f: round(f * self.MENU_MUSIC_S) / self.MENU_MUSIC_S       # noqa: E731 -- a pitch that meets itself
        turn = lambda f, at=0.0: np.sin(2 * np.pi * whole(f) * t + at)            # noqa: E731
        freqs = np.fft.rfftfreq(n, 1 / sr)
        below = lambda hz: 1 / (1 + (np.maximum(freqs, 1) / hz) ** 4)             # noqa: E731
        hiss = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) * (1 - below(1500)) * below(11000), n)
        hiss /= np.abs(hiss).max()

        def lay(track, at, sound):
            np.add.at(track, (int(at * sr) + np.arange(len(sound))) % n, sound)

        def span(lasts):
            return np.arange(int(sr * lasts)) / sr
        # the hum: clean tones and no air in it, so what is struck stands on nothing
        slow = 0.5 + 0.5 * turn(1 / 11.5, -1.2)
        dry = (0.026 * turn(41.2) + 0.044 * turn(82.4) * (0.7 + 0.3 * slow) + 0.018 * turn(82.9, 2)
               + 0.022 * turn(123.5, 2) * slow + 0.008 * turn(247.2) * (1 - slow))
        struck, slam = np.zeros(n), np.zeros(n)

        def note(hz, loud, lasts=1.7):
            """A cold key struck hard: every harmonic at once, the top of them gone in a moment."""
            at = span(lasts)
            tone = sum(k ** -0.75 * np.sin(2 * np.pi * hz * k * (1 + 0.0004 * k * k) * at) * np.exp(-at * (1.6 + 1.5 * k * hz / 330)) for k in range(1, 23))
            knock = hiss[:len(at)] * np.exp(-at * 420) * 3.0
            return loud * (tone + knock) * np.minimum(1, at / 0.0006) * np.minimum(1, (lasts - at) / 0.05)

        def steel(hz, loud, lasts=1.1):
            """Something dropped, a long way down."""
            at = span(lasts)
            ring = sum(a * np.sin(2 * np.pi * hz * k * at + k) * np.exp(-at * d)
                       for k, a, d in ((1, .8, 6), (2.32, 1, 7), (3.87, .8, 9), (5.13, .7, 11), (7.41, .5, 15), (9.9, .35, 20)))
            return loud * (ring + 1.6 * hiss[:len(at)] * np.exp(-at * 260)) * np.minimum(1, at / 0.0005)

        def tick(loud, high):
            at = span(0.05)
            return loud * (np.sin(2 * np.pi * (2300 if high else 1700) * at) + 0.7 * hiss[:len(at)]) * np.exp(-at * 190) * np.minimum(1, at / 0.0003)
        # One tune and one beat.  The first had each thing keep its own time, and was "a mash of random beats" (Aman)
        beat = self.MENU_BEAT_S
        # ...an octave under where it was first put (Aman: "deepen the music").  Every note keeps the harmonics over it,
        # so it is heard as deep on speakers that cannot play that low
        e, f, bb, b = 164.81, 174.61, 116.54, 123.47
        for turn_ in range(2):
            def at(bar, count):
                """When *count* (1 to 4, and 2.5 is between two of them) of a bar is, this time round."""
                return ((turn_ * 10 + bar - 1) * 4 + count - 1) * beat      # noqa: B023 -- used only within this turn
            # The tune: E, F leaning on it, E again, and a fall -- to B, where it rests, or to B flat, where it cannot
            tune = ((1, 1, e, .095), (1, 2.5, f, .080), (1, 3, e, .070), (2, 1, b, .090),               # eyes in the dark
                    (3, 1, e, .095), (3, 2.5, f, .080), (3, 3, e, .070), (4, 1, bb, .095),              # the droid looks back
                    (5, 1, bb, .100), (5, 2.5, b, .080), (5, 3, bb, .075), (6, 1, e / 2, .105),         # the Phantom, nearer: the tune, low
                    (7, 1, e, .090), (7, 2.5, f, .095), (7, 3, e, .080), (7, 4, f, .080),               # the last: it does not stop for breath
                    (8, 1, e, .095), (8, 2, f, .085), (8, 3, e, .085), (8, 4, f, .085),
                    (9, 1, e, .100), (9, 1.5, f, .070), (9, 2, e, .080), (9, 2.5, f, .075), (9, 3, e, .090), (9, 3.5, f, .080), (9, 4, e, .090), (9, 4.5, f, .085),
                    (10, 1, e / 2, .120))                                                               # and is gone
            for bar, count, hz, loud in tune:
                lay(struck, at(bar, count), note(hz, loud * 1.15, 2.2))
                if turn_ and bar in (1, 3, 5):                  # the answer: an octave up, a beat behind
                    lay(struck, at(bar, count) + beat, note(hz * 2, loud * .30, 1.1))
            # its eyes, as they open: two keys that fight, struck high together
            for bar, count in ((1, 2), (7, 3.5)):
                for hz in (e * 2, f * 2):
                    lay(struck, at(bar, count), note(hz, .050, 1.1))
            for bar in (2, 4, 6):                               # steel, always in the same place: the last beat of a pair of bars
                lay(struck, at(bar, 4), steel(e * 2, .032))
            for bar in range(1, 11):
                # the clock: on every beat, and between them too in the last; alone in the dark at the end
                for half in range(8):
                    if half % 2 == 0 or 7 <= bar <= 9:
                        lay(dry, at(bar, 1 + half / 2), tick(.030 if half == 0 else .018 if half % 2 == 0 else .012, half == 0))
                # the heart, under the clock and never off it: once a bar, then twice, then on every beat; and it stops dead
                for count in {1: (1,), 2: (1, 3), 3: (1, 2, 3, 4)}[1 if bar < 4 else 2 if bar < 7 else 3] if bar < 10 else ():
                    near = max(0.0, min(1.0, (bar - 2) / 6))
                    for off, k in ((0.0, 1.0), (beat / 2, 0.55)):
                        one = span(0.22)
                        thump = np.tanh(2.6 * np.sin(2 * np.pi * (50 * one + 2.6 * (1 - np.exp(-one * 48))))) * np.exp(-one * 21)
                        lay(dry, at(bar, count) + off, (0.09 + 0.15 * near) * k * (thump + 0.25 * hiss[:len(one)] * np.exp(-one * 300)) * np.minimum(1, one / 0.001))
            # breath drawn in over the bar before it comes at you, and cut off on the beat it does
            for bar, loud in ((5, .050), (7, .080), (10, .130)):
                up = np.linspace(0, 1, int(sr * 3 * beat))
                lay(dry, at(bar, 1) - 3 * beat, loud * hiss[sr:sr + len(up)] * up ** 3 * np.minimum(1, (1 - up) * 3 * beat / 0.004))
            # its hands shut on the droid (visions.SHUT_S), and that is the last of the heart: one blow, and the clamp of them
            one = span(1.1)
            blow = np.tanh(3.0 * np.sin(2 * np.pi * (38 * one + 3.4 * (1 - np.exp(-one * 30))))) * np.exp(-one * 4.6)
            crack = hiss[:len(one)] * np.exp(-one * 55)
            lay(slam, at(10, 1), (0.38 * blow + 0.40 * crack) * np.minimum(1, one / 0.0008))
            lay(struck, at(10, 1), steel(e, .085, 0.9))
        # a hard, empty room: a few answers off its walls, short, and with none of the low end in them
        answers = np.zeros(n)
        wall = span(1.3)
        answers[:len(wall)] = rng.standard_normal(len(wall)) * np.exp(-wall * 5.2) * 0.25
        for at, k in ((0.031, 1.0), (0.053, -0.7), (0.083, 0.55), (0.127, -0.4)):
            answers[int(at * sr)] += 6 * k
        tail = np.fft.irfft(np.fft.rfft(struck) * np.fft.rfft(answers) * (1 - below(380)) * below(7000), n)
        mix = dry + struck + tail * (0.20 * np.abs(struck).max() / np.abs(tail).max())
        mix -= mix.mean()
        # Its strikes are all peak: its level between them is under the chase's.  The blow stands over the tune and does
        # not turn it down; only the moment round it is held to what every track is (tests/test_audio.py)
        mix = _limit((mix + slam) * 0.5 / np.abs(mix).max(), 0.54)
        pcm = (mix * 32767).astype(np.int16)
        self.menu_music = pygame.sndarray.make_sound(np.column_stack((pcm, pcm)))

    def _generate_game_music(self):
        """The chase: 150 BPM, the Misirlou scale, four-on-the-floor -- arranged, not looped.

        It was one 8-bar phrase, 12.8 s, played fifteen times over an average run.  It is
        CHASE_BARS long now, in four phrases (see chase_phrase): the groove, a variation on
        it, a breakdown that drops to half time and builds back with a roll and a riser, and
        the groove again an octave wider, turning back into the top with a fill.  The same
        instruments, key and chords throughout, so every district's layer still sits on it.
        """
        sr, bpm = 44100, 150
        beat = 60.0 / bpm
        bar = beat * 4
        n = int(round(sr * bar * CHASE_BARS))
        mix = np.zeros(n + int(sr * LOOP_TAIL_S))
        rng = np.random.default_rng(150)        # its own noise, so its length moves no other sound's

        def at(bar_i, beats=0.0):
            return int(round((bar_i * 4 + beats) * beat * sr))

        def put(pos, wave):
            mix[pos:pos + len(wave)] += wave

        # Phrygian dominant from E (the Misirlou scale): E4 F4 G#4 A4 B4 C5 D5 E5
        SCALE = [329.63, 349.23, 415.30, 440.00, 493.88, 523.25, 587.33, 659.25]
        BASS = [82.41, 87.31, 110.00, 123.47]           # a chord every 2 bars: Em, F, Am, B
        STAB_CHORDS = [(164.81, 207.65, 246.94), (87.31, 110.00, 130.81),
                       (110.00, 138.59, 164.81), (123.47, 146.83, 185.00)]
        RIFFS = (
            (0, 1, 2, 3, 4, 5, 6, 7, 7, 6, 5, 4, 3, 2, 1, 0),      # up the scale and down
            (0, 7, 0, 7, 0, 5, 3, 1, 2, 3, 4, 5, 7, 5, 3, 0),      # octave jumps
            (0, 0, 7, 0, 6, 0, 5, 0, 4, 0, 3, 0, 2, 1, 0, 1),      # picked against the root
            (2, 1, 0, 1, 2, 3, 4, 3, 5, 4, 3, 2, 1, 2, 0, 7),      # turning round the third
        )
        sixteenth = beat / 4
        for b in range(CHASE_BARS):
            ph = chase_phrase(b)
            chord = (b // 2) % 4
            # ═══ RIFF: 16ths; sparse in the drop, swelling back through the build ═══
            pattern = None if ph == 'drop' and b % 8 < 2 else RIFFS[(2 if ph == 'B' else 0) + b % 2]
            gain = 0.35 + 0.65 * (b % 4) / 3 if ph == 'build' else 0.7 if ph == 'drop' else 1.0
            for ni in range(16) if pattern else ():
                if ph == 'drop' and ni % 4:
                    continue                                    # only on the beat, in the drop
                length = sixteenth * 0.75
                t = np.arange(int(sr * length)) / sr
                env = (np.exp(-t * 16) * 0.85 + 0.15) * np.clip((1 - t / length) * 3, 0, 1)
                for mult, g in ((1, 1.0), (2, 0.5)) if ph == 'D' else ((1, 1.0),):    # D: an octave wider
                    f = SCALE[pattern[ni]] * mult
                    tone = (np.sin(2 * np.pi * f * t) * 0.6 + np.sin(4 * np.pi * f * t) * 0.2
                            + np.sin(6 * np.pi * f * t) * 0.08)
                    put(at(b, ni / 4), tone * env * 0.26 * gain * g)
            # ═══ BASS: driving 8ths; one held note a bar under the drop ═══
            bf = BASS[chord]
            if ph == 'drop':
                t = np.arange(int(sr * bar)) / sr
                env = np.exp(-t * 0.9) * np.minimum(1, t / 0.01) * np.minimum(1, (bar - t) / 0.05)
                put(at(b), (np.sin(2 * np.pi * bf * t) * 0.45 + np.sin(4 * np.pi * bf * t) * 0.12) * env)
            else:
                for e in range(8):
                    t = np.arange(int(sr * beat / 2 * 0.8)) / sr
                    env = np.exp(-t * 8)
                    put(at(b, e / 2), (np.sin(2 * np.pi * bf * t) * 0.60
                                       + np.sin(4 * np.pi * bf * t) * 0.24) * env)
            # ═══ CHORD STABS: every other bar in the groove, every bar where it lifts ═══
            if ph in ('B', 'D') or (ph == 'A' and b % 2 == 0):
                for beat_i in (0, 2):
                    t = np.arange(int(sr * 0.15)) / sr
                    stab = sum(np.sin(2 * np.pi * cf * t) + np.sin(4 * np.pi * cf * t) * 0.3
                               for cf in STAB_CHORDS[chord])
                    put(at(b, beat_i), stab * np.exp(-t * 18) * 0.12)
            # ═══ KICK: four on the floor; half time in the drop ═══
            for beat_i in ((0, 2) if ph == 'drop' else (0, 1, 2, 3)):
                t = np.arange(int(sr * 0.1)) / sr
                put(at(b, beat_i), np.sin(2 * np.pi * np.cumsum(np.linspace(180, 35, len(t)) / sr))
                    * np.exp(-t * 25) * 0.60)
            # ═══ SNARE: the backbeat; rolling into the peak, and a fill back into the top ═══
            if ph == 'drop':
                hits = [(2, 0.32)]
            elif b == 2 * 8 + 7:                                  # the build's last bar: a 16th roll
                hits = [(i / 4, 0.10 + 0.22 * i / 15) for i in range(16)]
            elif b == 2 * 8 + 6:
                hits = [(i / 2, 0.14 + 0.08 * i / 7) for i in range(8)]
            elif b == CHASE_BARS - 1:
                hits = [(1, 0.32), (2, 0.2), (2.5, 0.22), (3, 0.24), (3.25, 0.26), (3.5, 0.28), (3.75, 0.3)]
            else:
                hits = [(1, 0.32), (3, 0.32)]
            for beats, g in hits:
                t = np.arange(int(sr * 0.08)) / sr
                snare = np.sin(2 * np.pi * 250 * t) * 0.4 + rng.uniform(-1, 1, len(t)) * 0.6
                put(at(b, beats), snare * np.exp(-t * 35) * g)
            # ═══ HI-HATS: driving 16ths; open 8ths in the drop ═══
            drop = ph == 'drop'
            for i in range(0, 16, 2 if drop else 1):
                hl = int(sr * (0.06 if drop else 0.025))
                accent = (0.16 if i % 4 == 0 else 0.08) * (0.7 if drop else 1.0)
                hh = rng.uniform(-1, 1, hl) * np.exp(-np.linspace(0, 1, hl) * (12 if drop else 30))
                put(at(b, i / 4), hh * accent)
            if ph == 'D':                                       # the peak: open hats on the off-beats
                for beat_i in range(4):
                    hl = int(sr * 0.11)
                    oh = np.diff(rng.uniform(-1, 1, hl), prepend=0.0) * np.exp(-np.linspace(0, 1, hl) * 9)
                    put(at(b, beat_i + 0.5), oh * 0.11)

        # ═══ The riser over the build, and a crash where each section lands ═══
        start, end = at(20), at(24)
        bright = np.diff(rng.uniform(-1, 1, end - start), prepend=0.0)     # differenced: tilted bright
        mix[start:end] += bright * np.linspace(0, 1, end - start) ** 2.5 * 0.09
        for b, g in ((0, 0.14), (8, 0.09), (24, 0.16)):
            t = np.arange(int(sr * 1.4)) / sr
            put(at(b), np.diff(rng.uniform(-1, 1, len(t)), prepend=0.0) * np.exp(-t * 3.2) * g)

        mix = _fold_loop(mix, n)
        self._chase = mix.copy()        # each district's track lays its layer over this

        # One gain for the chase and every district track built from it, so a district
        # layer reads as something laid ON the chase rather than the whole track being
        # re-levelled around it -- which would flatten the difference between them.
        # Its drums are nearly all peak, so levelled to the menu's peak it sat ~4 dB quieter and
        # PLAY turned the music down.  The hits are held under a ceiling first, every track on
        # the same one, and the whole lifted back to the peak: louder, with no less headroom.
        self._chase_ceiling = float(np.abs(mix).max()) * CHASE_CEILING
        mix = _limit(mix, self._chase_ceiling)
        # held hits leave a dense wave, and the Ogg encoder overshoots one by a few per cent
        self._music_gain = MUSIC_PEAK * 0.97 / (float(np.abs(mix).max()) or 1.0)
        s = _level(mix, MUSIC_PEAK, self._music_gain)
        self.game_music = pygame.sndarray.make_sound(np.column_stack((s, s)))

    def _generate_district_music(self):
        """The chase track with a layer for each district, same tempo and length.

        Each is a whole track rather than a layer played alongside, so nothing
        can drift out of step: entering a district crossfades to its track.  The
        layer comes forward in the breakdown, where the chase thins out: that is
        where a district sounds most like itself.
        """
        sr, beat = 44100, 60.0 / 150
        bar = beat * 4
        n = len(self._chase)
        size = n + int(sr * LOOP_TAIL_S)
        CHORDS = [(164.81, 207.65, 246.94), (174.61, 220.00, 261.63),
                  (220.00, 277.18, 329.63), (246.94, 293.66, 369.99)]    # Em, F, Am, B
        ROOTS = [82.41, 87.31, 110.00, 123.47]

        def note(length_s, decay):
            t = np.linspace(0, length_s, int(sr * length_s), False)
            return t, np.exp(-t * decay)

        def add(layer, pos, wave):
            end = min(size, pos + len(wave))
            if pos < end:
                layer[pos:end] += wave[:end - pos]

        def section(bar_i):
            return (bar_i // 2) % 4

        def forward(bar_i):
            return 1.5 if chase_phrase(bar_i) == 'drop' else 1.0

        stacks = np.zeros(size)       # a bright arpeggio climbing the chord, in eighths
        for i in range(CHASE_BARS * 8):
            chord = CHORDS[section(i // 8)]
            freq = chord[[0, 1, 2, 1][i % 4]] * 4
            t, env = note(beat / 2 * 0.9, 9)
            wave = (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(4 * np.pi * freq * t)) * env
            add(stacks, int(i * beat / 2 * sr), wave * 0.11 * forward(i // 8))

        foundry = np.zeros(size)      # metal struck on the off-beats, over a growling drone
        rng = np.random.default_rng(7)     # its own noise: the boot sounds' stream stays as it was
        for i in range(CHASE_BARS * 4):
            t, env = note(0.18, 28)
            hit = sum(np.sin(2 * np.pi * f * t) for f in (1250, 1790, 2630)) / 3
            hit = (hit + rng.uniform(-1, 1, len(t)) * 0.4) * env
            add(foundry, int((i + 0.5) * beat * sr), hit * 0.16 * forward(i // 4))
        for b in range(CHASE_BARS):
            t = np.linspace(0, bar, int(bar * sr), False)
            edges = np.minimum(1, t / 0.005) * np.minimum(1, (bar - t) / 0.005)    # no click at the bar line
            drone = np.tanh(3 * np.sin(2 * np.pi * ROOTS[section(b)] * t)) * edges * 0.07
            add(foundry, int(b * bar * sr), drone * forward(b))

        skyway = np.zeros(size)       # an airy pad an octave up, swelling each chord
        for s_i in range(CHASE_BARS // 2):
            length = 2 * bar
            t = np.linspace(0, length, int(length * sr), False)
            env = np.minimum(1, t / 0.6) * np.minimum(1, (length - t) / 0.6)
            pad = sum(np.sin(2 * np.pi * f * 2 * t) + np.sin(2 * np.pi * f * 2.006 * t)
                      for f in CHORDS[s_i % 4])
            pad *= env * (0.8 + 0.2 * np.sin(2 * np.pi * 0.5 * t))
            add(skyway, int(s_i * length * sr), pad * 0.035 * forward(2 * s_i))

        blackout = np.zeros(size)     # a sub boom on each bar, and a lone ping every two
        for b in range(CHASE_BARS):
            t, env = note(0.7, 5)
            sweep = np.linspace(58, 34, len(t))
            add(blackout, int(b * bar * sr), np.sin(2 * np.pi * np.cumsum(sweep / sr)) * env * 0.42)
            if b % 2 == 1:
                t, env = note(1.2, 3)
                add(blackout, int((b + 0.5) * bar * sr),
                    np.sin(2 * np.pi * 1318.5 * t) * env * 0.05 * forward(b))

        # Tension: played under every chase track, its volume following how close the
        # Phantom is.  A driving low pulse on sixteenths and a trembling high fifth.
        # TENSION_BARS long, which divides the chase exactly, so the two stay in step
        # for good without the layer costing a chase's length of memory.
        tn = int(round(sr * bar * TENSION_BARS))
        tension = np.zeros(tn + int(sr * LOOP_TAIL_S))
        sixteenth = beat / 4
        for i in range(TENSION_BARS * 16):
            t, env = note(sixteenth * 0.8, 14)
            root = ROOTS[section(i // 16)] / 2
            pulse = np.tanh(2.5 * np.sin(2 * np.pi * root * t)) * env
            p = int(i * sixteenth * sr)
            tension[p:p + len(pulse)] += pulse * (0.34 if i % 4 == 0 else 0.22)
        tension = _fold_loop(tension, tn)
        tt = np.arange(tn) / sr
        loop_s = tn / sr

        def whole(f):                   # a tone that fits the loop in whole cycles meets itself at the seam
            return round(f * loop_s) / loop_s

        tremolo = 0.5 + 0.5 * np.sin(2 * np.pi * whole(8) * tt)
        swell = 0.6 + 0.4 * np.sin(2 * np.pi * tt / (2 * bar))
        tension += ((np.sin(2 * np.pi * whole(659.25) * tt) + np.sin(2 * np.pi * whole(987.77) * tt))
                    * tremolo * swell * 0.035)
        s = _level(tension, TENSION_PEAK)
        self.music['tension'] = pygame.sndarray.make_sound(np.column_stack((s, s)))

        for name, layer in (('game_stacks', stacks), ('game_foundry', foundry),
                            ('game_skyway', skyway), ('game_blackout', blackout)):
            mix = _limit(self._chase * 0.9 + _fold_loop(layer, n), self._chase_ceiling)
            s = _level(mix, MUSIC_PEAK, self._music_gain)
            self.music[name] = pygame.sndarray.make_sound(np.column_stack((s, s)))

    def play_music(self, track='menu', fade_ms=0):
        """Start looping a track from MUSIC_NAMES; with *fade_ms*, crossfade from the last one.

        The track asked for is remembered even while the sound is off, because that is
        what unmuting has to play.  A game started with the sound off had never been
        told one, so M turned the music off and could never turn it back on.
        """
        self._current_track = track
        self.began = None
        if not self.enabled: return
        snd = self.music.get(track) or (self.menu_music if track == 'menu' else self.game_music)
        if not snd:
            return
        fading = None
        if fade_ms and self.music_channel:
            fading = self.music_channel
            fading.fadeout(fade_ms)
            self.music_channel = None
        else:
            self.stop_music(forget=False)
        slot = next((c for c in self._music_slots if c is not fading), None)
        if slot is not None:
            slot.play(snd, loops=-1, fade_ms=fade_ms)
            self.music_channel = slot
        else:                                   # no mixer of our own: as it comes
            self.music_channel = snd.play(loops=-1, fade_ms=fade_ms)
        self.began = pygame.time.get_ticks() / 1000     # when it did: the menu's visions keep time by it
        # The tension layer starts with every chase track, in step with it
        if self.tension_channel:
            self.tension_channel.stop()
            self.tension_channel = None
        layer = self.music.get('tension')
        if track.startswith('game') and layer:
            if self._tension_slot is not None:
                self._tension_slot.play(layer, loops=-1)
                self.tension_channel = self._tension_slot
            else:
                self.tension_channel = layer.play(loops=-1)
            if self.tension_channel:
                self.tension_channel.set_volume(self.tension)

    def stop_music(self, forget=True):
        """Stop background music.

        *forget* drops the track unmuting would come back to, which is what stopping
        means.  Changing track and muting both pass False: they are on their way back.
        """
        if self.music_channel:
            self.music_channel.stop()
            self.music_channel = None
        if self.tension_channel:
            self.tension_channel.stop()
            self.tension_channel = None
        if forget:
            self._current_track = None

    def set_tension(self, level):
        """How loud the tension layer plays, 0 to 1 (the music volume applies on top)."""
        self.tension = max(0.0, min(1.0, level))
        if self.tension_channel:
            self.tension_channel.set_volume(self.tension)

    def _pick(self, name, step):
        """Which sample *name* is this time: the coin's *step* up its scale (held at the top), or
        for an effect with more than one take, any but the one heard last."""
        takes = self.variants.get(name)
        if not takes:
            return self.sounds[name]
        if name not in SFX_TAKES:
            return takes[max(0, min(int(step or 0), len(takes) - 1))]
        take = self._rng.choice([t for t in takes if t is not self._last_take.get(name)])
        self._last_take[name] = take
        return take

    def play(self, name, step=None):
        if not (self.enabled and name in self.sounds):
            return
        self._pick(name, step).play()
        if name in DUCKERS:
            self._duck_hold = DUCK_HOLD_S
            self._set_duck(DUCK_GAIN)

    def _music_sounds(self):
        return {snd for snd in (*self.music.values(), self.menu_music, self.game_music) if snd}

    def _set_duck(self, gain):
        self._duck = gain
        for snd in self._music_sounds():
            snd.set_volume(self.music_volume * gain)

    def breathe(self, dt):
        """*dt* seconds have passed: the music held down under a hit comes back up.  Called from
        the frame on every screen, so nothing that ends a run leaves the track turned down."""
        if self._duck >= 1.0:
            return
        if self._duck_hold > 0:
            self._duck_hold -= dt
            if self._duck_hold > 0:
                return
            dt, self._duck_hold = -self._duck_hold, 0.0
        self._set_duck(min(1.0, self._duck + (1 - DUCK_GAIN) * dt / DUCK_RELEASE_S))

    def set_volumes(self, music, effects):
        """Music and sound-effect volume, each 0..1."""
        self.music_volume, self.sfx_volume = music, effects
        for snd in {*self.sounds.values(), *(t for takes in self.variants.values() for t in takes)}:
            snd.set_volume(effects)
        for snd in self._music_sounds():
            snd.set_volume(music * self._duck)

    def toggle(self):
        self.enabled = not self.enabled
        if not self.enabled:
            self.stop_music(forget=False)      # muting means come back to this track
        elif self._current_track:
            self.play_music(self._current_track)
