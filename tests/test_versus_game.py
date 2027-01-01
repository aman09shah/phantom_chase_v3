"""Local versus's shell (phantom_chase/versus_game.py): the lobby, the rounds, the devices."""

import os

import pytest

from phantom.headless import game
from phantom_chase import hands, hands_view, versus, versus_game
from phantom_chase.versus_game import INTRO, INTRO_S, KEYBOARD, LOBBY, MATCH_OVER, PLAYING, ROUND_OVER

pg = game.pygame
STEP = 1 / 60


class FakePad:
    """A raw joystick with Xbox numbering: A 0, B 1, X 2, Y 3, LB 4, RB 5, START 7."""

    def __init__(self, name="Xbox Controller"):
        self._name, self.buttons, self.axes, self.hat = name, set(), [0.0] * 6, (0, 0)

    def get_name(self): return self._name
    def get_numbuttons(self): return 12
    def get_button(self, i): return i in self.buttons
    def get_numhats(self): return 1
    def get_hat(self, i): return self.hat
    def get_numaxes(self): return 6
    def get_axis(self, i): return self.axes[i]


class NoKeys(dict):
    def __missing__(self, key):
        return False


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = versus_game.build(game)()
    shell.input.joysticks[7] = FakePad()
    shell.input.joysticks[8] = FakePad("PS5 Controller")
    return shell


def _join(g, *devices):
    for device in devices:
        assert g.lobby.join(device)


# ---- one device each ---------------------------------------------------------------------------

def test_each_device_is_read_on_its_own(g):
    pressed = NoKeys({pg.K_SPACE: True})
    g.input.joysticks[7].buttons = {2}                              # X: shoot, on the first pad
    kb, first, second = (g.input.device_keys(pressed, d) for d in (KEYBOARD, 7, 8))
    assert kb[pg.K_SPACE] and not kb[pg.K_f]
    assert first[pg.K_f] and not first[pg.K_SPACE]
    assert not second[pg.K_f] and not second[pg.K_SPACE]
    assert not g.input.device_keys(pressed, 99)[pg.K_SPACE]         # a pad that is gone holds nothing


def test_a_pad_s_b_and_rb_are_its_call_and_its_trick(g):
    g.input.joysticks[7].buttons = {1, 5}
    keys = g.input.device_keys(NoKeys(), 7)
    assert keys[game.BREAKTHROUGH_KEY] and keys[game.SUPER_KEY]


# ---- the lobby ---------------------------------------------------------------------------------

def test_players_join_with_a_and_start_once_two_have(g, monkeypatch):
    held = {KEYBOARD: set(), 7: set(), 8: set()}
    monkeypatch.setattr(g, '_controls', lambda device: held.get(device, set()))
    held[7] = {'start'}
    g.update(STEP)
    assert g.vs == LOBBY                                             # no one has joined
    held[7] = {'select'}                                             # A: in
    g.update(STEP)
    held[7] = set()
    g.update(STEP)
    held[7] = {'start'}
    g.update(STEP)
    assert g.lobby.devices == [7] and g.vs == LOBBY                  # one is not a match
    held[KEYBOARD] = {'select'}                                      # ENTER, on a slot: the keyboard is in
    g.update(STEP)
    held[7] = set()
    g.update(STEP)
    held[7] = {'start'}
    g.update(STEP)
    assert g.lobby.devices == [7, KEYBOARD] and g.vs == INTRO


def test_a_fifth_player_waits(g):
    _join(g, KEYBOARD, 7, 8, 9)
    assert not g.lobby.join(10)


# ---- a match -----------------------------------------------------------------------------------

def _play_round(g, frames=None):
    for _ in range(int(INTRO_S * 60) + 2):
        g.update(STEP)
    assert g.vs == PLAYING
    g.sim.rules.round_frames = 120 if frames is None else frames
    while g.vs == PLAYING:
        g.update(STEP)


def test_everyone_is_the_phantom_once_and_the_match_ends(g):
    _join(g, KEYBOARD, 7, 8)
    g.start_match()
    hunters = []
    while g.vs != MATCH_OVER:
        assert g.vs == INTRO
        hunters.append(next(i for i, s in enumerate(g.sim.seats) if s.role == game.Seat.PHANTOM))
        _play_round(g)
        assert g.vs == ROUND_OVER
        for _ in range(int(versus_game.ROUND_OVER_S * 60) + 2):
            g.update(STEP)
    assert hunters == [0, 1, 2]
    assert sum(g.match.points) > 0


def test_every_runner_plays_maxed_out_in_their_own_colour(g):
    _join(g, KEYBOARD, 7, 8)
    g.start_match()
    runners = g.sim.runners
    assert [s.player.skin_color for s in runners] == ['pink', 'gold']
    for seat in runners:
        assert seat.player.can_trap and seat.player.aero_dash and seat.player.can_super
        assert seat.player.health == versus.pips(2, 1)


def test_each_round_is_a_new_street_and_the_same_street_for_everyone_in_it(g):
    _join(g, KEYBOARD, 7)
    g.start_match()
    def street():
        """The street's first fifteen chunks: its opening alone is plain ground in every round."""
        w = g.sim.world
        for chunk in range(15):
            w.generate_chunk(chunk)
        return sorted((p.x, p.y, p.width) for p in w.platforms) + sorted((o.x, o.otype) for o in w.obstacles)
    first = street()
    _play_round(g)
    for _ in range(int(versus_game.ROUND_OVER_S * 60) + 2):
        g.update(STEP)
    assert street()[:len(first)] != first


def test_versus_never_writes_the_save(g, tmp_path):
    _join(g, KEYBOARD, 7)
    g.start_match()
    _play_round(g)
    g._save()
    assert not os.path.exists(tmp_path / "save.json")


def test_escape_pauses_a_round_and_from_the_lobby_goes_to_the_menu(g):
    """ESC in a round went straight back to the lobby, the match thrown away (Aman: very poor
    mapping).  It pauses it; from the pause, BACK TO THE LOBBY; from the lobby, the menu."""
    _join(g, KEYBOARD, 7)
    g.start_match()
    esc = pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode='', scancode=0)
    assert g.handle_event(esc) and g.paused and g.vs == INTRO and g.handoff is None
    assert g.handle_event(esc) and not g.paused                    # ESC again: on with it
    g.handle_event(esc)
    g.pick('lobby', KEYBOARD)
    assert g.vs == LOBBY and not g.paused
    assert g.handle_event(esc) and g.handoff == 'menu'      # the window goes back to the game's menu


