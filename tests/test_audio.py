"""Audio: the game loads the baked OGG files, and still synthesises when they are missing."""

import pytest

from phantom.headless import game
from phantom_chase import audio, visions

pg = game.pygame


def test_every_sound_and_both_music_loops_load_from_the_baked_files():
    sounds = game.SoundManager()
    assert sounds.source == "baked"
    assert set(sounds.sounds) == set(game.SFX_NAMES)
    assert sounds.menu_music.get_length() == pytest.approx(2 * visions.LOOP_S, abs=0.01)      # written to them
    assert sounds.game_music.get_length() == pytest.approx(audio.CHASE_BARS * 1.6, abs=0.01)


def test_muting_and_unmuting_brings_the_same_track_back():
    sounds = game.SoundManager()
    sounds.play_music("game_stacks")
    sounds.toggle()                                  # M, off
    assert not sounds.enabled and sounds.music_channel is None
    sounds.toggle()                                  # M, on again
    assert sounds.enabled and sounds._current_track == "game_stacks"


def test_a_game_started_with_the_sound_off_can_still_turn_it_on():
    """The track asked for while muted is what unmuting plays; there used to be none."""
    sounds = game.SoundManager()
    sounds.toggle()
    assert not sounds.enabled
    sounds.play_music("menu")                        # the menu opens, silently
    sounds.toggle()
    assert sounds.enabled and sounds._current_track == "menu"
    assert sounds.music_channel is not None


def test_stopping_the_music_still_forgets_it():
    """Muting means come back; stopping does not, and must not resume on the next unmute."""
    sounds = game.SoundManager()
    sounds.play_music("game")
    sounds.stop_music()
    assert sounds._current_track is None


def test_the_m_key_turns_the_music_back_on(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.settings["sound"] = False                      # a save with the sound off
    g._apply_settings()
    g.sound.play_music("menu")
    assert not g.sound.enabled
    g.toggle_setting("sound")
    assert g.settings["sound"] and g.sound.enabled
    assert g.sound.music_channel is not None
    g.toggle_setting("sound")
    assert not g.settings["sound"] and g.sound.music_channel is None


def test_without_the_files_the_game_synthesises_the_same_set(tmp_path):
    sounds = game.SoundManager(audio_dir=str(tmp_path))
    assert sounds.source == "synthesised"
    assert set(sounds.sounds) == set(game.SFX_NAMES)          # the baked names cannot drift
    assert set(game.IntroScreen(game.MenuSystem(), audio_dir=str(tmp_path)).sounds) == set(game.INTRO_SOUND_NAMES)


def test_the_baked_files_need_no_numpy(monkeypatch):
    from phantom_chase import audio
    monkeypatch.setattr(audio, "np", None)
    sounds = game.SoundManager()
    assert sounds.enabled and sounds.source == "baked"


def test_every_effect_is_baked_at_its_loudness():
    """The sound pass: each effect at the loudness its role asks for (within 1.5 dB)."""
    import importlib.util
    from pathlib import Path

    import numpy as np

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("bake_audio", root / "tools" / "bake_audio.py")
    bake = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bake)
    assert set(bake.SFX_TARGET_DB) == set(game.SFX_NAMES)
    pg = game.pygame
    for name, target in bake.SFX_TARGET_DB.items():
        mono = pg.sndarray.array(pg.mixer.Sound(str(root / "assets" / "audio" / "sfx" / f"{name}.ogg")))
        level = bake.loudest_rms_db(mono[:, 0].astype(float) / 32768)
        assert abs(level - target) < 1.5, (name, level, target)
    assert np.isfinite(level)


def test_no_music_track_is_clipped():
    """A clipped track is a square wave under the whole game: that was the bursting.

    np.clip used to flat-top every music mix at full scale -- the chase track alone
    had 210 runs of pinned samples.  The tracks are levelled down now instead, which
    also leaves the mixer room to sum a track, the tension layer and an effect
    without clamping the result.
    """
    import numpy as np

    sounds = game.SoundManager()
    assert sounds.source == "baked"
    for name in game.MUSIC_NAMES:
        mono = game.pygame.sndarray.array(sounds.music[name])[:, 0].astype(float) / 32768
        pinned = np.abs(mono) >= 0.999
        assert not (pinned[2:] & pinned[1:-1] & pinned[:-2]).any(), name
        assert np.abs(mono).max() <= 0.55, (name, np.abs(mono).max())


