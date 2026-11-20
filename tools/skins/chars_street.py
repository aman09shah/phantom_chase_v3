
# ==== round 8 ================================================================================
# Round 7: courier, shade, volt, glide pass.  Stomp's hip stalk and far leg vanish at night;
# bass's hop is too small and lands with no give.

# ==== round 7 ================================================================================
# Round 6: courier and shade pass (8/8).  Volt's tail outweighed the fox, stomp power-walked,
# bass barely left the ground, glide's carve was too gentle to read.  Every runner now covers
# about the same street per frame (~0.09), so none of them skates when they share one speed.

def hop(x, height):
    """A bob that is flat through both stances and rises only in the flight between: a hop,
    so a short-legged runner gets real air without its planted foot losing the street."""
    if x['action'] == 'run':
        ROOT.location.z = height * max(0.0, math.sin(2 * x['phase']))


# ==== round 6 ================================================================================
# Round 5 (revised rubric, fresh reviewer): nothing passed.  Every run was a jog with no airborne
# frame and a short stride, every jump froze at the apex, and each design had a read problem.
# Here: a sprint (a flight phase on every step, a longer stride, a full push-off, arms that
# pump), a jump that rises tucked, hangs and reaches for the ground, and the per-design fixes.
import bmesh


def far(name, colour, k=0.7, rim=(120, 255, 255)):
    """The far-side limb: the same colour a step darker, so the two sides read apart."""
    return rim_toon(name, tuple(int(v * k) for v in colour), rim)


def fin(name, length, root, loc, mat, angle, pivot, parent=None, line=0.04):
    """A flat triangle (a 3-sided cone squashed flat), its point along *angle*."""
    return part(name, 'cone', (root, 0.07, length), loc, mat, rot=(0, angle, 0), pivot=pivot, verts=3,
                subdiv=1, bevel=0.03, line=line, parent=parent)


def arc(name, size, loc, mat, parent=None, keep=0.35):
    """A ring facing the camera with its front cut away: a sound wave '(' moving left."""
    ob = part(name, 'torus', (size, size, size), loc, mat, rot=(90, 0, 0), minor=0.09, subdiv=0, line=0.0, parent=parent)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.x > -size * keep], context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def leg(pre, hip, l1, l2, w, mat, shoe, foot=(0.2, 0.12, 0.09), toe_dx=0.05, sole=None, parent=None):
    hx, hy, hz = hip
    th = part(pre + 'thigh', 'sphere', (w, w, l1 + w * 0.5), (hx, hy, hz - l1 / 2), mat, pivot=hip, parent=parent)
    sh = part(pre + 'shin', 'sphere', (w * 0.85, w * 0.85, l2 + w * 0.5), (hx, hy, hz - l1 - l2 / 2), mat,
              pivot=(hx, hy, hz - l1), parent=th)
    az = hz - l1 - l2
    ft = part(pre + 'foot', 'sphere', foot, (hx + toe_dx, hy, az), shoe, pivot=(hx, hy, az), parent=sh)
    if sole:
        part(pre + 'sole', 'cube', (foot[0] * 0.9, foot[1] * 0.85, 0.028), (hx + toe_dx, hy, az - foot[2] * 0.42),
             sole, bevel=0.01, subdiv=0, line=0.0, parent=ft)
    return th


def arm(pre, sh, l1, l2, w, mat, hand_mat, hand=0.1, parent=None):
    sx, sy, sz = sh
    a = part(pre + 'arm', 'sphere', (w, w, l1 + w * 0.5), (sx, sy, sz - l1 / 2), mat, pivot=sh, parent=parent)
    f = part(pre + 'fore', 'sphere', (w * 0.9, w * 0.9, l2 + w * 0.5), (sx, sy, sz - l1 - l2 / 2), mat,
             pivot=(sx, sy, sz - l1), parent=a)
    part(pre + 'hand', 'sphere', (hand,) * 3, (sx, sy, sz - l1 - l2 - hand * 0.15), hand_mat, parent=f)


# ---- a true arc for the jump -----------------------------------------------------------------
_root_motion = root_motion


def root_motion(action, f, n, hover):
    """As before, but the jump is a plain parabola: no slow-motion hang at the top, so the
    apex is a beat, not twelve frames of one pose."""
    ctx = _root_motion(action, f, n, hover)
    if action == 'jump' and 5 <= f < 26:
        t = (f - 5) / 21
        ROOT.location.z = hover + 0.95 * 4 * t * (1 - t)
        ctx['vy'] = 1 - 2 * t
        sz = 1 + 0.18 * max(0.0, ctx['vy']) ** 1.5
        ROOT.scale = (1 / math.sqrt(sz), 1, sz)
        ROOT.rotation_euler = (0, math.radians(6 + 6 * ctx['vy']), 0)
    return ctx


# ---- legs that stand on the street -----------------------------------------------------------
def lerp(a, b, k):
    return a + (b - a) * k


def lerp2(a, b, k):
    return (lerp(a[0], b[0], k), lerp(a[1], b[1], k))


def air3(poses, vy):
    """Rise, apex, fall: tucked going up, gathered at the top, reaching for the street coming down."""
    rise, apex, fall = poses
    if isinstance(apex, tuple):
        return lerp2(apex, rise, vy) if vy >= 0 else lerp2(apex, fall, -vy)
    return lerp(apex, rise, vy) if vy >= 0 else lerp(apex, fall, -vy)


def ik2(hip, tgt, l1, l2, bend=1):
    """Thigh and shin angles (radians, 0 = straight down, + = toward the front) that put the
    ankle of a two-bone leg from *hip* on *tgt*.  *bend* +1 puts the knee in front, -1 behind."""
    dx, dz = tgt[0] - hip[0], tgt[1] - hip[1]
    d = max(1e-4, min(math.hypot(dx, dz), (l1 + l2) * 0.999))
    phi = math.atan2(dx, -dz)
    c = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    a1 = phi + bend * math.acos(max(-1.0, min(1.0, c)))
    kx, kz = hip[0] + l1 * math.sin(a1), hip[1] - l1 * math.cos(a1)
    return a1, math.atan2(tgt[0] - kx, -(tgt[1] - kz))


def pose_leg(pre, tgt, l1, l2, toe=0.0, bend=1, hip_off=(0.0, 0.0)):
    """*tgt* is in the root's own space.  *toe* is the foot's pitch against the street, toe down +."""
    th = PARTS[pre + 'thigh']
    hip = (th['rest_loc'][0] + hip_off[0], th['rest_loc'][2] + hip_off[1])
    a1, a2 = ik2(hip, tgt, l1, l2, bend)
    t, s = -math.degrees(a1), -math.degrees(a2 - a1)
    at(pre + 'thigh', loc=(hip_off[0], 0, hip_off[1]), rot=(0, t, 0))
    at(pre + 'shin', rot=(0, s, 0))
    if pre + 'foot' in PARTS:
        at(pre + 'foot', rot=(0, toe - math.degrees(ROOT.rotation_euler.y) - t - s, 0))


