
# ==== round 2 ================================================================================
# Reviewer, round 1: run loops near-static; Pulse needs real fins, a bigger eye, a rim light,
# a white-hot flame and a dash wind-up; Jelly needs a pulsing bell and wavy strands; Wisp is
# EVE.  New: Pixel (screen face), Tumble (flipping cube), Koi (air-swimming fish).

def rim_toon(name, colour, rim=(120, 255, 255)):
    """toon(), plus a rim light along the top edges so a dark body holds its shape at night."""
    m = toon(name, colour)
    nt = m.node_tree
    emit = next(n for n in nt.nodes if n.type == 'EMISSION')
    mul = next(n for n in nt.nodes if n.type == 'MIX')
    lw = nt.nodes.new('ShaderNodeLayerWeight')
    lw.inputs['Blend'].default_value = 0.3
    edge = nt.nodes.new('ShaderNodeMath')
    edge.operation = 'GREATER_THAN'
    edge.inputs[1].default_value = 0.55
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    up = nt.nodes.new('ShaderNodeMath')
    up.operation = 'GREATER_THAN'
    up.inputs[1].default_value = 0.25
    both = nt.nodes.new('ShaderNodeMath')
    both.operation = 'MULTIPLY'
    mix = nt.nodes.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.inputs[7].default_value = rgb(rim)
    nt.links.new(lw.outputs['Facing'], edge.inputs[0])
    nt.links.new(geo.outputs['Normal'], sep.inputs[0])
    nt.links.new(sep.outputs['Z'], up.inputs[0])
    nt.links.new(edge.outputs[0], both.inputs[0])
    nt.links.new(up.outputs[0], both.inputs[1])
    nt.links.new(both.outputs[0], mix.inputs['Factor'])
    nt.links.new(mul.outputs[2], mix.inputs[6])
    nt.links.new(mix.outputs[2], emit.inputs[0])
    return m


def group(name, loc, parent=None):
    """An empty to pose several parts as one, with its origin where they turn about."""
    ob = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    bpy.context.view_layer.update()
    ob.parent = parent or ROOT
    ob.matrix_parent_inverse = (parent or ROOT).matrix_world.inverted()
    PARTS[name] = ob
    ob['rest_loc'] = list(ob.location)
    ob['rest_rot'] = list(ob.rotation_euler)
    return ob


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def root_motion(action, f, n, hover):
    """The whole body: two bobs a loop with squash and stretch, a jump that anticipates, hangs at
    the apex, squashes and springs on landing, and a dash that winds up from its first frame."""
    p = TAU * f / n
    ctx = {'action': action, 'f': f, 'n': n, 'phase': p, 'vy': 0.0, 'dash': 0.0, 'air': 0.0,
           'bob': 0.0, 'land': 0.0, 'wind': 0.0}
    x, z, lean, sz = 0.0, hover, 10.0, 1.0
    if action == 'run':
        b = math.sin(2 * p)
        ctx['bob'] = b
        z += 0.045 * (1 + b)
        sz = 1 + (0.04 * b if b > 0 else 0.06 * b)
        lean = 10 + 3 * math.sin(2 * p + 1)
    elif action == 'jump':
        if f < 5:
            k = ease_out(f / 4)
            sz, lean = 1 - 0.22 * k, 10 - 6 * k
            ctx['wind'] = k
        elif f < 26:
            t = (f - 5) / 21
            s = 2 * t - 1
            u = 0.5 + 0.5 * math.copysign(abs(s) ** 1.7, s)     # lingers at the apex
            z += 0.95 * 4 * u * (1 - u)
            ctx['vy'] = -s if abs(s) > 0.05 else 0.0
            ctx['vy'] = 1 - 2 * u
            ctx['air'] = 1.0
            sz = 1 + 0.18 * max(0.0, ctx['vy']) ** 1.5
            lean = 6 + 6 * ctx['vy']
        else:
            k = f - 26
            sz = (0.84, 0.78, 0.88, 1.05, 1.03, 1.0)[min(k, 5)]
            ctx['land'] = max(0.0, 1 - k / 3)
            lean = 10
    elif action == 'dash':
        if f < 4:
            k = ease_out(f / 3)
            x, lean, sz = -0.1 * k, 10 - 15 * k, 1 - 0.1 * k
            ctx['wind'] = k
        elif f < 11:
            k = ease((f - 4) / 6)
            x = -0.1 + 0.8 * ease_out((f - 4) / 6)
            lean, sz = 28, 0.8
            ctx['dash'] = 1 - k * 0.3
        else:
            k = ease((f - 11) / 12)
            x = 0.7 * (1 - k)
            lean, sz = 28 - 18 * k, 0.8 + 0.2 * k
            ctx['dash'] = 0.7 * (1 - k)
    sx = 1 / math.sqrt(sz)                                   # volume kept
    if action == 'dash' and 4 <= f < 11:
        sx = 1.32
    ROOT.location = (x, 0, z)
    ROOT.rotation_euler = (0, math.radians(lean), 0)
    ROOT.scale = (sx, 1, sz)
    return ctx


def lagged(x, frames):
    """The run phase *frames* behind: for parts that follow the body (2 bobs a loop)."""
    return 2 * x['phase'] - 2 * TAU * frames / x['n']


