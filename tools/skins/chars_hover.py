
# ==== round 3 ================================================================================
# Reviewer, round 2: Pixel 8, Jelly 8, Wisp 7, Pulse 4 (lens buried, reads as a bomb, overlaps
# Pixel), Tumble and Koi dropped.  New: Bubble (glass-dome pilot) and Sprout (pot bot).

def glass(name, tint=(140, 230, 255)):
    """A see-through dome: mostly clear, a cool tint, brighter at its edge."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    try:
        m.surface_render_method = 'BLENDED'
    except AttributeError:
        m.blend_method = 'BLEND'
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs[0].default_value = rgb(tint)
    em.inputs[1].default_value = 1.0
    lw = nt.nodes.new('ShaderNodeLayerWeight')
    lw.inputs['Blend'].default_value = 0.45
    ramp = nt.nodes.new('ShaderNodeMath')
    ramp.operation = 'MULTIPLY_ADD'
    ramp.inputs[1].default_value = 0.85
    ramp.inputs[2].default_value = 0.12
    mix = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(lw.outputs['Facing'], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


def tri(name, length, root, loc, mat, angle, pivot, line=0.04):
    """A flat triangular fin: a 3-sided cone squashed flat, its point along *angle*."""
    return part(name, 'cone', (root, 0.07, length), loc, mat, rot=(0, angle, 0), pivot=pivot, verts=3,
                subdiv=1, bevel=0.03, line=line)


def legs(x, amp=30, lift=0.05):
    """A stubby two-leg walk: one stride a loop, tucked in the air, braced in the dash."""
    p = x['phase']
    if x['action'] == 'run':
        a = amp * math.sin(p)
        at('leg', rot=(0, a, 0), loc=(0, 0, lift * max(0.0, math.cos(p))))
        at('leg_far', rot=(0, -a, 0), loc=(0, 0, lift * max(0.0, -math.cos(p))))
    else:
        tuck = 35 * x['air'] + 25 * x['dash'] - 10 * x['wind']
        at('leg', rot=(0, -tuck, 0))
        at('leg_far', rot=(0, -tuck * 0.7, 0))


# ---- Pulse: one big camera lens is the whole face ------------------------------------------
def pulse_build(c):
    hull, fin = rim_toon('hull', c['hull']), rim_toon('fin', c['fin'])
    acc, white = glow('acc', c['acc'], 2.4), glow('white', (255, 255, 255), 3.0)
    dark = toon('dark', (26, 18, 44))
    tri('fin_top', 0.44, 0.38, (-0.5, 0, 0.98), fin, -62, (-0.3, 0, 0.84))
    tri('fin_bot', 0.38, 0.32, (-0.46, 0, 0.34), fin, -118, (-0.3, 0, 0.46))
    part('shell', 'sphere', (0.8, 0.78, 0.78), (0, 0, 0.62), hull)
    part('lens', 'cyl', (0.54, 0.54, 0.16), (0.12, -0.36, 0.63), dark, rot=(90, 0, 0), line=0.04)
    part('ring', 'torus', (0.5, 0.5, 0.5), (0.12, -0.45, 0.63), glow('ring', c['ring'], 1.3), rot=(90, 0, 0), minor=0.09,
         line=0.0, subdiv=0)
    part('iris', 'cyl', (0.4, 0.4, 0.03), (0.12, -0.46, 0.63), acc, rot=(90, 0, 0), line=0.0)
    part('aperture', 'cyl', (0.17, 0.17, 0.03), (0.12, -0.48, 0.63), dark, rot=(90, 0, 0), line=0.0)
    part('shine', 'sphere', (0.08, 0.03, 0.08), (0.2, -0.5, 0.71), white, line=0.0, subdiv=0)
    part('collar', 'cyl', (0.32, 0.32, 0.1), (0, 0, 0.22), dark)
    part('flame', 'cone', (0.26, 0.26, 0.4), (0, 0, 0.0), glow('edge', c['flame_edge'], 1.6), rot=(180, 0, 0), line=0.0, pivot=(0, 0, 0.18))
    part('core', 'cone', (0.14, 0.14, 0.28), (0, -0.06, 0.06), white, rot=(180, 0, 0), line=0.0, pivot=(0, -0.06, 0.18))


def pulse_anim(x):
    trail = lagged(x, 2)
    fl = 1 + 0.3 * math.sin(2 * x['phase'] + math.pi) + 0.8 * max(0.0, x['vy']) + 0.5 * x['dash']
    fl = fl if x['action'] != 'jump' or x['air'] else 1 + 0.3 * x['wind']
    at('flame', scale=(1 - 0.25 * x['dash'], 1, fl))
    at('core', scale=(1, 1, fl * 0.9))
    swing = 7 * math.sin(trail) + 12 * x['wind'] - 22 * x['dash'] - 10 * max(0.0, x['vy']) + 10 * x['land']
    at('fin_top', rot=(0, swing, 0))
    at('fin_bot', rot=(0, -swing, 0))
    # the aperture: wide in the air, a slit in the dash, breathing on the run
    if x['dash'] > 0.3:
        iris, ap = 0.85, (0.28, 1, 1.3)
    elif x['air']:
        iris, ap = 1.0, (0.85, 1, 0.85)
    else:
        b = 1 + 0.06 * math.sin(2 * x['phase'])
        iris, ap = 0.8 * b, (1.0, 1, 1.0)
    at('iris', scale=(iris, 1, iris))
    at('aperture', scale=ap)


# ---- Jelly: round 2 plus the reviewer's polish -----------------------------------------------
STRANDS = ((0.2, -0.1), (-0.01, 0.0), (-0.22, 0.1))
BEADS = 4


def jelly_build(c):
    hull, skirt = rim_toon('hull', c['hull']), toon('skirt', c['skirt'])
    white, dark = glow('white', (255, 255, 255), 2.5), toon('dark', (30, 10, 40))
    bell = group('bell', (0, 0, 0.56))
    for i, (sx, sy) in enumerate(STRANDS):
        for j in range(BEADS):
            r = 0.15 - 0.02 * j
            part(f't{i}_{j}', 'sphere', (r, r, r), (sx, sy, 0.5 - 0.13 * j), toon(f'ten{i}', c['ten']), line=0.025, subdiv=0)
    part('core', 'sphere', (0.11, 0.07, 0.11), (-0.16, -0.31, 0.72), glow('core', c['acc'], 0.8), line=0.0, parent=bell)
    part('dome', 'sphere', (0.86, 0.78, 0.7), (0, 0, 0.84), hull, parent=bell)
    for k in range(7):
        a = TAU * k / 7
        part(f'sc{k}', 'sphere', (0.24, 0.22, 0.16), (0.36 * math.cos(a), 0.33 * math.sin(a), 0.54), skirt, parent=bell, line=0.03)
    for nm, xx in (('eye_a', 0.14), ('eye_b', 0.3)):
        part(nm, 'sphere', (0.14, 0.06, 0.16), (xx, -0.34, 0.9), white, line=0.022, parent=bell)
        part(nm + 'p', 'sphere', (0.07, 0.03, 0.085), (xx + 0.02, -0.375, 0.89), dark, line=0.0, subdiv=0, parent=bell)


def jelly_anim(x):
    p = x['phase']
    c = math.sin(2 * p)
    if x['action'] != 'run':
        c = 0.8 * x['wind'] - 0.6 * x['dash'] + (0.7 if x['land'] > 0 else 0) - 0.4 * x['air'] * max(0.0, x['vy'])
    at('bell', scale=(1.05 + 0.1 * c, 1.05 + 0.1 * c, 0.95 - 0.15 * c))
    at('core', scale=(1 + 0.25 * c,) * 3)
    lag = lagged(x, 3.5)
    if x['action'] == 'run':
        base = 22
    elif x['action'] == 'dash':
        base = 22 + 60 * min(1.0, x['dash'] * 1.4)
    else:
        base = 15 + 90 * max(0.0, -x['vy']) * x['air'] + 10 * x['wind']
    step = 0.13
    for i, (sx, _sy) in enumerate(STRANDS):
        px, pz = 0.0, 0.0
        splay = (i - 1) * 13 * x['land']
        for j in range(BEADS):
            wave = math.sin(lag - j * 0.8 - i * TAU / 3) * (12 + 6 * j) * (0.3 if x['dash'] > 0.5 else 1.0)
            ang = math.radians(base + wave + j * 4 + splay)
            if j:
                px -= step * math.sin(ang)
                pz -= step * math.cos(ang)
            at(f't{i}_{j}', loc=(px, 0, pz + step * j))


# ---- Wisp: mittens, a real flame, a chest emblem --------------------------------------------
def wisp_build(c):
    body, hood, hand = rim_toon('body', c['body']), rim_toon('hood', c['hood']), rim_toon('hand', c['hand'])
    acc, dark = glow('acc', c['acc']), toon('dark', (24, 18, 40))
    hot, whitehot = glow('hot', (255, 216, 74), 2.2), glow('whitehot', (255, 255, 235), 3.0)
    part('hand_far', 'sphere', (0.18, 0.14, 0.22), (-0.34, 0.3, 0.5), hand)
    part('thumb_far', 'sphere', (0.08, 0.08, 0.1), (-0.27, 0.3, 0.58), hand, parent=PARTS['hand_far'], line=0.03)
    part('body', 'sphere', (0.42, 0.4, 0.56), (0, 0, 0.42), body)
    part('belt', 'cyl', (0.46, 0.44, 0.15), (0, 0, 0.42), acc, line=0.025)
    part('emblem', 'cube', (0.13, 0.04, 0.13), (0.06, -0.22, 0.52), acc, rot=(0, 45, 0), bevel=0.02, line=0.02, subdiv=0)
    head = group('head', (0, 0, 0.8))
    part('flame', 'cone', (0.4, 0.38, 0.62), (-0.2, 0, 1.24), hood, rot=(0, -55, 0), parent=head, pivot=(-0.05, 0, 1.06))
    part('ember', 'cone', (0.19, 0.19, 0.24), (-0.4, 0, 1.39), hot, rot=(0, -55, 0), parent=PARTS['flame'], line=0.0)
    part('ember_core', 'cone', (0.09, 0.09, 0.12), (-0.41, -0.06, 1.38), whitehot, rot=(0, -55, 0), parent=PARTS['ember'], line=0.0)
    part('hood', 'sphere', (0.56, 0.5, 0.48), (0, 0, 1.0), hood, parent=head)
    part('face', 'cube', (0.34, 0.1, 0.22), (0.12, -0.22, 0.98), dark, bevel=0.06, parent=head, line=0.0)
    part('eye_a', 'cube', (0.07, 0.05, 0.12), (0.06, -0.28, 0.99), acc, bevel=0.03, parent=head, line=0.0, subdiv=0)
    part('eye_b', 'cube', (0.07, 0.05, 0.12), (0.2, -0.27, 0.99), acc, bevel=0.03, parent=head, line=0.0, subdiv=0)
    part('hand', 'sphere', (0.2, 0.15, 0.24), (0.38, -0.3, 0.48), hand)
    part('thumb', 'sphere', (0.09, 0.09, 0.11), (0.45, -0.32, 0.57), hand, parent=PARTS['hand'], line=0.03)
    part('cuff', 'cyl', (0.16, 0.12, 0.05), (0.36, -0.3, 0.37), acc, parent=PARTS['hand'], line=0.0)
    part('foot', 'sphere', (0.22, 0.22, 0.08), (0, 0, 0.1), acc, line=0.0)


def wisp_anim(x):
    p = x['phase']
    lag = lagged(x, 3)
    at('head', loc=(-0.025 * math.sin(lag) - 0.09 * x['dash'], 0, 0.035 * math.sin(lag) - 0.07 * x['vy'] - 0.06 * x['land']),
       rot=(0, 7 * math.sin(lag) - 16 * x['dash'] + 8 * x['wind'], 15 * x['dash']))
    at('flame', rot=(0, -15 * math.sin(lagged(x, 2) * 1.5) - 25 * x['dash'] - 20 * max(0.0, x['vy']) + 15 * x['land'], 0))
    at('ember', scale=(1 + 0.2 * math.sin(p * 6), 1, 1 + 0.35 * math.sin(p * 6 + 1)))
    sw = math.sin(p)
    at('hand', loc=(0.12 * sw - 0.3 * x['dash'] - 0.08 * x['wind'], 0, 0.06 * abs(sw) + 0.3 * x['vy']),
       rot=(0, 20 * sw - 30 * x['dash'], 0))
    at('hand_far', loc=(-0.12 * sw - 0.3 * x['dash'], 0, 0.06 * abs(math.cos(p)) + 0.3 * x['vy']))
    at('foot', scale=(1 + 0.25 * math.sin(4 * p), 1 + 0.25 * math.sin(4 * p), 1))


# ---- Pixel: open eyes and a smile, thick lines, ears that move ------------------------------
FACES = {'happy': [], 'wow': [], 'grit': []}


def glyph(name, face, kind, size, cx, cz, mat, angle=0, y=-0.43, **kw):
    ob = part(name, kind, size, (cx, y, cz), mat, rot=(90 if kind == 'torus' else 0, angle, 0),
              bevel=kw.pop('bevel', 0.02) if kind == 'cube' else 0.0, line=0.0, subdiv=0,
              parent=PARTS['screen'], **kw)
    FACES[face].append(ob)


def pixel_build(c):
    shell, ear = rim_toon('shell', c['shell']), rim_toon('ear', c['ear'])
    scr, ink = toon('scr', (16, 20, 44)), glow('ink', c['acc'], 3.0)
    dark, tipglow = toon('dark', (34, 30, 60)), glow('tip', c['ear'], 2.4)
    part('ear_back', 'cone', (0.3, 0.16, 0.34), (-0.2, 0, 1.06), ear, rot=(0, -28, 0), pivot=(-0.14, 0, 0.92))
    part('tip_back', 'cone', (0.12, 0.18, 0.13), (-0.27, 0, 1.18), tipglow, rot=(0, -28, 0), line=0.0, parent=PARTS['ear_back'])
    part('ear_front', 'cone', (0.3, 0.16, 0.34), (0.16, 0, 1.08), ear, rot=(0, 14, 0), pivot=(0.12, 0, 0.94))
    part('tip_front', 'cone', (0.12, 0.18, 0.13), (0.195, 0, 1.2), tipglow, rot=(0, 14, 0), line=0.0, parent=PARTS['ear_front'])
    part('shell', 'sphere', (0.84, 0.78, 0.8), (0, 0, 0.62), shell)
    part('screen', 'cube', (0.58, 0.06, 0.46), (0.1, -0.38, 0.64), scr, bevel=0.1, line=0.03)
    # open eyes and a smile (running)
    for nm, cx in (('ha', -0.0), ('hb', 0.2)):
        glyph(nm, 'happy', 'cube', (0.1, 0.03, 0.15), cx, 0.7, ink, bevel=0.04)
    glyph('hs1', 'happy', 'cube', (0.08, 0.03, 0.06), 0.04, 0.55, ink, angle=-35)
    glyph('hs2', 'happy', 'cube', (0.08, 0.03, 0.06), 0.16, 0.55, ink, angle=35)
    glyph('hs3', 'happy', 'cube', (0.08, 0.03, 0.06), 0.1, 0.53, ink)
    # O_O (in the air)
    for nm, cx in (('wa', 0.0), ('wb', 0.2)):
        glyph(nm, 'wow', 'torus', (0.15, 0.15, 0.15), cx, 0.68, ink, minor=0.22)
    # >_< (dashing)
    for nm, cx, s in (('g1', -0.02, -1), ('g2', 0.22, 1)):
        glyph(nm + 'a', 'grit', 'cube', (0.13, 0.03, 0.065), cx, 0.72, ink, angle=-30 * s)
        glyph(nm + 'b', 'grit', 'cube', (0.13, 0.03, 0.065), cx, 0.65, ink, angle=30 * s)
    glyph('gm', 'grit', 'cube', (0.18, 0.03, 0.06), 0.1, 0.55, ink)
    part('collar', 'cyl', (0.32, 0.32, 0.1), (0, 0, 0.22), dark)
    part('flame', 'cone', (0.24, 0.24, 0.34), (0, 0, 0.02), glow('edge', c['flame'], 1.8), rot=(180, 0, 0), line=0.0, pivot=(0, 0, 0.17))
    part('core', 'cone', (0.12, 0.12, 0.24), (0, -0.06, 0.07), glow('white', (255, 255, 255), 3), rot=(180, 0, 0), line=0.0, pivot=(0, -0.06, 0.17))


def pixel_face(x):
    if x['action'] == 'dash' and x['f'] < 18:
        return 'grit'
    if x['action'] == 'jump' and (x['air'] or x['wind'] > 0.5):
        return 'wow'
    return 'happy'


def pixel_anim(x):
    trail = lagged(x, 2)
    fold = 40 * min(1.0, x['dash'] * 1.3)
    ears = 12 * math.sin(trail) + 15 * max(0.0, x['vy']) - 12 * max(0.0, -x['vy']) * x['air'] - fold + 18 * x['land'] - 10 * x['wind']
    at('ear_back', rot=(0, ears, 0))
    at('ear_front', rot=(0, ears * 0.85 - 10 * math.sin(lagged(x, 3)), 0))
    fl = 1 + 0.3 * math.sin(2 * x['phase'] + math.pi) + 0.8 * max(0.0, x['vy']) + 0.5 * x['dash']
    at('flame', scale=(1, 1, fl))
    at('core', scale=(1, 1, fl * 0.9))
    face = pixel_face(x)
    for name, obs in FACES.items():
        for ob in obs:
            ob.hide_render = name != face


# ---- Bubble: a little pilot in a glass dome ---------------------------------------------------
def bubble_build(c):
    suit, trim, critter = rim_toon('suit', c['suit']), rim_toon('trim', c['trim']), rim_toon('critter', c['critter'])
    white, dark, acc = glow('white', (255, 255, 255), 2.6), toon('dark', (22, 16, 38)), glow('acc', c['acc'], 2.4)
    part('leg_far', 'sphere', (0.15, 0.14, 0.26), (-0.09, 0.12, 0.13), trim, pivot=(-0.09, 0.12, 0.25))
    part('pack', 'cube', (0.16, 0.3, 0.28), (-0.24, 0, 0.42), trim, bevel=0.06)
    part('puff', 'cone', (0.14, 0.14, 0.22), (-0.26, 0, 0.18), glow('puff', (255, 150, 40), 2.2), rot=(180, 0, 0), line=0.0, pivot=(-0.26, 0, 0.29))
    part('suit', 'sphere', (0.48, 0.46, 0.42), (0, 0, 0.38), suit)
    part('light', 'sphere', (0.1, 0.05, 0.1), (0.12, -0.23, 0.42), acc, line=0.0)
    part('leg', 'sphere', (0.16, 0.15, 0.27), (0.08, -0.12, 0.13), trim, pivot=(0.08, -0.12, 0.25))
    part('collar', 'torus', (0.5, 0.5, 0.5), (0, 0, 0.6), trim, minor=0.1, subdiv=0, line=0.02)
    pilot = group('pilot', (0.02, 0, 0.92))
    part('blob', 'sphere', (0.4, 0.34, 0.36), (0.03, 0, 0.9), critter, parent=pilot, line=0.03)
    for nm, xx in (('pe_a', 0.05), ('pe_b', 0.2)):
        part(nm, 'sphere', (0.13, 0.05, 0.16), (xx, -0.17, 0.95), white, parent=pilot, line=0.015)
        part(nm + 'p', 'sphere', (0.065, 0.03, 0.08), (xx + 0.02, -0.195, 0.94), dark, parent=pilot, line=0.0, subdiv=0)
    part('sprig', 'sphere', (0.08, 0.08, 0.14), (-0.02, 0, 1.12), acc, parent=pilot, line=0.015)
    part('dome', 'sphere', (0.8, 0.76, 0.76), (0, 0, 0.96), glass('glass', c['glass']), line=0.025)
    part('glint', 'sphere', (0.05, 0.02, 0.22), (-0.22, -0.34, 1.13), glow('glint', (255, 255, 255), 1.4), rot=(0, -40, 0), line=0.0, subdiv=0)


def bubble_anim(x):
    legs(x, amp=34, lift=0.09)
    at('puff', scale=(1, 1, max(0.01, 1.6 * max(0.0, x['vy']) * x['air'] + 1.2 * x['wind'])))
    lag = lagged(x, 3)
    slosh_x = -0.03 * math.sin(lag) - 0.1 * x['dash'] + 0.05 * x['wind']
    slosh_z = 0.03 * math.sin(lag) - 0.08 * max(0.0, x['vy']) + 0.06 * max(0.0, -x['vy']) * x['air'] - 0.07 * x['land']
    at('pilot', loc=(slosh_x, 0, slosh_z), rot=(0, 10 * math.sin(lag) - 20 * x['dash'], 0))
    at('sprig', rot=(0, -20 * math.sin(lagged(x, 5)) - 30 * x['dash'], 0))
    at('light', scale=(1 + 0.3 * math.sin(4 * x['phase']),) * 3)


# ---- Sprout: a hydroponic pot on stubby legs --------------------------------------------------
def sprout_build(c):
    pot, leaf, stem = rim_toon('pot', c['pot']), rim_toon('leaf', c['leaf'], rim=(230, 255, 160)), toon('stem', c['stem'])
    acc, dark, bud = glow('acc', c['acc'], 2.4), toon('dark', (24, 18, 40)), glow('bud', c['bud'], 2.6)
    legm, eyeglow = rim_toon('legs', (80, 110, 135)), glow('eyes', (120, 255, 255), 2.6)
    part('leg_far', 'sphere', (0.14, 0.13, 0.24), (-0.1, 0.1, 0.13), legm, pivot=(-0.1, 0.1, 0.24))
    part('pot', 'cone', (0.6, 0.56, 0.52), (0, 0, 0.48), pot, r2=0.62, verts=64)
    part('band', 'cyl', (0.8, 0.74, 0.09), (0, 0, 0.66), acc, line=0.02, verts=64)
    part('soil', 'cyl', (0.66, 0.6, 0.06), (0, 0, 0.73), dark, line=0.02)
    for nm, (xx, yy) in (('e_a', (0.13, -0.27)), ('e_b', (0.27, -0.2))):
        part(nm, 'cyl', (0.13, 0.13, 0.04), (xx, yy, 0.5), dark, rot=(90, 0, 0), line=0.0)
        part(nm + 'i', 'cyl', (0.08, 0.08, 0.03), (xx + 0.01, yy - 0.025, 0.5), eyeglow, rot=(90, 0, 0), line=0.0)
    part('cheek', 'sphere', (0.07, 0.03, 0.04), (0.29, -0.22, 0.4), glow('cheek', (255, 120, 170), 1.3), line=0.0, subdiv=0)
    part('leg', 'sphere', (0.15, 0.14, 0.25), (0.08, -0.1, 0.13), legm, pivot=(0.08, -0.1, 0.24))
    plant = group('plant', (0, 0, 0.74))
    part('stem', 'cyl', (0.06, 0.06, 0.3), (0, 0, 0.88), stem, parent=plant, subdiv=0, line=0.025)
    part('leaf_b', 'sphere', (0.46, 0.07, 0.2), (-0.2, 0, 1.08), leaf, rot=(0, 30, 0), parent=plant, pivot=(-0.02, 0, 1.0))
    part('leaf_f', 'sphere', (0.42, 0.07, 0.18), (0.19, 0, 1.1), leaf, rot=(0, -35, 0), parent=plant, pivot=(0.02, 0, 1.0))
    part('bud', 'sphere', (0.16, 0.16, 0.16), (0, 0, 1.06), bud, parent=plant, line=0.03)


def sprout_anim(x):
    legs(x, amp=32, lift=0.05)
    lag = lagged(x, 3)
    droop = 18 * max(0.0, x['vy']) - 22 * max(0.0, -x['vy']) * x['air'] + 20 * x['land']
    fold = 35 * min(1.0, x['dash'] * 1.3)
    at('plant', rot=(0, 6 * math.sin(lag) - 12 * x['dash'], 0))
    at('leaf_b', rot=(0, 12 * math.sin(lag) + droop - fold * 0.6, 0))
    at('leaf_f', rot=(0, -12 * math.sin(lag + 0.6) - droop - fold, 0))
    at('bud', scale=(1 + 0.12 * x['bob'] + 0.15 * x['land'],) * 3)


CHARS = {
    'pulse': (pulse_build, pulse_anim, 0.34, {'hull': (185, 125, 255), 'fin': (255, 110, 200), 'acc': (0, 245, 255),
                                               'ring': (200, 245, 255), 'flame_edge': (255, 40, 170)}),
    'jelly': (jelly_build, jelly_anim, 0.42, {'hull': (255, 105, 190), 'skirt': (218, 75, 165), 'acc': (90, 255, 255),
                                               'ten': (255, 170, 220)}),
    'wisp': (wisp_build, wisp_anim, 0.24, {'body': (235, 238, 250), 'hood': (255, 120, 50), 'hand': (200, 206, 226),
                                            'acc': (0, 240, 220)}),
    'pixel': (pixel_build, pixel_anim, 0.34, {'shell': (245, 245, 255), 'ear': (255, 90, 170), 'acc': (60, 255, 240),
                                               'flame': (0, 200, 255)}),
    'bubble': (bubble_build, bubble_anim, 0.0, {'suit': (240, 240, 250), 'trim': (255, 140, 40), 'critter': (140, 255, 90),
                                                 'acc': (255, 60, 140), 'glass': (170, 255, 225)}),
    'sprout': (sprout_build, sprout_anim, 0.0, {'pot': (242, 240, 248), 'leaf': (110, 255, 90), 'stem': (60, 170, 70),
                                                 'acc': (0, 225, 255), 'bud': (255, 90, 200)}),
}


def main():
    sc = reset()
    build, anim, hover, colours = CHARS[CHAR]
    make_root()
    build(colours)
    os.makedirs(OUT, exist_ok=True)
    toggles = [ob for obs in FACES.values() for ob in obs]
    for action, (start, n) in ACTIONS.items():
        for f in range(n):
            ctx = root_motion(action, f, n, hover)
            anim(ctx)
            frame = start + f
            for ob in [ROOT, *PARTS.values()]:
                ob.keyframe_insert('location', frame=frame)
                ob.keyframe_insert('rotation_euler', frame=frame)
                ob.keyframe_insert('scale', frame=frame)
            for ob in toggles:
                ob.keyframe_insert('hide_render', frame=frame)
    for action, (start, n) in ACTIONS.items():
        for f in range(n):
            sc.frame_set(start + f)
            sc.render.filepath = os.path.join(OUT, f'{action}_{f:02d}.png')
            bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f'{CHAR}.blend'))
    print('DONE', CHAR)


main()