def gait(q, stride, lift, duty, cx, h, back=0.04, heel=0.07):
    """A sprinting foot at its own phase *q* (0 = mid-stance), in the world: planted a little
    ahead and carried back with the street, the heel peeling up into a full push-off behind,
    kicked up under the seat, driven through knee-high, then reaching for the next step.
    Returns x, z and the toe pitch."""
    v = (q / TAU + duty / 2) % 1.0
    c = cx - back
    if v < duty:
        k = v / duty
        e = ease((k - 0.5) / 0.5)
        return c + stride / 2 - stride * k, h + heel * e, 42 * e
    w = (v - duty) / (1 - duty)
    fx = c - stride / 2 + stride * ease(w) ** 1.25
    fz = h + heel * (1 - w) ** 3 + lift * math.sin(math.pi * w ** 0.75)
    return fx, fz, 55 * math.sin(math.pi * w) * (1 - w) + 42 * (1 - w) ** 4 - 14 * ease((w - 0.72) / 0.28)


def jump_weight(x):
    f = x['f']
    return 0.0 if f < 5 or f >= 26 else min(1.0, (f - 4) / 2.5)


def legs_ik(x, legs, stride, lift, duty, h, q=None, air=None, dash=None, stand=0.1, back=0.04, hip_off=None):
    """legs: (prefix, thigh, shin, mid-stance phase, bend).  air: prefix -> (rise, apex, fall) ankle
    offsets from the hip in the root's space; dash: prefix -> offset.  A foot on the street (run
    stance, wind-ups, landings, the skid out of a dash) is planted in the world."""
    a = x['action']
    q = x['phase'] if q is None else q
    bpy.context.view_layer.update()
    M = ROOT.matrix_world.copy()
    Mi = M.inverted()

    def local(px, pz):
        v = Mi @ Vector((px, 0.0, pz))
        return v.x, v.z

    for i, (pre, l1, l2, mid, bend) in enumerate(legs):
        r = PARTS[pre + 'thigh']['rest_loc']
        ho = (hip_off or {}).get(pre, (0.0, 0.0))
        hip = (r[0] + ho[0], r[2] + ho[1])
        if a == 'run':
            fx, fz, toe = gait(q - mid, stride, lift, duty, (M @ Vector((hip[0], 0, hip[1]))).x, h, back)
            pose_leg(pre, local(fx, fz), l1, l2, toe, bend, ho)
            continue
        ground = local(ROOT.location.x + r[0] + (stand if i % 2 == 0 else -stand), h)
        if a == 'jump':
            w = jump_weight(x)
            off = air3(air[pre], x['vy'])
            toe = air3((25, 35, 10), x['vy']) * w
        else:
            w = min(1.0, x['dash'] / 0.7)
            off = dash[pre]
            toe = 20 * w
        pose_leg(pre, lerp2(ground, (hip[0] + off[0], hip[1] + off[1]), w), l1, l2, toe, bend, ho)


ARMS_AIR = {'rise': (-155, -115), 'apex': (-85, 55), 'fall': (-125, -150)}


def biped_arms(x, mid, amp=70, base=0.0, elbow=-85, dash=(70, -25), wind=40):
    """Arms against the legs on the run (driving forward, punching back), thrown up on the jump,
    out for balance at the top, up again on the way down, swept back on the dash."""
    a, s = x['action'], math.sin(x['phase'] - mid)
    for j, (pre, sign) in enumerate((('', 1), ('f_', -1))):
        if a == 'run':
            sh = base - sign * amp * s
            el = elbow - 25 * max(0.0, sign * s) + 20 * max(0.0, -sign * s)
        elif a == 'jump':
            w = jump_weight(x)
            sh = lerp(wind * x['wind'] + 30 * x['land'], air3((ARMS_AIR['rise'][j], ARMS_AIR['apex'][j], ARMS_AIR['fall'][j]), x['vy']), w)
            el = lerp(elbow, air3((-20, -55, -30), x['vy']), w)
        else:
            w = min(1.0, x['dash'] / 0.7)
            sh = lerp(wind * x['wind'], dash[0] + 8 * j, w)
            el = lerp(elbow, dash[1], w)
        at(pre + 'arm', rot=(0, sh, 0))
        at(pre + 'fore', rot=(0, el, 0))


def settle(x, amp):
    """The body's rise and fall on a run: lowest at mid-stance, highest in the flight between."""
    if x['action'] == 'run':
        ROOT.location.z = amp * (1 + x['bob'])


NEAR, FAR_ = 3 * math.pi / 4, 7 * math.pi / 4          # mid-stance of each leg = bottom of the bob
# How far a planted foot is carried back each frame of the loop, in Blender units (38 game px
# each): the same for every runner, so the game steps them all alike (skins.SKIN_STRIDE_PX).
# Was ~0.09 over a 24-frame loop, which made the game turn the loop at ~5 a second -- ten steps
# a second -- to keep a foot from skating at running speed.  A shorter stance (a sprint's) and a
# longer stride carry the foot back faster, so the loop turns at a runner's cadence instead.
STANCE = 0.11


def stride_for(duty, strides=1):
    """The stride that carries a planted foot back STANCE a frame, for a stance of *duty* of the
    loop and *strides* strides a loop (Volt's gallop has two)."""
    return STANCE * duty * ACTIONS['run'][1] / strides


SPRINT = dict(duty=0.2, back=0.04)


