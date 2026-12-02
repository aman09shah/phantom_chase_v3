
# ==== rigged bodies: one modelled mesh on an armature =========================================
# Stride and Spray (14-new-characters, round 1).  The seven before them are rigid primitives
# parented to a root; these two are each ONE continuous mesh, shaped from metaball volumes,
# voxel-remeshed into a single skin, smoothed and sculpted by script, then deformed by an
# armature with weights, shape keys reshaping it on the extreme poses (stretch on the push-off
# and the dash's surge, squash on the landing).  Shading follows the reference brief: two tones
# (a lit one and a cool shadow), a rim light of the character's own colour, and the inverted
# hull outline kept under the armature so the line follows the rig.
#
# Put after scene.py, motion.py and chars_street.py (bake.py does it), whose camera, root_motion
# (the parabola), gait, ik2, air3, ease, NEAR / FAR_, stride_for and STANCE this uses.
#
#     blender -b --factory-startup -P build.py -- <character> <out_dir> [preview]
#
# 'live' as the third argument builds into a new scene of its own in an open Blender
# (pc_char_<name>) instead of a fresh file, for looking at it while it is worked on.
import numpy as np
from mathutils import Matrix, Quaternion

LIVE = len(ARGS) > 2 and ARGS[2] == 'live'
PREVIEW = len(ARGS) > 2 and ARGS[2] == 'preview'
SC = None
MB = 0.575                       # a metaball's surface sits at this share of its radius (stiffness 2)
VOXEL = 0.011
# These two are drawn this much bigger than a Blender unit = pack_skins.UNIT game px, by the
# camera, to stand as tall as the seven: so a planted foot is carried back STANCE / ART_SCALE of
# their own units a frame, which is still STANCE * UNIT = skins.SKIN_STRIDE_PX on the street.
ART_SCALE = 1.15


def stage():
    global SC
    if not LIVE:
        SC = reset()
        return SC
    name = 'pc_char_' + CHAR
    old = bpy.data.scenes.get(name)
    if old is not None:                                   # only our own scene, and what is in it
        for ob in list(old.collection.all_objects):
            bpy.data.objects.remove(ob)
        bpy.data.scenes.remove(old)
    SC = bpy.data.scenes.new(name)
    dress(SC)
    try:
        bpy.context.window.scene = SC
    except Exception:
        pass
    return SC


def link(ob):
    SC.collection.objects.link(ob)
    return ob


def depsgraph():
    dg = SC.view_layers[0].depsgraph
    dg.update()
    return dg


# ---- the body's volumes ------------------------------------------------------------------------
class Blob:
    """One volume of the body: a capsule from *a* to *b* (radius *r*), or an ellipsoid at *a* with
    half-sizes *half* turned to *axis*.  *bones*: what moves it ({bone: share}); *tag*: what it
    is painted as; *fam*: the volumes that melt together before the whole is remeshed into one."""

    def __init__(self, fam, bones, tag, a, b=None, r=0.0, half=None, axis=None, far=False):
        self.fam, self.tag, self.far = fam, tag, far
        self.bones = bones if isinstance(bones, dict) else {bones: 1.0}
        self.a = Vector(a)
        self.b = Vector(b) if b is not None else None
        self.r, self.half = r, Vector(half) if half is not None else None
        if self.half is not None:
            d = Vector(axis) if axis is not None else Vector((1, 0, 0))
            self.rot = Vector((1, 0, 0)).rotation_difference(d.normalized())
        else:
            self.rot = None

    def element(self, mb):
        if self.half is not None:
            e = mb.elements.new(type='ELLIPSOID')
            big = max(self.half)
            e.radius = big / MB
            e.size_x, e.size_y, e.size_z = (h / big for h in self.half)
            e.co = self.a
            e.rotation = self.rot
        elif self.b is not None:
            e = mb.elements.new(type='CAPSULE')
            e.radius = self.r / MB
            d = self.b - self.a
            e.size_x = d.length / 2
            e.co = (self.a + self.b) / 2
            e.rotation = Vector((1, 0, 0)).rotation_difference(d.normalized())
        else:
            e = mb.elements.new(type='BALL')
            e.radius = self.r / MB
            e.co = self.a
        e.stiffness = 2.0

    def dist(self, P):
        """How far each point of *P* (N x 3) is outside this volume (negative inside)."""
        if self.half is not None:
            R = np.array(self.rot.to_matrix())
            loc = (P - np.array(self.a)) @ R
            k = np.maximum(np.linalg.norm(loc / np.array(self.half), axis=1), 1e-9)
            return np.linalg.norm(loc, axis=1) * (1 - 1 / k)        # to the surface along the radius
        a = np.array(self.a)
        if self.b is None:
            return np.linalg.norm(P - a, axis=1) - self.r
        ab = np.array(self.b) - a
        t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
        return np.linalg.norm(P - (a + t[:, None] * ab), axis=1) - self.r


def cap(fam, bones, tag, a, b, r, **kw):
    return Blob(fam, bones, tag, a, b, r=r, **kw)


def ell(fam, bones, tag, c, half, axis=None, **kw):
    return Blob(fam, bones, tag, c, half=half, axis=axis, **kw)


def ball(fam, bones, tag, c, r, **kw):
    return Blob(fam, bones, tag, c, r=r, **kw)


def spline(fam, bones_at, tag, pts, r, **kw):
    """Capsules along *pts*, segment i moved by bones_at(i)."""
    return [cap(fam, bones_at(i), tag, pts[i], pts[i + 1], r, **kw) for i in range(len(pts) - 1)]


def skin_mesh(blobs, name):
    """The volumes as one mesh: each family melted together as metaballs, the families joined and
    voxel-remeshed into one closed skin, then smoothed."""
    fams = {}
    for bl in blobs:
        fams.setdefault(bl.fam, []).append(bl)
    bm = bmesh.new()
    for fam, items in fams.items():
        mb = bpy.data.metaballs.new('pcmb' + fam)
        mb.resolution = mb.render_resolution = 0.008
        mb.threshold = 0.6
        ob = link(bpy.data.objects.new('pcmb' + fam + CHAR, mb))
        for bl in items:
            bl.element(mb)
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(depsgraph()))
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
        bpy.data.objects.remove(ob)
        bpy.data.metaballs.remove(mb)
    me = bpy.data.meshes.new(name + '_raw')
    bm.to_mesh(me)
    bm.free()
    raw = link(bpy.data.objects.new(name + '_raw', me))
    rm = raw.modifiers.new('remesh', 'REMESH')
    rm.mode, rm.voxel_size, rm.use_smooth_shade = 'VOXEL', VOXEL, True
    sm = raw.modifiers.new('smooth', 'SMOOTH')
    sm.factor, sm.iterations = 0.6, 4
    out = bpy.data.meshes.new_from_object(raw.evaluated_get(depsgraph()))
    out.name = name
    bpy.data.objects.remove(raw)
    bpy.data.meshes.remove(me)
    return out


