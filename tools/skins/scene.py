"""Phantom Chase character concepts, built, rigged-by-hierarchy, keyframed and rendered in Blender.

    blender -b --factory-startup -P build.py -- <character> <out_dir>

Each character is a few big shapes parented to a root at its feet.  Three actions are
keyframed on the timeline (run 1-32 loop, jump 101-132, dash 201-224) with squash and
stretch, anticipation and follow-through, then rendered side-on, orthographic, with
transparent film.  Cel shading and an inverted-hull outline match the game's look:
a dark outline, flat lit slabs, one glowing accent.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index('--') + 1:]
CHAR, OUT = ARGS[0], ARGS[1]
RES = 360
TAU = math.tau
ACTIONS = {'run': (1, 32), 'jump': (101, 32), 'dash': (201, 24)}


# ---- scene ----------------------------------------------------------------------------------
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return dress(bpy.context.scene)


def dress(sc):
    """The camera, light, film and engine on scene *sc* (a fresh file's, or one made in an open Blender)."""
    for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
        try:
            sc.render.engine = eng
            break
        except TypeError:
            pass
    sc.render.resolution_x = sc.render.resolution_y = RES
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.view_settings.view_transform = 'Standard'
    try:
        sc.eevee.taa_render_samples = 16
    except AttributeError:
        pass
    world = bpy.data.worlds.new('w')
    world.color = (0.02, 0.02, 0.04)
    sc.world = world
    cam_data = bpy.data.cameras.new('cam')
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = 2.9
    cam = bpy.data.objects.new('cam', cam_data)
    cam.location = (0.2, -10, 1.0)
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sun_d = bpy.data.lights.new('sun', 'SUN')
    sun_d.energy = 3.0
    sun = bpy.data.objects.new('sun', sun_d)
    sun.rotation_euler = (math.radians(55), math.radians(-25), math.radians(-20))
    sc.collection.objects.link(sun)
    return sc


def rgb(c):
    return tuple((v / 255) ** 2.2 for v in c) + (1,)


def toon(name, colour):
    """Three flat steps of light on *colour*: the game's lit top, body and shaded foot."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    diff = nt.nodes.new('ShaderNodeBsdfDiffuse')
    s2r = nt.nodes.new('ShaderNodeShaderToRGB')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation = 'CONSTANT'
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (0.42, 0.42, 0.5, 1)
    els[1].position, els[1].color = 0.35, (0.78, 0.78, 0.82, 1)
    e = els.new(0.72)
    e.color = (1.12, 1.12, 1.1, 1)
    mul = nt.nodes.new('ShaderNodeMix')
    mul.data_type = 'RGBA'
    mul.blend_type = 'MULTIPLY'
    mul.inputs['Factor'].default_value = 1.0
    mul.inputs[7].default_value = rgb(colour)
    emit = nt.nodes.new('ShaderNodeEmission')
    nt.links.new(diff.outputs[0], s2r.inputs[0])
    nt.links.new(s2r.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], mul.inputs[6])
    nt.links.new(mul.outputs[2], emit.inputs[0])
    nt.links.new(emit.outputs[0], out.inputs[0])
    return m


def glow(name, colour, strength=2.2):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    emit = nt.nodes.new('ShaderNodeEmission')
    emit.inputs[0].default_value = rgb(colour)
    emit.inputs[1].default_value = strength
    nt.links.new(emit.outputs[0], out.inputs[0])
    return m


OUTLINE = None


def outline_mat():
    global OUTLINE
    if OUTLINE is None:
        OUTLINE = glow('outline', (14, 6, 26), 1.0)
        OUTLINE.use_backface_culling = True
    return OUTLINE


ROOT = None
PARTS = {}


def part(name, kind, size, loc, mat, rot=(0, 0, 0), bevel=0.0, smooth=True, line=0.05,
         subdiv=1, pivot=None, parent=None, **kw):
    """One shape: built at *size*, its scale applied so the outline is even, parented."""
    ops = {
        'cube': lambda: bpy.ops.mesh.primitive_cube_add(size=1),
        'sphere': lambda: bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=32, ring_count=16),
        'cyl': lambda: bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=1, vertices=kw.get('verts', 24)),
        'cone': lambda: bpy.ops.mesh.primitive_cone_add(radius1=0.5, radius2=kw.get('r2', 0), depth=1, vertices=kw.get('verts', 24)),
        'torus': lambda: bpy.ops.mesh.primitive_torus_add(major_radius=0.5, minor_radius=kw.get('minor', 0.08),
                                                          major_segments=48, minor_segments=12),
    }
    ops[kind]()
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = size
    ob.rotation_euler = [math.radians(a) for a in rot]
    ob.location = loc
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if pivot is not None:
        bpy.context.scene.cursor.location = pivot
        bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
    if bevel:
        b = ob.modifiers.new('bevel', 'BEVEL')
        b.width, b.segments = bevel, 3
    if subdiv:
        s = ob.modifiers.new('sub', 'SUBSURF')
        s.levels = s.render_levels = subdiv
    if smooth:
        for p in ob.data.polygons:
            p.use_smooth = True
    ob.data.materials.append(mat)
    if line:
        ob.data.materials.append(outline_mat())
        so = ob.modifiers.new('outline', 'SOLIDIFY')
        so.thickness, so.offset = line, 1.0
        so.use_flip_normals = True
        so.material_offset = 1
    bpy.context.view_layer.update()
    ob.parent = parent or ROOT
    ob.matrix_parent_inverse = (parent or ROOT).matrix_world.inverted()
    PARTS[name] = ob
    ob['rest_loc'] = list(ob.location)
    ob['rest_rot'] = list(ob.rotation_euler)
    return ob


def make_root():
    global ROOT
    ROOT = bpy.data.objects.new('root', None)
    bpy.context.scene.collection.objects.link(ROOT)
    return ROOT


def at(name, loc=None, rot=None, scale=None):
    """Pose a part relative to its rest: loc offset, rot in degrees added, scale absolute."""
    ob = PARTS[name]
    rl, rr = Vector(ob['rest_loc']), list(ob['rest_rot'])
    ob.location = rl + Vector(loc or (0, 0, 0))
    ob.rotation_euler = [rr[i] + math.radians((rot or (0, 0, 0))[i]) for i in range(3)]
    ob.scale = scale or (1, 1, 1)