@pytest.mark.parametrize('stage', [LOBBY, INTRO, PLAYING, ROUND_OVER, MATCH_OVER])
def test_every_screen_draws(g, stage):
    _join(g, KEYBOARD, 7, 8)
    if stage != LOBBY:
        g.start_match()
        for _ in range(30):
            g.update(STEP)
        if stage != INTRO:
            _play_round(g, frames=600 if stage == PLAYING else 60)
        if stage == MATCH_OVER:
            g.match.round = g.match.players
        g.vs = stage
    g.draw()


# ---- over the network ----------------------------------------------------------------------------

def test_a_host_and_a_friend_play_a_whole_match_and_agree_on_it(monkeypatch, tmp_path):
    import time
    from phantom_chase import netplay
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    host_lobby = netplay.NetLobby.hosting(port=0)
    join_lobby = netplay.NetLobby.joining('127.0.0.1', host_lobby.link.port)
    host = versus_game.build_net(game, host_lobby)()
    friend = versus_game.build_net(game, join_lobby)()
    try:
        start = {'now': False}
        monkeypatch.setattr(host, '_controls', lambda device: {'start'} if start['now'] and device == KEYBOARD else set())
        monkeypatch.setattr(friend, '_controls', lambda device: set())
        for _ in range(300):
            host.update(STEP)
            friend.update(STEP)
            if host_lobby.players() == 2 and join_lobby.seat == 1:
                break
            time.sleep(0.002)
        host.draw(), friend.draw()                              # the lobby, both ends
        start['now'] = True
        host.update(STEP)
        start['now'] = False
        for _ in range(300):
            host.update(STEP)
            friend.update(STEP)
            if friend.vs != versus_game.NET_LOBBY:
                break
            time.sleep(0.002)
        assert host.vs == friend.vs == INTRO and host.match_seed == friend.match_seed
        assert (host.you, friend.you) == (0, 1)
        presses = {host: 0, friend: 0}
        for g in (host, friend):
            g.input.game_keys = (lambda who: lambda pressed: game.ActionKeys(
                [pg.K_SPACE] if presses[who] % 40 == 0 else [pg.K_LSHIFT] if presses[who] % 90 < 20 else []))(g)
        shortened = set()
        for _ in range(8000):
            for g in (host, friend):
                if g.vs == INTRO and (g, g.match.round) not in shortened:
                    g.sim.rules.round_frames = 400                 # both shorten it before frame 0
                    shortened.add((g, g.match.round))
                presses[g] += 1
                g.update(STEP)
            time.sleep(0.0003)
            if host.vs == friend.vs == MATCH_OVER:
                break
        assert host.vs == friend.vs == MATCH_OVER
        assert host.match.points == friend.match.points
        assert host.session.desync is None and friend.session.desync is None
        host.draw(), friend.draw()
    finally:
        host_lobby.link.close()
        join_lobby.link.close()


def _started_pair(monkeypatch, tmp_path):
    """A host and a friend over localhost UDP, their match begun."""
    import time
    from phantom_chase import netplay
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    hl = netplay.NetLobby.hosting(port=0)
    jl = netplay.NetLobby.joining('127.0.0.1', hl.link.port)
    host, friend = versus_game.build_net(game, hl)(), versus_game.build_net(game, jl)()
    for _ in range(300):
        host.update(STEP), friend.update(STEP)
        if hl.players() == 2 and jl.seat == 1:
            break
        time.sleep(0.002)
    hl.start(77)
    for _ in range(300):
        host.update(STEP), friend.update(STEP)
        if friend.vs != versus_game.NET_LOBBY:
            break
        time.sleep(0.002)
    assert host.vs == friend.vs == INTRO
    return host, friend, hl, jl


def test_quick_chat_crosses_the_network_and_shows_over_the_sender(monkeypatch, tmp_path):
    import time
    host, friend, hl, jl = _started_pair(monkeypatch, tmp_path)
    try:
        keys = {'host': NoKeys(), 'friend': NoKeys()}
        whose = {'now': 'host'}
        monkeypatch.setattr(versus_game.pygame.key, 'get_pressed', lambda: keys[whose['now']])
        keys['host'] = NoKeys({pg.K_1: True})
        whose['now'] = 'host'
        host.update(STEP)
        for _ in range(100):
            whose['now'] = 'friend'
            friend.update(STEP)
            whose['now'] = 'host'
            host.update(STEP)
            if friend.chat.showing(0, pg.time.get_ticks() / 1000):
                break
            time.sleep(0.002)
        assert friend.chat.showing(0, pg.time.get_ticks() / 1000) == "NICE!"
        whose['now'] = 'friend'
        friend.draw()                                            # the bubble, over P1
    finally:
        hl.link.close(), jl.link.close()


def test_holding_view_keeps_the_face_buttons_out_of_the_run(monkeypatch, tmp_path):
    host, friend, hl, jl = _started_pair(monkeypatch, tmp_path)
    try:
        pad_ = FakePad()
        friend.input.joysticks[3] = pad_
        for _ in range(int(INTRO_S * 60) + 2):
            friend.update(STEP)
        assert friend.vs == PLAYING
        pad_.buttons = {6, 0}                                    # VIEW + A: chat, not a jump
        friend.update(STEP)
        mine = friend.session.inputs[friend.session.local]
        assert mine[max(mine)] & 1 == 0                          # no jump went in
        assert friend.chat.said[1][0] == "NICE!"                 # VIEW + A: the first phrase, said
    finally:
        hl.link.close(), jl.link.close()


# ---- ONLINE: host a room, join with its code ------------------------------------------------------

def _key(char=None, key=None, mod=0):
    return pg.event.Event(pg.KEYDOWN, key=key if key is not None else ord(char.lower()), mod=mod,
                          unicode=char or '', scancode=0)