def sculpt(me, centre, radius, move, scale=None):
    """A proportional-edit stroke: points within *radius* of *centre* moved by *move* (and/or
    scaled about the centre by *scale*), smoothly less towards the edge."""
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(n, 3)
    c = np.array(centre)
    d = np.linalg.norm((co - c) / np.array(radius if isinstance(radius, tuple) else (radius,) * 3), axis=1)
    w = np.clip(1 - d * d, 0, 1) ** 2
    if move is not None:
        co += w[:, None] * np.array(move)
    if scale is not None:
        co += w[:, None] * (co - c) * (np.array(scale) - 1)
    me.vertices.foreach_set('co', co.ravel())
    me.update()


# ---- the rig -----------------------------------------------------------------------------------
BONES = {}            # name -> (head, tail, parent), in order, parents first
REST = {}


def rig(bones):
    """The armature, named root so export_game.py takes the body's travel out of it."""
    global ROOT
    ad = bpy.data.armatures.new('rig_' + CHAR)
    ROOT = link(bpy.data.objects.new('root', ad))
    ROOT.show_in_front = True
    SC.view_layers[0].objects.active = ROOT
    # edit bones need edit mode: an operator, given the armature as its context
    with bpy.context.temp_override(active_object=ROOT, object=ROOT, selected_objects=[ROOT],
                                   selected_editable_objects=[ROOT], scene=SC, view_layer=SC.view_layers[0]):
        bpy.ops.object.mode_set(mode='EDIT')
        for name, (h, t, p) in bones.items():
            eb = ad.edit_bones.new(name)
            eb.head, eb.tail, eb.roll = h, t, 0.0
            if p:
                eb.parent = ad.edit_bones[p]
            eb.use_connect = False
        bpy.ops.object.mode_set(mode='OBJECT')
    BONES.clear()
    BONES.update(bones)
    for name in bones:
        REST[name] = ad.bones[name].matrix_local.copy()
        ROOT.pose.bones[name].rotation_mode = 'QUATERNION'
    return ROOT


def weigh(ob, blobs, soft=0.016, passes=4):
    """Weights from the volumes: each point mostly to the bones of the volumes it lies on, blended
    where volumes meet, then smoothed over the skin so a bend folds rather than creases."""
    me = ob.data
    n = len(me.vertices)
    P = np.empty(n * 3)
    me.vertices.foreach_get('co', P)
    P = P.reshape(n, 3)
    names = list(BONES)
    W = np.zeros((n, len(names)))
    D = np.stack([bl.dist(P) for bl in blobs], axis=1)
    near = np.exp(-np.maximum(D, 0) / soft) * np.where(D < 0, 1 + np.minimum(-D, 0.05) * 10, 1)
    for j, bl in enumerate(blobs):
        for bone, share in bl.bones.items():
            W[:, names.index(bone)] += near[:, j] * share
    # a limb moves only its own side of the body: the far boot's inside took a fifth of the near
    # foot and stretched into a web between the skates when the legs parted
    LIMB = ('thigh', 'shin', 'foot', 'arm', 'fore', 'hand')
    other = np.zeros_like(W, dtype=bool)
    for j, name in enumerate(names):
        if name.replace('f_', '', 1) in LIMB:
            other[:, j] = P[:, 1] * (1 if name.startswith('f_') else -1) < -0.012
    W[other] = 0
    E = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get('vertices', E)
    E = E.reshape(-1, 2)
    deg = np.bincount(E.ravel(), minlength=n).astype(float)[:, None]
    for _ in range(passes):
        W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
        acc = np.zeros_like(W)
        np.add.at(acc, E[:, 0], W[E[:, 1]])
        np.add.at(acc, E[:, 1], W[E[:, 0]])
        W = 0.5 * W + 0.5 * acc / np.maximum(deg, 1)
        W[other] = 0
    top = np.argsort(-W, axis=1)[:, :3]                     # at most three bones a point
    keep = np.zeros_like(W)
    rows = np.arange(n)[:, None]
    keep[rows, top] = W[rows, top]
    keep /= np.maximum(keep.sum(1, keepdims=True), 1e-9)
    for j, name in enumerate(names):
        vg = ob.vertex_groups.new(name=name)
        idx = np.nonzero(keep[:, j] > 0.01)[0]
        for i in idx:
            vg.add([int(i)], float(keep[i, j]), 'REPLACE')
    return np.argmin(D, axis=1), P                           # the volume each point is painted as


# ---- paint and shading -------------------------------------------------------------------------
def lin(c):
    return np.array([(v / 255) ** 2.2 for v in c])


def paint(me, base, glow_):
    """*base*, *glow_*: N x 3 colours, display-referred 0-1, onto the skin's point colours."""
    for name, cols in (('paint', base), ('glow', glow_)):
        at = me.color_attributes.new(name, 'FLOAT_COLOR', 'POINT')
        rgba = np.concatenate([np.clip(cols, 0, None) ** 2.2, np.ones((len(cols), 1))], axis=1)
        at.data.foreach_set('color', rgba.ravel())


