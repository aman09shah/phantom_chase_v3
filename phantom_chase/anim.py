"""Easing curves and keyframe tracks: motion that is shaped rather than computed.

A Track is (time, value, ease) keys; the ease on a key shapes the move *into* it.
Values are numbers or tuples of numbers (positions, colours).  The intro is timed
with these, so a beat moves by editing a key rather than a formula.
"""


def linear(k):
    return k


def in_quad(k):
    return k * k


def out_quad(k):
    return 1 - (1 - k) ** 2


def in_cubic(k):
    return k ** 3


def out_cubic(k):
    return 1 - (1 - k) ** 3


def in_out_cubic(k):
    return 4 * k ** 3 if k < 0.5 else 1 - (-2 * k + 2) ** 3 / 2


def out_expo(k):
    return 1.0 if k >= 1 else 1 - 2 ** (-10 * k)


def out_back(k, s=1.70158):
    """Past the mark and back: an arrival with some weight in it."""
    k -= 1
    return 1 + (s + 1) * k ** 3 + s * k ** 2


def window(t, start, end):
    """How far through [start, end] *t* is, from 0 to 1, clamped."""
    if end <= start:
        return float(t >= end)
    return max(0.0, min(1.0, (t - start) / (end - start)))


def _lerp(a, b, k):
    if isinstance(a, tuple):
        return tuple(x + (y - x) * k for x, y in zip(a, b))
    return a + (b - a) * k


class Track:
    def __init__(self, *keys):
        self.keys = [(k[0], k[1], k[2] if len(k) > 2 else linear) for k in keys]
        if any(a[0] > b[0] for a, b in zip(self.keys, self.keys[1:])):
            raise ValueError("keys out of order")

    def __call__(self, t):
        keys = self.keys
        if t <= keys[0][0]:
            return keys[0][1]
        for (t0, v0, _), (t1, v1, ease) in zip(keys, keys[1:]):
            if t < t1:
                return _lerp(v0, v1, ease(window(t, t0, t1)))
        return keys[-1][1]
