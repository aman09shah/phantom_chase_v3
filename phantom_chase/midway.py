"""The middle level: small platforms between the street's low ledges and the skyline, in climbs of two to four.

A first one was a long deck over the street, and was the street again, higher up; and it took the street under it from the
ledges, pads and pits that made that street worth running (Aman, 2 January 2027).  So these are laid last, over a street that
is already built, where there is air for them, and take nothing from it: without them the rest is the same to the pixel
(tests/test_midway.py).

This is where a climb goes; what is in its way, and the building of it, is the generator's (InfiniteWorldGenerator._lay_middle).
Widths and gaps grow with the speed, so a climb is the same to play early in a run and deep in one.
"""
from phantom_chase.tuning import (MID_GAP, MID_HAZARD_LAND, MID_HAZARD_LEAVE, MID_HIGH, MID_LOW, MID_OVER, MID_PIECES, MID_STEP,
                                  MID_STEP_W, MID_TRIES, MID_WIDTH)

WIDE = {'barrier': 50, 'hazard': 35}        # Obstacle.TYPES' widths (tests/test_midway.py)


def climb(rng, reach, start, free, hazard):
    """Platforms one jump apart from *start*, (its left, its right, its height over the street), as (left, width, height, hazard).

    *free*(left, width, height, hazard): nothing is in the way of it there.  *hazard*(): what stands on the next one, or None.
    """
    pace, (begin, right, height), out = reach / 236, start, []
    laid = [start]
    for _ in range(rng.randint(*MID_PIECES)):
        kind = hazard()
        for k in range(MID_TRIES + MID_TRIES // 2):
            kind = kind if k < MID_TRIES else None
            step = rng.randint(*MID_STEP)
            up = height < MID_LOW or height + step <= MID_HIGH and (height - step < MID_LOW or rng.random() < 0.5)
            to = height + step if up else height - step
            left = right + int(rng.randint(25 if kind else MID_GAP[0], MID_GAP[1]) * pace)     # seen before it is landed on
            wide = (int(reach * (MID_HAZARD_LAND + MID_HAZARD_LEAVE)) + WIDE[kind] if kind
                    else int(rng.randint(*MID_WIDTH) * (1 + pace) / 2))
            over = step >= MID_OVER and left > begin + 20 and not (out and out[-1][3])      # not over a wall it holds
            apart = all(abs(h - to) >= MID_OVER or left > r + 20 or left + wide < b - 20 for b, r, h in laid)
            if MID_LOW <= to <= MID_HIGH and apart and (left > right + 20 or over) and free(left, wide, to, kind):
                break
        else:
            break
        out.append((left, wide, to, kind))
        begin, right, height = left, left + wide, to
        laid.append((begin, right, height))
    return out


def first_step(rng, x):
    """A low step of the climb's own, where the street has no ledge to start from: (left, width, height)."""
    return x, rng.randint(*MID_STEP_W), rng.randint(70, 92)