def painted(name, rim, shadow=(0.66, 0.62, 0.88), glow_strength=3.0):
    """Two tones: the paint where the light falls, a cool shadow of it where it does not; a rim
    of the character's own colour on the edges turned to the light; and its glow on top."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new
    out = N('ShaderNodeOutputMaterial')
    att = N('ShaderNodeAttribute')
    att.attribute_name = 'paint'
    gat = N('ShaderNodeAttribute')
    gat.attribute_name = 'glow'
    diff = N('ShaderNodeBsdfDiffuse')
    s2r = N('ShaderNodeShaderToRGB')
    bw = N('ShaderNodeRGBToBW')
    step = N('ShaderNodeValToRGB')                           # the terminator: one soft-edged step
    step.color_ramp.interpolation = 'EASE'
    e0, e1 = step.color_ramp.elements
    e0.position, e0.color = 0.30, (0, 0, 0, 1)
    e1.position, e1.color = 0.36, (1, 1, 1, 1)
    shade = N('ShaderNodeMix')
    shade.data_type = 'RGBA'
    shade.blend_type = 'MULTIPLY'
    shade.inputs['Factor'].default_value = 1.0
    shade.inputs[7].default_value = (*shadow, 1)
    two = N('ShaderNodeMix')
    two.data_type = 'RGBA'
    L(att.outputs['Color'], shade.inputs[6])
    L(diff.outputs[0], s2r.inputs[0])
    L(s2r.outputs[0], bw.inputs[0])
    L(bw.outputs[0], step.inputs[0])
    L(step.outputs[0], two.inputs['Factor'])
    L(shade.outputs[2], two.inputs[6])
    L(att.outputs['Color'], two.inputs[7])
    # the rim: edges facing up and back toward the key light
    lw = N('ShaderNodeLayerWeight')
    lw.inputs['Blend'].default_value = 0.35
    edge = N('ShaderNodeMath')
    edge.operation = 'GREATER_THAN'
    edge.inputs[1].default_value = 0.6
    geo = N('ShaderNodeNewGeometry')
    dot = N('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    dot.inputs[1].default_value = (-0.45, 0, 0.9)
    up = N('ShaderNodeMath')
    up.operation = 'GREATER_THAN'
    up.inputs[1].default_value = 0.2
    both = N('ShaderNodeMath')
    both.operation = 'MULTIPLY'
    rimmix = N('ShaderNodeMix')
    rimmix.data_type = 'RGBA'
    rimmix.inputs[7].default_value = rgb(rim)
    L(lw.outputs['Facing'], edge.inputs[0])
    L(geo.outputs['Normal'], dot.inputs[0])
    L(dot.outputs['Value'], up.inputs[0])
    L(edge.outputs[0], both.inputs[0])
    L(up.outputs[0], both.inputs[1])
    L(both.outputs[0], rimmix.inputs['Factor'])
    L(two.outputs[2], rimmix.inputs[6])
    gl = N('ShaderNodeVectorMath')
    gl.operation = 'SCALE'
    gl.inputs['Scale'].default_value = glow_strength
    L(gat.outputs['Color'], gl.inputs[0])
    add = N('ShaderNodeMix')
    add.data_type = 'RGBA'
    add.blend_type = 'ADD'
    add.inputs['Factor'].default_value = 1.0
    L(rimmix.outputs[2], add.inputs[6])
    L(gl.outputs[0], add.inputs[7])
    emit = N('ShaderNodeEmission')
    L(add.outputs[2], emit.inputs[0])
    L(emit.outputs[0], out.inputs[0])
    return m


def body(blobs, colour, rim, line=0.032, shapes=None):
    """The one skin: modelled from *blobs*, weighted, painted by colour(owner_tags, P, far), with
    the armature then the outline (the hull under the rig, so the line follows it)."""
    me = skin_mesh(blobs, 'body_' + CHAR)
    for args in SCULPT.get(CHAR, ()):
        sculpt(me, *args)
    # the two legs must be two below the hips: joined, the skin between them webs when they part
    hip = BONES['hips'][0][2]
    web = sum(1 for v in me.vertices if abs(v.co.y) < 0.012 and v.co.z < hip - 0.16)
    if web:
        raise SystemExit(f'{CHAR}: {web} points join the legs below the hips')
    ob = link(bpy.data.objects.new('body_' + CHAR, me))
    ob.parent = ROOT
    owner, P = weigh(ob, blobs)
    tags = np.array([blobs[i].tag for i in owner])
    far = np.array([blobs[i].far for i in owner])
    Nrm = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('normal', Nrm)
    base, glw = colour(tags, P, Nrm.reshape(-1, 3))
    base = np.where(far[:, None], base * np.array((0.66, 0.66, 0.74)), base)
    glw = np.where(far[:, None], glw * 0.7, glw)
    paint(me, base, glw)
    me.materials.append(painted('paint_' + CHAR, rim))
    me.materials.append(outline_mat())
    for p in me.polygons:
        p.use_smooth = True
    if shapes:
        shapes(ob)
    am = ob.modifiers.new('rig', 'ARMATURE')
    am.object = ROOT
    so = ob.modifiers.new('outline', 'SOLIDIFY')
    so.thickness, so.offset, so.use_flip_normals, so.material_offset = line, 1.0, True, 1
    return ob


def shape_keys(ob, keys):
    """Corrective shapes in the rest pose: name -> f(P) giving each point's new place."""
    me = ob.data
    ob.shape_key_add(name='Basis', from_mix=False)
    n = len(me.vertices)
    P = np.empty(n * 3)
    me.vertices.foreach_get('co', P)
    P = P.reshape(n, 3)
    for name, f in keys.items():
        k = ob.shape_key_add(name=name, from_mix=False)
        k.data.foreach_set('co', f(P.copy()).ravel())
    return ob


def squash_keys(hip, top, back):
    """stretch: taller and thinner (volume kept), the push-off; squash: the landing's give; smear:
    the dash's surge, the body drawn out behind itself."""
    def scaled(P, sz):
        q = P.copy()
        k = np.clip((P[:, 2] - 0.08) / (top - 0.08), 0, 1)       # the feet stay where they are
        q[:, 2] = 0.08 + (P[:, 2] - 0.08) * (1 + (sz - 1) * k)
        q[:, 0] = P[:, 0] * (1 + (1 / math.sqrt(sz) - 1) * k)
        q[:, 1] = P[:, 1] * (1 + (1 / math.sqrt(sz) - 1) * k)
        return q

    def smear(P):
        q = P.copy()
        b = np.clip(-(P[:, 0] - 0.02) / back, 0, 1)                # what is behind the front edge...
        b *= np.clip((P[:, 2] - (hip - 0.12)) / 0.12, 0, 1)        # ...of the body: the legs are posed, not smeared
        q[:, 0] = P[:, 0] - 0.22 * b ** 1.4
        q[:, 2] = P[:, 2] - 0.03 * b * np.clip((P[:, 2] - hip) / (top - hip), 0, 1)
        return q
    return {'stretch': lambda P: scaled(P, 1.12), 'squash': lambda P: scaled(P, 0.84), 'smear': smear}


# ---- posing: 2D forward kinematics in the root's space ---------------------------------------
def ry(deg):
    return Matrix.Rotation(math.radians(deg), 3, 'Y')


def pose(rel, move=None, scale=None):
    """Set every bone: rel[name] its turn about Y in degrees relative to its parent (Blender's
    sense: a hanging bone's foot goes back, an upright one tips forward), or ('abs', deg) in the
    root's space; move[name] a shift of its head; scale[name] a scale of a bone with no children."""
    move, scale = move or {}, scale or {}
    phi, head, posed = {}, {}, {}
    for name, (h, t, p) in BONES.items():
        r = rel.get(name, 0.0)
        if p is None:
            head[name] = Vector(h) + Vector(move.get(name, (0, 0, 0)))
            phi[name] = r[1] if isinstance(r, tuple) else r
        else:
            head[name] = head[p] + ry(phi[p]) @ (Vector(h) - Vector(BONES[p][0])) + Vector(move.get(name, (0, 0, 0)))
            phi[name] = r[1] if isinstance(r, tuple) else phi[p] + r
        R = (ry(phi[name]) @ REST[name].to_3x3()).to_4x4()
        M = Matrix.Translation(head[name]) @ R
        if name in scale:
            M = M @ Matrix.Diagonal((*scale[name], 1.0))
        posed[name] = M
        par = posed[p] @ REST[p].inverted() if p else Matrix.Identity(4)
        ROOT.pose.bones[name].matrix_basis = (par @ REST[name]).inverted() @ M
    return phi, head


def root_matrix():
    return Matrix.LocRotScale(ROOT.location, ROOT.rotation_euler, ROOT.scale)


def rest_phi(name):
    """A hanging bone's own lean at rest, in pose()'s sense (0 straight down)."""
    h, t, _ = BONES[name]
    return math.degrees(math.atan2(-(t[0] - h[0]), -(t[2] - h[2])))


def leg_angles(hip, tgt, l1, l2, bend=1):
    a1, a2 = ik2(hip, tgt, l1, l2, bend)
    return -math.degrees(a1), -math.degrees(a2)


def blen(name):
    h, t, _ = BONES[name]
    return (Vector(t) - Vector(h)).length


