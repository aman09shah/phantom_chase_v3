"""Rollback netcode (phantom_chase/netplay.py): machines that see each other's inputs late, or
lose some, still play the same run -- the run they would have played sitting side by side."""

import random

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound
from phantom.runner import make_sim
from phantom_chase import hands, netplay, versus
from phantom_chase.netplay import LoopHub, Session

Seat = game.Seat
MAXED = {'shoot': 3, 'dash': 3, 'double_jump': 3, 'trap': 3, 'super': 1}
SEED = 404


def _room(roles, sound=None):
    sim = make_sim(sound=sound or CountingSound())
    sim.rules = versus.VersusRules(round_s=600)
    return sim.reset(seed=SEED, seats=[Seat(r, dict(MAXED) if r == Seat.RUNNER else None) for r in roles])


def _player(seat):
    """What the player in *seat* presses each frame: its own seeded habits, held for a while."""
    rng = random.Random(seat * 7919 + 1)
    held, left = 0, 0

    def press(frame):
        nonlocal held, left
        if left <= 0:
            held = rng.choice((0, 0, 0, 1, 2, 4, 8, 4 | 1, 16, 32, 64, 128, 256, 512)) if seat else rng.choice((0, 4, 4, 1, 8, 2))
            left = rng.randint(3, 40)
        left -= 1
        return held
    return press


def _play(roles, frames, lag=0, jitter=0, loss=0.0, settle=200, cut=None, skip=None):
    """Every machine of a room playing *frames* frames over a LoopHub, then running on with no
    one pressing anything until every input is in.  *skip(seat, tick)*: that machine does not
    tick then (a frame it dropped, as a slow or hitching machine does).  (sessions, players'
    inputs by frame)."""
    hub = LoopHub(lag=lag, jitter=jitter, loss=loss, seed=9)
    n = len(roles)
    sessions = [Session(_room(roles), n, i, hub.link(i)) for i in range(n)]
    players = [_player(i) for i in range(n)]
    pressed = [dict() for _ in range(n)]
    for tick in range(frames + settle):
        if cut is not None and tick == cut[0]:
            hub.cut.add(cut[1])
        if cut is not None and tick == cut[0] + cut[2]:
            hub.cut.discard(cut[1])
        for i, s in enumerate(sessions):
            if skip is not None and skip(i, tick):
                continue
            if s.frame + s.delay not in pressed[i]:
                bits = players[i](s.frame) if tick < frames else 0
                pressed[i][s.frame + s.delay] = bits
                s.press(bits)
            s.tick()
        hub.tick()
    return sessions, pressed


def _offline(roles, pressed, upto):
    """The same run on one machine with every input known: what the room should agree on."""
    sim = _room(roles)
    n = len(roles)
    for f in range(upto):
        sim.step(1 / 60, [netplay.Held(pressed[i].get(f, 0)) for i in range(n)])
    return netplay.digest(sim)


def _agreed(sessions, roles, pressed):
    """The last frame every machine has settled and taken a digest of: the same on all of them,
    and the same as one machine with every input known.  Returns how far that is."""
    done = min(s.settled() for s in sessions)
    common = set.intersection(*(set(f for f in s.digests if f <= done) for s in sessions))
    assert common, "no digest every machine has settled"
    f = max(common)
    assert len({s.digests[f] for s in sessions}) == 1, "the machines disagree"
    assert sessions[0].digests[f] == _offline(roles, pressed, f + 1), "they agree on a run no one played"
    assert all(s.desync is None for s in sessions)
    return f


ROOM = (Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)


def test_with_no_lag_every_machine_plays_the_same_run_without_going_back():
    sessions, pressed = _play(ROOM, 900)
    assert _agreed(sessions, ROOM, pressed) >= 900
    assert all(s.rollbacks == 0 for s in sessions)