# ---- Courier: a parcel runner, the city's fastest delivery -------------------------------------
def courier_build(c):
    jk, jk_f = rim_toon('jacket', c['jacket']), far('jacket_f', c['jacket'])
    pants, pants_f = rim_toon('pants', c['pants']), far('pants_f', c['pants'], 0.62)
    shell, shoe_f = rim_toon('shell', c['shell']), far('shoe_f', c['shell'], 0.78)
    pack, visor, acc, tip = rim_toon('pack', c['pack']), glow('visor', c['visor'], 2.4), glow('acc', c['acc']), glow('tip', c['visor'], 3.0)
    leg('f_', (0.0, 0.1, 0.53), 0.31, 0.31, 0.12, pants_f, shoe_f, foot=(0.22, 0.13, 0.1), sole=acc)
    leg('', (0.0, -0.1, 0.53), 0.31, 0.31, 0.12, pants, shell, foot=(0.22, 0.13, 0.1), sole=acc)
    for pre in ('', 'f_'):
        part(pre + 'stripe', 'cube', (0.03, 0.04, 0.26), (0.05, -0.16 if pre == '' else 0.16, 0.38), acc, subdiv=0, line=0.0,
             parent=PARTS[pre + 'thigh'])
    torso = group('torso', (0, 0, 0.53))
    arm('f_', (0.02, 0.19, 0.89), 0.18, 0.17, 0.095, jk_f, shoe_f, parent=torso)
    part('body', 'sphere', (0.36, 0.32, 0.46), (0.0, 0, 0.77), jk, parent=torso)
    part('zip', 'cube', (0.03, 0.03, 0.3), (0.13, -0.13, 0.75), acc, rot=(0, 12, 0), subdiv=0, line=0.0, parent=torso)
    pk = group('pack', (-0.14, 0, 0.83), parent=torso)
    part('box', 'cube', (0.26, 0.36, 0.36), (-0.27, 0.02, 0.83), pack, bevel=0.05, parent=pk)
    part('band', 'cube', (0.27, 0.37, 0.05), (-0.27, 0.02, 0.89), acc, subdiv=0, line=0.0, parent=pk)
    a0 = part('ant0', 'cyl', (0.03, 0.03, 0.18), (-0.35, 0.1, 1.09), shell, pivot=(-0.35, 0.1, 1.0), parent=pk, line=0.02)
    a1 = part('ant1', 'cyl', (0.025, 0.025, 0.18), (-0.35, 0.1, 1.26), shell, pivot=(-0.35, 0.1, 1.17), parent=a0, line=0.02)
    part('ant_tip', 'sphere', (0.09, 0.09, 0.09), (-0.35, 0.1, 1.36), tip, parent=a1, line=0.02)
    hd = group('head', (0.02, 0, 0.95), parent=torso)
    part('helmet', 'sphere', (0.5, 0.46, 0.46), (0.05, 0, 1.16), shell, parent=hd)
    part('visor', 'sphere', (0.34, 0.32, 0.18), (0.13, -0.08, 1.16), toon('glass', (26, 22, 48)), parent=hd, line=0.03)
    part('eye_a', 'sphere', (0.07, 0.04, 0.1), (0.15, -0.245, 1.165), visor, parent=hd, line=0.0)
    part('eye_b', 'sphere', (0.06, 0.04, 0.09), (0.25, -0.2, 1.165), visor, parent=hd, line=0.0)
    arm('', (0.02, -0.19, 0.89), 0.18, 0.17, 0.095, jk, shell, parent=torso)


def courier_anim(x):
    settle(x, 0.05)
    if x['action'] == 'run':
        ROOT.rotation_euler.y += math.radians(5)
    legs_ik(x, [('', 0.31, 0.31, NEAR, 1), ('f_', 0.31, 0.31, FAR_, 1)], stride=stride_for(SPRINT['duty']), lift=0.3, h=0.055, **SPRINT,
            air={'': ((0.12, -0.3), (0.2, -0.22), (0.12, -0.5)), 'f_': ((-0.2, -0.44), (0.02, -0.26), (-0.03, -0.54))},
            dash={'': (0.22, -0.32), 'f_': (-0.38, -0.38)})
    biped_arms(x, NEAR, amp=72, elbow=-85)
    lag = lagged(x, 2)
    d, vy, air = x['dash'], x['vy'], x['air']
    at('torso', rot=(0, 4 * math.sin(2 * x['phase']) + 14 * d - 4 * x['wind'], 0))
    at('head', rot=(0, -5 * math.sin(lag) - 10 * d + 6 * x['land'], 0))
    at('pack', loc=(0, 0, 0.02 * math.sin(lag) - 0.04 * vy * air), rot=(0, 5 * math.sin(lag) + 6 * vy * air, 0))
    at('ant0', rot=(0, 10 * math.sin(lagged(x, 3)) - 22 * d - 16 * vy * air + 12 * x['land'], 0))
    at('ant1', rot=(0, 14 * math.sin(lagged(x, 5)) - 18 * d - 12 * vy * air + 10 * x['land'], 0))


# ---- Shade: the Phantom's assassin, scarf streaming, a blade over the shoulder ---------------------
SCARF = 8


def shade_build(c):
    body, body_f = rim_toon('body', c['body']), far('body_f', c['body'], 0.72)
    plate, scarf, visor = rim_toon('plate', c['plate']), rim_toon('scarf', c['scarf'], rim=(255, 200, 240)), glow('visor', c['visor'], 2.6)
    hot, sheath = glow('hot', c['scarf'], 2.2), rim_toon('sheath', (30, 26, 50))
    leg('f_', (0.0, 0.09, 0.5), 0.3, 0.3, 0.11, body_f, body_f, foot=(0.2, 0.11, 0.08), sole=visor)
    leg('', (0.0, -0.09, 0.5), 0.3, 0.3, 0.11, body, plate, foot=(0.2, 0.11, 0.08), sole=visor)
    torso = group('torso', (0, 0, 0.5))
    arm('f_', (0.02, 0.17, 0.84), 0.17, 0.16, 0.085, body_f, body_f, hand=0.09, parent=torso)
    part('sheath', 'cube', (0.075, 0.04, 0.5), (-0.1, 0.15, 0.8), sheath, rot=(0, -35, 0), bevel=0.02, parent=torso)
    part('edge', 'cube', (0.02, 0.045, 0.44), (-0.115, 0.15, 0.79), visor, rot=(0, -35, 0), subdiv=0, line=0.0, parent=torso)
    part('guard', 'cube', (0.14, 0.05, 0.035), (-0.245, 0.15, 1.005), plate, rot=(0, -35, 0), bevel=0.01, subdiv=0, parent=torso, line=0.02)
    part('hilt', 'cyl', (0.065, 0.065, 0.2), (-0.31, 0.15, 1.09), plate, rot=(0, -35, 0), parent=torso, line=0.03)
    part('pommel', 'sphere', (0.07, 0.07, 0.07), (-0.37, 0.15, 1.17), visor, parent=torso, line=0.02)
    part('body', 'sphere', (0.32, 0.28, 0.42), (0.0, 0, 0.72), body, parent=torso)
    part('belt', 'cyl', (0.33, 0.29, 0.06), (0.0, 0, 0.6), plate, parent=torso, line=0.02)
    prev, x0 = torso, -0.04
    for i in range(SCARF):
        w = 0.085 * (1 - 0.05 * i)
        prev = part(f'scarf{i}', 'cube', (0.13, 0.03, w), (x0 - 0.055, 0.03, 0.93), scarf if i < SCARF - 1 else hot,
                    bevel=0.015, line=0.025, pivot=(x0, 0.03, 0.93), parent=prev)
        x0 -= 0.11
    hd = group('head', (0.02, 0, 0.9), parent=torso)
    part('wrap', 'torus', (0.34, 0.34, 0.34), (0.0, 0, 0.94), scarf, minor=0.16, parent=hd, line=0.03)
    part('head', 'sphere', (0.44, 0.4, 0.42), (0.04, 0, 1.12), body, parent=hd)
    part('mask', 'sphere', (0.3, 0.14, 0.22), (0.13, -0.13, 1.08), plate, parent=hd, line=0.03)
    part('slit', 'cube', (0.3, 0.06, 0.055), (0.16, -0.2, 1.13), visor, bevel=0.02, subdiv=0, parent=hd, line=0.02)
    arm('', (0.02, -0.17, 0.84), 0.17, 0.16, 0.085, body, plate, hand=0.09, parent=torso)


