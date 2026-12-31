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
VIOLET, RED = (0.42, 0.07, 1.0), (1.0, 0.02, 0.16)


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


def paint():
    return (mat('hull', (0.085, 0.055, 0.17)), mat('plate', (0.20, 0.15, 0.36), 0.3, 0.38), mat('steel', (0.42, 0.40, 0.58), 0.8, 0.3),
            mat('dark', (0.012, 0.008, 0.025), 0.2, 0.5))


def gun(charge):
    """A rail cannon hung at the edge of the screen: its rails part and light from the back as it charges."""
    stage(150, 134, -24, 9)
    body, plate, steel, dark = paint()
    k = charge
    lit = tuple(v + (r - v) * k for v, r in zip(VIOLET, RED))
    glow = mat('glow', lit, 0, 0.5, 5 + 9 * k)
    part = 7 + 5 * k                                                # the rails, apart
    hull([(-12, 13), (4, 23), (34, 25), (62, 18), (62, -18), (34, -25), (4, -23), (-12, -13)], 40, body, bevel=2.5)
    hull([(2, 27), (30, 31), (54, 24), (48, 15), (6, 15)], 44, plate, bevel=1.6, taper=0.86)
    hull([(2, -27), (30, -31), (54, -24), (48, -15), (6, -15)], 44, plate, bevel=1.6, taper=0.86)
    for up in (1, -1):
        hull([(-52, up * part), (-46, up * (part + 6)), (-8, up * (part + 9)), (4, up * (part + 6)), (4, up * part)], 15, plate, bevel=1.0, taper=0.8)
        box((34, 6, 1.6), (-26, 0, up * (part - 0.6)), glow if k > 0.02 else steel, 0.3)
        # Fins that open with it
        fin = hull([(8, up * 28), (22, up * (42 + 5 * k)), (44, up * (46 + 7 * k)), (36, up * 27)], 7, body, bevel=0.8, taper=0.7)
        edge = hull([(20, up * (40.5 + 5 * k)), (22, up * (43 + 5 * k)), (45, up * (47 + 7 * k)), (44, up * (43.5 + 7 * k))], 8, glow, bevel=0.3, taper=0.9)
        fin.rotation_euler[1] = edge.rotation_euler[1] = -up * 0.16 * k
    for i in range(4):                                              # its coils, lit from the back
        x, on = -8 - 11 * i, k * 4 >= i + 0.5
        for up in (1, -1):
            box((4.2, 17, 7), (x, 0, up * (part + 4)), steel, 0.8)
            box((2.0, 17.6, 5), (x, 0, up * (part + 4)), glow if on else dark, 0.2)
    if k > 0:
        ball(2.2 + 4.2 * k, (-16, 0, 0), glow, (1.6, 1, 1))
    # Its eye, on the side you see
    tube(15, 8, (22, -20, 0), steel, 'Y')
    tube(12.5, 9, (22, -21, 0), dark, 'Y')
    ring(10.5 - 2 * k, 1.1, (22, -25.6, 0), glow)
    ball(5.6 - 1.6 * k, (22, -24, 0), glow)
    ball(1.4, (20, -30, 2.4), mat('spark', (1, 1, 1), 0, 0.3, 12))
    for z in (-9, 0, 9):
        box((10, 1.2, 2.2), (47, -20, z), dark, 0.3)