def test_with_lag_they_guess_go_back_and_still_agree():
    sessions, pressed = _play(ROOM, 1500, lag=5)              # 5 frames each way: more than the delay
    assert _agreed(sessions, ROOM, pressed) >= 1500
    assert all(s.rollbacks > 0 for s in sessions)
    assert all(s.rolled / s.rollbacks <= netplay.MAX_ROLLBACK for s in sessions)


def test_with_jitter_and_lost_messages_they_still_agree():
    sessions, pressed = _play(ROOM, 1500, lag=3, jitter=6, loss=0.25, settle=400)
    assert _agreed(sessions, ROOM, pressed) >= 1500


def test_four_machines_agree():
    roles = (Seat.RUNNER, Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM)
    sessions, pressed = _play(roles, 900, lag=4, jitter=2, loss=0.1, settle=400)
    assert _agreed(sessions, roles, pressed) >= 900


def test_two_phantoms_moves_are_the_same_on_every_machine():
    """Their cool-downs, their meters and what each has under way are the run's too, and go back with it."""
    roles = (Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM, Seat.PHANTOM)
    sessions, pressed = _play(roles, 900, lag=4, jitter=2, loss=0.1, settle=400)
    assert _agreed(sessions, roles, pressed) >= 900
    for a, b in zip(sessions[0].sim.pilot_bodies(), sessions[3].sim.pilot_bodies()):
        assert a.asked and (a.cool, a.power) == (b.cool, b.power)


def test_a_machine_that_hears_nothing_waits_rather_than_running_off():
    sessions, pressed = _play(ROOM, 400, lag=1, cut=(200, 2, 150), settle=300)
    assert all(s.stalls > 0 for s in sessions)
    _agreed(sessions, ROOM, pressed)


def test_going_back_is_silent():
    """A frame stepped again was heard the first time: it must not be heard twice."""
    hub = LoopHub(lag=6)
    sound = CountingSound()
    a = Session(_room(ROOM, sound), 3, 0, hub.link(0))
    hub.link(1), hub.link(2)                                   # the others' ends, never read
    for f in range(120):
        a.press(4 if f % 30 < 10 else 1 if f % 17 == 0 else 0)
        a.tick()
        hub.tick()
    before = dict(sound.counts)
    a.wrong_from = a.frame - 6
    a._roll_back()
    assert sound.counts == before and a.rollbacks == 1


def test_a_desync_is_caught():
    sessions, _ = _play(ROOM, 200, lag=2, settle=0)
    sessions[1].sim.runners[0].player.world_x += 5.0           # one machine's run goes its own way
    for _ in range(300):
        for s in sessions:
            s.press(0)
            s.tick()
        sessions[0].link.hub.tick() if hasattr(sessions[0].link, 'hub') else None
    assert any(s.desync is not None for s in sessions)


def test_an_input_has_a_bit_for_every_button_of_both_sides():
    keys = netplay.Held(netplay.mask(netplay.Held(0b101101)))
    assert keys[game.pygame.K_SPACE] and keys[game.pygame.K_LSHIFT] and keys[game.pygame.K_f]
    assert keys[game.SUPER_KEY] and not keys[game.pygame.K_LEFT] and not keys[game.BREAKTHROUGH_KEY]
    assert netplay.KEYS[4] == game.BREAKTHROUGH_KEY and netplay.KEYS[5] == game.SUPER_KEY
    assert {codes[0] for codes in hands.KEYS.values()} <= set(netplay.KEYS) == set(game.SIM_KEYS)


def test_udp_carries_inputs_between_two_sockets():
    a, b = netplay.UdpLink(), netplay.UdpLink()
    try:
        a.peers[1] = ('127.0.0.1', b.port)
        b.peers[0] = ('127.0.0.1', a.port)
        a.send(1, b'\x01hello')
        got = []
        for _ in range(200):
            got += b.poll()
            if got:
                break
            import time
            time.sleep(0.005)
        assert got == [(0, b'\x01hello')]
    finally:
        a.close()
        b.close()


