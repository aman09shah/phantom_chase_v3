"""Friend challenges (phantom_chase/challenge.py): a street and a run, as a code."""

import pytest

from phantom.headless import game
from phantom.players.archetypes import make_player
from phantom.runner import make_sim
from phantom_chase import challenge
from phantom_chase.challenge import Challenge, ChallengeError, Ghost

pg = game.pygame


def _recorded_run(seed=777, kind='cautious', frames=4 * 60 * 60, god=False):
    """A challenge's run played by a scripted runner: (its inputs, where it was each frame)."""
    sim = challenge.setup(make_sim(), seed)
    sim.god = god
    player, inputs, trail = make_player(kind, 2), [], []
    for frame in range(frames):
        keys = player(sim, frame)
        inputs.append(challenge.mask(keys))
        died = sim.step(1 / 60, challenge.Held(inputs[-1]))['died']
        trail.append((round(sim.player.world_x, 4), round(sim.player.y, 4)))
        if died:
            break
    return inputs, trail, sim


def test_a_code_comes_back_as_the_challenge_it_was():
    ch = Challenge(123456, 'Aman', 1234, 56789, [0, 0, 1, 1, 1, 4, 0, 9] * 50, '1.9.0')
    back = challenge.decode(challenge.encode(ch))
    assert (back.seed, back.name, back.metres, back.score, back.inputs, back.version) == \
           (ch.seed, ch.name, ch.metres, ch.score, ch.inputs, ch.version)


def test_a_long_run_still_fits_in_one_chat_message():
    """Discord takes 2,000 characters a message.  A run is mostly the same keys held a while."""
    inputs, trail, _ = _recorded_run(god=True)                 # four minutes: it cannot end
    code = challenge.encode(Challenge(777, 'Someone', 999, 99999, inputs, '1.9.0'))
    assert len(trail) > 60 * 60, 'a long run: the test needs one'
    assert len(code) < 2000, len(code)


def test_the_code_is_found_wherever_it_is_in_what_was_pasted():
    code = challenge.encode(Challenge(5, 'X', 10, 20, [1, 2, 3]))
    assert challenge.decode(f"beat this!!\n{code}\nlol").seed == 5


@pytest.mark.parametrize('text', ['', 'hello', 'PHANTOM-', 'PHANTOM-abc$$', 'PHANTOM-' + 'A' * 40])
def test_anything_else_is_not_a_challenge(text):
    with pytest.raises(ChallengeError):
        challenge.decode(text)


def test_the_ghost_runs_exactly_as_the_run_it_was_made_from():
    inputs, trail, _ = _recorded_run(frames=90 * 60)
    ghost = Ghost(Challenge(777, inputs=inputs), challenge.setup(make_sim(), 777))
    seen = []
    for frame in range(1, len(trail) + 1):
        ghost.advance_to(frame)
        seen.append((round(ghost.player.world_x, 4), round(ghost.player.y, 4)))
    assert seen == trail


def test_the_ghost_stops_where_its_run_ended():
    inputs, trail, sim = _recorded_run(frames=200)
    ghost = Ghost(Challenge(777, inputs=inputs), challenge.setup(make_sim(), 777))
    ghost.advance_to(10_000)
    assert ghost.ended and ghost.sim.frame == len(inputs)


def test_both_play_the_daily_run_s_rules_on_the_challenge_s_street():
    a, b = challenge.setup(make_sim(), 42), challenge.setup(make_sim(), 42)
    assert a.owned_abilities == challenge.CHALLENGE_LOADOUT and a.controller_factory is None
    street = lambda s: [(p.x, p.y, p.width) for p in s.world.platforms]
    assert street(a) == street(b) != street(challenge.setup(make_sim(), 43))


# ---- in the game: FRIENDS ------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    clipboard = {'text': ''}
    monkeypatch.setattr(challenge, 'copy', lambda text: clipboard.update(text=text) or True)
    monkeypatch.setattr(challenge, 'paste', lambda: clipboard['text'])
    shell = game.Game()
    shell.clipboard = clipboard
    shell.boot_screen.enabled = False
    shell._finish_intro()
    return shell


def _play_out(g, kind='cautious', limit=600 * 60):
    """Play the run under way with a scripted runner until its card comes up."""
    player = make_player(kind, 2)
    g._runin = 0
    g.input.game_keys = lambda pressed: player(g.sim, g.sim.frame)
    for _ in range(limit):
        g.advance(g.STEP)
        if g.state == game.STATE_GAME_OVER:
            return
    raise AssertionError('the run never ended')


def test_friends_is_on_the_menu(g):
    assert list(g.menu.buttons)[:2] == ['play', 'friends']
    g.menu.buttons['friends']['callback']()
    assert g.state == game.STATE_FRIENDS
    g.draw()


def test_a_new_challenge_is_a_daily_rules_run_with_one_life(g):
    g.open_friends()
    g.friends_go('new')
    assert g.state == game.STATE_PLAYING and g.challenge is not None
    assert g.sim.owned_abilities == challenge.CHALLENGE_LOADOUT and g.sim.controller_factory is None
    assert not g.revive_allowed() and g.player.rank_bonus == 0.0


