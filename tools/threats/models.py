"""The Cyber Gun, the Heli Bomber and its bomb, modelled and rendered: run by tools/threats/make.py, inside Blender.

One unit is one pixel of the game's 1280x720.  x is right on the screen, z up, and the camera looks along +y.
Each picture's middle is the thing's own place in the game (CyberGun.draw, HeliBomber.draw, HeliBomb.draw).
"""

import math
import random
import sys

import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT, ONLY, SCALE, SAMPLES, STEP = ARGS[0], ARGS[1].split(','), float(ARGS[2]), int(ARGS[3]), int(ARGS[4])
GUN_FRAMES, DOOR_FRAMES, ROTOR_FRAMES, BLAST_FRAMES = 12, 5, 6, 15       # as threat_art has them


def mat(name, colour, metal=0.35, rough=0.42, glow=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*colour, 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    if glow:                                    # it lights what is round it by *glow*, and is seen in its own colour
        t = m.node_tree
        ray, by, lamp = (t.nodes.new(k) for k in ('ShaderNodeLightPath', 'ShaderNodeMapRange', 'ShaderNodeEmission'))
        by.inputs['To Min'].default_value, by.inputs['To Max'].default_value = glow, 1.15
        lamp.inputs['Color'].default_value = (*colour, 1)
        t.links.new(ray.outputs['Is Camera Ray'], by.inputs['Value'])
        t.links.new(by.outputs['Result'], lamp.inputs['Strength'])
        t.links.new(lamp.outputs['Emission'], next(n for n in t.nodes if n.type == 'OUTPUT_MATERIAL').inputs['Surface'])
    return m


def finish(ob, material, bevel=1.0, smooth=True):
    ob.data.materials.clear()
    ob.data.materials.append(material)
    if bevel:
        b = ob.modifiers.new('b', 'BEVEL')
        b.width, b.segments, b.limit_method = bevel, 3, 'ANGLE'
        b.harden_normals = False
    if smooth:
        for p in ob.data.polygons:
            p.use_smooth = True
        n = ob.modifiers.new('n', 'WEIGHTED_NORMAL')
        n.keep_sharp = True
    return ob


def box(size, at, material, bevel=1.0, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at, rotation=rot)
    ob = bpy.context.object
    ob.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(ob, material, bevel)


def hull(profile, depth, material, y=0.0, bevel=2.0, taper=0.7, about=None):
    """A side view (x, z), given a thickness: full in the middle, *taper* of it at each side, narrowing to its
    middle or to *about*, the outline of what it lies on."""
    n, verts, faces = len(profile), [], []
    on = about or profile
    cx, cz = sum(p[0] for p in on) / len(on), sum(p[1] for p in on) / len(on)
    rows = ((-depth / 2, taper), (-depth / 4, 1.0), (depth / 4, 1.0), (depth / 2, taper))
    for d, k in rows:
        verts += [(cx + (x - cx) * k, y + d, cz + (z - cz) * k) for x, z in profile]
    faces.append(tuple(range(n)))
    faces.append(tuple(reversed(range(3 * n, 4 * n))))
    for r in range(3):
        for i in range(n):
            j = (i + 1) % n
            faces.append((r * n + i, (r + 1) * n + i, (r + 1) * n + j, r * n + j))
    me = bpy.data.meshes.new('hull')
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new('hull', me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    return finish(ob, material, bevel)


def tube(r, length, at, material, axis='X', r2=None, bevel=0.6, sides=32):
    rot = {'X': (0, math.pi / 2, 0), 'Y': (math.pi / 2, 0, 0), 'Z': (0, 0, 0)}[axis]
    bpy.ops.mesh.primitive_cone_add(radius1=r, radius2=r if r2 is None else r2, depth=length, location=at, rotation=rot, vertices=sides)
    return finish(bpy.context.object, material, bevel)


def ring(r, thick, at, material, axis='Y'):
    rot = {'X': (0, math.pi / 2, 0), 'Y': (math.pi / 2, 0, 0), 'Z': (0, 0, 0)}[axis]
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=thick, location=at, rotation=rot, major_segments=48, minor_segments=12)
    return finish(bpy.context.object, material, 0)


def ball(r, at, material, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=at, segments=40, ring_count=20)
    bpy.context.object.scale = scale
    return finish(bpy.context.object, material, 0)


def light(at, colour, energy, size, to=(0, 0, 0)):
    bpy.ops.object.light_add(type='AREA', location=at)
    ob = bpy.context.object
    ob.data.color, ob.data.energy, ob.data.size = colour, energy, size
    ob.rotation_euler = (Vector(to) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()


def stage(w, h, yaw, pitch):
    """An empty scene, lit, with a flat camera *yaw* degrees round and *pitch* over the thing."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.samples, s.cycles.use_denoising = SAMPLES, True
    s.render.film_transparent = True
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = round(w * SCALE), round(h * SCALE), 100
    s.render.image_settings.file_format, s.render.image_settings.color_mode = 'PNG', 'RGBA'
    s.view_settings.view_transform = 'Standard'
    s.world = bpy.data.worlds.new('w')
    s.world.use_nodes = True
    back = next(n for n in s.world.node_tree.nodes if n.type == 'BACKGROUND')
    back.inputs[0].default_value, back.inputs[1].default_value = (0.36, 0.33, 0.62, 1), 0.75
    a, b = math.radians(yaw), math.radians(pitch)
    at = Vector((math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b))) * 600
    bpy.ops.object.camera_add(location=at)
    cam = bpy.context.object
    cam.rotation_euler = (-at).to_track_quat('-Z', 'Y').to_euler()
    cam.data.type, cam.data.ortho_scale, cam.data.clip_end = 'ORTHO', max(w, h), 2000
    s.camera = cam
    light((-160, -260, 300), (1.0, 0.96, 1.0), 2.6e6, 160)          # the key: high, and from where you look
    light((220, 160, 120), (0.75, 0.35, 1.0), 2.4e6, 120)           # its neon rim
    light((-200, 180, 40), (0.2, 0.75, 1.0), 1.2e6, 120)


def shoot(name):
    bpy.context.scene.render.filepath = f'{OUT}/{name}.png'
    bpy.ops.render.render(write_still=True)


def cel(name, colour):
    """Three flat steps of one colour, as the game's characters are shaded."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    out, diff, seen, ramp, mul, lamp = (t.nodes.new('ShaderNode' + n) for n in (
        'OutputMaterial', 'BsdfDiffuse', 'ShaderToRGB', 'ValToRGB', 'Mix', 'Emission'))
    ramp.color_ramp.interpolation = 'CONSTANT'
    steps = ramp.color_ramp.elements
    steps[0].position, steps[0].color = 0.0, (0.40, 0.40, 0.50, 1)
    steps[1].position, steps[1].color = 0.30, (0.80, 0.80, 0.84, 1)
    steps.new(0.70).color = (1.35, 1.30, 1.35, 1)
    mul.data_type, mul.blend_type = 'RGBA', 'MULTIPLY'
    mul.inputs['Factor'].default_value, mul.inputs[7].default_value = 1.0, (*colour, 1)
    for a, b in ((diff.outputs[0], seen.inputs[0]), (seen.outputs[0], ramp.inputs[0]), (ramp.outputs[0], mul.inputs[6]),
                 (mul.outputs[2], lamp.inputs[0]), (lamp.outputs[0], out.inputs[0])):
        t.links.new(a, b)
    return m