def legs(x, run_foot, air, dash, stand=0.1, h=None, hips=(0.0, 0.0), dash_world=None):
    """Thigh and shin angles (absolute, in the root's space) and the foot's world pitch for each
    leg.  run_foot(pre, hip_world_x) -> world (x, z, toe pitch) on the run; on the jump and the
    dash a foot on the street is planted in the world and eased into the air pose *air* (rise,
    apex, fall offsets from the hip) or the dash pose *dash*."""
    a = x['action']
    M = root_matrix()
    Mi = M.inverted()
    out = {}
    for i, pre in enumerate(('', 'f_')):
        hh = BONES[pre + 'thigh'][0]
        hip = (hh[0] + hips[0], hh[2] + hips[1])
        l1, l2 = blen(pre + 'thigh'), (Vector(BONES[pre + 'shin'][1]) - Vector(BONES[pre + 'thigh'][1])).length
        if a == 'run':
            fx, fz, toe = run_foot(pre, (M @ Vector((hip[0], 0, hip[1]))).x)
            v = Mi @ Vector((fx, 0, fz))
            tgt = (v.x, v.z)
        else:
            g = Mi @ Vector((ROOT.location.x + hh[0] + (stand if i == 0 else -stand), 0, h))
            ground = (g.x, g.z)
            if a == 'jump':
                w = jump_weight(x)
                off = track(air_u(x), [(u, v[pre]) for u, v in air]) if isinstance(air, list) else air3(air[pre], x['vy'])
                toe = air3((25, 35, 10), x['vy']) * w
            else:
                w = min(1.0, x['dash'] / 0.7)
                toe = 20 * w
                if dash_world:                 # (ahead of the hip, height above the street), in the world
                    hw = M @ Vector((hip[0], 0, hip[1]))
                    dx, dz = dash_world[pre]
                    v = Mi @ Vector((hw.x + dx, 0, dz))
                    off = (v.x - hip[0], v.z - hip[1])
                else:
                    off = dash[pre]
            tgt = lerp2(ground, (hip[0] + off[0], hip[1] + off[1]), w)
        t, s = leg_angles(hip, tgt, l1, l2)
        out[pre] = (t - rest_phi(pre + 'thigh'), s - rest_phi(pre + 'shin'), toe)
    return out


def key_frame(frame, shapes=None, ob=None):
    for prop in ('location', 'rotation_euler', 'scale'):
        ROOT.keyframe_insert(prop, frame=frame)
    for pb in ROOT.pose.bones:
        for prop in ('location', 'rotation_quaternion', 'scale'):
            pb.keyframe_insert(prop, frame=frame, group=pb.name)
    if shapes and ob is not None:
        for k, v in shapes.items():
            kb = ob.data.shape_keys.key_blocks[k]
            kb.value = max(0.0, min(1.0, v))
            kb.keyframe_insert('value', frame=frame)


def keyed(t, keys):
    """A value from key poses: *keys* (phase 0-1, value) around a loop, eased between keys --
    the key poses set first, the in-betweens filled after."""
    t %= 1.0
    ks = sorted(keys)
    ks = ks + [(ks[0][0] + 1, ks[0][1])]
    for (t0, v0), (t1, v1) in zip(ks, ks[1:]):
        if t0 <= t < t1 or (t < ks[0][0] and t + 1 < t1):
            tt = t if t >= t0 else t + 1
            return lerp(v0, v1, ease((tt - t0) / (t1 - t0)))
    return ks[0][1]


def track(u, keys):
    """A value at *u* (0-1) from key poses (u, value) along it, eased between them; values may be
    numbers or tuples."""
    ks = sorted(keys, key=lambda k: k[0])
    u = max(ks[0][0], min(ks[-1][0], u))
    for (u0, v0), (u1, v1) in zip(ks, ks[1:]):
        if u <= u1:
            t = (u - u0) / max(1e-9, u1 - u0)
            k = 0.5 * t + 0.5 * ease(t)               # half eased: no pose stalls on its key
            if isinstance(v0, tuple):
                return tuple(lerp(a, b, k) for a, b in zip(v0, v1))
            return lerp(v0, v1, k)
    return ks[-1][1]


def air_u(x):
    """Where in the air the jump is: 0 leaving the street, 0.5 the top, 1 coming down fast --
    the game picks the jump's frame by the runner's own vertical speed, so each of these is a pose."""
    return (1 - x['vy']) / 2


def chain(names, world, wave, root_phi):
    """A trailing chain (a cord, a hood): its first link held at *world* degrees in the world
    (0 hanging, + trailing back), the rest each turned by wave(i): follow-through."""
    rel = {}
    for i, n in enumerate(names):
        rel[n] = (('abs', world - root_phi) if i == 0 else 0.0)
        if i:
            rel[n] = wave(i)
        else:
            rel[n] = ('abs', world - root_phi + wave(0))
    return rel


# ---- Stride: a sprinter on running blades -----------------------------------------------------
STRIDE_DUTY = 0.2
STRIDE_BONES = {
    'hips': ((0, 0, 0.62), (0, 0, 0.70), None),
    'spine': ((0, 0, 0.70), (0, 0, 0.84), 'hips'),
    'chest': ((0, 0, 0.84), (0.02, 0, 0.98), 'spine'),
    'neck': ((0.02, 0, 0.98), (0.04, 0, 1.05), 'chest'),
    'head': ((0.04, 0, 1.05), (0.04, 0, 1.24), 'neck'),
}
for _pre, _y in (('', -0.085), ('f_', 0.085)):
    STRIDE_BONES.update({
        _pre + 'thigh': ((0, _y, 0.62), (0, _y, 0.41), 'hips'),
        _pre + 'shin': ((0, _y, 0.41), (0.075, _y, 0.17), _pre + 'thigh'),
        _pre + 'foot': ((0.075, _y, 0.17), (-0.07, _y, 0.03), _pre + 'shin'),
    })
for _pre, _y in (('', -0.165), ('f_', 0.165)):
    STRIDE_BONES.update({
        _pre + 'arm': ((0.02, _y, 0.95), (0.02, _y, 0.77), 'chest'),
        _pre + 'fore': ((0.02, _y, 0.77), (0.02, _y, 0.6), _pre + 'arm'),
        _pre + 'hand': ((0.02, _y, 0.6), (0.02, _y, 0.53), _pre + 'fore'),
    })


BLADE = [(0.06, 0.27), (0.085, 0.18), (0.075, 0.1), (0.035, 0.045), (-0.02, 0.026), (-0.08, 0.034)]
BLADE_C = (-0.0, 0.17)            # the middle of the C: its outside edge is the one that glows