def shade_anim(x):
    a, p, d, vy = x['action'], x['phase'], x['dash'], x['vy']
    settle(x, 0.05)
    ROOT.rotation_euler.y += math.radians(8 if a == 'run' else 10 * d)
    legs_ik(x, [('', 0.3, 0.3, NEAR, 1), ('f_', 0.3, 0.3, FAR_, 1)], stride=stride_for(SPRINT['duty']), lift=0.32, h=0.045, **SPRINT,
            air={'': ((0.12, -0.28), (0.22, -0.2), (0.12, -0.5)), 'f_': ((-0.22, -0.4), (0.0, -0.24), (-0.04, -0.52))},
            dash={'': (0.24, -0.3), 'f_': (-0.4, -0.34)})
    biped_arms(x, NEAR, amp=70, elbow=-80, dash=(95, -5), wind=60)
    lag = lagged(x, 2)
    tr = 3 * math.sin(2 * p) + 8 * d
    at('torso', rot=(0, tr, 0))
    at('head', rot=(0, -6 - 4 * math.sin(lag) - 10 * d if a == 'run' else -6 * d + 5 * x['land'], 0))
    # the scarf: a wave running back along it; its root held against the world, flat and
    # streaming in the dash, hanging as Shade rises and floating up as it falls
    amp = 1.0 - 0.65 * min(1.0, d * 1.4)
    world = {'run': 10, 'jump': -34 * vy * x['air'] + 12 * x['land'] - 10 * x['wind'], 'dash': 3}[a]
    root = world - math.degrees(ROOT.rotation_euler.y) - tr
    for i in range(SCARF):
        wave = (5 + 2.2 * i) * amp * math.sin(2 * p * (1 if a == 'run' else 1.5) - 0.8 * i)
        at(f'scarf{i}', rot=(0, (root if i == 0 else 0) + wave, 0))


# ---- Volt: a robo-fox, a gallop, a brush of a tail with a live plug -----------------------------
TAIL = 4
VOLT_LEN = {'f_': (0.21, 0.21), 'ff_': (0.21, 0.21), 'b_': (0.18, 0.18), 'fb_': (0.18, 0.18)}


def volt_build(c):
    white, white_f = rim_toon('white', c['white']), far('white_f', c['white'], 0.74)
    blue, blue_f = rim_toon('blue', c['blue']), far('blue_f', c['blue'], 0.66)
    eye, spark, nose = glow('eye', c['acc'], 2.6), glow('spark', c['tip'], 3.0), toon('nose', (30, 24, 50))
    for pre, hip in (('ff_', (0.23, 0.11, 0.4)), ('fb_', (-0.16, 0.11, 0.35))):
        leg(pre, hip, *VOLT_LEN[pre], 0.1, blue_f, white_f, foot=(0.13, 0.1, 0.07), toe_dx=0.03)
    sp = group('spine', (0, 0, 0.47))
    part('torso', 'sphere', (0.56, 0.34, 0.38), (0.0, 0, 0.53), white, rot=(0, -20, 0), parent=sp)
    part('belly', 'sphere', (0.42, 0.3, 0.16), (0.02, 0, 0.42), blue, rot=(0, -20, 0), parent=sp, line=0.03)
    part('bolt', 'cube', (0.4, 0.03, 0.05), (-0.02, -0.17, 0.56), eye, rot=(0, -24, 0), subdiv=0, line=0.0, parent=sp)
    base, dirn = Vector((-0.27, 0, 0.55)), Vector((-math.cos(math.radians(32)), 0, math.sin(math.radians(32))))
    prev = sp
    for i in range(TAIL):
        piv = base + dirn * (0.13 * i)
        g = 0.135 + 0.015 * i if i < TAIL - 1 else 0.15               # a brush: thickening, then the white tip
        prev = part(f'tail{i}', 'sphere', (0.22, g, g), tuple(piv + dirn * 0.075),
                    blue if i < TAIL - 1 else white, rot=(0, 32, 0), pivot=tuple(piv), parent=prev, line=0.035)
    part('plug', 'sphere', (0.1, 0.1, 0.1), tuple(base + dirn * (0.13 * TAIL + 0.03)), spark, parent=prev, line=0.03)
    hd = group('head', (0.24, 0, 0.66), parent=sp)
    part('neck', 'sphere', (0.22, 0.26, 0.3), (0.22, 0, 0.78), white, rot=(0, 20, 0), parent=hd)
    part('head', 'sphere', (0.42, 0.4, 0.38), (0.33, 0, 0.98), white, parent=hd)
    part('ruff', 'sphere', (0.22, 0.34, 0.18), (0.27, 0, 0.86), blue, parent=hd, line=0.03)
    part('snout', 'sphere', (0.32, 0.16, 0.13), (0.56, 0, 0.92), white, rot=(0, 6, 0), parent=hd, line=0.035)
    part('nose', 'sphere', (0.07, 0.07, 0.06), (0.715, -0.02, 0.91), nose, parent=hd, line=0.0)
    part('eye', 'sphere', (0.12, 0.06, 0.1), (0.43, -0.17, 1.02), eye, rot=(0, -15, 0), parent=hd, line=0.02)
    part('eye2', 'sphere', (0.08, 0.05, 0.08), (0.53, -0.1, 1.02), eye, rot=(0, -15, 0), parent=hd, line=0.02)
    fin('ear_b', 0.34, 0.19, (0.22, 0.06, 1.27), blue_f, -14, (0.24, 0.06, 1.12), parent=hd)
    fin('ear', 0.36, 0.19, (0.34, -0.04, 1.28), white, -8, (0.35, -0.04, 1.12), parent=hd)
    fin('ear_in', 0.2, 0.09, (0.345, -0.08, 1.25), eye, -8, (0.35, -0.08, 1.15), parent=PARTS['ear'], line=0.0)
    for pre, hip in (('f_', (0.19, -0.11, 0.4)), ('b_', (-0.2, -0.11, 0.35))):
        leg(pre, hip, *VOLT_LEN[pre], 0.1, blue, white, foot=(0.13, 0.1, 0.07), toe_dx=0.03)


VOLT_MID = {'b_': 4.0, 'fb_': 4.45, 'f_': 5.35, 'ff_': 5.8}           # hind, hind, fore, fore, then a flight


