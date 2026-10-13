"""The intro's sounds, synthesised: seeded, so two bakes are the same audio.

tools/bake_audio.py writes these to assets/audio/intro/, and the game plays the files;
it synthesises here only when a file is missing.  Each is a mono float array at RATE.  Shaped for where it sits in THE HUNT: the eyes are
felt more than heard, the lock is the sharpest thing before the bolt, the heartbeat
is what the cuts land on, the riser climbs to the claws and stops dead, and the slam is
the loudest thing in it by a distance.
"""
import numpy as np

RATE = 44100


def _t(sec):
    return np.arange(int(RATE * sec)) / RATE


def _env(n, attack, release, curve=1.0):
    e = np.ones(n)
    a, r = max(1, int(attack * RATE)), max(1, int(release * RATE))
    e[:a] = np.linspace(0, 1, a)
    e[-r:] *= np.linspace(1, 0, r) ** curve
    return e


def _decay(n, tau):
    return np.exp(-np.arange(n) / RATE / tau)


def _sweep(f0, f1, sec, shape=1.0):
    k = np.linspace(0, 1, int(RATE * sec)) ** shape
    f = f0 * (f1 / f0) ** k
    return np.sin(2 * np.pi * np.cumsum(f) / RATE)


def _lp(x, cutoff):
    """A one-pole low pass, as a convolution with its (truncated) decaying kernel."""
    a = np.exp(-2 * np.pi * cutoff / RATE)
    n = int(min(len(x), max(16, 6 / (1 - a))))
    k = (1 - a) * a ** np.arange(n)
    return np.convolve(x, k)[:len(x)]


def _hp(x, cutoff):
    return x - _lp(x, cutoff)


def _bp(x, lo, hi):
    return _lp(_hp(x, lo), hi)


def _norm(x, peak):
    m = np.abs(x).max() or 1.0
    return x / m * peak


def _place(dst, src, at):
    i = int(at * RATE)
    j = min(len(dst), i + len(src))
    if j > i:
        dst[i:j] += src[:j - i]