def test_three_machines_meet_in_a_lobby_and_play_one_run_over_udp():
    host = netplay.NetLobby.hosting(port=0)
    joiners = [netplay.NetLobby.joining('127.0.0.1', host.link.port) for _ in range(2)]
    import time
    try:
        for _ in range(400):
            for lobby in (host, *joiners):
                lobby.poll()
            if host.players() == 3 and all(j.seat is not None for j in joiners):
                break
            time.sleep(0.002)
        assert host.players() == 3 and sorted(j.seat for j in joiners) == [1, 2]
        host.start(seed=SEED)
        for _ in range(400):
            for lobby in (host, *joiners):
                lobby.poll()
            if all(j.started for j in joiners):
                break
            time.sleep(0.002)
        assert all(j.started and j.seed == SEED and j.seats == 3 for j in joiners)

        machines = sorted([host, *joiners], key=lambda m: m.seat)
        sessions = [Session(_room(ROOM), 3, m.seat, m.link) for m in machines]
        players = [_player(i) for i in range(3)]
        pressed = [dict() for _ in range(3)]
        for tick in range(900):
            for i, s in enumerate(sessions):
                if s.frame + s.delay not in pressed[i]:
                    bits = players[i](s.frame) if tick < 600 else 0
                    pressed[i][s.frame + s.delay] = bits
                    s.press(bits)
                s.tick()
            time.sleep(0.0005)
        assert _agreed(sessions, ROOM, pressed) >= 600
    finally:
        for lobby in (host, *joiners):
            lobby.link.close()


def test_the_host_s_2v2_reaches_everyone_in_start():
    lobby = netplay.NetLobby.hosting(port=0)
    try:
        for i in range(1, 4):
            lobby.roster[i] = ('127.0.0.1', 40000 + i)
        lobby.start(seed=5, phantoms=2)
        joiner = netplay.NetLobby(netplay.UdpLink(0), ('127.0.0.1', lobby.link.port))
        joiner.seat = 2
        joiner._start_from(lobby._start_message())
        assert (joiner.seed, joiner.seats, joiner.phantoms) == (5, 4, 2)
        joiner.link.close()
    finally:
        lobby.link.close()


# ---- quick-chat -----------------------------------------------------------------------------------

def test_a_phrase_reaches_the_others_once_though_sent_three_times():
    hub = LoopHub(lag=1)
    links = [hub.link(i) for i in range(3)]
    chats = [netplay.Chat(i) for i in range(3)]
    assert chats[0].say(links[0], range(3), netplay.PHRASES.index("GG"), now=10.0)
    hub.tick(), hub.tick()
    for i in (1, 2):
        got = links[i].poll()
        assert len(got) == netplay.Chat.COPIES
        chats[i].take(got, now=10.1)
        assert chats[i].showing(0, now=10.2) == "GG"
        assert chats[i].showing(0, now=10.1 + netplay.Chat.SHOWN_S + 0.1) is None
    assert len(chats[1].seen) == 1


def test_a_player_cannot_flood_the_room():
    hub = LoopHub()
    links = [hub.link(i) for i in range(2)]
    chat = netplay.Chat(0)
    assert chat.say(links[0], range(2), 0, now=5.0)
    assert not chat.say(links[0], range(2), 1, now=5.0 + netplay.Chat.EVERY_S / 2)
    assert chat.say(links[0], range(2), 1, now=5.0 + netplay.Chat.EVERY_S)


def test_chat_never_reaches_the_run():
    """Phrases ride the same link as the inputs; the session sets them aside, out of the sim."""
    hub = LoopHub()
    a, b = Session(_room(ROOM), 3, 0, hub.link(0)), Session(_room(ROOM), 3, 1, hub.link(1))
    hub.link(2)
    netplay.Chat(0).say(a.link, range(3), 0, now=1.0)
    hub.tick()
    b.receive()
    assert len(b.extra) == netplay.Chat.COPIES and b.confirmed[0] == b.delay - 1


# ---- room codes ------------------------------------------------------------------------------------

@pytest.mark.parametrize('ip, port', [('192.168.29.155', 7477), ('10.0.0.2', 1), ('255.255.255.255', 65535),
                                      ('127.0.0.1', 50123)])