def test_a_room_s_code_is_copied_for_the_host_and_pasted_in_by_a_friend(monkeypatch, tmp_path):
    import time
    from phantom_chase import challenge, netplay
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    clip = {'text': ''}
    monkeypatch.setattr(challenge, 'copy', lambda t: clip.update(text=t) or True)
    monkeypatch.setattr(challenge, 'paste', lambda: clip['text'])
    host, friend = versus_game.build_net(game)(), versus_game.build_net(game)()
    try:
        assert host.vs == friend.vs == versus_game.ONLINE
        host.draw()
        host.handle_event(_key(key=pg.K_RETURN))                    # HOST A ROOM
        assert host.vs == versus_game.NET_LOBBY and host.copied and clip['text'] == host.code
        assert netplay.parse_room_code(host.code)[1] == host.net.link.port
        host.draw()
        friend.handle_event(_key(key=pg.K_RIGHT))                   # JOIN WITH A CODE
        friend.handle_event(_key(key=pg.K_RETURN))                  # ...from the clipboard
        assert friend.vs == versus_game.NET_LOBBY and friend.net.host[1] == host.net.link.port
        for _ in range(300):
            host.update(STEP), friend.update(STEP)
            if host.net.players() == 2 and friend.net.seat == 1:
                break
            time.sleep(0.002)
        assert host.net.players() == 2 and friend.net.seat == 1
    finally:
        for g in (host, friend):
            if g.net is not None:
                g.net.link.close()


def test_a_code_can_be_typed_and_a_wrong_one_says_so(monkeypatch, tmp_path):
    from phantom_chase import challenge, netplay
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    monkeypatch.setattr(challenge, 'paste', lambda: 'not a code')
    g = versus_game.build_net(game)()
    g.handle_event(_key(key=pg.K_RIGHT))
    g.handle_event(_key(key=pg.K_RETURN))                           # nothing typed, nothing pasted
    assert g.vs == versus_game.ONLINE and g.note
    for ch in "PC12345":
        g.handle_event(_key(ch))
    g.handle_event(_key(key=pg.K_RETURN))
    assert g.vs == versus_game.ONLINE and "ROOM CODE" in g.note
    g.draw()
    code = netplay.room_code('127.0.0.1', 50999)
    g.typed = ''
    for ch in code.replace('-', ''):
        g.handle_event(_key(ch))
    g.handle_event(_key(key=pg.K_RETURN))
    try:
        assert g.vs == versus_game.NET_LOBBY and g.net.host == ('127.0.0.1', 50999)
    finally:
        g.net.link.close()


def test_on_a_pad_the_d_pad_chooses_and_a_goes(monkeypatch, tmp_path):
    from phantom_chase import challenge
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    monkeypatch.setattr(challenge, 'copy', lambda t: True)
    g = versus_game.build_net(game)()
    pad_ = FakePad()
    g.input.joysticks[5] = pad_
    pad_.hat = (1, 0)                                               # D-pad right
    g.update(STEP)
    pad_.hat = (0, 0)
    g.update(STEP)
    assert g.choice == 'join'
    pad_.hat = (-1, 0)
    g.update(STEP)
    pad_.hat = (0, 0)
    pad_.buttons = {0}                                              # A, on HOST A ROOM
    g.update(STEP)
    try:
        assert g.vs == versus_game.NET_LOBBY and g.net.host is None
    finally:
        g.net.link.close()


# ---- watching ------------------------------------------------------------------------------------

def test_a_watcher_sees_the_whole_match_the_players_play(monkeypatch, tmp_path):
    import time
    from phantom_chase import netplay
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    hl = netplay.NetLobby.hosting(port=0)
    jl = netplay.NetLobby.joining('127.0.0.1', hl.link.port)
    wl = netplay.NetLobby.joining('127.0.0.1', hl.link.port, watch=True)
    host, friend, watcher = (versus_game.build_net(game, lobby)() for lobby in (hl, jl, wl))
    late = None
    machines = [host, friend, watcher]
    try:
        for _ in range(400):
            for m in machines:
                m.update(STEP)
            if hl.players() == 2 and jl.seat == 1 and wl.seat == netplay.MAX_SEATS:
                break
            time.sleep(0.002)
        assert wl.is_watcher and hl.watchers == [netplay.MAX_SEATS]
        hl.start(321)
        for _ in range(400):
            for m in machines:
                m.update(STEP)
            if all(m.vs == INTRO for m in machines):
                break
            time.sleep(0.002)
        assert watcher.you is None and watcher.session.watching
        for g in (host, friend):
            g.input.game_keys = lambda pressed, g=g: game.ActionKeys(
                [pg.K_SPACE] if g.sim.frame % 45 == 0 else [pg.K_LSHIFT] if g.sim.frame % 80 < 15 else [])
        shortened = set()
        for tick in range(9000):
            if tick == 200:                                       # someone comes to watch part way
                ll = netplay.NetLobby.joining('127.0.0.1', hl.link.port, watch=True)
                late = versus_game.build_net(game, ll)()
                machines.append(late)
            for m in machines:
                if m.vs == INTRO and (m, m.match.round) not in shortened:
                    m.sim.rules.round_frames = 300
                    shortened.add((m, m.match.round))
                m.update(STEP)
            time.sleep(0.0002)
            if all(m.vs == MATCH_OVER for m in machines):
                break
        assert all(m.vs == MATCH_OVER for m in machines)
        assert watcher.match.points == host.match.points == friend.match.points
        assert late.match.points == host.match.points             # it started with the score so far
        assert watcher.session.desync is None and watcher.session.rollbacks == 0
        watcher.draw()
    finally:
        for m in machines:
            m.net.link.close()


def test_the_runners_row_makes_them_teammates_for_the_match(g, monkeypatch):
    held = {KEYBOARD: set(), 7: set(), 8: set()}
    monkeypatch.setattr(g, '_controls', lambda device: held.get(device, set()))
    _join(g, KEYBOARD, 7, 8)
    g.focus = 'side'
    held[8] = {'select'}
    g.update(STEP)
    held[8] = set()
    assert g.teammates
    g.draw()
    g.start_match()
    assert g.sim.rules.teammates
    g.draw()