def flat(name, colour):
    """One flat colour, whatever lights it."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    out, lamp = t.nodes.new('ShaderNodeOutputMaterial'), t.nodes.new('ShaderNodeEmission')
    lamp.inputs[0].default_value = (*colour, 1)
    t.links.new(lamp.outputs[0], out.inputs[0])
    return m


def drawn(w, h, yaw, pitch):
    """stage(), for the flat look: one sun, no more, and the engine that can count its steps."""
    stage(w, h, yaw, pitch)
    s = bpy.context.scene
    for ob in [o for o in s.objects if o.type == 'LIGHT']:
        bpy.data.objects.remove(ob)
    for engine in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
        try:
            s.render.engine = engine
            break
        except TypeError:
            pass
    s.eevee.taa_render_samples = 32
    next(n for n in s.world.node_tree.nodes if n.type == 'BACKGROUND').inputs[1].default_value = 0.0
    bpy.ops.object.light_add(type='SUN', rotation=(math.radians(48), math.radians(-28), 0))
    bpy.context.object.data.energy = 3.2


def lined(ob, width=1.5):
    """A dark line round it: the same shape, a little larger, seen only from behind."""
    ink = bpy.data.materials.get('ink') or flat('ink', (0.006, 0.002, 0.014))
    ink.use_backface_culling = ink.use_backface_culling_shadow = True
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)     # or the line is as stretched as the shape
    ob.data.materials.append(ink)
    m = ob.modifiers.new('line', 'SOLIDIFY')
    m.thickness, m.offset, m.use_flip_normals, m.material_offset, m.use_rim = width, 1, True, 1, False
    return ob


HULL, SHADE = (0.115, 0.055, 0.26), (0.030, 0.014, 0.070)


def lit(k):
    return tuple(v + (r - v) * k for v, r in zip((0.50, 0.12, 1.0), (1.0, 0.03, 0.18)))


def gun(charge):
    """An eye in the air: a dark ball, one lens, one ring.  As it charges the ring comes forward and closes on
    the lens, and both turn from violet to red."""
    drawn(120, 100, -42, 6)
    k = charge
    glow = flat('glow', lit(k))
    lined(ball(25, (6, 0, 0), cel('hull', HULL)))
    # Its lens looks down the street, to the left: a dark cup, the light in it, a glint
    lined(tube(15, 9, (-17, 0, 0), cel('shade', SHADE), 'X', bevel=0.5), 1.2)
    tube(11, 1, (-21.8, 0, 0), flat('well', (0.012, 0.004, 0.03)), 'X', bevel=0)
    ball(8.6 - 3.0 * k, (-21.5, 0, 0), glow, (0.5, 1, 1))
    ball(2.0, (-25.5, -2.6, 3.2), flat('glint', (1, 0.9, 1)))
    lined(ring(35 - 13 * k, 2.0, (8 - 42 * k, 0, 0), glow, 'X'), 1.0)


def heli(door):
    """A gunship: two canopies in steps behind a blunt nose, a gun under its chin, bombs in a row under its wings,
    a tail swept up.  The bay in its belly opens, *door* of the way, on a red light."""
    drawn(150, 90, 24, -7)
    body, shade, red = cel('hull', HULL), cel('shade', SHADE), flat('red', (1.0, 0.03, 0.18))
    pane = cel('pane', (0.05, 0.10, 0.34))
    lined(hull([(-26, 13), (-68, 13), (-70, 8), (-26, -5)], 9, body, bevel=0.6, taper=0.8), 1.3)                       # tail
    lined(hull([(-55, 10), (-66, 32), (-74, 32), (-70, 8)], 3, body, bevel=0.4, taper=0.92), 1.3)
    lined(box((11, 26, 1.6), (-61, 0, 10), body, 0.3), 1.0)
    lined(hull([(50, -10), (55, -5), (49, 0), (30, 4), (16, 8), (10, 14), (-20, 14), (-36, 9), (-32, -4), (-16, -11), (40, -12)],
               22, body, bevel=0.8, taper=0.80), 1.5)
    lined(hull([(50, -1), (42, 8), (31, 9), (27, 1)], 13, pane, bevel=0.6, taper=0.72), 1.2)                           # its two canopies
    lined(hull([(31, 5), (24, 17), (12, 19), (6, 9)], 15, pane, bevel=0.6, taper=0.74), 1.2)
    lined(hull([(13, 13), (11, 21), (-16, 21), (-24, 13)], 17, shade, bevel=0.8, taper=0.8), 1.2)                      # engines
    lined(tube(2.4, 9, (-1, 0, 24), shade, 'Z', bevel=0), 1.0)
    lined(ball(4.0, (41, -3, -13), shade), 1.0)                                                                          # chin gun
    lined(tube(1.4, 22, (52, -4, -15), shade, 'X', bevel=0), 0.9)
    box((9, 1, 2.2), (45, -10.6, -5.2), red, 0.2, (0, math.radians(8), math.radians(22)))
    for side in (1, -1):                                                                                                 # wings, and what hangs there
        lined(box((20, 28, 2.4), (-6, side * 21, -1), body, 0.4, (side * math.radians(-10), 0, 0)), 1.2)
        for q in (17, 30):
            y, z = side * q, -9 - 0.16 * q
            box((4, 1.6, 6), (-5, y, z + 6), shade, 0.2)
            for turn in (0, math.pi / 2):
                lined(box((5, 7, 0.8), (-15, y, z), shade, 0.1, (turn, 0, 0)), 0.7)
            lined(ball(1, (-4, y, z), body, (11.5, 3.9, 3.9)), 1.1)
            ring(3.7, 0.9, (1.5, y, z), red, 'X')
    if door > 0:
        lined(box((25, 12, 1 + 6 * door), (15, 0, -11 - 3 * door), flat('bay', (1.0, 0.10, 0.25)), 0.3), 0.9)
        for x in (2, 28):
            lined(box((1.4, 13, 9 * door), (x + (x - 15) * 0.18 * door, 0, -11 - 4.5 * door), body, 0.2, (0, math.radians(-22 if x > 15 else 22) * door, 0)), 0.9)


def hull_of(profile, depth, material):
    return hull(profile, depth, material, bevel=0.6, taper=0.92)


def rotor(turn):
    """The main rotor alone, *turn* of the way from one blade to the next; blurred, as it is never still."""
    stage(150, 90, 24, -7)
    s = bpy.context.scene
    bpy.ops.object.empty_add(location=(-1, 0, 28))
    hub = bpy.context.object
    for q in range(4):
        a = q * math.tau / 4
        blade = box((56, 5, 1.0), (-1 + 31 * math.cos(a), 31 * math.sin(a), 28), mat('blade', (0.16, 0.12, 0.30), 0.0, 0.8), 0.2, (0, 0, a))
        tip = box((6, 5.2, 1.2), (-1 + 57 * math.cos(a), 57 * math.sin(a), 28), mat('tip', (0.75, 0.35, 1.0), 0, 0.5, 3), 0.2, (0, 0, a))
        for ob in (blade, tip):
            ob.parent = hub
            ob.matrix_parent_inverse = hub.matrix_world.inverted()
    each = math.tau / 4
    hub.rotation_euler[2] = turn * each
    hub.keyframe_insert('rotation_euler', index=2, frame=1)
    hub.rotation_euler[2] = turn * each + each * 0.42
    hub.keyframe_insert('rotation_euler', index=2, frame=2)
    curve = hub.animation_data.action.fcurves[0]
    curve.extrapolation = 'LINEAR'
    for key in curve.keyframe_points:
        key.interpolation = 'LINEAR'
    s.render.use_motion_blur, s.render.motion_blur_shutter = True, 1.0
    s.frame_set(1)


def bomb():
    """Nose to the right; the game turns it the way it falls."""
    drawn(44, 44, 0, 8)
    body = cel('hull', HULL)
    for q in (-1, 1):
        lined(hull_of([(-15, q * 9), (-7, q * 9), (-4, q * 3), (-12, q * 3)], 2, body), 1.0)
    lined(ball(1, (0, 0, 0), body, (12.5, 7, 7)), 1.3)
    ring(6.4, 1.3, (4.6, 0, 0), flat('red', (1.0, 0.03, 0.18)), 'X')


def blast(k):
    """The bomb going off on the street, *k* of the way through: a white heart, then fire, then smoke that thins away."""
    stage(200, 170, 0, 6)
    bpy.context.scene.cycles.transparent_max_bounces = 64
    dice = random.Random(7)
    grown = 1 - (1 - k) ** 3
    noise = bpy.data.textures.new('clouds', 'CLOUDS')
    noise.noise_scale, noise.noise_depth = 13, 3
    m = bpy.data.materials.new('fire')
    m.use_nodes = True
    t = m.node_tree
    new = t.nodes.new
    face, cloud, add, heat, lamp, clear, thin, mix = (new('ShaderNode' + n) for n in (
        'LayerWeight', 'TexNoise', 'Math', 'ValToRGB', 'Emission', 'BsdfTransparent', 'Math', 'MixShader'))
    face.inputs['Blend'].default_value = 0.42
    cloud.inputs['Scale'].default_value, cloud.inputs['Detail'].default_value = 0.055, 4
    where = new('ShaderNodeNewGeometry')
    t.links.new(where.outputs['Position'], cloud.inputs['Vector'])
    bright = new('ShaderNodeMath')                              # hot in its middle, cooler at its edges and with age
    bright.operation = 'MULTIPLY_ADD'
    t.links.new(face.outputs['Facing'], bright.inputs[0])
    bright.inputs[1].default_value, bright.inputs[2].default_value = -0.50, 1.25 - 1.35 * k ** 0.8
    add.operation = 'MULTIPLY_ADD'
    t.links.new(cloud.outputs['Fac'], add.inputs[0])
    add.inputs[1].default_value = 0.75
    t.links.new(bright.outputs[0], add.inputs[2])
    less = new('ShaderNodeMath')
    less.operation, less.inputs[1].default_value = 'SUBTRACT', 0.36
    t.links.new(add.outputs[0], less.inputs[0])
    t.links.new(less.outputs[0], heat.inputs['Fac'])
    ramp = heat.color_ramp
    ramp.elements[0].position, ramp.elements[0].color = 0.0, (0.030, 0.012, 0.045, 1)
    ramp.elements[1].position, ramp.elements[1].color = 1.0, (1, 0.95, 0.75, 1)
    for at, colour in ((0.22, (0.12, 0.02, 0.06, 1)), (0.42, (0.75, 0.05, 0.03, 1)), (0.62, (1.0, 0.24, 0.02, 1)), (0.80, (1.0, 0.62, 0.10, 1))):
        ramp.elements.new(at).color = colour
    t.links.new(heat.outputs['Color'], lamp.inputs['Color'])
    thin.operation = 'MULTIPLY_ADD'                             # it thins from its edges, late
    t.links.new(face.outputs['Facing'], thin.inputs[0])
    late = max(0.0, (k - 0.45) / 0.55)
    thin.inputs[1].default_value, thin.inputs[2].default_value, thin.use_clamp = 1.5 * late, 1.05 * late ** 1.5, True
    t.links.new(thin.outputs[0], mix.inputs['Fac'])
    t.links.new(lamp.outputs[0], mix.inputs[1])
    t.links.new(clear.outputs[0], mix.inputs[2])
    t.links.new(mix.outputs[0], next(n for n in t.nodes if n.type == 'OUTPUT_MATERIAL').inputs['Surface'])
    for i in range(20):
        a, far = math.pi * ((i * 0.618) % 1), 0.15 + 0.85 * ((i * 0.38) % 1)       # spread evenly, or it leans
        r = (10 + 17 * dice.random()) * (0.45 + 0.75 * grown) * (1.15 - 0.45 * far)
        x, z = 56 * far * math.cos(a) * grown, 46 * far * math.sin(a) * grown + 16 * k * far
        puff = ball(r, (x, dice.uniform(-14, 14), max(z, r * 0.45)), m)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bump = puff.modifiers.new('d', 'DISPLACE')
        bump.texture, bump.strength, bump.texture_coords = noise, r * 0.75, 'GLOBAL'
    ember = mat('ember', (1.0, 0.45, 0.05), 0, 0.5, 2)
    if k < 0.75:
        for i in range(22):                                     # thrown clear of it
            a, far = dice.uniform(0.08, math.pi - 0.08), dice.uniform(0.7, 1.25)
            x, z = 74 * far * math.cos(a) * grown, 66 * far * math.sin(a) * grown - 34 * k * k
            if z > 1:
                ball(dice.uniform(1.2, 2.6) * (1 - k), (x, -30, z), ember)


JOBS = {'gun': (GUN_FRAMES, lambda i: gun(i / (GUN_FRAMES - 1))), 'heli': (DOOR_FRAMES, lambda i: heli(i / (DOOR_FRAMES - 1))),
        'rotor': (ROTOR_FRAMES, lambda i: rotor(i / ROTOR_FRAMES)), 'bomb': (1, lambda i: bomb()),
        'blast': (BLAST_FRAMES, lambda i: blast((i + 1) / BLAST_FRAMES))}
for job in ONLY:
    frames, build = JOBS[job]
    for i in sorted({*range(0, frames, STEP), frames - 1}):
        build(i)
        shoot(f'{job}_{i:02d}')