def volt_anim(x):
    a, p, d, vy = x['action'], x['phase'], x['dash'], x['vy']
    q = 2 * p
    if a == 'run':
        fl = ((q - 0.35) % TAU) / 2.8                               # the suspension between strides
        ROOT.location.z = 0.07 * math.sin(math.pi * fl) if fl < 1 else 0.0
        ROOT.rotation_euler.y = math.radians(-3 + 6 * math.sin(q + 2.2))
    else:
        ROOT.rotation_euler.y = math.radians({'jump': -18 * vy * x['air'] + 6 * x['wind'], 'dash': 6 * d}[a])
    gather = math.sin(q - 0.6)                                      # +: legs drawn in under the body
    hips = {'f_': (-0.04 * gather, 0), 'ff_': (-0.04 * gather, 0), 'b_': (0.04 * gather, 0), 'fb_': (0.04 * gather, 0)} \
        if a == 'run' else None
    legs_ik(x, [('f_', *VOLT_LEN['f_'], VOLT_MID['f_'], 1), ('ff_', *VOLT_LEN['ff_'], VOLT_MID['ff_'], 1),
                ('b_', *VOLT_LEN['b_'], VOLT_MID['b_'], -1), ('fb_', *VOLT_LEN['fb_'], VOLT_MID['fb_'], -1)],
            stride=stride_for(0.2, strides=2), lift=0.15, duty=0.2, h=0.04, q=q, stand=0.04, back=0.0, hip_off=hips,
            air={'f_': ((0.16, -0.14), (0.04, -0.16), (0.16, -0.3)), 'ff_': ((0.12, -0.17), (0.0, -0.18), (0.12, -0.31)),
                 'b_': ((-0.24, -0.14), (-0.02, -0.17), (-0.1, -0.31)), 'fb_': ((-0.2, -0.17), (0.02, -0.18), (-0.06, -0.31))},
            dash={'f_': (0.28, -0.14), 'ff_': (0.23, -0.18), 'b_': (-0.3, -0.12), 'fb_': (-0.25, -0.16)})
    lag = lagged(x, 2)
    at('spine', rot=(0, 9 * gather if a == 'run' else 0, 0))
    at('head', rot=(0, -6 * math.sin(lag) - 7 * gather * (a == 'run') - 4 * d + 8 * vy * x['air'] - 6 * x['land'], 0))
    flat = 40 * min(1.0, d * 1.5) + 25 * max(0.0, vy) * x['air']
    at('ear', rot=(0, -12 * math.sin(lagged(x, 3)) - flat, 0))
    at('ear_b', rot=(0, -12 * math.sin(lagged(x, 4)) - flat, 0))
    for i in range(TAIL):                                       # driven by the body's rise, lagging down the brush
        wave = (9 + 4 * i) * math.sin(q - 1.3 - 0.8 * i) * (1 - 0.7 * d)
        rise = -18 * d - 16 * vy * x['air'] + 14 * x['land']
        at(f'tail{i}', rot=(0, wave + (rise if i == 0 else rise * 0.3), 0))
    at('plug', scale=(1 + 0.25 * math.sin(6 * p) + 0.3 * d,) * 3)


# ---- Bass: a street boombox on a strut, speakers for eyes, an EQ that moves with every step ---------
EQ = 5
DZ = 0.06


def bass_build(c):
    body, trim = rim_toon('body', c['body']), rim_toon('trim', c['trim'])
    legm, legm_f, shoe, shoe_f = rim_toon('legm', c['leg']), far('legm_f', c['leg'], 0.6), rim_toon('shoe', c['trim']), far('shoe_f', c['trim'], 0.7)
    cone, cap, ring, rim = toon('cone', (32, 26, 54)), glow('cap', c['cap'], 2.6), glow('ring', c['acc'], 2.2), rim_toon('rim', c['body'])
    screen = toon('screen', (20, 16, 36))
    leg('f_', (0.0, 0.12, 0.47), 0.27, 0.27, 0.11, legm_f, shoe_f, foot=(0.25, 0.15, 0.12), sole=cap)
    leg('', (0.0, -0.12, 0.47), 0.27, 0.27, 0.11, legm, shoe, foot=(0.25, 0.15, 0.12), sole=cap)
    bx = group('box', (0, 0, 0.46 + DZ))
    part('body', 'cube', (0.8, 0.4, 0.6), (0, 0, 0.69 + DZ), body, bevel=0.08, parent=bx)
    part('band', 'cube', (0.81, 0.41, 0.08), (0, 0, 0.42 + DZ), trim, bevel=0.02, subdiv=0, parent=bx, line=0.02)
    part('deck', 'cube', (0.26, 0.42, 0.05), (0.0, 0, 0.5 + DZ), screen, bevel=0.01, subdiv=0, parent=bx, line=0.0)
    hd = group('handle', (-0.06, 0, 0.99 + DZ), parent=bx)
    part('handle', 'torus', (0.66, 0.36, 0.5), (-0.06, 0.0, 0.99 + DZ), trim, rot=(90, 0, 0), minor=0.14, parent=hd, line=0.03)
    an = part('ant', 'cyl', (0.028, 0.028, 0.36), (0.42, 0.12, 1.14 + DZ), trim, rot=(0, 22, 0), pivot=(0.35, 0.12, 0.98 + DZ), parent=bx, line=0.02)
    part('ant_tip', 'sphere', (0.08, 0.08, 0.08), (0.49, 0.12, 1.31 + DZ), ring, parent=an, line=0.02)
    part('screen', 'cube', (0.52, 0.04, 0.13), (0.0, -0.205, 0.89 + DZ), screen, bevel=0.02, subdiv=0, parent=bx, line=0.02)
    cols = ((0, 240, 255), (60, 255, 200), (150, 255, 80), (255, 230, 90), (255, 70, 190))
    for i in range(EQ):
        bx_ = -0.2 + 0.1 * i
        part(f'eq{i}', 'cube', (0.065, 0.03, 0.1), (bx_, -0.225, 0.88 + DZ), glow(f'eqm{i}', cols[i], 2.2),
             subdiv=0, line=0.0, pivot=(bx_, -0.225, 0.83 + DZ), parent=bx)
    for side, sx in (('b', -0.19), ('f', 0.19)):
        sp = group(f'spk_{side}', (sx, -0.2, 0.62 + DZ), parent=bx)
        part(f'rim_{side}', 'cyl', (0.33, 0.33, 0.05), (sx, -0.2, 0.62 + DZ), rim, rot=(90, 0, 0), parent=sp, line=0.025)
        part(f'cone_{side}', 'cone', (0.28, 0.28, 0.06), (sx, -0.235, 0.62 + DZ), cone, rot=(90, 0, 0), r2=0.22, parent=sp, line=0.0)
        part(f'mid_{side}', 'torus', (0.18, 0.18, 0.18), (sx, -0.24, 0.62 + DZ), trim, rot=(90, 0, 0), minor=0.12, parent=sp, line=0.0)
        part(f'cap_{side}', 'sphere', (0.1, 0.07, 0.1), (sx + 0.02, -0.255, 0.625 + DZ), cap, parent=sp, line=0.02)
    for k in (1, 2, 3):
        arc(f'wave{k}', 0.6, (-0.3, 0, 0.72 + DZ), ring, parent=ROOT)