def test_the_host_s_settings_reach_everyone_in_start():
    from phantom_chase import netplay
    lobby = netplay.NetLobby.hosting(port=0)
    try:
        for i in range(1, 4):
            lobby.roster[i] = ('127.0.0.1', 40000 + i)
        lobby.start(seed=5, phantoms=2, teammates=True)
        joiner = netplay.NetLobby(netplay.UdpLink(0), ('127.0.0.1', lobby.link.port))
        joiner.seat = 1
        joiner._start_from(lobby._start_message())
        assert (joiner.phantoms, joiner.teammates) == (2, True)
        joiner.link.close()
    finally:
        lobby.link.close()


def test_leaving_an_online_lobby_with_escape_does_not_crash(monkeypatch, tmp_path):
    """ESC closed the socket at once, and the frame drawn after it asked the closed socket its
    port: WinError 10038 (Aman's crash, 11 November).  The socket closes once the window is
    handed back, and nothing is drawn after ESC."""
    from phantom_chase import challenge
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    monkeypatch.setattr(challenge, 'copy', lambda t: True)
    g = versus_game.build_net(game)()
    g.host_room()
    esc = pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode='', scancode=0)
    assert g.handle_event(esc) and g.handoff == 'menu'
    g.update(STEP)
    g.draw()                                                    # what crashed
    pg.event.clear()
    pg.event.post(esc)
    g.handoff = None
    assert g.run() == 'menu'
    assert g.net.link.sock.fileno() == -1                       # closed, once handed back


def test_a_crash_in_versus_says_it_was_versus(g):
    """The report read 'mode: hunter, run: ordinary' for a crash in the online lobby; with P1 the
    Phantom, the Game's own context would have crashed on the missing runner."""
    assert g.crash_context()['screen'] == 'versus lobby'
    _join(g, KEYBOARD, 7)
    g.start_match()
    ctx = g.crash_context()
    assert ctx['run'] == 'versus on one screen' and ctx['round'] == '1 of 2' and 'mode' not in ctx


# ---- a controller, all the way through ---------------------------------------------------------------

def test_pads_go_with_the_window_from_the_menu_to_versus_and_back(monkeypatch, tmp_path):
    """SDL says a pad is plugged in once, when the game starts; the game handed to versus was a new
    one that had never heard it, so no pad worked there, nor in the menu after (Aman, 11 November)."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    menu = game.Game()
    menu.input.joysticks[7] = pad_ = FakePad()
    for handoff in ('versus', 'online', 'menu'):
        nxt = game._next_game(handoff, menu)
        assert nxt.input.pad(7) is not None and nxt.input.pad(7).device is pad_, handoff
        if handoff == 'versus':
            pad_.buttons = {0}
            nxt.update(STEP)
            assert nxt.lobby.devices == [7]                       # A joins, on the pad from the menu
            pad_.buttons = set()
        menu = nxt


def test_b_with_no_one_joined_goes_back_to_the_menu(g):
    pad_ = g.input.joysticks[7]
    pad_.buttons = {1}                                            # B, from a pad that has not joined
    g.update(STEP)
    assert g.handoff == 'menu'


def test_b_on_a_joined_pad_leaves_and_start_in_a_round_pauses_it(g):
    pad_ = g.input.joysticks[7]
    _join(g, 7, 8)
    pad_.buttons = {1}
    g.update(STEP)
    assert g.lobby.devices == [8] and g.handoff is None
    pad_.buttons = set()
    g.update(STEP)
    _join(g, 7)
    g.start_match()
    pad_.buttons = {7}                                            # START
    g.update(STEP)
    assert g.paused and g.vs == INTRO and g.match is not None     # the match waits: it is not thrown away
    pad_.buttons = set()
    g.update(STEP)
    pad_.buttons = {7}                                            # START again: on with it
    g.update(STEP)
    assert not g.paused


def test_b_on_the_online_screen_goes_back_to_the_menu(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = versus_game.build_net(game)()
    g.input.joysticks[5] = pad_ = FakePad()
    pad_.buttons = {1}
    g.update(STEP)
    assert g.handoff == 'menu'


# ---- the kit on screen: every runner's bomb and trap --------------------------------------------

def _round(g):
    _join(g, KEYBOARD, 7, 8)
    g.start_match()
    g.vs = PLAYING
    return [s for s in g.sim.seats if s.role == game.Seat.RUNNER]


def _words(g, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    g.draw()
    return drawn


def test_each_runner_s_card_shows_their_reversal_and_their_trap(g, monkeypatch):
    """A runner had a super and a trap and nothing on screen said whether either was ready."""
    runners = _round(g)
    runners[0].super_charge = game.SUPER_CHARGE
    words = _words(g, monkeypatch)
    assert words.count("REVERSAL") == len(runners) and words.count("TRAP") == len(runners)
    assert g.card_super(runners[0]) == ('ready', 1.0)
    assert g.card_super(runners[1]) == ('charging', 0.0)
    runners[1].hunt = game.REVERSAL_FRAMES // 2
    assert g.card_super(runners[1]) == ('hunting', 0.5)
    assert "HUNT" in _words(g, monkeypatch)


def test_every_runner_s_bomb_and_trap_are_drawn_on_the_street(g, monkeypatch):
    """Only the run on your own drew a bomb or a trap: in versus they flew and stuck unseen."""
    runners = _round(g)
    seen = []
    monkeypatch.setattr(g, '_draw_super', lambda cam_x, t: seen.append(g.sim.seat))
    g.draw()
    assert seen == runners and g.sim.seat is g.sim.seats[0]     # each runner's, and the sim put back
    trapped = []
    monkeypatch.setattr(game.traps, 'draw_trap', lambda surface, trap, cam_x: trapped.append(trap))
    runners[1].trap = game.traps.Trap(runners[1].player.world_x, game.GROUND_Y - 40, 0, 0)
    g.draw()
    assert trapped == [runners[1].trap]


def test_a_runner_s_throw_is_named_by_their_own_device(g):
    """The throw said Q over a runner on a pad: the label read the machine's last device."""
    _round(g)
    on_pad = next(i for i, d in enumerate(g.lobby.devices) if d == 7 and g.sim.seats[i].role == game.Seat.RUNNER)
    on_keys = next((i for i, d in enumerate(g.lobby.devices) if d == KEYBOARD and g.sim.seats[i].role == game.Seat.RUNNER), None)
    assert g.label_for(on_pad) == "RB"
    if on_keys is not None:
        assert g.label_for(on_keys) == "Q"
    g.input.last_device = 'keyboard'
    g.sim.seat = g.sim.seats[on_pad]
    g._label_seat = on_pad
    assert g.super_label() == "RB"