def sounds(rng=None):
    rng = rng or np.random.default_rng(1906)
    noise = lambda sec: rng.uniform(-1, 1, int(RATE * sec))
    out = {}

    # Rain on the street and a drone under it, swelling the whole way to the cut
    sec = 8.70
    t = _t(sec)
    rain = _bp(noise(sec), 400, 5000) * 0.5 + _hp(noise(sec), 6000) * 0.25
    drops = np.zeros_like(t)
    for at in rng.uniform(0, sec, 340):
        _place(drops, _hp(noise(0.012), 2000) * _decay(int(0.012 * RATE), 0.003) * rng.uniform(0.2, 1), at)
    swell = 0.25 + 0.75 * (t / sec) ** 1.8
    drone = (np.sin(2 * np.pi * 41 * t) * 0.6 + np.sin(2 * np.pi * 55.3 * t) * 0.35
             + np.sin(2 * np.pi * 82.4 * t + np.sin(2 * np.pi * 0.3 * t)) * 0.2)
    drone = np.tanh(drone * 1.6) * swell
    amb = rain * 0.22 + drops * 0.35 + drone * 0.5
    out['ambience'] = _norm(amb * _env(len(t), 0.8, 0.006), 0.2)

    # The eyes: a low swell felt in the chest, and something glassy over it
    t = _t(1.6)
    body = np.tanh(_sweep(36, 64, 1.6, 0.5) * 2.2) * _env(len(t), 0.05, 1.2, 2)
    glass = sum(np.sin(2 * np.pi * f * t) * a for f, a in ((1870, 0.5), (2731, 0.35), (3907, 0.2)))
    glass *= (0.6 + 0.4 * np.sin(2 * np.pi * 7 * t)) * _decay(len(t), 0.45) * _env(len(t), 0.02, 0.3)
    out['eyes'] = _norm(body * 0.9 + glass * 0.12, 0.26)

    # Its sight coming up: a chirp, static, and a thump
    t = _t(0.3)
    chirp = np.zeros_like(t)
    chirp[:int(0.06 * RATE)] = _sweep(400, 2400, 0.06) * 0.6
    stat = _hp(noise(0.3), 1500) * _decay(len(t), 0.07)
    thump = np.sin(2 * np.pi * 70 * t) * _decay(len(t), 0.05)
    out['sight'] = _norm(chirp + stat * 0.5 + thump * 0.8, 0.45)

    # A servo tick as the reticle moves
    t = _t(0.05)
    out['tick'] = _norm(_hp(noise(0.05), 2500) * _decay(len(t), 0.004)
                        + np.sin(2 * np.pi * 3100 * t) * _decay(len(t), 0.012) * 0.4, 0.22)

    # NO MATCH: two short low notes
    note = np.sign(np.sin(2 * np.pi * 220 * _t(0.07))) * _env(int(0.07 * RATE), 0.003, 0.02)
    deny = np.zeros(int(0.2 * RATE))
    _place(deny, note, 0.0)
    _place(deny, note * 0.8, 0.11)
    out['deny'] = _norm(_lp(deny, 2500), 0.25)

    # The lock: a hard click and a two-tone, rising
    t = _t(0.3)
    lock = np.zeros_like(t)
    _place(lock, _hp(noise(0.01), 1000) * _decay(int(0.01 * RATE), 0.002), 0)
    for at, f in ((0.0, 1760), (0.09, 2640)):
        tone = np.sign(np.sin(2 * np.pi * f * _t(0.085))) * 0.5 + np.sin(2 * np.pi * f * _t(0.085))
        _place(lock, _lp(tone, 6000) * _env(int(0.085 * RATE), 0.002, 0.01), at)
    out['lock'] = _norm(lock, 0.38)

    # The zoom stepping in: a clunk and a short whirr
    t = _t(0.18)
    out['zoom'] = _norm(np.sin(2 * np.pi * 90 * t) * _decay(len(t), 0.03)
                        + _sweep(900, 1500, 0.18) * 0.15 * _env(len(t), 0.01, 0.05), 0.4)

    # The droid's visor lighting: small, bright, rising -- its voice, not its hunter's
    t = _t(0.16)
    out['notice'] = _norm(_sweep(880, 1760, 0.16, 0.6) * _env(len(t), 0.005, 0.08), 0.3)

    # The bolt: a whoosh up and a kick
    t = _t(0.55)
    whoosh = np.zeros_like(t)
    sw = noise(0.45)
    band = _bp(sw, 300, 4000) * np.linspace(0, 1, len(sw)) ** 1.5 * _env(len(sw), 0.01, 0.06)
    _place(whoosh, band, 0)
    kick = np.tanh(_sweep(130, 42, 0.35, 0.4) * 3) * _decay(int(0.35 * RATE), 0.12)
    _place(whoosh, kick * 1.2, 0.0)
    _place(whoosh, _hp(noise(0.15), 3000) * _decay(int(0.15 * RATE), 0.04) * 0.6, 0.0)
    out['bolt'] = _norm(whoosh, 0.55)

    # A heartbeat, lub-dub
    beat = np.zeros(int(0.45 * RATE))
    for at, a in ((0.0, 1.0), (0.17, 0.7)):
        hit = np.tanh(_sweep(75, 38, 0.18, 0.5) * 2.5) * _decay(int(0.18 * RATE), 0.05)
        _place(beat, hit * a, at)
    out['heart'] = _norm(_lp(beat, 400), 0.42)

    # A cut's swish
    t = _t(0.14)
    out['swish'] = _norm(_bp(noise(0.14), 1500, 7000) * np.sin(np.pi * np.linspace(0, 1, len(t))) ** 2, 0.18)

    # The riser: octaves climbing together, the top fading in as the bottom fades out
    sec = 8.45 - 5.00
    t = _t(sec)
    k = t / sec
    riser = np.zeros_like(t)
    for octave in range(6):
        pos = (octave + k * 1.6) / 6.0                   # where this voice is in the stack, rising
        f = 55 * 2 ** (pos * 6)
        amp = np.exp(-((pos - 0.5) ** 2) / 0.05)
        riser += np.sin(2 * np.pi * np.cumsum(f) / RATE) * amp
    riser += _hp(noise(sec), 2000) * k ** 3 * 0.6
    out['riser'] = _norm(riser * (0.15 + 0.85 * k ** 2.2) * _env(len(t), 0.3, 0.004), 0.26)

    # The wind-up: a growl
    t = _t(0.32)
    growl = np.tanh((np.sign(np.sin(2 * np.pi * 68 * t)) * 0.6 + np.sin(2 * np.pi * 101 * t))
                    * (0.6 + 0.4 * np.sin(2 * np.pi * 23 * t)) * 2)
    out['windup'] = _norm(_lp(growl, 900) * _env(len(t), 0.03, 0.08), 0.3)

    # Three claws: scrapes, each with a ring of metal in it
    claws = np.zeros(int(0.4 * RATE))
    for i in range(3):
        n = int(0.14 * RATE)
        scrape = _bp(noise(0.14), 2500, 9000) * _decay(n, 0.035)
        ring = np.sin(2 * np.pi * (2400 + 300 * i) * _t(0.14)) * _decay(n, 0.05) * 0.4
        _place(claws, scrape + ring, i * 0.035)
    out['slash'] = _norm(claws, 0.5)

    # The frame coming apart
    t = _t(0.2)
    out['tear'] = _norm(_bp(noise(0.2), 600, 5000) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 45 * t)))
                        * _decay(len(t), 0.07), 0.5)

    # The inhale before the hit: a reversed wash
    sec = 0.39
    t = _t(sec)
    wash = _hp(noise(sec), 1800) * (t / sec) ** 3.2 + _sweep(200, 900, sec, 2) * (t / sec) ** 4 * 0.3
    out['suck'] = _norm(wash * _env(len(t), 0.01, 0.004), 0.45)

    # The slam: the floor dropping out, a crack, and metal ringing off into the dark
    sec = 2.6
    t = _t(sec)
    sub = np.tanh(_sweep(72, 27, 1.2, 0.35) * 2.5)
    sub = np.concatenate([sub, np.zeros(len(t) - len(sub))]) * _decay(len(t), 0.55)
    crack = np.zeros_like(t)
    _place(crack, noise(0.04) * _decay(int(0.04 * RATE), 0.008), 0)
    metal = sum(np.sin(2 * np.pi * f * t) * a for f, a in ((211, 0.5), (347, 0.4), (563, 0.3), (912, 0.22),
                                                           (1488, 0.12)))
    metal *= _decay(len(t), 0.7) * 0.5
    tail = _lp(noise(sec), 2500) * _decay(len(t), 0.4) * 0.25
    out['slam'] = _norm(sub * 1.0 + crack * 0.7 + metal + tail, 0.89)

    # The tagline decoding
    tag = np.zeros(int(0.65 * RATE))
    for i in range(18):
        f = rng.uniform(1800, 4200)
        blip = np.sin(2 * np.pi * f * _t(0.012)) * _env(int(0.012 * RATE), 0.001, 0.006)
        _place(tag, blip, i * 0.03)
    out['tag'] = _norm(tag, 0.12)
    return out