def heli(door):
    """An armoured helicopter seen a little from below, its belly doors *door* open.  Its rotor is drawn apart."""
    stage(190, 110, 24, -13)
    body, plate, steel, dark = paint()
    red, violet = mat('red', RED, 0, 0.5, 9), mat('violet', VIOLET, 0, 0.5, 6)
    glass = mat('glass', (0.02, 0.10, 0.22), 0.7, 0.10)
    shape = [(-30, 11), (-12, 18), (10, 17), (27, 9), (54, -5), (45, -12), (20, -17), (-18, -17), (-34, -5)]
    hull(shape, 38, body, bevel=1.1, taper=0.68)
    hull([(9, 16.4), (26, 8.6), (44, -0.6), (26, 0.5), (12, 6)], 39.4, glass, bevel=0.4, taper=0.68, about=shape)
    hull([(24, -4.6), (50, -5.2), (48.5, -7.8), (23, -7.6)], 39.6, red, bevel=0.2, taper=0.68, about=shape)         # its eye, a slit round the nose
    hull([(-26, 4), (4, 4), (14, -5), (4, -13), (-22, -13)], 43, plate, bevel=0.9, taper=0.8)
    hull([(-26, 16), (-8, 25), (10, 24), (19, 14), (-20, 11)], 22, plate, bevel=1.0, taper=0.75)       # its engine
    for side in (-1, 1):
        tube(5.5, 22, (-8, side * 13, 19), steel, 'X')
        tube(4.2, 1.5, (-19.4, side * 13, 19), violet, 'X', bevel=0)
        tube(4.4, 1.5, (3.4, side * 13, 19), dark, 'X', bevel=0)
    hull([(-24, 13), (-70, 9), (-78, 3), (-70, 0), (-24, -6)], 13, body, bevel=1.4, taper=0.7)      # the tail
    box((40, 14, 1.6), (-46, 0, 6), violet, 0.3, (0, -0.07, 0))
    ring(12, 2.6, (-80, 0, 6), plate)
    ring(9, 0.8, (-80, -2, 6), violet)
    for q in range(5):
        a = q * math.tau / 5
        box((16, 1.2, 3), (-80 + 4.5 * math.cos(a), 0, 6 + 4.5 * math.sin(a)), steel, 0.2, (0, -a, 0))
    hull([(-88, 17), (-94, 31), (-82, 31), (-73, 17)], 3, plate, bevel=0.6, taper=0.9)
    hull([(-84, -6), (-90, -15), (-81, -14), (-75, -6)], 3, plate, bevel=0.6, taper=0.9)
    for side in (-1, 1):                                            # stub wings, a lamp at the end of each
        box((20, 20, 2.6), (-4, side * 29, -4), plate, 0.8, (side * 0.12, 0, 0))
        tube(4.2, 24, (-3, side * 38, -7), steel, 'X', r2=3)
        ball(3.2, (10, side * 38, -7), red)
    ball(4.6, (31, 0, -16), dark)                                   # a gun under its chin
    tube(1.7, 16, (40, 0, -18.5), steel, 'X')
    tube(2.6, 14, (2, 0, 31), steel, 'Z')
    tube(6, 4, (2, 0, 36), plate, 'Z')
    # The bay in its belly
    box((26, 20, 2), (-6, 0, -17.6), mat('bay', (1.0, 0.10, 0.25), 0, 0.5, 5 * door + 0.2), 0.2)
    for side in (-1, 1):
        a = side * 1.75 * door
        y, z = side * (10.5 - 5.2 * math.cos(a)), -19 - 5.2 * abs(math.sin(a))
        box((27, 10.4, 1.6), (-6, y, z), steel, 0.4, (-a, 0, 0))


def rotor(turn):
    """The main rotor alone, *turn* of the way from one blade to the next; blurred, as it is never still."""
    stage(190, 110, 24, -13)
    s = bpy.context.scene
    body, plate, steel, dark = paint()
    bpy.ops.object.empty_add(location=(2, 0, 38))
    hub = bpy.context.object
    for q in range(4):
        a = q * math.tau / 4
        blade = box((66, 6.5, 1.0), (2 + 36 * math.cos(a), 36 * math.sin(a), 38), mat('blade', (0.30, 0.26, 0.48), 0.2, 0.5), 0.2, (0, 0, a))
        tip = box((8, 6.8, 1.2), (2 + 66 * math.cos(a), 66 * math.sin(a), 38), mat('tip', (0.75, 0.35, 1.0), 0, 0.5, 3), 0.2, (0, 0, a))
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
    stage(44, 44, 0, 12)
    body, plate, steel, dark = paint()
    red = mat('red', RED, 0, 0.5, 8)
    tube(6.4, 14, (0, 0, 0), plate, 'X')
    ball(6.4, (7, 0, 0), body, (1.25, 1, 1))
    tube(6.4, 8, (-11, 0, 0), body, 'X', r2=3.2)            # radius1 is at -x, so turned about
    bpy.context.object.rotation_euler[1] = -math.pi / 2
    tube(6.7, 2.4, (3.4, 0, 0), red, 'X', bevel=0.2)
    ball(1.8, (14.6, 0, 0), red)
    for q in range(4):
        a = q * math.pi / 2 + math.pi / 4
        box((8, 1.0, 7), (-13.5, 6 * math.cos(a), 6 * math.sin(a)), steel, 0.3, (math.pi / 2 - a, 0, 0))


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