def _loudness(sound, sr=44100):
    """Loudness as the ear weighs it (ITU BS.1770's K-weighting, applied to the spectrum):
    plain RMS is mostly kick drum, and called the chase 1.5 dB quiet when it matched."""
    import numpy as np
    a = game.pygame.sndarray.array(sound)[:, 0].astype(float) / 32768
    f = np.fft.rfftfreq(len(a), 1 / sr)
    big, q = 10 ** (3.99984 / 40), np.sqrt(10 ** (3.99984 / 40)) / 0.7071752
    s = 1j * f / 1681.97
    shelf = np.abs(big * (big * s ** 2 + q * s + 1) / (s ** 2 + q * s + big)) ** 2
    high_pass = f ** 4 / ((38.1355 ** 2 - f ** 2) ** 2 + (f * 38.1355 / 0.5003270) ** 2 + 1e-30)
    power = (np.abs(np.fft.rfft(a)) ** 2 * shelf * high_pass).sum() * 2 / len(a) ** 2
    return -0.691 + 10 * np.log10(power)


@pytest.mark.parametrize("name", [n for n in game.MUSIC_NAMES if n.startswith("game")])
def test_the_chase_is_a_little_louder_than_the_menu(name):
    """Pressing PLAY turned the music down once.  The menu's is a hush now: the chase lifts from it, and does
    not leap at you."""
    sounds = game.SoundManager()
    assert sounds.source == "baked"
    assert 0.5 < _loudness(sounds.music[name]) - _loudness(sounds.music["menu"]) < 5