def stride_blobs():
    B = [
        ell('b', 'hips', 'shorts', (0.0, 0, 0.64), (0.105, 0.115, 0.085)),
        ell('b', 'spine', 'jacket', (0.01, 0, 0.76), (0.085, 0.1, 0.085)),
        ell('b', {'chest': 0.8, 'spine': 0.2}, 'jacket', (0.025, 0, 0.88), (0.115, 0.135, 0.105), axis=(1, 0, 0.15)),
        ell('b', 'chest', 'jacket', (0.01, 0, 0.94), (0.085, 0.18, 0.06)),
        cap('b', 'neck', 'skin', (0.02, 0, 0.97), (0.04, 0, 1.06), 0.04),
        # the helmet: a teardrop drawn back, a visor band across its front
        ell('h', 'head', 'helmet', (0.03, 0, 1.13), (0.125, 0.1, 0.1)),
        ell('h', 'head', 'helmet', (-0.08, 0, 1.16), (0.11, 0.06, 0.055), axis=(1, 0, -0.25)),
        ell('h', 'head', 'face', (0.1, 0, 1.1), (0.06, 0.08, 0.065)),
        cap('b', {'neck': 0.6, 'head': 0.4}, 'skin', (0.03, 0, 1.03), (0.06, 0, 1.08), 0.045),
    ]
    for pre, y, far_ in (('', -0.085, False), ('f_', 0.085, True)):
        fam = 'leg' + pre
        B += [
            ell(fam, pre + 'thigh', 'shorts', (0.0, y, 0.57), (0.085, 0.07, 0.075), far=far_),
            ell(fam, pre + 'thigh', 'skin', (0.01, y, 0.5), (0.11, 0.056, 0.07), axis=(0.05, 0, -1), far=far_),
            ball(fam, {pre + 'thigh': 0.5, pre + 'shin': 0.5}, 'skin', (0.0, y, 0.41), 0.05, far=far_),
            ell(fam, pre + 'shin', 'socket', (0.012, y, 0.375), (0.055, 0.05, 0.052), axis=(0.25, 0, -1), far=far_),
        ]
        # the blade: a long "C" under the knee, bulging forward, its toe sweeping back onto the street
        B += spline(fam, lambda i, pre=pre: {pre + 'shin': 1.0} if i < 2 else ({pre + 'shin': 0.4, pre + 'foot': 0.6} if i == 2 else {pre + 'foot': 1.0}),
                    'blade', [(0.02, y, 0.34)] + [(px, y, pz) for px, pz in BLADE], 0.029, far=far_)
    for pre, y, far_ in (('', -0.165, False), ('f_', 0.165, True)):
        fam = 'arm' + pre
        B += [
            ball(fam, pre + 'arm', 'jacket', (0.02, y, 0.93), 0.06, far=far_),
            ell(fam, pre + 'arm', 'skin', (0.02, y, 0.85), (0.1, 0.048, 0.05), axis=(0, 0, -1), far=far_),
            ell(fam, pre + 'fore', 'skin', (0.02, y, 0.69), (0.1, 0.042, 0.044), axis=(0, 0, -1), far=far_),
            ball(fam, pre + 'hand', 'glove', (0.02, y, 0.565), 0.045, far=far_),
        ]
    return B


STRIDE_C = {'skin': (206, 146, 108), 'jacket': (255, 74, 54), 'shorts': (58, 62, 130), 'helmet': (245, 246, 255),
            'face': (40, 34, 66), 'socket': (60, 58, 92), 'blade': (112, 118, 160), 'glove': (40, 36, 70)}


def stride_colour(tags, P, Nrm):
    n = len(tags)
    base = np.array([np.array(STRIDE_C[t]) / 255 for t in tags])
    glw = np.zeros((n, 3))
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    # a light-to-cool fall down the body: brighter at the shoulders, cooler at the shins
    base *= (0.88 + 0.16 * np.clip((z - 0.2) / 0.9, 0, 1))[:, None]
    hot = np.array((255, 160, 40)) / 255
    # the visor: a band across the helmet's front, dark glass round it
    visor = ((tags == 'face') | (tags == 'helmet') & (x > 0.07)) & (np.abs(z - 1.12) < 0.028)
    glw[visor] = np.array((90, 240, 255)) / 255
    base[visor] = np.array((150, 250, 255)) / 255
    # the jacket's stripe: a white band down its side and the sleeves' caps
    stripe = (tags == 'jacket') & (np.abs(x + 0.25 * (z - 0.9)) < 0.03) & (Nrm[:, 1] < -0.5)
    base[stripe] = np.array((255, 244, 236)) / 255
    # the blade's edge: hot on its front
    bl = tags == 'blade'
    # its outside edge: where the blade's surface faces away from the middle of its C
    radial = np.stack([x - BLADE_C[0], z - BLADE_C[1]], axis=1)
    radial /= np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), 1e-6)
    facing = Nrm[:, 0] * radial[:, 0] + Nrm[:, 2] * radial[:, 1]
    edge = bl & (facing > 0.3) & (z > 0.045)
    glw[edge] = hot * 0.9
    base[edge] = hot
    # the jacket cropped above the waist; the shorts' band
    crop = (tags == 'jacket') & (z < 0.72)
    base[crop] = np.array(STRIDE_C['skin']) / 255
    band = (tags == 'shorts') & (np.abs(z - 0.68) < 0.02)
    base[band] = np.array((255, 74, 54)) / 255
    return base, glw


# The jump's key poses, by air_u: leaving the street (the push leg trailing, the knee driving,
# arms thrown up), tucking, the top (knees high, arms out), opening, reaching for the street.
STRIDE_AIR_LEGS = [(0.0, {'': (0.24, -0.2), 'f_': (-0.3, -0.33)}),
                   (0.28, {'': (0.22, -0.13), 'f_': (-0.06, -0.2)}),
                   (0.5, {'': (0.18, -0.11), 'f_': (0.08, -0.13)}),
                   (0.74, {'': (0.16, -0.3), 'f_': (0.0, -0.24)}),
                   (1.0, {'': (0.2, -0.43), 'f_': (-0.02, -0.42)})]
STRIDE_AIR_SPINE = [(0.0, -4.0), (0.28, 10.0), (0.5, 18.0), (0.74, 8.0), (1.0, -8.0)]
STRIDE_AIR_ARMS = [(0.0, (-160.0, 55.0, -20.0, -30.0)), (0.28, (-120.0, 10.0, -50.0, -60.0)),
                   (0.5, (-80.0, 70.0, -20.0, -10.0)), (0.74, (-120.0, 30.0, -30.0, -40.0)),
                   (1.0, (-155.0, -140.0, -25.0, -20.0))]