def test_the_round_s_page_shows_each_side_s_buttons_on_the_devices_they_hold(g):
    """It said DASH SPRINTS and SUPER: ITS TRICK, which named no button anyone could press."""
    _join(g, 7, KEYBOARD)
    g.start_match()
    assert g.lobby.devices[g.match.phantom_seats()[0]] == 7                     # the first round's Phantom is on the pad
    (_, _, phantom, _), (_, _, runners, _) = g.intro_rows()
    keys = {move: shown for shown, move, _ in phantom + runners}
    controls = g.pad_controls()
    assert {name: shown for shown, name, _ in phantom} == {name: [('pad', controls[move][0], 'xbox')] for move, (name, _) in hands_view.NAMES.items()}
    assert keys['REVERSAL'] == [('key', game.key_label(game.SUPER_KEY).upper())]            # the runner has the keyboard
    assert len(keys['TRAP']) == 2


@pytest.mark.parametrize('bots_in, two', [(0, False), (0, True), (1, False)])
def test_the_round_s_page_fits_the_screen(g, monkeypatch, bots_in, two):
    """The longest names there can be, both devices' keys on a row, two Phantoms."""
    _join(g, KEYBOARD, 7, 8)
    g.lobby.add_bot('hard') if bots_in or two else g.lobby.join(9)
    g.two_phantoms = two
    monkeypatch.setattr(g, 'player_name', lambda i: 'W' * game.NAME_MAX)
    g.start_match()
    right, real = [], game.gfx.blit
    monkeypatch.setattr(game.gfx, 'blit', lambda surf, art, at, *a, **k: (
        right.append((at[0] + art.get_width(), at[1] + art.get_height())) if surf is game.screen and art.get_width() < game.WIDTH else None) or real(surf, art, at, *a, **k))
    g._draw_intro(game.screen)
    assert right and max(x for x, _ in right) <= game.WIDTH and max(y for _, y in right) <= game.HEIGHT
    number = g.menu.row_text("5", 96, (255, 255, 255)).get_width()
    title = g.menu.row_text(f"{'W' * game.NAME_MAX} IS THE PHANTOM", 58, (255, 255, 255)).get_width()
    assert g.menu.MENU_LEFT + title < game.WIDTH - g.menu.MENU_LEFT - number


def test_the_match_s_card_breaks_the_screen_afresh_each_match_and_lists_the_winner_first(g):
    _join(g, KEYBOARD, 7, 8)
    for _ in range(2):
        g.start_match()
        _play_round(g)
        assert g._go_at is None
        g.match.points[:] = [1, 4, 2]
        g.match.round, g.vs = g.match.players, MATCH_OVER
        g.draw()
        assert g._go_at is not None and g._go_break is not None
    won, _, rows = g.standings()
    assert won == f"{g.player_name(1)} WINS" and [p for _, p, _ in rows] == [4, 2, 1]


# ---- the Phantom is HUNT's (Aman, 1 January) ----------------------------------------------------

@pytest.mark.parametrize('bound', [{}, {'dash': 'lb', 'shoot': 'y'}])
@pytest.mark.parametrize('move', hands.MOVES)
def test_each_of_its_moves_is_on_a_button_of_its_own_on_its_player_s_own_device(g, monkeypatch, move, bound):
    """One press is that move and no other, whatever the player has bound; and a runner's pad is a runner's."""
    g.input.pad_bindings.update(bound)
    _join(g, 7, KEYBOARD)
    g.start_match()                                             # round 1: P1, on the pad, is the Phantom
    monkeypatch.setattr(game.pad.PadDevice, 'held',
                        lambda self, control: control == g.pad_controls()[move][0])
    monkeypatch.setattr(pg.key, 'get_pressed', lambda: NoKeys())
    mine, theirs = g.seat_keys()
    assert hands.Pad.read(mine).asked == {move}
    assert not any(theirs[k] for k in game.SIM_KEYS)
    monkeypatch.setattr(game.pad.PadDevice, 'held', lambda self, control: False)
    g.match.round = 1
    g.start_round()                                             # round 2: P2, on the keyboard
    key = g.key_controls().get(move) or g.input.bindings[move]
    monkeypatch.setattr(pg.key, 'get_pressed', lambda: NoKeys({key: True}))
    assert hands.Pad.read(g.seat_keys()[1]).asked == {move}


def test_what_only_its_player_needs_is_shown_only_for_a_phantom_played_here(g, monkeypatch):
    """Over a bot's Phantom there is no button to press; in STEALTH nothing over its head gives it away."""
    marked, real = [], hands_view.draw_ready
    monkeypatch.setattr(hands_view, 'draw_ready', lambda *a, **k: marked.append(1) or real(*a, **k))
    _join(g, 7, KEYBOARD)
    g.start_match()
    g.vs = PLAYING
    g.draw()
    assert marked and any("PHANTOM" in str(i) for i in ("PHANTOM",))
    tags = len(g.tag_layout(0))
    g.sim.enemy.current_ability = 'stealth'
    marked.clear()
    g.draw()
    assert not marked and len(g.tag_layout(0)) == tags - 1
    g.sim.enemy.current_ability = None
    monkeypatch.setattr(g, 'slot_level', lambda i: 'easy')
    g.draw()
    assert not marked


def test_a_runner_who_loses_a_pip_has_how_many_are_left_over_their_head(g, monkeypatch):
    _join(g, 7, KEYBOARD)
    g.start_match()
    g.vs = PLAYING
    g.draw()
    said = _words(g, monkeypatch)
    p = g.sim.seats[1].player
    p.health -= 1
    g.sim.frame += 1
    g.draw()
    assert any(f"{p.health} LEFT" in s for s in said), said


# ---- bots in the lobby (Aman, 11 November) -----------------------------------------------------

def _press(g, monkeypatch, device, *controls):
    """Press *controls* on *device* for a frame, then let go."""
    held = {device: set(controls)}
    monkeypatch.setattr(g, '_controls', lambda d: held.get(d, set()))
    g.update(STEP)
    held[device] = set()
    g.update(STEP)


