"""Drawing must not use the world's random stream (the promise in ``phantom.seeding``).

If it did, a rendered game and a headless run of the same seed would build
different levels after the first frame that drew the effect.
"""

import random

from phantom.headless import game
from phantom.runner import make_sim
from phantom.seeding import set_seed


def test_drawing_the_player_leaves_the_world_stream_untouched():
    set_seed(3)
    sim = make_sim()
    sim.reset()
    player = sim.player
    player.on_ground, player.vy = False, 4.0              # falling: the jet exhaust flickers
    player.speed_boost_timer, player.invincible = 60, 0   # speed lines
    surface = game.pygame.Surface((game.WIDTH, game.HEIGHT))
    before = random.getstate()
    player.draw(surface, player.world_x - 300, 1.0)
    assert random.getstate() == before
