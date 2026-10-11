"""Audio: the game loads the baked OGG files, and still synthesises when they are missing."""

from phantom.headless import game

pg = game.pygame


def test_every_sound_and_both_music_loops_load_from_the_baked_files():
    sounds = game.SoundManager()
    assert sounds.source == "baked"
    assert set(sounds.sounds) == set(game.SFX_NAMES)
    assert 15.5 < sounds.menu_music.get_length() < 16.5
    assert 12.5 < sounds.game_music.get_length() < 13.1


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


def test_the_boot_screen_loads_its_baked_sounds():
    assert set(game.BootScreen().sounds) == set(game.BOOT_SOUND_NAMES)


def test_without_the_files_the_game_synthesises_the_same_set(tmp_path):
    sounds = game.SoundManager(audio_dir=str(tmp_path))
    assert sounds.source == "synthesised"
    assert set(sounds.sounds) == set(game.SFX_NAMES)          # the baked names cannot drift
    assert set(game.BootScreen(audio_dir=str(tmp_path)).sounds) == set(game.BOOT_SOUND_NAMES)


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