def test_an_open_slot_picked_gets_a_bot_and_picked_again_its_level_goes_up(g, monkeypatch):
    _join(g, 7)
    assert g.focus == 'slot0'
    _press(g, monkeypatch, 7, 'right')
    assert g.focus == 'slot1'
    for level in versus_game.bots.LEVELS:
        _press(g, monkeypatch, 7, 'select')
        assert g.lobby.bot_level(1) == level
    _press(g, monkeypatch, 7, 'select')
    assert g.lobby.devices == [7]                                   # past HARD: no bot


def test_a_player_s_slot_is_theirs_and_they_leave_it_themselves(g, monkeypatch):
    """B made a bot on the keyboard and left on a pad, and a pad's RB turned someone else's slot into
    a bot.  Another player's slot is theirs; B (or BACKSPACE) is leaving, on every device."""
    _join(g, 7, KEYBOARD)
    _press(g, monkeypatch, 7, 'right')                              # P2's slot: the keyboard's
    _press(g, monkeypatch, 7, 'select')
    assert g.lobby.devices == [7, KEYBOARD]
    _press(g, monkeypatch, KEYBOARD, 'leave')                       # BACKSPACE
    assert g.lobby.devices == [7]


def test_one_person_and_a_bot_is_a_match_and_the_bot_plays_its_seat(g, monkeypatch):
    _join(g, 7)
    g.lobby.add_bot('hard')
    assert g.lobby.ready()
    g.start_match()
    g.vs = PLAYING
    bot_seat = g.sim.seats[1]
    for _ in range(240):
        g.update(STEP)
    assert g.match.phantom_seats() == (0,) and bot_seat.role == game.Seat.RUNNER
    assert bot_seat.player.jump_count > 0 or bot_seat.player.dash_timer or bot_seat.player.distance > 0


def test_a_bot_takes_its_turn_as_the_phantom(g):
    _join(g, 7)
    g.lobby.add_bot('normal')
    g.start_match()
    g.match.round = 1
    g.start_round()
    assert g.sim.seats[1].role == game.Seat.PHANTOM
    g.vs = PLAYING
    for _ in range(120):
        g.update(STEP)
    assert g.sim.enemy.pilot is not None and g.sim.seats[1].keys is not None


def test_none_but_bots_is_not_a_match(g):
    g.lobby.add_bot('easy')
    g.lobby.add_bot('easy')
    assert not g.lobby.ready()


def test_with_the_room_s_phantom_a_bot_everyone_runs_every_round(g, monkeypatch):
    _join(g, 7, 8)
    g.focus = 'phantom'
    for want in ('easy', 'normal', 'hard', None):
        _press(g, monkeypatch, 7, 'select')
        assert g.bot_phantom == want
    _press(g, monkeypatch, 7, 'left')                               # LEFT on a setting: the other way
    assert g.bot_phantom == 'hard'
    g.bot_phantom = 'hard'
    assert g.lobby.ready(bot_phantom=True)
    g.start_match()
    assert g.match.players == 3 and g.match.rounds() == versus.COOP_ROUNDS
    for _ in range(g.match.rounds()):
        assert g.match.phantom_seats() == (2,)
        g.start_round()
        assert [s.role for s in g.sim.seats] == [game.Seat.RUNNER, game.Seat.RUNNER, game.Seat.PHANTOM]
        g.match.round += 1


def test_one_person_against_the_room_s_bot_phantom_is_a_match(g):
    _join(g, 7)
    assert not g.lobby.ready() and g.lobby.ready(bot_phantom=True)


def test_slowed_frames_never_step_a_bot(g):
    """A bot is asked for its keys once a step: the frames latched while time is slowed must not
    ask it again, or it would see the run twice and be a different bot in every room."""
    _join(g, 7)
    g.lobby.add_bot('hard')
    g.start_match()
    g.vs = PLAYING
    asked = []
    real = versus_game.bots.RunnerBot.__call__
    versus_game.bots.RunnerBot.__call__ = lambda self, sim, seat: asked.append(sim.frame) or real(self, sim, seat)
    try:
        g.sim.time_scale = 0.25                 # nothing in the game slows the room now: the shell still must cope
        g._lag = 0.0
        for _ in range(8):
            g.advance(game.Game.STEP)
    finally:
        versus_game.bots.RunnerBot.__call__ = real
    assert len(asked) == len(set(asked))


def test_the_lobby_and_a_round_with_bots_draw(g):
    _join(g, 7)
    g.lobby.add_bot('easy')
    g.bot_phantom = 'normal'
    g.draw()
    g.start_match()
    g.draw()
    g.vs = PLAYING
    g.draw()


def test_the_room_s_bot_phantom_has_its_own_colour_and_its_intro_names_no_phantom_buttons(g):
    _join(g, 7, 8, 9, KEYBOARD)
    g.bot_phantom = 'hard'
    g.start_match()
    assert g.colour(4) == versus_game.RGB[4] and g.player_name(4) == "BOT"
    ((whose, _, rows, last),) = g.intro_rows()                 # nobody in the room plays it
    assert whose.startswith("THE RUNNERS") and "SURVIVE IT" in last and "AMBUSH" not in [move for _, move, _ in rows]
    g.draw()
    g.vs = PLAYING
    g.draw()


# ---- one cursor, for the keyboard, every pad and the mouse (Aman, 13 November) -------------------------
# "text hard to read in versus screen. add clickable options too in versus and friends screens" and
# "very poor keyboard and controller controls and mapping in friends section and all its options".

def _click(g, pos, button=1):
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, pos=pos, button=button))


def _hover(g, pos):
    g.handle_event(pg.event.Event(pg.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))


def _rect(g, what):
    return next(r for i, r, _ in g.items() if i == what)


@pytest.fixture
def plain_mouse(monkeypatch):
    """Clicks at the positions given: the window's scaling is not what is being tested."""
    monkeypatch.setattr(game, 'logical_event', lambda event: event)


