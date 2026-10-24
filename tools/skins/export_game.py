"""Re-render a character's saved .blend for the game: the body's travel taken out (the game's
physics moves it; the sprite carries only the pose), at the frames the game draws.

    blender -b <char>.blend -P export_game.py -- <out_dir>

Frames written: run_00..23 (the loop), rise, apex, fall, land (from the jump), dash.
"""
import os
import sys

import bpy

OUT = sys.argv[sys.argv.index('--') + 1]
JUMP, DASH = 101, 201
PICK = {'rise': JUMP + 8, 'apex': JUMP + 15, 'fall': JUMP + 21, 'land': JUMP + 27, 'dash': DASH + 7}

sc = bpy.context.scene
root = bpy.data.objects['root']
action = root.animation_data.action
try:
    curves = list(action.fcurves)
except AttributeError:
    curves = []
if not curves:
    slot = root.animation_data.action_slot
    curves = list(action.layers[0].strips[0].channelbag(slot).fcurves)
loc = {c.array_index: c for c in curves if c.data_path == 'location'}
rest_z = loc[2].evaluate(JUMP)
for k in loc[2].keyframe_points:                 # the jump's rise and fall: the game's to do
    if JUMP <= k.co[0] < DASH:
        k.co[1] = rest_z
        k.handle_left[1] = k.handle_right[1] = rest_z
for k in loc[0].keyframe_points:                 # the dash's surge forward: the game's too
    if k.co[0] >= DASH:
        k.co[1] = 0.0
        k.handle_left[1] = k.handle_right[1] = 0.0
for c in (loc[0], loc[2]):
    c.update()

os.makedirs(OUT, exist_ok=True)
frames = [(f'run_{i:02d}', 1 + i) for i in range(24)] + list(PICK.items())
for name, f in frames:
    sc.frame_set(f)
    sc.render.filepath = os.path.join(OUT, name + '.png')
    bpy.ops.render.render(write_still=True)
print('EXPORTED', len(frames))