def test_a_room_code_names_its_host_however_it_is_typed(ip, port):
    code = netplay.room_code(ip, port)
    assert code.startswith('PC-') and len(code) == 14
    for typed in (code, code.lower(), code.replace('-', ' '), code[3:].replace('-', ''), f"join me!! {code} :)",
                  code.replace('0', 'O').replace('1', 'I')):
        assert netplay.parse_room_code(typed) == (ip, port), typed


@pytest.mark.parametrize('text', ['', 'hello there', 'PC-12345', 'PC-ZZZZZ-ZZZZZ'])
def test_anything_else_is_not_a_room_code(text):
    with pytest.raises(ValueError):
        netplay.parse_room_code(text)


# ---- watchers ------------------------------------------------------------------------------------

def _play_watched(frames, lag=3, loss=0.1, cut_watcher=False, settle=400):
    hub = LoopHub(lag=lag, jitter=2, loss=loss, seed=4)
    n, w = len(ROOM), 3
    players = [Session(_room(ROOM), n, i, hub.link(i), watchers=[w]) for i in range(n)]
    watcher = Session(_room(ROOM), n, None, hub.link(w), me=w)
    if cut_watcher:
        hub.cut.add(w)
    habits = [_player(i) for i in range(n)]
    pressed = [dict() for _ in range(n)]
    for tick in range(frames + settle):
        for i, s in enumerate(players):
            if s.frame + s.delay not in pressed[i]:
                bits = habits[i](s.frame) if tick < frames else 0
                pressed[i][s.frame + s.delay] = bits
                s.press(bits)
            s.tick()
        watcher.tick()
        hub.tick()
    return players, watcher, pressed


def test_a_watcher_sees_the_run_the_players_play_and_never_goes_back():
    players, watcher, pressed = _play_watched(1200)
    f = _agreed(players + [watcher], ROOM, pressed)
    assert f >= 1200 and watcher.frame > 1200
    assert watcher.rollbacks == 0 and not watcher.saves
    assert all(p.desync is None for p in players) and watcher.desync is None


def test_the_players_never_wait_for_a_watcher():
    players, watcher, pressed = _play_watched(600, loss=0.0, cut_watcher=True, settle=100)
    unwatched, _, _ = _play_watched(600, loss=0.0, settle=100)
    assert watcher.frame == watcher.delay                       # it heard nothing: the frames before any press
    assert [p.stalls for p in players] == [p.stalls for p in unwatched]
    assert _agreed(players, ROOM, pressed) >= 600


# ---- keeping in step: a machine that falls behind is waited for -----------------------------
# Aman found online play laggy at times.  Measured: two machines in step never go back or wait,
# but once one drops frames (a hitch, a slower laptop) nothing brought them back in step, so the
# other ran on at the rollback limit for the rest of the match: every frame it went back about
# 7.5 frames (the other player seen jumping) and froze whenever the gap passed the limit.

HITCHES = (lambda seat, tick: seat == 1 and tick % 300 < 8)           # 8 frames dropped every 5 s
SLOWER = (lambda seat, tick: seat == 1 and tick % 12 == 0)            # about 55 frames a second


@pytest.mark.parametrize("skip", [HITCHES, SLOWER], ids=["hitches", "slower"])
def test_a_machine_that_falls_behind_is_waited_for_not_run_away_from(skip):
    room = (Seat.RUNNER, Seat.PHANTOM)
    sessions, pressed = _play(room, 1800, lag=1, jitter=1, skip=skip)
    ahead = sessions[0]
    assert ahead.rolled <= 120          # frames stepped again: ~470 without, as it ran at the limit
    assert ahead.stalls <= 8            # and it hardly ever hits the limit and freezes
    _agreed(sessions, room, pressed)


def test_machines_in_step_never_wait():
    sessions, _ = _play((Seat.RUNNER, Seat.PHANTOM), 900, lag=2, jitter=1)
    assert all(s.waits == 0 and s.stalls == 0 for s in sessions)