def test_the_lobby_is_clicked_through(g, plain_mouse):
    _hover(g, _rect(g, 'slot0').center)
    assert g.focus == 'slot0'
    _click(g, _rect(g, 'slot0').center)                         # the keyboard is in
    _click(g, _rect(g, 'slot1').center)                         # ...and a bot beside it
    assert g.lobby.devices[0] == KEYBOARD and g.lobby.bot_level(1) == 'easy'
    _click(g, (_rect(g, 'phantom').right - 10, _rect(g, 'phantom').centery))   # its right: the next one
    assert g.bot_phantom == 'easy'
    _click(g, (_rect(g, 'phantom').x + 10, _rect(g, 'phantom').centery))   # ...its left: the one before
    assert g.bot_phantom is None
    _hover(g, _rect(g, 'start').center)
    assert g.focus == 'start'
    _click(g, _rect(g, 'start').center)
    assert g.vs == INTRO


def test_the_key_strip_s_back_is_clicked_to_leave(g, plain_mouse):
    g.draw()
    _click(g, g._strip_back.center)
    assert g.handoff == 'menu'


def test_the_cursor_goes_down_to_the_settings_and_back_up_to_the_slot_it_left(g, monkeypatch):
    _join(g, 7, 8)
    _press(g, monkeypatch, 7, 'right')
    _press(g, monkeypatch, 7, 'right')
    assert g.focus == 'slot2'
    _press(g, monkeypatch, 7, 'down')
    assert g.focus == 'phantom'
    _press(g, monkeypatch, 7, 'up')
    assert g.focus == 'slot2'


def test_the_left_stick_and_wasd_move_the_cursor_as_the_d_pad_and_arrows_do(g, monkeypatch):
    pad_ = g.input.joysticks[7]
    pad_.axes[0] = 1.0                                          # left stick, right
    g.update(STEP)
    pad_.axes[0] = 0.0
    g.update(STEP)
    assert g.focus == 'slot1'
    monkeypatch.setattr(pg.key, 'get_pressed', lambda: NoKeys({pg.K_a: True}))
    g.update(STEP)
    assert g.focus == 'slot0'


def test_a_setting_that_does_not_apply_is_passed_over_and_says_why(g, monkeypatch):
    _join(g, 7)
    _press(g, monkeypatch, 7, 'down')
    assert g.focus == 'phantom'
    _press(g, monkeypatch, 7, 'down')                           # TEAMS and RUNNERS take more players
    assert g.focus == 'start' or g.focus == 'phantom'
    assert g.focus not in ('teams', 'side')
    assert "FOUR" in g.row_words('teams')[1] and "THREE" in g.row_words('side')[1]


def test_a_pad_not_in_yet_joins_with_a_wherever_the_cursor_is(g, monkeypatch):
    _join(g, KEYBOARD)
    g.lobby.add_bot('easy')
    g.focus = 'start'
    _press(g, monkeypatch, 8, 'select')                         # the friend picking up a pad: in, not START
    assert g.lobby.devices[-1] == 8 and g.vs == LOBBY


def test_each_slot_says_what_picking_it_does_in_the_buttons_of_the_device_in_use(g):
    _join(g, KEYBOARD)
    g.lobby.add_bot('normal')
    assert g.slot_hint(1) == "ENTER: MAKE IT HARD" and g.slot_hint(2) == "ENTER: ADD A BOT"
    assert g.slot_hint(0) == "BACKSPACE: LEAVE"
    g._nav = 7
    assert g.slot_hint(2) == "A: JOIN"                          # that pad is not in yet


def test_a_paused_round_does_not_go_on_and_resume_carries_it_on(g, monkeypatch):
    _join(g, 7, 8)
    g.start_match()
    g.vs = PLAYING
    g.toggle_pause()
    frame = g.sim.frame
    for _ in range(30):
        g.update(STEP)
    assert g.sim.frame == frame and g.paused
    _press(g, monkeypatch, 7, 'select')                         # RESUME, where the cursor starts
    assert not g.paused
    assert g.sim.frame > frame                                  # on again


def test_the_result_s_buttons_play_again_or_go_to_the_lobby(g, plain_mouse, monkeypatch):
    _join(g, 7, 8)
    g.start_match()
    g.match.round = g.match.players
    g.vs, g.focus = MATCH_OVER, 'again'
    g.draw()
    _press(g, monkeypatch, 7, 'select')
    assert g.vs == INTRO and g.match.round == 0
    g.match.round = g.match.players
    g.vs, g.focus = MATCH_OVER, 'again'
    _click(g, _rect(g, 'lobby').center)
    assert g.vs == LOBBY


def _sizes(g, monkeypatch, draw):
    sizes, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface',
                        lambda text, size, *a, **k: sizes.append((size, str(text))) or real(text, size, *a, **k))
    draw(game.screen)
    return sizes


def test_nothing_on_the_lobby_or_over_a_round_is_too_small_to_read(g, monkeypatch):
    """The lobby's lines were 18-20 px straight on the bright city, its BOT tags 18, the intro's
    controls 20 and 18.  The screens sit on the menus' darkened page now, and no line is under
    TEXT_MIN_PX."""
    _join(g, KEYBOARD, 7, 8)
    g.lobby.add_bot('hard')
    for focus in ('slot0', 'slot3', 'phantom', 'start'):
        g.focus = focus
        assert min(_sizes(g, monkeypatch, g._draw_lobby))[0] >= versus_game.TEXT_MIN_PX
    g.start_match()
    assert min(_sizes(g, monkeypatch, g._draw_intro))[0] >= versus_game.TEXT_MIN_PX
    g.toggle_pause()                                        # the run's own pause menu, at its sizes
    assert [r for _, r, _ in g._pause_items()] == [game.MenuSystem.column_row(k) for k in range(len(g.PAUSE_ITEMS))]
    g.match.round, g._go_settled = g.match.players, True    # its card, built
    assert min(_sizes(g, monkeypatch, g._draw_match_over))[0] >= versus_game.TEXT_MIN_PX


def test_the_round_s_cards_are_not_in_14_px_print(g, monkeypatch):
    _round(g)
    assert min(_sizes(g, monkeypatch, g._draw_hud))[0] >= 16


def test_the_lobby_is_on_the_menus_darkened_page(g, monkeypatch):
    drawn = []
    monkeypatch.setattr(g.menu, 'draw_page', lambda surface, chase=True: drawn.append(chase))
    g.draw()
    assert drawn