def stride_anim(x, ob):
    a, p, d, vy = x['action'], x['phase'], x['dash'], x['vy']
    settle(x, 0.06)                                       # lowest at mid-stance, highest in the flight
    ROOT.rotation_euler.y += math.radians(6)              # the run's lean, kept through the landing and the dash
    stride = stride_for(STRIDE_DUTY) / ART_SCALE

    def load(pre):
        """How much of the body a planted blade is carrying: 0 off the street, 1 at mid-stance."""
        v = ((p - (NEAR if pre == '' else FAR_)) / TAU + STRIDE_DUTY / 2) % 1.0
        return math.sin(math.pi * v / STRIDE_DUTY) if v < STRIDE_DUTY and a == 'run' else 0.0

    def foot(pre, hx):
        fx, fz, toe = gait(p - (NEAR if pre == '' else FAR_), stride, 0.34, STRIDE_DUTY, hx, 0.115, 0.04, heel=0.08)
        return fx, fz - 0.035 * load(pre), toe          # the blade gives under the body: the C closes

    L = legs(x, foot, air=STRIDE_AIR_LEGS, dash={'': (0.24, -0.3), 'f_': (-0.4, -0.32)}, stand=0.1, h=0.115)
    lean = math.degrees(ROOT.rotation_euler.y)
    rel = {}
    # the torso: the key poses of each step (contact, down, push, flight), the mirror for the other
    step = (2 * p / TAU) % 1.0
    twist = keyed(step, [(0.0, 2.0), (0.12, 5.0), (0.3, -1.0), (0.6, 1.0)]) if a == 'run' else 0.0
    jw = jump_weight(x) if a == 'jump' else 0.0
    rel['spine'] = twist + 10 * d - 5 * x['wind'] + 4 * x['land'] + jw * track(air_u(x), STRIDE_AIR_SPINE)
    rel['chest'] = 2 + 4 * d
    rel['neck'] = -4
    rel['head'] = -0.6 * (lean + rel['spine'] + rel['chest']) + 3 * math.sin(lagged(x, 2)) * (a == 'run') + 6 * x['land']
    blade_flex = {}
    for pre in ('', 'f_'):
        t, s, toe = L[pre]
        rel[pre + 'thigh'] = ('abs', t)
        rel[pre + 'shin'] = ('abs', s)
        # the blade rolls under the planted foot; on the push it flings back, in the air it trails
        rel[pre + 'foot'] = ('abs', -0.75 * toe - lean + 8 + 13 * load(pre))     # ...its toe kept on the street
        blade_flex[pre] = toe
    arms = biped(x, amp=78, elbow=-95, dash=(80, -20), wind=50)
    if a == 'jump' and jw > 0:
        sh_n, sh_f, el_n, el_f = track(air_u(x), STRIDE_AIR_ARMS)
        for pre, sh_, el_ in (('', sh_n, el_n), ('f_', sh_f, el_f)):
            arms[pre + 'arm'] = lerp(arms[pre + 'arm'], sh_, jw)
            arms[pre + 'fore'] = lerp(arms[pre + 'fore'], el_, jw)
    rel.update(arms)
    ph, _ = pose(rel)
    push = max(0.0, math.sin(2 * p - 2 * NEAR + 0.9)) if a == 'run' else 0.0
    sh = {
        'stretch': (0.6 * push if a == 'run' else 0.0) + (max(0.0, vy) * x['air'] if a == 'jump' else 0.0),
        'squash': (x['land'] * 1.0 if a == 'jump' else 0.0) + (0.35 * max(0.0, -x['bob']) if a == 'run' else 0.0) + 0.6 * x['wind'],
        'smear': (min(1.0, d * 1.4) if a == 'dash' and x['f'] < 13 else 0.5 * d) if a == 'dash' else 0.0,
    }
    return sh


def biped(x, amp=70, elbow=-85, dash=(70, -25), wind=40, base=0.0, mid=NEAR):
    """Arms against the legs on the run, a tight pump with the elbow closing on the forward swing;
    thrown up on the jump, out at the top, up again on the way down; swept back on the dash."""
    a, s = x['action'], math.sin(x['phase'] - mid)
    rel = {}
    for j, (pre, sign) in enumerate((('', 1), ('f_', -1))):
        if a == 'run':
            sh = base - sign * amp * s
            el = elbow - 25 * max(0.0, sign * s) + 25 * max(0.0, -sign * s)
        elif a == 'jump':
            w = jump_weight(x)
            sh = lerp(wind * x['wind'] + 30 * x['land'], air3((ARMS_AIR['rise'][j], ARMS_AIR['apex'][j], ARMS_AIR['fall'][j]), x['vy']), w)
            el = lerp(elbow, air3((-20, -55, -30), x['vy']), w)
        else:
            w = min(1.0, x['dash'] / 0.7)
            sh = lerp(wind * x['wind'], dash[0] + 8 * j, w)
            el = lerp(elbow, dash[1], w)
        rel[pre + 'arm'] = sh
        rel[pre + 'fore'] = el
        rel[pre + 'hand'] = 0.4 * el
    return rel


SCULPT = {
    # (centre, radius, move[, scale]): the helmet's crown drawn back into a fin, the chest
    # squared off, the calf of the blade's socket tucked
    'stride': [((-0.12, 0, 1.2), 0.1, (-0.04, 0, 0.025)),
               ((0.1, 0, 0.9), (0.08, 0.2, 0.1), (0.015, 0, 0.0)),
               ((0.03, 0, 0.76), (0.07, 0.15, 0.06), None, (0.9, 0.92, 1.0))],
    'spray': [((-0.13, 0, 0.98), 0.1, (-0.02, 0, -0.02)),
              ((0.13, 0, 0.82), (0.08, 0.22, 0.12), (0.02, 0, -0.01))],
}


# ---- Spray: a tagger on inline skates -----------------------------------------------------------
SPRAY_BONES = {
    'hips': ((0, 0, 0.56), (0, 0, 0.64), None),
    'spine': ((0, 0, 0.64), (0, 0, 0.78), 'hips'),
    'chest': ((0, 0, 0.78), (0.01, 0, 0.93), 'spine'),
    'neck': ((0.01, 0, 0.93), (0.03, 0, 1.0), 'chest'),
    'head': ((0.03, 0, 1.0), (0.03, 0, 1.2), 'neck'),
    'hood': ((-0.1, 0, 0.98), (-0.16, 0, 0.9), 'chest'),
    'can': ((0.03, -0.17, 0.62), (0.03, -0.17, 0.52), 'hips'),
}
for _pre, _y in (('', -0.075), ('f_', 0.075)):
    SPRAY_BONES.update({
        _pre + 'thigh': ((0, _y, 0.56), (0, _y, 0.33), 'hips'),
        _pre + 'shin': ((0, _y, 0.33), (0, _y, 0.12), _pre + 'thigh'),
        _pre + 'foot': ((0, _y, 0.12), (0.15, _y, 0.12), _pre + 'shin'),
    })
for _pre, _y in (('', -0.19), ('f_', 0.19)):
    SPRAY_BONES.update({
        _pre + 'arm': ((0.01, _y, 0.89), (0.01, _y, 0.72), 'chest'),
        _pre + 'fore': ((0.01, _y, 0.72), (0.01, _y, 0.56), _pre + 'arm'),
        _pre + 'hand': ((0.01, _y, 0.56), (0.01, _y, 0.5), _pre + 'fore'),
    })


