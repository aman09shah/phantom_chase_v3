"""Render a fixed set of frames with frozen clocks, or compare two sets.

    python tools/golden_frames.py capture DIR         # render every frame into DIR
    python tools/golden_frames.py compare BEFORE AFTER

For changes that should not alter what the game looks like, such as performance
work or moving code between modules: capture before, capture after, compare.
Clocks, random seeds and the run itself are fixed, so an unchanged renderer
produces identical images.
"""

import argparse
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FROZEN_WALL = 1_000_000.0
LOADOUT = {"shoot": 3, "dash": 3, "double_jump": 1, "armor_level": 2}


def capture(out_dir):
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    from phantom_chase import paths
    paths.scratch("golden_")                          # a fresh save; no real one read or written

    from phantom.headless import game as g
    from phantom.players.archetypes import make_player
    from phantom.seeding import set_seed

    pg = g.pygame
    clock = {"ticks": 0}
    pg.time.get_ticks = lambda: clock["ticks"]
    g.time.time = lambda: FROZEN_WALL

    # The skyline and stars are drawn from `random` when the game is built, and
    # particles from VFX_RNG while the run plays: seed both, or no two captures match.
    random.seed(2024)
    g.VFX_RNG.seed(2024)
    G = g.Game()
    G._save = lambda *args, **kwargs: None
    names = []

    def shot(name, ticks_ms=12_345):
        clock["ticks"] = ticks_ms
        g.VFX_RNG.seed(7)
        world_rng = random.getstate()         # a few draw calls use `random`; keep the run unaffected
        random.seed(99)
        G.draw()
        random.setstate(world_rng)
        pg.image.save(g.screen, str(out / f"{name}.png"))
        names.append(name)

    # The intro, one moment from each of its beats: the eyes, its sight, the lock, the
    # chase and its close-ups, the claws, the slam, and the title on its way to the menu
    G.boot_screen.enabled = False                 # its sound: nothing to hear in a capture
    for at in (0.1, 1.0, 2.6, 3.8, 4.4, 5.3, 5.7, 6.7, 8.3, 8.6, 9.4, 9.9, 10.7):
        G.boot_screen.start_time = FROZEN_WALL - at
        shot(f"intro_{int(at * 1000):05d}ms", int(at * 1000))

    G.state = g.STATE_MENU
    G._menu_enter_time = FROZEN_WALL - 10
    # The menu's city (phantom_chase/menu_city.py): the train mid-crossing at 1.7 s, the Phantom's
    # billboard with its eyes shut at 0.12 s, the city further along at 12.5 s, and the hunt's
    # beat at 17.45 s -- the Phantom on the droid's heels, the eyes flared, the spire's searchlight
    # on the droid -- and half a second on, the Phantom's shadow thrown up the wall
    for ms in (0, 120, 1_700, 3_300, 8_000, 12_500, 17_450, 17_950):
        shot(f"menu_{ms:05d}ms", ms)

    G.owned_abilities.update(LOADOUT)
    set_seed(1234)
    G.start_game()
    G.state = g.STATE_PLAYING
    player = make_player("cautious", 3)
    frame = 0
    for mark in (5, 35, 65):
        while frame < mark * 60:
            if G.sim.step(1 / 60, player(G.sim, frame))["died"]:
                break
            frame += 1
        shot(f"play_{mark:03d}s")

    # The key hint along the bottom, as key caps and as an Xbox pad's buttons, and while a trap
    # is aimed; then put back as it was
    hint_was, pads, last = G.settings.get("controls_hint"), G.input.pads, G.input.last_device
    G.settings["controls_hint"] = "on"
    shot("play_hint_keyboard")
    G.sim.trap_aiming = True
    shot("play_hint_aiming")
    G.sim.trap_aiming = False
    fake = type("Pad", (), {"family": "xbox", "name": "xbox"})()
    G.input.pads, G.input.last_device = (lambda: iter([fake])), "pad"
    shot("play_hint_xbox")
    G.settings["controls_hint"], G.input.pads, G.input.last_device = hint_was, pads, last

    # Effects a short run may not show, forced on at the end of the run.
    e, p = G.sim.enemy, G.sim.player
    e.announce_timer, e.ability_announce = 60, "STEALTH MODE!"
    e.current_ability, e.stealth_alpha, e.ability_timer = "stealth", 38, 100
    p.shield_timer, p.speed_boost_timer, p.on_ground, p.vy, p.invincible = 300, 200, False, 4.0, 0
    gun = G.sim.cyber_gun
    gun.active, gun.appear_anim, gun.charge_timer = True, 1.0, 20
    gun.projectiles.append(gun.shot(G.camera.x + 900, 500.0, -5.5, life=100))
    heli = G.sim.heli_bomber
    heli.active, heli.appear_anim, heli.world_x = True, 1.0, p.world_x + 300
    bomb = g.HeliBomb(p.world_x + 300, 70, p.world_x + 420, g.GROUND_Y)
    bomb.frame = 30
    heli.bombs.append(bomb)
    shot("effects_stealth")
    e.current_ability, e.stealth_alpha, e.rage_active = "rage", 255, True
    e.announce_timer, e.ability_announce = 45, "RAGE BURST!"
    shot("effects_rage")
    # Adrenaline Rush: the blast of a catch lived through, early and halfway out
    e.rage_active, e.current_ability, e.announce_timer = False, None, 0
    blast = g.Blast(p.world_x, p.y - p.height / 2)
    G.sim.blasts.append(blast)
    G._adrenaline_at = G.game_time
    for age in (3, 12):
        blast.age = age
        shot(f"effects_adrenaline_{age:02d}")
    G.sim.blasts.clear()
    G._adrenaline_at = -99
    # A mission's badge: popped in and holding, then its medal on the way to the corner
    line = "MISSION COMPLETE: Run 250 m in one run   +50 coins"
    for ms in (600, 2550):
        G._mission_news = [(line, g.NEON_GREEN, G.game_time - ms / 1000)]
        G._news_badges = {line: ("mission", "Run 250 m in one run", 50)}
        shot(f"mission_badge_{ms:04d}ms")
    G._mission_news, G._news_badges, G._mission_medals = [], {}, []
    # Event words stamped in (impact.py): SPIKED! over the Phantom slamming in, landing in its
    # shards, and settled; PERFECT DASH! over the runner mid-pop; then gone again
    for ms in (40, 140, 400):
        G._crossfire_at = ("spikes", G.game_time - ms / 1000)
        shot(f"word_spiked_{ms:03d}ms")
    G._crossfire_at = None
    G._perfect_at = G.game_time - 0.05
    shot("word_perfect_050ms")
    G._perfect_at = -99
    # The Foundry's neon sign: hung up unlit, its tubes buzzing on one by one, steady with its
    # lines on the plate under it, and cut out as it powers down
    foundry = 2 * g.districts.DISTRICT_CHUNKS
    for ms in (30, 140, 1500, 2600):
        G._district_card = (2, g.districts.of_chunk(foundry), G.game_time - ms / 1000)
        shot(f"district_sign_{ms:04d}ms")
    G._district_card = None
    # A laser gate ahead, the runner on its trigger strip: armed on a lit and a dark beat of
    # its flicker, the strip lit, powering down a third and two thirds in, off, and re-armed in
    # its surge; then gone, so every frame after this one is as it was.
    gate = g.LaserGate(p.world_x + 600, 0)
    G.sim.world.lasers.append(gate)
    down = g.LASER_GATE_POWER_DOWN_FRAMES
    for name, at, in_zone in (("armed_lit", 0, False), ("armed_dark", 10, False), ("zone_lit", 0, True)):
        gate.now, gate.runner_in_zone = at, in_zone
        shot(f"laser_gate_{name}")
    gate.power_down(0)
    for name, at in (("down_a", down // 3), ("down_b", 2 * down // 3), ("open", down + 5)):
        gate.now = at
        shot(f"laser_gate_{name}")
    gate.rearm(100)
    gate.now = 102
    shot("laser_gate_rearmed")
    G.sim.world.lasers.remove(gate)
    # The trap: aimed at the mouse (its arc, landing ring and crosshair, and the slot lit), in
    # flight, armed on a lit and a dark beat, and the Phantom it jammed -- JAMMED! over it, then
    # torn by static and EXPOSED, with its chip on the right; then put away, so the frames after
    # this are as they were.
    can_trap, mouse = p.can_trap, g.mouse_pos
    p.can_trap = True
    G._mouse_aim = True
    g.mouse_pos = lambda pos=None: (int(p.world_x - G.camera.x) + 330, g.GROUND_Y - 4)
    G.sim.trap_aiming = True
    G.sim.trap_aim = G._trap_aim_input()
    shot("trap_aim")
    G.sim.trap_aiming = False
    G.sim.trap = g.traps.Trap(p.world_x + 120, p.y - 120, 5.0, -2.0)
    G.sim.trap.age = 7
    shot("trap_flying")
    G.sim.trap = g.traps.Trap.armed_at(p.world_x + 220, float(g.GROUND_Y))
    for name, age in (("lit", 3), ("dark", 20)):
        G.sim.trap.age = age
        shot(f"trap_armed_{name}")
    G.sim.trap = None
    jx, jy = e.world_x, e.y
    e.world_x, e.y = p.world_x - 170, float(g.GROUND_Y)
    e.jam(g.TRAP_JAM_FRAMES)
    G._jam_word = ("phantom", G.game_time - 0.3)
    shot("trap_jammed")
    G._jam_word = ("phantom", G.game_time - 2.0)
    shot("trap_exposed", 12_445)
    e.jammed, e.exposed, e.world_x, e.y = 0, False, jx, jy
    G._jam_word, G._mouse_aim, g.mouse_pos, p.can_trap = None, False, mouse, can_trap

    # Jet Boots: hovering with a full tank, low and sputtering, and dry -- the droid's thrust and
    # the HUD's fuel slot together; then taken off again, so the frames after this are as they were.
    jet_state = (p.jet_fuel_max, p.jet_fuel, p.jet, p.jetting, p.on_ground, p.vy, p.y)
    p.jet_fuel_max, p.on_ground, p.vy, p.y = g.jet_fuel_frames(3), False, 0.5, p.y - 120
    for name, fuel, jet, jetting in (("full", 1.0, 1.0, True), ("low", 0.15, 1.0, True), ("dry", 0.0, 0.4, False)):
        p.jet_fuel, p.jet, p.jetting = p.jet_fuel_max * fuel, jet, jetting
        shot(f"jet_hover_{name}")
    p.jet_fuel_max, p.jet_fuel, p.jet, p.jetting, p.on_ground, p.vy, p.y = jet_state

    G.state = g.STATE_PAUSED
    shot("pause")
    G.state = g.STATE_CONTINUE
    G.continue_timer = 6.4
    shot("continue")
    # YES pressed: the potion it spends swelling, then shattering, before the run resumes
    revives, G.revives = G.revives, 2
    for ms in (150, 340, 480):
        G._revive_spend = ms / 1000
        shot(f"continue_yes_{ms:03d}ms")
    G._revive_spend, G.revives = None, revives
    G._game_over()
    # GAME OVER: the screen cracking from where the runner fell, breaking, its pieces falling off
    # the card as it builds, and the card whole; then settled, as a press leaves it
    for ms in (0, 120, 380, 600, 950):
        shot(f"game_over_break_{ms:03d}ms", 20_000 + ms)
    G._settle_gameover()
    shot("game_over")
    # The run's coins pouring into the bank in the card's corner: as the card opens, and mid-pour
    G._pour, G._pour_settled = [G.total_coins, G.total_coins + 40, None], False
    shot("game_over_pour_000ms", 20_000)
    shot("game_over_pour_900ms", 20_900)
    G._pour = None

    G.restart_game()
    G.resume_game()                    # the countdown now follows a pause or a continue
    G._countdown_start = FROZEN_WALL - 1.2
    shot("countdown_2")
    G._countdown_start = FROZEN_WALL - 3.1
    shot("countdown_chase")

    G.total_coins = 180
    G.owned_abilities.clear()
    G.open_shop()
    shot("shop")
    # A purchase: the heading's count running down, its coins flying into the row bought, and
    # the level pip it filled popping in a glow of the row's colour
    G.total_coins, G._shop_selected = 1500, 0
    clock["ticks"] = 20_000
    G._buy(G._shop_rows()[0])
    for ms in (0, 80, 150, 500):
        shot(f"shop_buy_{ms:03d}ms", 20_000 + ms)
    G.total_coins, G._shop_spent, G._shop_pop = 180, None, None
    G.owned_abilities.clear()
    G.open_shop()
    G._open_shop_tab("upgrades")
    shot("shop_upgrades")
    G.open_shop()
    # The key strip on a pad: its own buttons in place of the keyboard's keys, Xbox and PlayStation
    pads, last = G.input.pads, G.input.last_device
    for family in ("xbox", "playstation"):
        fake = type("Pad", (), {"family": family, "name": family})()
        G.input.pads, G.input.last_device = (lambda fake=fake: iter([fake])), "pad"
        shot(f"shop_pad_{family}")
    G.input.pads, G.input.last_device = pads, last
    G.open_guide()
    shot("guide")
    G._guide_scroll = 400
    shot("guide_scrolled")
    G.open_settings(g.STATE_MENU)
    shot("settings")
    G.open_controls()
    shot("controls")
    # The stats charts are read off the run history: a fixed one, not whoever's is on this machine.
    # Adaptive left the game in 1.9.0 and its runs stay in players' histories, so it stays here.
    g.RUNS_FILE = os.path.join(os.getcwd(), "runs.jsonl")
    from phantom_chase import history
    causes = ("phantom", "phantom", "cyber_gun", "pit", "phantom", "spikes", "bomb", "phantom_shot")
    for i in range(34):
        history.append({"distance_m": 300 + (i * 977) % 2600 + (4100 if i == 21 else 0),
                        "mode": ("rookie", "hunter", "adaptive", "daily")[i % 7 % 4],
                        "cause": causes[i % len(causes)]}, g.RUNS_FILE)
    G.open_stats()
    shot("stats_intro", clock["ticks"] + 300)
    shot("stats", clock["ticks"] + 5_000)

    # The shop's preview panel animates, a vignette to each ability, so one still of it
    # proves almost nothing: the sprite was being upscaled from a 72px thumbnail and the
    # dash and jump were snapping mid-cycle, and neither showed up in the lone "shop"
    # frame above.  Each row is sampled across its own period instead -- the blaster's
    # arc runs 1.2 s, the jump's two hops 2 s, the pose cycle 3 s.
    # The perk keys are a save from when perks were sold: they must change nothing drawn.
    G.total_coins = 20_000
    G.owned_abilities.update({"shoot": 2, "dash": 2, "double_jump": 1, "armor_level": 2,
                              "revival_potion": 1, "perk": "overclock",
                              "owned_perks": ["overclock", "ironclad"]})
    G.open_shop()
    # Jet Boots' scene runs its own 3.2 s (Game.JET_SCENE_S): sampled across that, not the others'.
    jet_times = tuple(int(g.Game.JET_SCENE_S * 1000 * i / 4) for i in range(4))
    # ...and the trap's its own 3 s (Game.TRAP_SCENE_S): thrown, armed, sprung, jammed
    trap_times = tuple(int(g.Game.TRAP_SCENE_S * 1000 * i / 6) for i in range(6))
    own_times = {"double_jump": jet_times, "trap": trap_times}
    for key in ("shoot", "dash", "double_jump", "trap", "magnet_upgrade", "armor_level",
                "revival_potion", "spare_pip"):
        if key == "spare_pip":
            G.owned_abilities["armor_level"] = 4        # the Spare Pip is on sale once the armour is maxed
        row = next(r for r in G._all_shop_rows() if r["key"] == key)
        G._open_shop_tab(G._shop_tab_of(row))
        G._shop_selected = [r["key"] for r in G._shop_rows()].index(key)
        for ms in own_times.get(key, (0, 600, 1_200, 1_900)):
            shot(f"shop_{key}_{ms:05d}ms", ms)
    # The LOCKER's blaster skins: each fired at a Phantom across its own loop (Game.SKIN_PREVIEW_S),
    # the glance and the stun, so the shot, its muzzle flash and both impacts are each in a frame
    skin_times = tuple(int(g.Game.SKIN_PREVIEW_S * 1000 * i / 8) for i in range(8))
    G.open_locker()
    # ...and its looks: each one mid-stride, and the originals through the rest of what they show
    for tab in ("runners", "phantoms"):
        G._open_shop_tab(tab)
        for i, row in enumerate(G._shop_rows()):
            G._shop_selected = i
            for ms in (1_000, 2_800, 3_100, 4_600) if not i else (1_000,):
                shot(f"locker_{tab}_{row['key'].replace(':', '_')}_{ms:05d}ms", ms)
    # ...and what is left behind, what a dash leaves and what closes on a Phantom winding up, in the middle of it
    for tab, ms in (("trails", 6_100), ("dashes", 3_700), ("windups", 3_500)):
        G._open_shop_tab(tab)
        for i, row in enumerate(G._shop_rows()):
            G._shop_selected = i
            shot(f"locker_{tab}_{row['key'].replace(':', '_')}_{ms:05d}ms", ms)
    G._open_shop_tab("blasters")
    for i, (skin, *_rest) in enumerate(g.BLASTER_SKINS):
        G._shop_selected = i
        for ms in skin_times:
            shot(f"locker_blaster_{skin}_{ms:05d}ms", ms)
    # ...the other levels of each move line: the dash's first faster recharge (selling level 2)
    # and its last (4), Jet Boots' bigger tank, the trap's longer jam, and the blaster's second
    # and third charge, each burst across its own period (a shot's flight and the leads between)
    def round_times(shots):
        period = g.Game.PREVIEW_SHOT_S + g.Game.PREVIEW_ROUND_LEAD_S * (shots - 1)
        return tuple(int(period * 1000 * i / 5) for i in range(5))

    for key, owned, times in (("dash", 1, (0, 600, 1_200, 1_900)), ("dash", 3, (0, 600, 1_200, 1_900)),
                              ("shoot", 2, round_times(g.at_level(g.BLASTER_CHARGES_BY_LEVEL, 3))),
                              ("shoot", 3, round_times(g.at_level(g.BLASTER_CHARGES_BY_LEVEL, 4))),
                              ("double_jump", 2, jet_times), ("trap", 2, trap_times)):
        was = G.owned_abilities.get(key)
        G.owned_abilities[key] = owned
        G.open_shop()
        G._open_shop_tab("abilities")
        G._shop_selected = [r["key"] for r in G._shop_rows()].index(key)
        for ms in times:
            shot(f"shop_{key}_lv{owned + 1}_{ms:05d}ms", ms)
        G.owned_abilities[key] = was

    # The tutorial: its bar on the mode screen, each section a second in, with its
    # card and first prompt up, and the end card.
    from phantom.nulls import Keys
    G.open_modes()
    # PLAY's cards, each scene on its own clock: the Rookie on its route, the Hunter's gaze locked
    # on the droid, and the Daily's calendar dropping yesterday's page (on a fixed date)
    real_date, g.daily_date = g.daily_date, lambda: "2026-11-17"
    for choice, ms in (("rookie", 2_900), ("hunter", 2_600), ("daily", 500)):
        G._mode_choice = choice
        shot(f"modes_{choice}_{ms:04d}ms", 30_000 + ms)
    G._mode_choice = "tutorial"
    shot("modes_tutorial")
    g.daily_date = real_date
    set_seed(1234)
    G.start_tutorial()
    G._runin = G.stage.cut = 0
    G.input.game_keys = lambda pressed: Keys(set())
    for i in range(len(g.tut.COURSE)):
        G.sim._enter(i)
        for _ in range(60):
            G.update(1 / 60)
        shot(f"tutorial_{i + 1:02d}_{g.tut.COURSE[i].key}")
    G._finish_tutorial()
    shot("tutorial_end")

    print(f"captured {len(names)} frames into {out}")
    return names


def compare(before_dir, after_dir):
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import numpy as np
    import pygame

    before, after = Path(before_dir), Path(after_dir)
    missing = 0
    print(f"{'frame':20s} {'max diff':>8s} {'changed':>9s} {'> 24':>8s}")
    for png in sorted(before.glob("*.png")):
        other = after / png.name
        if not other.exists():
            print(f"{png.stem:20s} missing in {after}")
            missing += 1
            continue
        a = pygame.surfarray.array3d(pygame.image.load(str(png))).astype(np.int16)
        b = pygame.surfarray.array3d(pygame.image.load(str(other))).astype(np.int16)
        if a.shape != b.shape:
            print(f"{png.stem:20s} size differs: {a.shape} vs {b.shape}")
            missing += 1
            continue
        diff = np.abs(a - b).max(axis=2)
        print(f"{png.stem:20s} {int(diff.max()):8d} {float((diff > 0).mean()):9.3%} {float((diff > 24).mean()):8.3%}")
    return missing


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    cap = sub.add_parser("capture")
    cap.add_argument("out_dir")
    cmp_ = sub.add_parser("compare")
    cmp_.add_argument("before_dir")
    cmp_.add_argument("after_dir")
    args = ap.parse_args(argv)
    if args.command == "capture":
        capture(args.out_dir)
        return 0
    return 1 if compare(args.before_dir, args.after_dir) else 0


if __name__ == "__main__":
    sys.exit(_main())
