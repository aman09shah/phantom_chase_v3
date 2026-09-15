"""Audio: the game loads the baked OGG files, and still synthesises when they are missing."""

from phantom.headless import game

pg = game.pygame


def test_every_sound_and_both_music_loops_load_from_the_baked_files():
    sounds = game.SoundManager()
    assert sounds.source == "baked"
    assert set(sounds.sounds) == set(game.SFX_NAMES)
    assert 15.5 < sounds.menu_music.get_length() < 16.5
    assert 12.5 < sounds.game_music.get_length() < 13.1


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