def spray_blobs():
    B = [
        ell('b', 'hips', 'jeans', (0.0, 0, 0.58), (0.095, 0.11, 0.075)),
        # the hoodie: oversized, a pouch pocket, the hood bunched behind the neck
        ell('b', {'spine': 0.7, 'hips': 0.3}, 'hoodie', (0.0, 0, 0.72), (0.15, 0.165, 0.11)),
        ell('b', {'chest': 0.8, 'spine': 0.2}, 'hoodie', (0.01, 0, 0.84), (0.155, 0.19, 0.12)),
        ell('b', 'chest', 'hoodie', (0.0, 0, 0.9), (0.1, 0.21, 0.07)),
        ell('b', 'hood', 'hood', (-0.13, 0, 0.96), (0.1, 0.14, 0.095), axis=(1, 0, 0.6)),
        cap('b', 'neck', 'skin', (0.02, 0, 0.93), (0.03, 0, 1.0), 0.045),
        ell('hd', 'head', 'skin', (0.035, 0, 1.1), (0.105, 0.095, 0.105)),
        ell('hd', 'head', 'hair', (0.01, 0, 1.15), (0.1, 0.097, 0.08), axis=(1, 0, -0.3)),
        ell('hd', 'head', 'hair', (-0.03, 0, 1.2), (0.06, 0.05, 0.045), axis=(1, 0, 0.5)),
        ell('hd', 'head', 'mask', (0.1, 0, 1.065), (0.055, 0.085, 0.045)),
        # the headphones: a big cup over each ear, a band over the top
        ell('ph', 'head', 'phones', (0.01, -0.105, 1.11), (0.05, 0.03, 0.058), axis=(1, 0, 0)),
        ell('ph2', 'head', 'phones', (0.01, 0.105, 1.11), (0.05, 0.03, 0.058), far=True),
        cap('ph', 'head', 'band', (0.01, -0.1, 1.15), (0.0, 0, 1.22), 0.018),
        cap('ph2', 'head', 'band', (0.0, 0, 1.22), (0.01, 0.1, 1.15), 0.018, far=True),
        # the can, on the near hip
        cap('can', 'can', 'can', (0.03, -0.17, 0.53), (0.03, -0.17, 0.62), 0.032),
        ball('can', 'can', 'cap', (0.03, -0.17, 0.645), 0.022),
    ]
    for pre, y, far_ in (('', -0.075, False), ('f_', 0.075, True)):
        fam = 'leg' + pre
        B += [
            ell(fam, pre + 'thigh', 'jeans', (0.0, y, 0.45), (0.13, 0.06, 0.062), axis=(0, 0, -1), far=far_),
            ell(fam, pre + 'shin', 'jeans', (0.0, y, 0.24), (0.12, 0.05, 0.052), axis=(0, 0, -1), far=far_),
            # the skate: a high boot, a frame, four wheels in a row
            ell(fam, {pre + 'shin': 0.3, pre + 'foot': 0.7}, 'boot', (0.02, y, 0.14), (0.075, 0.048, 0.07), axis=(0.3, 0, 1), far=far_),
            ell(fam, pre + 'foot', 'boot', (0.075, y, 0.1), (0.12, 0.046, 0.045), far=far_),
            cap(fam, pre + 'foot', 'frame', (-0.07, y, 0.062), (0.225, y, 0.062), 0.022, far=far_),
        ]
        for k in range(4):                    # the wheel row: the long, straight base line a skater stands on
            B.append(ball(fam, pre + 'foot', 'wheel', (-0.055 + 0.088 * k, y, 0.036), 0.036, far=far_))
    for pre, y, far_ in (('', -0.19, False), ('f_', 0.19, True)):
        fam = 'arm' + pre
        B += [
            ell(fam, pre + 'arm', 'sleeve', (0.01, y, 0.81), (0.1, 0.066, 0.068), axis=(0, 0, -1), far=far_),
            ell(fam, pre + 'fore', 'sleeve', (0.01, y, 0.65), (0.09, 0.062, 0.064), axis=(0, 0, -1), far=far_),
            ell(fam, pre + 'fore', 'cuff', (0.01, y, 0.57), (0.03, 0.066, 0.066), axis=(0, 0, -1), far=far_),
            ball(fam, pre + 'hand', 'glove', (0.01, y, 0.525), 0.04, far=far_),
        ]
    return B


SPRAY_C = {'hoodie': (255, 214, 40), 'sleeve': (255, 158, 30), 'hood': (240, 190, 30), 'jeans': (52, 70, 140), 'skin': (176, 112, 82),
           'hair': (34, 28, 52), 'mask': (40, 220, 210), 'phones': (255, 60, 170), 'band': (40, 36, 66),
           'can': (240, 242, 255), 'cap': (255, 60, 170), 'boot': (245, 245, 255), 'frame': (70, 66, 104),
           'wheel': (40, 36, 66), 'glove': (40, 36, 66), 'cuff': (40, 36, 66)}


def spray_colour(tags, P, Nrm):
    n = len(tags)
    base = np.array([np.array(SPRAY_C[t]) / 255 for t in tags])
    glw = np.zeros((n, 3))
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    base *= (0.9 + 0.12 * np.clip((z - 0.2) / 0.9, 0, 1))[:, None]
    # paint splats on the hoodie: the tagger's own colours, flicked across it
    rng = np.random.default_rng(7)
    hoodie = np.isin(tags, ('hoodie', 'hood'))
    for _ in range(14):
        c = np.array((rng.uniform(-0.15, 0.15), rng.uniform(-0.22, 0.22), rng.uniform(0.6, 0.95)))
        r = rng.uniform(0.018, 0.035)
        col = np.array((255, 60, 170) if rng.random() < 0.55 else (40, 220, 230)) / 255
        hit = hoodie & (np.linalg.norm(P - c, axis=1) < r * 1.6)
        base[hit] = col
    # the drip of the near-side tag: a stripe down the hoodie's side
    drip = hoodie & (y < -0.1) & (np.abs(x + 0.02) < 0.02) & (z < 0.86)
    base[drip] = np.array((255, 60, 170)) / 255
    # the wheels' hubs glow, the cups' rings glow
    wheel = tags == 'wheel'
    hub = wheel & (np.abs(y) > 0.06)
    glw[hub] = np.array((40, 240, 255)) / 255
    base[hub] = np.array((150, 250, 255)) / 255
    ring = (tags == 'phones') & (np.abs(y) > 0.125)
    glw[ring] = np.array((255, 60, 170)) / 255
    eyes = (tags == 'skin') & (x > 0.11) & (np.abs(z - 1.11) < 0.012) & (y < 0)
    base[eyes] = np.array((20, 16, 34)) / 255
    lace = (tags == 'boot') & (x > 0.07) & (z > 0.11)
    base[lace] = np.array((255, 60, 170)) / 255
    return base, glw


# The jump is a grab: off the street with the skates together, knees pulled up and the near hand
# down on the near skate over the top, let go and the skates put down for the landing.
SPRAY_AIR_LEGS = [(0.0, {'': (0.12, -0.33), 'f_': (-0.06, -0.34)}),
                  (0.2, {'': (0.18, -0.15), 'f_': (0.06, -0.16)}),
                  (0.4, {'': (0.08, -0.14), 'f_': (0.16, -0.12)}),
                  (0.6, {'': (-0.08, -0.17), 'f_': (0.13, -0.14)}),
                  (0.8, {'': (0.1, -0.25), 'f_': (0.02, -0.27)}),
                  (1.0, {'': (0.16, -0.36), 'f_': (-0.04, -0.37)})]
SPRAY_AIR_SPINE = [(0.0, -6.0), (0.2, 14.0), (0.4, 22.0), (0.6, 28.0), (0.8, 8.0), (1.0, -4.0)]
SPRAY_AIR_ARMS = [(0.0, (-150.0, -130.0, -20.0, -20.0)), (0.2, (-15.0, -110.0, -15.0, -40.0)),
                  (0.4, (10.0, -80.0, -10.0, -30.0)), (0.6, (40.0, -60.0, -5.0, -20.0)),
                  (0.8, (-60.0, -120.0, -30.0, -40.0)), (1.0, (-95.0, 60.0, -30.0, -30.0))]