def bass_anim(x):
    a, p, d, vy, f = x['action'], x['phase'], x['dash'], x['vy'], x['f']
    hop(x, 0.26)
    legs_ik(x, [('', 0.27, 0.27, NEAR, 1), ('f_', 0.27, 0.27, FAR_, 1)], stride=0.6, lift=0.24, h=0.065, duty=0.28, back=0.03,
            air={'': ((0.08, -0.3), (0.14, -0.2), (0.08, -0.44)), 'f_': ((-0.14, -0.36), (0.0, -0.22), (0.0, -0.46))},
            dash={'': (0.14, -0.3), 'f_': (-0.28, -0.3)})
    beat = max(0.0, -x['bob']) ** 3 if a == 'run' else (x['land'] if a == 'jump' else min(1.0, d * 1.4))
    lag = lagged(x, 2)
    t = ((2 * x['phase'] - math.pi) % TAU) / TAU            # 0 the moment a foot lands
    give = math.exp(-t * 16) if a == 'run' else 0.0
    at('box', loc=(0, 0, -0.03 * beat - 0.05 * give), rot=(0, 4 * math.sin(lag) - 4 * x['wind'], 0),
       scale=(1 + 0.1 * give, 1, 1 - 0.14 * give))
    for side in 'bf':
        at(f'cap_{side}', scale=(1 + 0.5 * beat, 1 + 0.7 * beat, 1 + 0.5 * beat))
        at(f'cone_{side}', scale=(1, 1 + 1.2 * beat, 1))
        at(f'mid_{side}', scale=(1 + 0.12 * beat,) * 3)
    for i in range(EQ):
        lvl = 0.35 + 0.65 * abs(math.sin(2 * p + 1.7 * i) * math.cos(p + 0.9 * i))
        if a != 'run':
            lvl = max(lvl, beat, 0.9 * x['air'] * (1 - abs(vy)))
        at(f'eq{i}', scale=(1, 1, 0.3 + 1.1 * lvl))
    at('handle', rot=(0, 8 + 10 * math.sin(lagged(x, 3)) - 22 * d - 20 * vy * x['air'] + 15 * x['land'], 0))
    at('ant', rot=(0, 16 * math.sin(lagged(x, 5)) - 30 * d - 25 * vy * x['air'] + 18 * x['land'], 0))
    for k in (1, 2, 3):                                     # the dash drops the bass: arcs, thinning as they spread
        t = (f - 3 - 2.5 * (k - 1)) / 8 if a == 'dash' else -1
        if 0 <= t <= 1:
            s = 0.5 + 0.9 * t
            at(f'wave{k}', loc=(-0.1 - 0.5 * t, 0, 0), scale=(s, 1, s * (1 - 0.5 * t)))
        else:
            at(f'wave{k}', scale=(0.001,) * 3)


# ---- Glide: a rider on a hoverboard, carving, ollie-and-grab on the jump --------------------------
FEET = {'': 0.19, 'f_': -0.17}
RIBBON = 6
DECK_Z, ANKLE = 0.17, 0.083


def glide_build(c):
    deck_m, hood, hood_f = rim_toon('deck', c['deck'], rim=c['under']), rim_toon('hood', c['hood']), far('hood_f', c['hood'], 0.72)
    shell, shell_f, pants, pants_f = rim_toon('shell', c['shell']), far('shell_f', c['shell'], 0.78), rim_toon('pants', c['pants']), far('pants_f', c['pants'], 0.62)
    under, strip, goggle = glow('under', c['under'], 2.4), glow('strip', c['hood'], 2.2), glow('goggle', c['acc'], 2.6)
    flame, whitehot = glow('flame', c['acc'], 2.4), glow('whitehot', (235, 255, 255), 3.0)
    dk = group('deck', (0, 0, DECK_Z))
    part('board', 'cube', (1.04, 0.34, 0.075), (0, 0, DECK_Z), deck_m, bevel=0.035, parent=dk)
    part('under', 'cube', (0.84, 0.26, 0.02), (0, 0, DECK_Z - 0.045), under, subdiv=0, line=0.0, parent=dk)
    part('strip', 'cube', (0.9, 0.02, 0.022), (0, -0.172, DECK_Z + 0.005), strip, subdiv=0, line=0.0, parent=dk)
    part('pod', 'cyl', (0.15, 0.15, 0.18), (-0.5, 0, DECK_Z), deck_m, rot=(0, 90, 0), parent=dk, line=0.03)
    fl = part('flame', 'cone', (0.13, 0.13, 0.32), (-0.75, 0, DECK_Z), flame, rot=(0, -90, 0), pivot=(-0.59, 0, DECK_Z), parent=dk, line=0.0)
    part('core', 'cone', (0.06, 0.06, 0.18), (-0.68, -0.03, DECK_Z), whitehot, rot=(0, -90, 0), pivot=(-0.59, -0.03, DECK_Z), parent=fl, line=0.0)
    leg('f_', (-0.01, 0.08, 0.6), 0.2, 0.2, 0.1, pants_f, shell_f, foot=(0.19, 0.12, 0.09), toe_dx=0.03)
    leg('', (0.03, -0.08, 0.6), 0.2, 0.2, 0.1, pants, shell, foot=(0.19, 0.12, 0.09), toe_dx=0.03)
    torso = group('torso', (0, 0, 0.6))
    arm('f_', (0.0, 0.19, 0.88), 0.16, 0.16, 0.085, hood_f, shell_f, parent=torso)
    part('body', 'sphere', (0.36, 0.32, 0.42), (0.0, 0, 0.78), hood, parent=torso)
    part('pocket', 'sphere', (0.2, 0.1, 0.1), (0.08, -0.14, 0.69), strip, parent=torso, line=0.0)
    hd = group('head', (0.02, 0, 0.95), parent=torso)
    part('head', 'sphere', (0.42, 0.4, 0.4), (0.04, 0, 1.13), shell, parent=hd)
    part('goggle', 'sphere', (0.28, 0.12, 0.15), (0.15, -0.15, 1.15), goggle, parent=hd, line=0.03)
    part('strap', 'cyl', (0.43, 0.41, 0.05), (0.04, 0, 1.15), pants, parent=hd, line=0.0)
    part('fin', 'cube', (0.24, 0.05, 0.07), (-0.02, 0, 1.33), strip, rot=(0, -10, 0), bevel=0.02, subdiv=0, parent=hd, line=0.02)
    rib, prev, x0 = rim_toon('rib', c['under'], rim=(240, 255, 200)), hd, -0.15
    for i in range(RIBBON):                                 # the goggle strap's tails, streaming back
        prev = part(f'rib{i}', 'cube', (0.12, 0.03, 0.06 * (1 - 0.06 * i)), (x0 - 0.05, 0.06, 1.15), rib,
                    bevel=0.012, line=0.022, pivot=(x0, 0.06, 1.15), parent=prev)
        x0 -= 0.1
    arm('', (0.02, -0.19, 0.88), 0.16, 0.16, 0.085, hood, shell, parent=torso)