def test_the_menu_s_music_is_sharp():
    """Aman, of the first one: "need sharpness, current v is blurred".  Its notes swelled in, a 4 s echo lay over
    them, and there was nothing over 6 kHz: here each strike begins at once, and stands well clear of what is round it."""
    import numpy as np
    a = _mono(game.SoundManager().music["menu"])
    spectrum, f = np.fft.rfft(a), np.fft.rfftfreq(len(a), 1 / 44100)
    power = np.abs(spectrum) ** 2
    assert 10 * np.log10(power[f > 6000].sum() / power.sum()) > -40
    spectrum[f < 300] = 0                                   # without the hum
    a = np.fft.irfft(spectrum, len(a))
    level = 20 * np.log10(np.sqrt((a[:len(a) // 441 * 441].reshape(-1, 441) ** 2).mean(axis=1)) + 1e-6)      # each 10 ms
    assert np.percentile(np.diff(level), 99.8) > 15          # dB in 10 ms: the blurred one was 11, the chase is 25


def test_the_menu_s_music_keeps_one_beat():
    """Aman, of the sharp one: "a little mash of random beats".  Its heart, its clock, its notes and its steel each
    kept a time of their own, and a third of what was struck fell nowhere."""
    import numpy as np
    a, half = _mono(game.SoundManager().music["menu"]), audio.SoundManager.MENU_BEAT_S / 2
    spectrum = np.fft.rfft(a)
    spectrum[np.fft.rfftfreq(len(a), 1 / 44100) < 300] = 0
    a, step = np.fft.irfft(spectrum, len(a)), 220
    level = 20 * np.log10(np.sqrt((a[:len(a) // step * step].reshape(-1, step) ** 2).mean(axis=1)) + 1e-4)
    rise = level[2:] - level[:-2]
    struck = [(i + 1.5) * step / 44100 for i in range(1, len(rise) - 1) if rise[i] > 9 and rise[i - 1] <= rise[i] > rise[i + 1]]
    on = [abs(t / half - round(t / half)) * half < 0.03 for t in struck]
    assert len(struck) > 50 and sum(on) / len(on) > 0.85


def test_the_hands_shut_on_the_blow_in_the_menu_s_music():
    """The loudest moment of each round is the capture, at the moment it is seen."""
    import numpy as np
    a, sr = _mono(game.SoundManager().music["menu"]), 44100
    for start in (0, visions.LOOP_S):
        part = np.abs(a[int(start * sr):int((start + visions.LOOP_S) * sr)])
        assert part.argmax() / sr == pytest.approx(visions.SHUT_S, abs=0.05)


def test_the_menu_s_visions_change_on_its_bars():
    """Ten bars to once round them, so each thing that is seen has its own place in the tune."""
    assert 40 * audio.SoundManager.MENU_BEAT_S == pytest.approx(visions.LOOP_S)


def test_the_limiter_holds_its_ceiling_without_a_step_and_wraps_the_loop():
    import numpy as np
    n = 44100 * 2
    period = 441                                            # 100 Hz: louder stretches start on a zero
    wave = np.sin(np.arange(n) * 2 * np.pi / period) * 0.3
    for at in (25, 69):
        wave[at * period:(at + 5) * period] *= 3
    wave[-period:] *= 3                                     # and one across the seam
    wave[:4 * period] *= 3
    out = audio._limit(wave, 0.35)
    assert np.abs(out).max() <= 0.35 + 1e-9
    # a 100 Hz tone at 0.35 moves at most ~0.005 a sample: a step in the gain is a click
    assert np.abs(np.diff(np.concatenate((out, out[:1])))).max() < 0.0065
    quiet = audio._limit(wave * 0.1, 0.35)
    assert np.array_equal(quiet, wave * 0.1)                # under the ceiling: untouched


def test_a_track_the_tension_layer_and_an_effect_fit_together():
    """The three things that play at once have to sum below full scale, or the mixer clamps."""
    import numpy as np

    sounds = game.SoundManager()

    def peak(sound):
        return float(np.abs(game.pygame.sndarray.array(sound)[:, 0]).max()) / 32768

    loudest_effect = max(peak(sounds.sounds[n]) for n in game.SFX_NAMES)
    for name in game.MUSIC_NAMES:
        if name.startswith("game"):
            assert peak(sounds.music[name]) + peak(sounds.music["tension"]) + loudest_effect < 1.2, name


# ---- the chase tracks: arranged, and seamless where they loop ---------------------------------
# Every chase track was one 8-bar phrase, 12.8 s, heard fifteen times over an average run, and
# each faded to silence over its last 0.1 s and back in over its first: a dip in the music every
# 12.8 s, with the downbeat kick swallowed in it.

def _mono(sound):
    return game.pygame.sndarray.array(sound)[:, 0].astype(float) / 32768


CHASE_TRACKS = [name for name in game.MUSIC_NAMES if name.startswith("game")]


def test_every_chase_track_is_the_whole_arrangement():
    sounds = game.SoundManager()
    bar_s = 4 * 60 / 150
    for name in CHASE_TRACKS:
        assert len(_mono(sounds.music[name])) / 44100 == pytest.approx(audio.CHASE_BARS * bar_s, abs=0.01), name


def test_the_arrangement_changes_from_phrase_to_phrase():
    """Compared above the bass, where the riff, the stabs and the hats are: the bass and
    kick run through every phrase, so a whole-band comparison is mostly what they share."""
    import numpy as np
    track = _mono(game.SoundManager().music["game"])
    phrase = round(8 * 4 * 60 / 150 * 44100)            # eight bars
    assert len(track) >= 4 * phrase

    def above_bass(x):
        spectrum = np.fft.rfft(x)
        spectrum[np.fft.rfftfreq(len(x), 1 / 44100) < 500] = 0
        return np.fft.irfft(spectrum, len(x))

    def rms(x):
        return float(np.sqrt(np.mean(x ** 2)))
    a, b, breakdown, peak = (above_bass(track[i * phrase:(i + 1) * phrase]) for i in range(4))
    for other in (b, breakdown, peak):
        assert rms(a - other) > 0.5 * rms(a), "a phrase that is the first one again is a loop, not a section"
    assert rms(peak) > 1.2 * rms(a), "the last phrase lifts: the riff an octave wider, open hats"


@pytest.mark.parametrize("name", game.MUSIC_NAMES)
def test_a_loop_does_not_dip_where_it_meets_itself(name):
    """The seam is as loud as every other bar line: the music is staccato, so a bar's
    last few milliseconds are quiet anyway, and the seam is held to the same measure."""
    import numpy as np
    track = _mono(game.SoundManager().music[name])
    bar = round((2.0 if name == "menu" else 1.6) * 44100)
    win = 44100 // 25                                   # 40 ms either side of the line

    def around(line):
        return np.concatenate([track[line - win:line], track[line:line + win]]) if line else             np.concatenate([track[-win:], track[:win]])

    def rms(x):
        return float(np.sqrt(np.mean(x ** 2)))
    lines = [rms(around(i * bar)) for i in range(1, len(track) // bar)]
    assert rms(around(0)) > 0.5 * float(np.median(lines)), f"{name} dips where it loops"


@pytest.mark.parametrize("name", game.MUSIC_NAMES)
def test_a_loop_does_not_click_where_it_meets_itself(name):
    import numpy as np
    track = _mono(game.SoundManager().music[name])
    steps = np.abs(np.diff(track))
    assert abs(track[0] - track[-1]) <= np.percentile(steps, 99.9), name


def test_the_music_plays_when_every_effect_channel_is_busy():
    """At the intro's slam its rain, riser, heartbeat, tear and slam held every one of the
    mixer's eight channels: the menu's music asked for one, got none, and never started."""
    sounds = game.SoundManager()
    busy = []
    while len(busy) < 128:
        channel = sounds.music["tension"].play()            # effects take any channel not kept back
        if channel is None:
            break
        busy.append(channel)
    try:
        sounds.play_music("menu", fade_ms=1200)
        assert sounds.music_channel is not None and sounds.music_channel.get_busy()
        sounds.play_music("game", fade_ms=600)              # a crossfade still has somewhere to go
        assert sounds.music_channel.get_busy() and sounds.tension_channel.get_busy()
    finally:
        pg.mixer.stop()


# ---- variation: the coin's scale, and more than one take of what is heard most ---------------

def test_the_coin_has_a_step_for_every_note_of_its_scale_each_higher_than_the_last():
    """A coin is the most repeated sound in the game and was one sample: it has a scale now."""
    import numpy as np

    sounds = game.SoundManager()
    steps = sounds.variants['coin']
    assert len(steps) == len(audio.COIN_SCALE) >= 6
    assert steps[0] is sounds.sounds['coin']                       # step 0 is the coin as it was

    def pitch(snd):
        mono = pg.sndarray.array(snd)[:, 0].astype(float)
        half = mono[:len(mono) // 2]                                # its first note
        spectrum = np.abs(np.fft.rfft(half * np.hanning(len(half))))
        return np.argmax(spectrum) * 44100 / len(half)

    pitches = [pitch(s) for s in steps]
    assert pitches == sorted(pitches) and pitches[-1] > pitches[0] * 1.8, pitches
    lengths = [s.get_length() for s in steps]
    assert max(lengths) - min(lengths) < 0.02                       # every step as long as the first


def test_a_step_past_the_top_of_the_scale_holds_the_top_note():
    sounds = game.SoundManager()
    scale = sounds.variants['coin']
    assert sounds._pick('coin', 2) is scale[2]
    assert sounds._pick('coin', 99) is scale[-1]
    assert sounds._pick('coin', None) is scale[0]
    sounds.play('coin', 3)                                          # and it plays


@pytest.mark.parametrize("name", sorted(audio.SFX_TAKES))
def test_what_is_heard_most_has_more_than_one_take_and_never_the_same_twice_running(name):
    sounds = game.SoundManager()
    takes = sounds.variants[name]
    assert len(takes) == len(audio.SFX_TAKES[name]) + 1 and takes[0] is sounds.sounds[name]
    picked = [sounds._pick(name, None) for _ in range(40)]
    assert set(map(id, picked)) == set(map(id, takes))               # every take is heard...
    assert all(a is not b for a, b in zip(picked, picked[1:]))      # ...and none twice in a row


def test_the_takes_are_baked_and_synthesised_alike(tmp_path):
    baked, synthesised = game.SoundManager(), game.SoundManager(audio_dir=str(tmp_path))
    assert baked.source == "baked" and synthesised.source == "synthesised"
    assert {k: len(v) for k, v in baked.variants.items()} == {k: len(v) for k, v in synthesised.variants.items()}
    assert set(baked.variants) == {'coin', *audio.SFX_TAKES}


def test_the_effects_volume_reaches_every_take():
    sounds = game.SoundManager()
    sounds.set_volumes(1.0, 0.25)
    assert all(abs(s.get_volume() - 0.25) < 0.01 for takes in sounds.variants.values() for s in takes)


def test_picking_a_take_never_touches_the_worlds_random_stream():
    import random
    sounds = game.SoundManager()
    random.seed(5)
    before = random.getstate()
    for _ in range(10):
        sounds._pick('jump', None)
    assert random.getstate() == before


# ---- ducking: the music makes room for what the player has to hear ----------------------------

def _music_level(sounds):
    return sounds.music["game"].get_volume()


def test_a_hit_ducks_the_music_and_a_coin_does_not():
    """The music, the tension layer and every effect were simply summed: a hit and the Phantom's
    tells had to be heard through the track at full level."""
    sounds = game.SoundManager()
    sounds.set_volumes(0.8, 1.0)
    sounds.play("coin")
    assert _music_level(sounds) == pytest.approx(0.8, abs=0.01)
    for name in audio.DUCKERS:
        sounds.play(name)
        assert _music_level(sounds) == pytest.approx(0.8 * audio.DUCK_GAIN, abs=0.01), name
        assert sounds.music["tension"].get_volume() == pytest.approx(0.8 * audio.DUCK_GAIN, abs=0.01)
        sounds.breathe(audio.DUCK_HOLD_S + audio.DUCK_RELEASE_S + 0.1)
        assert _music_level(sounds) == pytest.approx(0.8, abs=0.01), name
    assert 0.4 < audio.DUCK_GAIN < 0.6                                # about 6 dB


def test_the_music_is_held_down_then_comes_back_gradually():
    sounds = game.SoundManager()
    sounds.play("damage")
    low = _music_level(sounds)
    sounds.breathe(audio.DUCK_HOLD_S * 0.5)
    assert _music_level(sounds) == pytest.approx(low, abs=0.01)       # held under the hit
    sounds.breathe(audio.DUCK_HOLD_S * 0.5 + 0.001)
    levels = []
    for _ in range(200):
        sounds.breathe(1 / 60)
        levels.append(_music_level(sounds))
    rising = [b - a for a, b in zip(levels, levels[1:]) if b != a]
    assert levels[0] < 0.75 and levels[-1] == pytest.approx(1.0, abs=0.01)
    assert rising and all(0 < step < 0.05 for step in rising)         # a ramp, not a jump back


def test_the_music_volume_set_while_ducked_is_the_one_it_comes_back_to():
    sounds = game.SoundManager()
    sounds.play("damage")
    sounds.set_volumes(0.5, 1.0)
    assert _music_level(sounds) == pytest.approx(0.5 * audio.DUCK_GAIN, abs=0.01)
    sounds.breathe(5.0)
    assert _music_level(sounds) == pytest.approx(0.5, abs=0.01)


def test_the_game_lets_the_music_back_up_on_every_screen(monkeypatch, tmp_path):
    """The release is driven from the frame, not the run: a death ducks the music, and the
    result card that follows must not sit under a track left turned down."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.state = game.STATE_GAME_OVER
    g.sound.play("death")
    assert _music_level(g.sound) < 0.75
    for _ in range(120):
        g.advance(1 / 60)
    assert _music_level(g.sound) == pytest.approx(1.0, abs=0.01)


def test_the_smash_is_a_boom_lower_and_longer_than_a_hit():
    import numpy as np
    sounds = game.SoundManager(audio_dir=None)
    assert 'smash' in audio.DUCKERS
    smash, hit = sounds.sounds['smash'], sounds.sounds['damage']
    assert smash.get_length() > hit.get_length()
    wave = game.pygame.sndarray.array(smash)[:, 0].astype(float)
    spectrum = abs(np.fft.rfft(wave))
    hz = np.fft.rfftfreq(len(wave), 1 / 44100)
    assert spectrum[hz < 200].sum() > spectrum[(hz >= 200) & (hz < 400)].sum()     # its weight is in the thud
    assert spectrum[hz > 2000].sum() > 0.05 * spectrum.sum()                        # with the crack of debris over it