def spray_anim(x, ob):
    """A skating stride: one skate glides under the body while the other pushes out behind and
    is drawn back through, low, to set down again.  The key poses of each push -- set-down,
    glide, push, extension, recovery -- then the mirror for the other leg."""
    a, p, d, vy, f = x['action'], x['phase'], x['dash'], x['vy'], x['f']
    if a == 'run':
        ROOT.location.z = -0.09 + 0.02 * math.sin(2 * p + 0.6)
        ROOT.rotation_euler.y = math.radians(24 + 3 * math.sin(2 * p - 0.4))
    elif a == 'jump':
        ROOT.location.z += -0.09                          # export_game holds the jump at its first frame's height
        k = max(0.0, (f - 26) / 5) if f >= 26 else 0.0
        ROOT.rotation_euler.y = math.radians(lerp(16 + 6 * vy * x['air'], 24, ease(k)) if f >= 26 else 16 + 6 * vy * x['air'])
    else:
        ROOT.location.z += -0.09 - 0.04 * min(1.0, d * 1.4)
        ROOT.rotation_euler.y += math.radians(14)           # ends at the run's lean: no pop into the loop
    lean = math.degrees(ROOT.rotation_euler.y)

    # a skate's path relative to the body, keyed: phase 0 set down ahead, glide, push back and
    # out, lift, drawn forward low.  Behind the body it rolls back no faster than the street.
    PUSH = [(0.0, (0.12, 0.0)), (0.32, (0.06, 0.0)), (0.62, (-0.3, 0.0)), (0.74, (-0.4, 0.06)),
            (0.86, (-0.1, 0.13)), (0.95, (0.12, 0.05))]

    def foot(pre, hx):
        t = (p / TAU + (0.0 if pre == '' else 0.5)) % 1.0
        fx = keyed(t, [(k, v[0]) for k, v in PUSH])
        fz = keyed(t, [(k, v[1]) for k, v in PUSH])
        toe = keyed(t, [(0.0, 0.0), (0.62, 0.0), (0.74, 18.0), (0.86, -8.0), (0.95, -4.0)])
        return hx + fx, 0.12 + fz, toe

    L = legs(x, foot, air=SPRAY_AIR_LEGS,
             dash=None, dash_world={'': (0.3, 0.12), 'f_': (-0.4, 0.2)}, stand=0.1, h=0.12)
    rel = {}
    step = (2 * p / TAU) % 1.0
    jw = jump_weight(x) if a == 'jump' else 0.0
    rel['spine'] = (keyed(step, [(0.0, 6.0), (0.31, 10.0), (0.6, 4.0)]) if a == 'run' else 0.0) + 8 * d - 4 * x['wind'] + 8 * x['land'] \
        + jw * track(air_u(x), SPRAY_AIR_SPINE)
    rel['chest'] = 4 + 6 * d
    rel['neck'] = -6
    rel['head'] = -0.7 * (lean + rel['spine'] + rel['chest']) + 4 * math.sin(lagged(x, 2)) * (a == 'run')
    for pre in ('', 'f_'):
        t, s, toe = L[pre]
        rel[pre + 'thigh'] = ('abs', t)
        rel[pre + 'shin'] = ('abs', s)
        rel[pre + 'foot'] = ('abs', (0.0 if a == 'dash' else toe) - lean)     # wheels flat on the street in the tuck
    if a == 'run':
        # the arms: wide, long swings against the pushes, the near one reaching forward as the
        # far skate pushes
        s1 = math.sin(p + 0.3)
        rel.update({'arm': -75 * s1 + 5, 'fore': -25 - 20 * max(0.0, -s1), 'hand': -10,
                    'f_arm': 75 * s1 + 5, 'f_fore': -25 - 20 * max(0.0, s1), 'f_hand': -10})
    elif a == 'jump':
        rel.update(biped(x, amp=0, elbow=-40, wind=40))
        sh_n, sh_f, el_n, el_f = track(air_u(x), SPRAY_AIR_ARMS)
        for pre, sh_, el_ in (('', sh_n, el_n), ('f_', sh_f, el_f)):
            rel[pre + 'arm'] = lerp(rel[pre + 'arm'], sh_, jw)
            rel[pre + 'fore'] = lerp(rel[pre + 'fore'], el_, jw)
    else:
        w = min(1.0, d / 0.7)                                  # the tuck: one arm behind the back
        rel.update({'arm': lerp(30 * x['wind'], 85, w), 'fore': lerp(-30, -60, w), 'hand': 0,
                    'f_arm': lerp(-30 * x['wind'], -60, w), 'f_fore': lerp(-30, -50, w), 'f_hand': 0})
    root_phi = lean + rel['spine'] + rel['chest']
    trail = {'run': 18 + 6 * math.sin(lagged(x, 3)), 'jump': 30 * max(0.0, -vy) * x['air'] - 20 * max(0.0, vy) * x['air'] + 15 * x['land'],
             'dash': 45 * min(1.0, d * 1.5)}[a]
    rel['hood'] = ('abs', -trail - 0.0)                       # the bunched hood lifts behind
    rel['can'] = ('abs', -(10 * math.sin(lagged(x, 4)) * (a == 'run') + 25 * max(0.0, -vy) * x['air'] + 30 * min(1.0, d * 1.5) - 12 * x['land']) - lean)
    pose(rel)
    push = max(0.0, math.sin(2 * p - 1.2)) if a == 'run' else 0.0
    return {
        'stretch': (0.4 * push if a == 'run' else 0.0) + (max(0.0, vy) * x['air'] * 0.8 if a == 'jump' else 0.0),
        'squash': (x['land'] if a == 'jump' else 0.0) + 0.6 * x['wind'],
        'smear': (min(1.0, d * 1.4) if x['f'] < 13 else 0.5 * d) if a == 'dash' else 0.0,
    }


RIGGED = {
    'stride': (STRIDE_BONES, stride_blobs, stride_colour, stride_anim, (90, 240, 255), (0.62, 1.26, 0.25)),
    'spray': (SPRAY_BONES, spray_blobs, spray_colour, spray_anim, (255, 90, 200), (0.56, 1.22, 0.25)),
}


def rigged_main():
    sc = stage()
    cam = sc.camera                    # the same root on the same pixel, ART_SCALE closer
    cam.data.ortho_scale /= ART_SCALE
    cam.location.x /= ART_SCALE
    cam.location.z /= ART_SCALE
    bones, blobs_f, colour, anim, rim, (hip, top, back) = RIGGED[CHAR]
    rig(bones)
    blobs = blobs_f()
    ob = body(blobs, colour, rim, shapes=lambda o: shape_keys(o, squash_keys(hip, top, back)))
    os.makedirs(OUT, exist_ok=True)
    for action, (start, n) in ACTIONS.items():
        for f in range(n):
            ctx = root_motion(action, f, n, 0.0)
            sh = anim(ctx, ob)
            key_frame(start + f, sh, ob)
    sc.frame_start, sc.frame_end = 1, 224
    if PREVIEW:
        sc.render.resolution_x = sc.render.resolution_y = 240
        for action, (start, n) in ACTIONS.items():
            for f in range(0, n, 2):
                sc.frame_set(start + f)
                sc.render.filepath = os.path.join(OUT, f'{action}_{f:02d}.png')
                bpy.ops.render.render(write_still=True, scene=sc.name)
    if not LIVE:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f'{CHAR}.blend'))
    print('DONE', CHAR, len(ob.data.vertices), 'verts')


if CHAR in RIGGED:
    rigged_main()
