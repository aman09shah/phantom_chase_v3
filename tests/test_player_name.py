"""The player's name (SETTINGS > NAME): on their friend challenges and in online rooms only."""

import json
import time
from pathlib import Path

import pytest

from phantom.headless import game
from phantom_chase import challenge, netplay, versus_game

pg = game.pygame


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.boot_screen.enabled = False
    shell._finish_intro()
    return shell


def _key(char=None, key=None):
    return pg.event.Event(pg.KEYDOWN, key=key if key is not None else ord(char.lower()), mod=0,
                          unicode=char or '', scancode=0)


@pytest.mark.parametrize('typed, kept', [('Aman', 'AMAN'), ('  la   la  ', 'LA LA'), ('x' * 30, 'X' * 12),
                                         ('héllo!?', 'HLLO'), ('', ''), (None, '')])
def test_a_name_is_kept_in_capitals_digits_and_single_spaces(typed, kept):
    assert game.clean_name(typed) == kept


def test_settings_takes_a_typed_name_and_keeps_it(g):
    g.open_settings(game.STATE_MENU)
    assert g.settings_menu.buttons['player_name']['text'] == "NAME: NOT SET"
    g.settings_menu.activate('player_name')
    for ch in "Aman 9":
        g.handle_event(_key(ch))
    assert g.settings_menu.buttons['player_name']['text'] == "NAME: AMAN 9_"
    g.handle_event(_key(key=pg.K_BACKSPACE))
    g.handle_event(_key(key=pg.K_RETURN))
    assert g.settings['player_name'] == "AMAN" and g.state == game.STATE_SETTINGS
    assert json.loads(Path(game.SAVE_FILE).read_text())['settings']['player_name'] == "AMAN"
    g.draw()


def test_escape_while_typing_keeps_the_old_name_and_stays_in_settings(g):
    g.settings['player_name'] = 'OLD'
    g.open_settings(game.STATE_MENU)
    g.settings_menu.activate('player_name')
    g.handle_event(_key('Z'))
    g.handle_event(_key(key=pg.K_ESCAPE))
    assert g.settings['player_name'] == 'OLD' and g.state == game.STATE_SETTINGS


def test_the_name_goes_in_a_challenge_code(g, monkeypatch):
    clip = {}
    monkeypatch.setattr(challenge, 'copy', lambda t: clip.update(text=t) or True)
    g.settings['player_name'] = 'aman'
    g.friends_go('new')
    g.player.health = 0
    g._game_over()
    assert challenge.decode(clip['text']).name == 'AMAN'


def test_names_cross_the_lobby_and_show_over_the_players(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    hl = netplay.NetLobby.hosting(port=0, name='HOSTY')
    jl = netplay.NetLobby.joining('127.0.0.1', hl.link.port, name='FRIEND')
    host, friend = versus_game.build_net(game, hl)(), versus_game.build_net(game, jl)()
    try:
        for _ in range(300):
            host.update(1 / 60), friend.update(1 / 60)
            if hl.names.get(1) == 'FRIEND':
                break
            time.sleep(0.002)
        assert hl.names == {0: 'HOSTY', 1: 'FRIEND'}
        host.draw()                                              # the lobby lists them
        hl.start(5)
        for _ in range(300):
            host.update(1 / 60), friend.update(1 / 60)
            if friend.vs != versus_game.NET_LOBBY:
                break
            time.sleep(0.002)
        assert jl.names == {0: 'HOSTY', 1: 'FRIEND'}
        assert friend.player_name(0) == 'P1 HOSTY' and host.player_name(1) == 'P2 FRIEND'
        friend.draw()
    finally:
        hl.link.close(), jl.link.close()


def test_without_a_name_a_player_is_their_number(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    local = versus_game.build(game)()
    assert local.player_name(2) == 'P3'