# ---- online, the same -------------------------------------------------------------------------------

def test_host_join_and_watch_are_clicked(monkeypatch, tmp_path, plain_mouse):
    from phantom_chase import challenge
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    monkeypatch.setattr(challenge, 'copy', lambda t: True)
    monkeypatch.setattr(challenge, 'paste', lambda: 'not a code')
    g = versus_game.build_net(game)()
    _hover(g, _rect(g, 'watch').center)
    assert g.choice == 'watch'
    _click(g, _rect(g, 'join').center)                          # nothing on the clipboard: it says so
    assert g.vs == versus_game.ONLINE and g.note
    _click(g, _rect(g, 'host').center)
    try:
        assert g.vs == versus_game.NET_LOBBY and g.net.host is None
    finally:
        g.net.link.close()


def test_typing_a_code_is_not_read_as_wasd(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = versus_game.build_net(game)()
    g.choice = 'join'
    monkeypatch.setattr(pg.key, 'get_pressed', lambda: NoKeys({pg.K_d: True}))
    g.update(STEP)
    g.handle_event(_key('D'))
    assert g.choice == 'join' and g.typed == 'D'


def _hosting(monkeypatch, tmp_path, players):
    from phantom_chase import challenge
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    copied = []
    monkeypatch.setattr(challenge, 'copy', lambda t: copied.append(t) or True)
    g = versus_game.build_net(game)()
    g.host_room()
    for k in range(1, players):
        g.net.roster[k] = ('127.0.0.1', 40000 + k)
    return g, copied


def test_the_host_s_room_is_clicked_too(monkeypatch, tmp_path, plain_mouse):
    g, copied = _hosting(monkeypatch, tmp_path, 3)
    try:
        g.draw()
        _click(g, _rect(g, 'side').center)
        assert g.teammates
        _click(g, _rect(g, 'copy').center)
        assert copied[-1] == g.code
        assert not dict((i, ok) for i, _, ok in g.items())['teams']     # 2v2 takes four
        _click(g, _rect(g, 'start').center)
        assert g.net.started
    finally:
        g.net.link.close()


def test_online_start_asks_before_leaving_and_sends_nothing_while_it_asks(monkeypatch, tmp_path):
    host, friend, hl, jl = _started_pair(monkeypatch, tmp_path)
    try:
        pad_ = FakePad()
        friend.input.joysticks[3] = pad_
        for _ in range(int(INTRO_S * 60) + 2):
            friend.update(STEP)
        assert friend.vs == PLAYING
        pad_.buttons = {7}                                          # START
        friend.update(STEP)
        assert friend.paused and friend.handoff is None and friend.vs == PLAYING
        pad_.buttons = set()
        friend.input.game_keys = lambda pressed: game.ActionKeys([pg.K_SPACE])   # jump held all along
        friend.update(STEP)
        mine = friend.session.inputs[friend.session.local]
        assert mine[max(mine)] == 0                                 # nothing went in while it asked
        friend.focus = 'menu'                                       # LEAVE THE MATCH
        pad_.buttons = {0}
        friend.update(STEP)
        assert friend.handoff == 'menu'
    finally:
        hl.link.close(), jl.link.close()


def test_friends_names_the_pad_s_d_pad_on_a_pad():
    g = game.Game()
    g.input.last_device = 'pad'
    assert ("D-PAD", "CHOOSE") in g.friends_keys()


def test_the_phantom_is_drawn_over_the_round_s_end_not_left_mid_blink(g, monkeypatch):
    """A catch stuns the Phantom, and the round ends with it: nothing steps the stun on after
    that, and frozen at a hidden frame of its blink the Phantom vanished for the round's result
    (the judge of LEARN THE PHANTOM saw a speck where it stood)."""
    _round(g)
    e = g.sim.enemy

    def caught(dt, keys):
        e.stunned = 30                                  # 30 % 6 < 3: a hidden frame
        g.sim.rules.over = 'phantom'
    monkeypatch.setattr(g.sim, 'step', caught)
    g.update(STEP)
    assert g.vs == ROUND_OVER
    blits = []
    monkeypatch.setattr(e, '_blit_sprite', lambda *a, **k: blits.append(a))
    g.draw()
    assert blits


@pytest.mark.parametrize("players", [2, 3, 4, 5])
def test_every_part_of_every_card_fits_inside_it(g, players):
    """Each card names its bars, shows each move's charge and says how it scores: with four
    players the cards are narrowest, and nothing on one may spill past its edge."""
    devices = [KEYBOARD, 7, 8, 9][:players]
    g.input.joysticks[9] = FakePad()
    _join(g, *devices)
    g.bot_phantom = 'easy' if players == 5 else None
    g.start_match()
    for _ in range(int(versus_game.INTRO_S * 60) + 5):
        g.update(STEP)
    for i, seat in enumerate(g.sim.seats):
        if seat.role == game.Seat.RUNNER:
            seat.super_charge = game.SUPER_CHARGE // 2          # the Reversal's chip part-filled
    g.draw()
    names = {name for (_, name) in g._spots}
    assert {*hands.MOVES, 'pips', 'points', 'chip DASH', 'chip TRAP'} <= names
    assert ('chip REVERSAL' in names) == (players < 5)            # five cards have no room for it all
    for (i, name), rect in g._spots.items():
        x, y = g.card_origin(i)
        card = pg.Rect(x, y, g.card_width(), g.CARD_H)
        assert card.contains(rect), (players, i, name, rect, card)


def test_a_pad_that_drops_out_pauses_the_round_and_its_player_has_it_again_when_it_is_back(g, monkeypatch):
    """It comes back as a new pad: its player's seat held the old one, and had no controls for the rest of the match."""
    _join(g, KEYBOARD, 7)
    g.start_match()
    g.vs = PLAYING
    g.handle_event(pg.event.Event(pg.JOYDEVICEREMOVED, instance_id=7))
    assert g.paused
    monkeypatch.setattr(game.pad, 'open_pad', lambda index: (12, FakePad()))
    g.handle_event(pg.event.Event(pg.JOYDEVICEADDED, device_index=0))
    assert g.lobby.devices == [KEYBOARD, 12]