def glide_anim(x):
    a, p, d, vy, f = x['action'], x['phase'], x['dash'], x['vy'], x['f']
    sz = ROOT.scale.z
    ROOT.rotation_euler = (0, 0, 0)
    sz = 1 + 0.5 * (sz - 1)
    ROOT.scale = (1 / math.sqrt(sz), 1, sz)
    pitch, roll, pump, lean, flm, grab = 0.0, 0.0, 0.0, 18.0, 1.0, 0.0
    c2 = math.sin(2 * p)
    if a == 'run':                                          # a carve: weight rocks heel to toe, sinks and rises
        ROOT.location.z = 0.03 * (1 + math.sin(2 * p - 1.2))
        pitch = 5 * math.sin(2 * p + 0.6)
        roll = 9 * c2
        pump = 0.1 + 0.06 * math.sin(2 * p - 0.4)
        lean = 26 + 7 * math.sin(2 * p + 0.6)
        flm = 1 + 0.18 * math.sin(6 * p) + 0.2 * max(0.0, c2)
    elif a == 'jump':
        if f < 5:
            pitch, pump = -12 * ease(f / 4), 0.07 + 0.1 * x['wind']
        elif f < 26:
            pitch = -24 * (1 - ease((f - 5) / 5)) + 7 * max(0.0, -vy)
            grab = min(ease((f - 7) / 4), ease((24 - f) / 4))
            pump = 0.06
        else:
            pump = 0.07 + 0.12 * x['land']
        lean, flm = 14 - 6 * vy * x['air'] + 10 * x['land'], 0.6
    else:
        w = min(1.0, d / 0.7)
        pitch = -6 * x['wind'] + 5 * w
        pump, lean, flm = 0.07 + 0.05 * x['wind'] + 0.08 * w, 18 + 22 * w, 1 + 1.6 * w
    lift = 0.13 * grab                                      # knees up, the board pulled up to the hand
    at('deck', loc=(0, 0, lift), rot=(roll, pitch, 0))
    at('flame', scale=(flm, 1, 1))
    th = math.radians(pitch)
    for pre, ax in FEET.items():
        on = (ax * math.cos(th) + ANKLE * math.sin(th), DECK_Z + lift - ax * math.sin(th) + ANKLE * math.cos(th))
        kn = 0.035 * c2 * (1 if ax > 0 else -1) if a == 'run' else 0.0    # front knee sinks as the back one rises
        pose_leg(pre, on, 0.2, 0.2, pitch, 1, hip_off=(0, -pump - kn))
    at('torso', loc=(0, 0, -pump), rot=(0, lean + 22 * grab, 0))
    at('head', rot=(0, -0.35 * lean + 4 + 4 * math.sin(lagged(x, 2)), 0))
    world = {'run': 8, 'jump': -32 * vy * x['air'] + 10 * x['land'], 'dash': 2}[a]
    root = world - (lean + 22 * grab) - (-0.35 * lean + 4)
    amp = 1.0 - 0.6 * min(1.0, d * 1.4)
    for i in range(RIBBON):
        wave = (6 + 2.5 * i) * amp * math.sin(2 * p * (1 if a == 'run' else 1.5) - 0.85 * i)
        at(f'rib{i}', rot=(0, (root if i == 0 else 0) + wave, 0))
    w = min(1.0, d / 0.7) if a == 'dash' else 0.0
    bal = c2 if a == 'run' else 0.0
    at('arm', rot=(0, lerp(lerp(-60 + 35 * bal, -12, grab), 75, w), 0))
    at('fore', rot=(0, lerp(lerp(-35 - 15 * bal, -20, grab), -10, w), 0))
    at('f_arm', rot=(0, lerp(lerp(60 + 35 * math.sin(2 * p + 0.8) * (a == 'run'), 125, grab), 85, w), 0))
    at('f_fore', rot=(0, -25, 0))


# ---- Stomp: a mini walker mech, built for Breakthrough, jets in its feet --------------------------
PUFFS = 3


def stomp_build(c):
    hull, band = rim_toon('hull', c['hull']), rim_toon('band', c['band'])
    legm, legm_f = rim_toon('legm', c['leg']), far('legm_f', c['leg'], 0.52)
    visor, light, jet, smoke = glow('visor', c['acc'], 2.6), glow('light', (240, 255, 255), 3.0), glow('jet', c['acc'], 2.4), toon('smoke', c['smoke'])
    dark = toon('dark', (30, 26, 50))
    joint_f = glow('joint_f', tuple(int(v * 0.75) for v in c['band']), 1.6)
    for pre, y, m in (('f_', 0.17, legm_f), ('', -0.17, legm)):
        part(pre + 'hipj', 'sphere', (0.18, 0.13, 0.18), (-0.02, y, 0.58), band if pre == '' else joint_f, line=0.03)
        leg(pre, (-0.02, y, 0.58), 0.36, 0.36, 0.16, m, hull if pre == '' else legm_f, foot=(0.3, 0.17, 0.085), toe_dx=0.07)
        part(pre + 'knee', 'sphere', (0.15, 0.15, 0.15), (-0.02, y - 0.02 * (1 if y < 0 else -1), 0.22), band if pre == '' else joint_f,
             parent=PARTS[pre + 'shin'], line=0.03)
        part(pre + 'jet', 'cone', (0.16, 0.16, 0.34), (-0.01, y, -0.35), jet, rot=(180, 0, 0), pivot=(-0.01, y, -0.18),
             parent=PARTS[pre + 'foot'], line=0.0)
    cab = group('cab', (0, 0, 0.8))
    part('pelvis', 'cube', (0.4, 0.46, 0.3), (-0.02, 0, 0.66), hull, bevel=0.06, parent=cab, line=0.03)
    part('hip_light', 'cube', (0.26, 0.04, 0.05), (-0.02, -0.235, 0.66), glow('hip_glow', c['band'], 2.4), bevel=0.015, subdiv=0,
         parent=cab, line=0.0)
    part('piston', 'cyl', (0.07, 0.07, 0.22), (0.12, -0.2, 0.68), hull, parent=cab, line=0.02)
    part('hull', 'cube', (0.66, 0.5, 0.44), (0.02, 0, 0.98), hull, bevel=0.1, parent=cab)
    part('band', 'cube', (0.67, 0.51, 0.07), (0.02, 0, 0.84), band, bevel=0.02, subdiv=0, parent=cab, line=0.02)
    part('visor', 'cube', (0.3, 0.06, 0.1), (0.19, -0.245, 1.04), visor, bevel=0.03, subdiv=0, parent=cab, line=0.02)
    for i in range(3):
        part(f'vent{i}', 'cube', (0.16, 0.03, 0.022), (0.17, -0.25, 0.93 - 0.04 * i), dark, subdiv=0, parent=cab, line=0.0)
    part('light', 'sphere', (0.08, 0.06, 0.08), (0.36, -0.12, 0.94), light, parent=cab, line=0.02)
    part('stack', 'cyl', (0.1, 0.1, 0.24), (-0.22, 0.1, 1.27), dark, parent=cab, line=0.03)
    for i in range(PUFFS):
        part(f'puff{i}', 'sphere', (0.16, 0.16, 0.16), (-0.22, 0.1, 1.42), smoke, parent=cab, line=0.025)
    part('boost', 'cone', (0.16, 0.16, 0.34), (-0.48, 0.0, 0.98), jet, rot=(0, -90, 0), pivot=(-0.3, 0, 0.98), parent=cab, line=0.0)