def test_the_code_a_run_leaves_replays_to_where_that_run_ended(g):
    """The heart of it: what was played in the game, given as a code, plays again exactly."""
    g.friends_go('new')
    _play_out(g)
    metres = int(g.player.distance / game.PX_PER_M)
    sent = challenge.decode(g.clipboard['text'])
    assert (sent.seed, sent.metres, sent.version) == (g.challenge.seed, metres, game.VERSION)
    ghost = Ghost(sent, challenge.setup(make_sim(), sent.seed))
    ghost.advance_to(10 ** 9)
    assert ghost.ended and int(ghost.player.distance / game.PX_PER_M) == metres
    assert ghost.sim.frame == g.sim.frame
    g.draw()                                                 # the card: CHALLENGE SET


def test_answering_a_code_races_its_ghost_on_its_street(g):
    g.friends_go('new')
    first_street = [(p.x, p.y) for p in g.sim.world.platforms[:40]]
    _play_out(g, kind='cautious')
    theirs = g.clipboard['text']
    g.to_menu()
    g.open_friends()
    g.friends_go('paste')
    assert g.challenge.against is not None and g.challenge.ghost is not None
    assert [(p.x, p.y) for p in g.sim.world.platforms[:40]] == first_street
    _play_out(g, kind='dasher')
    assert g.challenge.ghost.sim.frame >= min(g.sim.frame, len(challenge.decode(theirs).inputs))
    g.draw()                                                 # the card: YOU WIN / THEY WIN
    words, _, _ = g._challenge_card()
    assert words in ('YOU WIN', 'THEY WIN')


def test_a_paste_that_is_not_a_code_says_so_and_stays(g):
    g.clipboard['text'] = 'lol what'
    g.open_friends()
    g.friends_go('paste')
    assert g.state == game.STATE_FRIENDS and g.challenge is None
    assert "CHALLENGE CODE" in g._friends_note[0]
    g.draw()


def test_choosing_a_mode_afterwards_is_not_a_challenge(g):
    g.friends_go('new')
    g.to_menu()
    g.play_mode('rookie')
    assert g.challenge is None and g.revive_allowed()


def test_versus_is_handed_the_window_from_friends(g):
    g.open_friends()
    g.friends_go('versus')
    assert g.handoff == 'versus'


def test_online_versus_is_handed_the_window_from_friends(g):
    g.open_friends()
    g.friends_go('online')
    assert g.handoff == 'online'


# ---- the whole kit: a challenge plays the game as it is ----------------------------------------

def test_a_challenge_runner_has_every_move_at_its_top_level_the_trap_and_the_bomb():
    """Challenges played by the Daily Run's kit: one jump of boots, no hover, no trap, no bomb."""
    sim = challenge.setup(make_sim(), 9)
    p = sim.player
    assert p.can_super and p.can_trap and p.jet_fuel_max > 0 and p.can_double_jump
    for key, _, _, levels in game.SHOP_ITEMS:
        if key in ('shoot', 'dash', 'double_jump', 'trap', 'armor_level'):
            assert challenge.CHALLENGE_LOADOUT[key] == len(levels), key


def test_the_bomb_s_key_goes_in_the_code_and_comes_back_out():
    keys = challenge.Held(challenge.mask({**{k: False for k in challenge.KEYS}, game.SUPER_KEY: True}))
    assert keys[game.SUPER_KEY]
    ch = Challenge(1, inputs=[challenge.mask({**{k: False for k in challenge.KEYS}, game.SUPER_KEY: True})] * 3)
    assert challenge.Held(challenge.decode(challenge.encode(ch)).inputs[0])[game.SUPER_KEY]


def test_a_run_that_sets_off_a_bomb_and_throws_a_trap_replays_exactly():
    sim = challenge.setup(make_sim(), 31)
    sim.god = True
    sim.super_charge = game.SUPER_CHARGE                        # both start full: the replay is the test
    player, inputs, trail = make_player('gunner', 2), [], []
    for frame in range(40 * 60):
        keys = player(sim, frame)
        held = {k: keys[k] for k in challenge.KEYS}
        if frame % 400 in (200, 230, 330):                      # the bomb: slow, throw, set off
            held[game.SUPER_KEY] = True
        if frame % 300 in range(100, 112):                      # Holdback held, a shot to throw the trap
            held[pg.K_LEFT] = True
            held[pg.K_f] = frame % 300 == 108
        inputs.append(challenge.mask(held))
        sim.step(1 / 60, challenge.Held(inputs[-1]))
        trail.append((round(sim.player.world_x, 4), round(sim.player.y, 4)))
    assert sim.bombs_set_off and sim.traps_thrown, 'the run needs a bomb set off and a trap thrown'
    twin = challenge.setup(make_sim(), 31)
    twin.god, twin.super_charge = True, game.SUPER_CHARGE
    ghost = Ghost(Challenge(31, inputs=inputs), twin)
    seen = []
    for frame in range(1, len(trail) + 1):
        ghost.advance_to(frame)
        seen.append((round(ghost.player.world_x, 4), round(ghost.player.y, 4)))
    assert seen == trail


def test_in_the_game_a_challenge_s_trap_is_never_aimed_so_its_ghost_throws_it_the_same(g):
    g.friends_go('new')
    g._mouse_aim = True                                         # the mouse has moved: an ordinary run aims by it
    g._runin = 0
    g.input.game_keys = lambda pressed: game.ActionKeys(())
    g.advance(g.STEP)
    assert g.sim.trap_aim is None
