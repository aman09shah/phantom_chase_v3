"""Sound effects and music: loaded from the baked OGG files, synthesised when any is missing."""

import os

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

# Audio baked from the synthesis below by tools/bake_audio.py. Loading the files is
# faster than synthesising at start-up, and needs no numpy. If any file is missing
# the game synthesises instead.
AUDIO_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'audio')
SFX_NAMES = ('jump', 'land', 'coin', 'shoot', 'damage', 'enemy_hit', 'dash', 'level_up', 'death',
             'click', 'powerup', 'double_jump', 'beep_high', 'beep_go', 'static_click', 'stealth',
             'phantom_near', 'explosion', 'heartbeat', 'phantom_tell', 'perfect', 'launch',
             'phantom_charge')
# The chase track, and the chase with each district's layer over it
MUSIC_NAMES = ('menu', 'game', 'game_stacks', 'game_foundry', 'game_skyway', 'game_blackout', 'tension')
BOOT_SOUND_NAMES = ('boot_beep', 'ok_beep', 'warning', 'hum', 'glitch', 'alarm', 'crackle',
                    'flash_hit', 'run_impact', 'error_beep')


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
        self.menu_music = None
        self.game_music = None
        self.music = {}         # every track by name (MUSIC_NAMES)
        self.music_channel = None
        self.tension_channel = None     # the layer that rises as the Phantom closes in
        self.tension = 0.0
        self._current_track = None
        self.available = True
        self.music_volume = self.sfx_volume = 1.0
        self.source = None      # 'baked' or 'synthesised'
        try:
            sfx = load_baked_sounds(audio_dir and os.path.join(audio_dir, 'sfx'), SFX_NAMES)
            music = load_baked_sounds(audio_dir and os.path.join(audio_dir, 'music'), MUSIC_NAMES)
            if sfx is not None and music is not None:
                self.sounds = sfx
                self.music = music
                self.menu_music, self.game_music = music['menu'], music['game']
                self.source = 'baked'
            else:
                self._gen()
                self._generate_music()
                self.source = 'synthesised'
        except Exception:  # noqa: BLE001  (a broken audio device must never stop the game)
            self.enabled = False
            self.available = False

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

    def _gen(self):
        sr = 44100
        n = int(sr*0.12); f = np.linspace(400,900,n)
        self.sounds['jump'] = self._mk(np.sin(2*np.pi*np.cumsum(f/sr))*self._ev(n))
        n = int(sr*0.08); t = np.linspace(0,0.08,n,False)
        self.sounds['land'] = self._mk(np.sin(2*np.pi*80*t)*self._ev(n,r=0.06), 0.15)
        n = int(sr*0.18); h = n//2; t = np.linspace(0,0.18,n,False); w = np.zeros(n)
        w[:h] = np.sin(2*np.pi*880*t[:h]); w[h:] = np.sin(2*np.pi*1320*t[h:])
        self.sounds['coin'] = self._mk(w*self._ev(n), 0.2)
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

    def _generate_music(self):
        """Generate procedural music tracks for menu and gameplay."""
        self._generate_menu_music()
        self._generate_game_music()
        self.music = {'menu': self.menu_music, 'game': self.game_music}
        self._generate_district_music()

    def _generate_menu_music(self):
        """Ambient synthwave loop for menu screens (~16 seconds)."""
        sr = 44100
        bpm = 120
        beat = 60.0 / bpm
        bar = beat * 4
        total_bars = 8
        total_len = int(sr * bar * total_bars)
        bar_samples = int(sr * bar)

        chords = [
            (110.00, 130.81, 164.81),   # Am
            (87.31,  110.00, 130.81),   # F
            (130.81, 164.81, 196.00),   # C
            (98.00,  123.47, 146.83),   # G
        ]
        bass_roots = [55.0, 43.65, 65.41, 49.0]
        mix = np.zeros(total_len)

        for ci in range(4):
            s0 = ci * 2 * bar_samples
            s1 = min(s0 + 2 * bar_samples, total_len)
            slen = s1 - s0
            seg_t = np.linspace(0, 2 * bar, slen, False)
            root, third, fifth = chords[ci]
            bass_f = bass_roots[ci]

            bass = np.sin(2 * np.pi * bass_f * seg_t) * 0.50
            bass += np.sin(2 * np.pi * bass_f * 2 * seg_t) * 0.16
            pad = np.zeros(slen)
            for note in (root, third, fifth):
                for detune in (-0.4, 0.0, 0.4):
                    f = note + detune
                    pad += np.sin(2 * np.pi * f * seg_t) * 0.06
                    pad += np.sin(2 * np.pi * f * 2 * seg_t) * 0.03
            arp_notes = [root * 2, third * 2, fifth * 2, root * 4]
            sixteenth = beat / 4
            arp = np.zeros(slen)
            for i in range(int(2 * bar / sixteenth)):
                a_s = int(i * sixteenth * sr)
                a_e = min(a_s + int(sixteenth * sr * 0.7), slen)
                if a_s >= slen: break
                note = arp_notes[i % len(arp_notes)]
                a_len = a_e - a_s
                a_t = np.linspace(0, sixteenth * 0.7, a_len, False)
                arp[a_s:a_e] += np.sin(2 * np.pi * note * a_t) * np.exp(-a_t * 14) * 0.20
            mix[s0:s1] += bass + pad + arp

        kick_interval = int(beat * sr)
        for i in range(total_bars * 4):
            pos = i * kick_interval
            k_len = min(int(sr * 0.12), total_len - pos)
            if k_len <= 0: break
            kt = np.linspace(0, 0.12, k_len, False)
            kick = np.sin(2 * np.pi * np.cumsum(np.linspace(160, 38, k_len) / sr)) * np.exp(-kt * 28) * 0.44
            mix[pos:pos + k_len] += kick

        eighth = int(beat * sr // 2)
        for i in range(total_bars * 8):
            pos = i * eighth
            hh_len = min(int(sr * 0.035), total_len - pos)
            if hh_len <= 0: break
            hh = np.random.uniform(-1, 1, hh_len) * np.exp(-np.linspace(0, 1, hh_len) * 22) * 0.10
            mix[pos:pos + hh_len] += hh

        for i in range(total_bars):
            for bo in (1, 3):
                pos = int((i * 4 + bo) * beat * sr)
                sn_len = min(int(sr * 0.1), total_len - pos)
                if sn_len <= 0: break
                sn_t = np.linspace(0, 0.1, sn_len, False)
                snare = (np.sin(2 * np.pi * 200 * sn_t) * 0.5 + np.random.uniform(-1, 1, sn_len) * 0.5)
                mix[pos:pos + sn_len] += snare * np.exp(-sn_t * 30) * 0.20

        fade = int(sr * 0.15)
        mix[:fade] *= np.linspace(0, 1, fade)
        mix[-fade:] *= np.linspace(1, 0, fade)
        s = _level(mix, MUSIC_PEAK)
        self.menu_music = pygame.sndarray.make_sound(np.column_stack((s, s)))

    def _generate_game_music(self):
        """High-energy chase track — Pump-It / Misirlou inspired.

        150 BPM, Phrygian dominant scale riffs, heavy four-on-the-floor
        kicks, driving 16th hi-hats, aggressive bass, and synth stabs.
        ~12 seconds seamless loop.
        """
        sr = 44100
        bpm = 150
        beat = 60.0 / bpm           # 0.4s per beat
        bar = beat * 4              # 1.6s per bar
        total_bars = 8              # ~12.8 seconds
        total_len = int(sr * bar * total_bars)
        bar_samples = int(sr * bar)

        # Phrygian dominant scale from E  (the Misirlou scale)
        # E4, F4, G#4, A4, B4, C5, D5, E5
        SCALE = [329.63, 349.23, 415.30, 440.00, 493.88, 523.25, 587.33, 659.25]
        # Bass roots for 4 chord sections (2 bars each): Em, F, Am, Bdim
        BASS = [82.41, 87.31, 110.00, 123.47]
        # Chord tones for stabs
        STAB_CHORDS = [
            (164.81, 207.65, 246.94),   # Em: E3, G#3, B3
            (87.31, 110.00, 130.81),    # F:  F2, A2, C3
            (110.00, 138.59, 164.81),   # Am: A2, C#3, E3
            (123.47, 146.83, 185.00),   # B:  B2, D3, F#3
        ]

        mix = np.zeros(total_len)

        # ═══ RAPID MISIRLOU-STYLE RIFF ═══
        # Pattern: fast 16th-note runs up and down the scale
        sixteenth = beat / 4
        # Riff patterns (scale indices) — 16 notes per bar repeating
        riff_pattern = [
            0, 1, 2, 3, 4, 5, 6, 7,    # ascending run
            7, 6, 5, 4, 3, 2, 1, 0,    # descending run
        ]
        riff_pattern2 = [
            0, 7, 0, 7, 0, 5, 3, 1,    # octave jumps
            2, 3, 4, 5, 7, 5, 3, 0,    # mixed
        ]
        for bar_i in range(total_bars):
            pattern = riff_pattern if bar_i % 2 == 0 else riff_pattern2
            for ni in range(16):
                pos = int((bar_i * 16 + ni) * sixteenth * sr)
                n_len = min(int(sixteenth * sr * 0.75), total_len - pos)
                if n_len <= 0: break
                freq = SCALE[pattern[ni]]
                n_t = np.linspace(0, sixteenth * 0.75, n_len, False)
                # Sharp attack, quick decay for that staccato energy
                env = np.exp(-n_t * 16) * 0.85 + 0.15
                env *= np.clip(np.linspace(1, 0, n_len) * 3, 0, 1)  # fade tail
                # Main tone + slight overdrive harmonics
                tone = np.sin(2 * np.pi * freq * n_t) * 0.6
                tone += np.sin(2 * np.pi * freq * 2 * n_t) * 0.2
                tone += np.sin(2 * np.pi * freq * 3 * n_t) * 0.08
                mix[pos:pos + n_len] += tone * env * 0.26

        # ═══ HEAVY BASS ═══
        for ci in range(4):
            s0 = ci * 2 * bar_samples
            s1 = min(s0 + 2 * bar_samples, total_len)
            slen = s1 - s0
            bf = BASS[ci]
            # Pulsing bass on 8th notes
            eighth_s = int(beat * sr / 2)
            bass_seg = np.zeros(slen)
            for i in range(int(2 * bar / (beat / 2))):
                bp = int(i * eighth_s)
                b_len = min(int(eighth_s * 0.8), slen - bp)
                if b_len <= 0: break
                b_t = np.linspace(0, beat / 2 * 0.8, b_len, False)
                b_env = np.exp(-b_t * 8)
                bass_seg[bp:bp + b_len] += np.sin(2 * np.pi * bf * b_t) * b_env * 0.60
                bass_seg[bp:bp + b_len] += np.sin(2 * np.pi * bf * 2 * b_t) * b_env * 0.24
            mix[s0:s1] += bass_seg

        # ═══ CHORD STABS (on beats 1 and 3 of every other bar) ═══
        for ci in range(4):
            for bar_off in range(2):
                bar_idx = ci * 2 + bar_off
                if bar_off % 2 == 1: continue  # stabs on even bars only
                for beat_i in (0, 2):
                    pos = int((bar_idx * 4 + beat_i) * beat * sr)
                    st_len = min(int(sr * 0.15), total_len - pos)
                    if st_len <= 0: break
                    st_t = np.linspace(0, 0.15, st_len, False)
                    stab = np.zeros(st_len)
                    for cf in STAB_CHORDS[ci]:
                        stab += np.sin(2 * np.pi * cf * st_t)
                        stab += np.sin(2 * np.pi * cf * 2 * st_t) * 0.3
                    stab *= np.exp(-st_t * 18) * 0.12
                    mix[pos:pos + st_len] += stab

        # ═══ FOUR-ON-THE-FLOOR KICK (heavy) ═══
        kick_interval = int(beat * sr)
        for i in range(total_bars * 4):
            pos = i * kick_interval
            k_len = min(int(sr * 0.1), total_len - pos)
            if k_len <= 0: break
            kt = np.linspace(0, 0.1, k_len, False)
            k_freq = np.linspace(180, 35, k_len)
            kick = np.sin(2 * np.pi * np.cumsum(k_freq / sr)) * np.exp(-kt * 25) * 0.60
            mix[pos:pos + k_len] += kick

        # ═══ SNARE (beats 2 and 4, punchy) ═══
        for i in range(total_bars):
            for bo in (1, 3):
                pos = int((i * 4 + bo) * beat * sr)
                sn_len = min(int(sr * 0.08), total_len - pos)
                if sn_len <= 0: break
                sn_t = np.linspace(0, 0.08, sn_len, False)
                snare = (np.sin(2 * np.pi * 250 * sn_t) * 0.4
                         + np.random.uniform(-1, 1, sn_len) * 0.6)
                snare *= np.exp(-sn_t * 35) * 0.32
                mix[pos:pos + sn_len] += snare

        # ═══ 16TH-NOTE HI-HATS (driving) ═══
        sixteenth_s = int(sixteenth * sr)
        for i in range(total_bars * 16):
            pos = i * sixteenth_s
            hh_len = min(int(sr * 0.025), total_len - pos)
            if hh_len <= 0: break
            # Accent pattern: louder on beats, softer on off-beats
            accent = 0.16 if i % 4 == 0 else 0.08
            hh = np.random.uniform(-1, 1, hh_len) * np.exp(-np.linspace(0, 1, hh_len) * 30) * accent
            mix[pos:pos + hh_len] += hh

        self._chase = mix.copy()        # each district's track lays its layer over this

        # ═══ Crossfade for seamless looping ═══
        fade = int(sr * 0.1)
        mix[:fade] *= np.linspace(0, 1, fade)
        mix[-fade:] *= np.linspace(1, 0, fade)

        # One gain for the chase and every district track built from it, so a district
        # layer reads as something laid ON the chase rather than the whole track being
        # re-levelled around it -- which would flatten the difference between them.
        self._music_gain = MUSIC_PEAK / (float(np.abs(mix).max()) or 1.0)
        s = _level(mix, MUSIC_PEAK, self._music_gain)
        self.game_music = pygame.sndarray.make_sound(np.column_stack((s, s)))

    def _generate_district_music(self):
        """The chase track with a layer for each district, same tempo and length.

        Each is a whole track rather than a layer played alongside, so nothing
        can drift out of step: entering a district crossfades to its track.
        """
        sr, beat = 44100, 60.0 / 150
        bar = beat * 4
        n = len(self._chase)
        CHORDS = [(164.81, 207.65, 246.94), (174.61, 220.00, 261.63),
                  (220.00, 277.18, 329.63), (246.94, 293.66, 369.99)]    # Em, F, Am, B
        ROOTS = [82.41, 87.31, 110.00, 123.47]

        def note(length_s, decay):
            t = np.linspace(0, length_s, int(sr * length_s), False)
            return t, np.exp(-t * decay)

        def add(layer, pos, wave):
            end = min(n, pos + len(wave))
            if pos < end:
                layer[pos:end] += wave[:end - pos]

        def section(bar_i):
            return (bar_i // 2) % 4

        stacks = np.zeros(n)          # a bright arpeggio climbing the chord, in eighths
        for i in range(8 * 8):
            chord = CHORDS[section(i // 8)]
            freq = chord[[0, 1, 2, 1][i % 4]] * 4
            t, env = note(beat / 2 * 0.9, 9)
            wave = (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(4 * np.pi * freq * t)) * env
            add(stacks, int(i * beat / 2 * sr), wave * 0.11)

        foundry = np.zeros(n)         # metal struck on the off-beats, over a growling drone
        rng = np.random.default_rng(7)     # its own noise: the boot sounds' stream stays as it was
        for i in range(8 * 4):
            t, env = note(0.18, 28)
            hit = sum(np.sin(2 * np.pi * f * t) for f in (1250, 1790, 2630)) / 3
            hit = (hit + rng.uniform(-1, 1, len(t)) * 0.4) * env
            add(foundry, int((i + 0.5) * beat * sr), hit * 0.16)
        for b in range(8):
            t = np.linspace(0, bar, int(bar * sr), False)
            drone = np.tanh(3 * np.sin(2 * np.pi * ROOTS[section(b)] * t)) * 0.07
            add(foundry, int(b * bar * sr), drone)

        skyway = np.zeros(n)          # an airy pad an octave up, swelling each chord
        for s_i in range(4):
            length = 2 * bar
            t = np.linspace(0, length, int(length * sr), False)
            env = np.minimum(1, t / 0.6) * np.minimum(1, (length - t) / 0.6)
            pad = sum(np.sin(2 * np.pi * f * 2 * t) + np.sin(2 * np.pi * f * 2.006 * t)
                      for f in CHORDS[s_i])
            pad *= env * (0.8 + 0.2 * np.sin(2 * np.pi * 0.5 * t))
            add(skyway, int(s_i * length * sr), pad * 0.035)

        blackout = np.zeros(n)        # a sub boom on each bar, and a lone ping every two
        for b in range(8):
            t, env = note(0.7, 5)
            sweep = np.linspace(58, 34, len(t))
            add(blackout, int(b * bar * sr), np.sin(2 * np.pi * np.cumsum(sweep / sr)) * env * 0.42)
            if b % 2 == 1:
                t, env = note(1.2, 3)
                add(blackout, int((b + 0.5) * bar * sr), np.sin(2 * np.pi * 1318.5 * t) * env * 0.05)

        # Tension: played under every chase track, its volume following how close the
        # Phantom is.  A driving low pulse on sixteenths and a trembling high fifth.
        # The same length as the chase, so the two stay in step for good.
        tension = np.zeros(n)
        sixteenth = beat / 4
        for i in range(8 * 16):
            t, env = note(sixteenth * 0.8, 14)
            root = ROOTS[section(i // 16)] / 2
            pulse = np.tanh(2.5 * np.sin(2 * np.pi * root * t)) * env
            add(tension, int(i * sixteenth * sr), pulse * (0.34 if i % 4 == 0 else 0.22))
        tt = np.arange(n) / sr
        tremolo = 0.5 + 0.5 * np.sin(2 * np.pi * 8 * tt)
        swell = 0.6 + 0.4 * np.sin(2 * np.pi * tt / (2 * bar))
        tension += (np.sin(2 * np.pi * 659.25 * tt) + np.sin(2 * np.pi * 987.77 * tt)) * tremolo * swell * 0.035
        edge = int(sr * 0.1)
        tension[:edge] *= np.linspace(0, 1, edge)
        tension[-edge:] *= np.linspace(1, 0, edge)
        s = _level(tension, TENSION_PEAK)
        self.music['tension'] = pygame.sndarray.make_sound(np.column_stack((s, s)))

        fade = int(sr * 0.1)
        for name, layer in (('game_stacks', stacks), ('game_foundry', foundry),
                            ('game_skyway', skyway), ('game_blackout', blackout)):
            mix = self._chase * 0.9 + layer
            mix[:fade] *= np.linspace(0, 1, fade)
            mix[-fade:] *= np.linspace(1, 0, fade)
            s = _level(mix, MUSIC_PEAK, self._music_gain)
            self.music[name] = pygame.sndarray.make_sound(np.column_stack((s, s)))

    def play_music(self, track='menu', fade_ms=0):
        """Start looping a track from MUSIC_NAMES; with *fade_ms*, crossfade from the last one.

        The track asked for is remembered even while the sound is off, because that is
        what unmuting has to play.  A game started with the sound off had never been
        told one, so M turned the music off and could never turn it back on.
        """
        self._current_track = track
        if not self.enabled: return
        snd = self.music.get(track) or (self.menu_music if track == 'menu' else self.game_music)
        if not snd:
            return
        if fade_ms and self.music_channel:
            self.music_channel.fadeout(fade_ms)
            self.music_channel = None
        else:
            self.stop_music(forget=False)
        self.music_channel = snd.play(loops=-1, fade_ms=fade_ms)
        # The tension layer starts with every chase track, in step with it
        if self.tension_channel:
            self.tension_channel.stop()
            self.tension_channel = None
        layer = self.music.get('tension')
        if track.startswith('game') and layer:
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

    def play(self, name):
        if self.enabled and name in self.sounds: self.sounds[name].play()

    def set_volumes(self, music, effects):
        """Music and sound-effect volume, each 0..1."""
        self.music_volume, self.sfx_volume = music, effects
        for snd in self.sounds.values():
            snd.set_volume(effects)
        for snd in {*self.music.values(), self.menu_music, self.game_music}:
            if snd:
                snd.set_volume(music)

    def toggle(self):
        self.enabled = not self.enabled
        if not self.enabled:
            self.stop_music(forget=False)      # muting means come back to this track
        elif self._current_track:
            self.play_music(self._current_track)