def stomp_anim(x):
    a, p, d, vy, f = x['action'], x['phase'], x['dash'], x['vy'], x['f']
    if a == 'run':
        hop(x, 0.12)
        ROOT.rotation_euler.y = math.radians(6 + 3 * math.sin(2 * p))
    legs_ik(x, [('', 0.36, 0.36, NEAR, -1), ('f_', 0.36, 0.36, FAR_, -1)], stride=stride_for(0.22), lift=0.22, duty=0.22, h=0.045, back=0.02,
            air={'': ((0.06, -0.42), (0.14, -0.34), (0.06, -0.58)), 'f_': ((-0.12, -0.48), (-0.02, -0.36), (-0.02, -0.58))},
            dash={'': (0.12, -0.45), 'f_': (-0.3, -0.42)}, stand=0.12)
    lag = lagged(x, 2)
    # the stomp: on each footfall the cab drops and jolts, then rebounds
    t = ((2 * p - 3 * math.pi / 2 + 0.55) % TAU) / TAU      # 0 just as a foot lands
    jolt = math.exp(-t * 14) * math.cos(t * 30) if a == 'run' else x['land']
    at('cab', loc=(0, 0, -0.07 * jolt - 0.015 * math.sin(lag)), rot=(0, 3 * math.sin(lag) + 2 * jolt + 6 * d - 4 * vy * x['air'], 0))
    jet = max(0.0, vy) * x['air'] * 1.5 + 0.8 * x['wind'] * (a == 'jump') + 0.5 * x['land']
    if a == 'run':                                          # the jets kick each hop off the street
        jet = 0.9 * max(0.0, math.sin(2 * p + 0.5)) ** 2
    for pre in ('', 'f_'):
        at(pre + 'jet', scale=(1, 1, max(0.001, jet + 0.15 * math.sin(6 * p) * (jet > 0))))
    at('boost', scale=(max(0.001, min(1.0, d * 1.6) * (1 + 0.15 * math.sin(6 * p))), 1, 1))
    for i in range(PUFFS):                                   # smoke out of the stack, a fat puff on each stomp
        tt = ((x['f'] * 24 / x['n'] + 8 * i) % 24) / 24       # three puffs a loop, whatever its length
        back = 0.25 + 0.5 * (a == 'dash') * min(1.0, d * 1.5)
        s = (0.35 + 0.9 * tt * (1 - 0.6 * tt)) * (1 + 0.35 * max(0.0, jolt))
        at(f'puff{i}', loc=(-back * tt - 0.05, 0, 0.3 * tt), scale=(s,) * 3)


CHARS = {
    'courier': (courier_build, courier_anim, 0.0, {'jacket': (110, 70, 220), 'pants': (78, 70, 140), 'shell': (240, 242, 255),
                                                    'pack': (150, 240, 60), 'visor': (255, 60, 180), 'acc': (0, 240, 255)}),
    'shade': (shade_build, shade_anim, 0.0, {'body': (66, 58, 120), 'plate': (160, 160, 206), 'scarf': (255, 50, 140),
                                              'visor': (110, 255, 210)}),
    'volt': (volt_build, volt_anim, 0.0, {'white': (238, 242, 255), 'blue': (70, 135, 255), 'acc': (0, 240, 255),
                                            'tip': (255, 60, 190)}),
    'bass': (bass_build, bass_anim, 0.0, {'body': (236, 238, 252), 'trim': (130, 80, 240), 'cap': (255, 60, 190),
                                            'acc': (0, 240, 255), 'leg': (190, 196, 230)}),
    'glide': (glide_build, glide_anim, 0.0, {'deck': (40, 36, 72), 'under': (150, 255, 70), 'hood': (240, 60, 170),
                                              'shell': (240, 242, 255), 'pants': (60, 56, 104), 'acc': (0, 240, 255)}),
    'stomp': (stomp_build, stomp_anim, 0.0, {'hull': (224, 232, 244), 'band': (255, 60, 170), 'leg': (150, 158, 200),
                                              'acc': (0, 240, 255), 'smoke': (205, 198, 240)}),
}


def main():
    sc = reset()
    build, anim, hover, colours = CHARS[CHAR]
    make_root()
    build(colours)
    quick = len(ARGS) > 2 and ARGS[2] == 'quick'
    os.makedirs(OUT, exist_ok=True)
    for action, (start, n) in ACTIONS.items():
        for f in range(n):
            for name in PARTS:
                at(name)
            ctx = root_motion(action, f, n, hover)
            anim(ctx)
            for ob in [ROOT, *PARTS.values()]:
                ob.keyframe_insert('location', frame=start + f)
                ob.keyframe_insert('rotation_euler', frame=start + f)
                ob.keyframe_insert('scale', frame=start + f)
    step = 1
    if quick:
        step = 2
        sc.render.resolution_x = sc.render.resolution_y = 220
    for action, (start, n) in ACTIONS.items():
        for f in range(0, n, step):
            sc.frame_set(start + f)
            sc.render.filepath = os.path.join(OUT, f'{action}_{f:02d}.png')
            bpy.ops.render.render(write_still=True)
    if not quick:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f'{CHAR}.blend'))
    print('DONE', CHAR)


if CHAR in CHARS:          # chars_rigged.py is put after this file and builds its own
    main()
