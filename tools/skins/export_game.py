"""Re-render a character's saved .blend for the game: the body's travel taken out (the game's
physics moves it; the sprite carries only the pose), at the frames the game draws.

    blender -b <char>.blend -P export_game.py -- <out_dir>

Frames written: run_00..31 (the loop), jump_00..31 and dash_00..23, every frame of each: the game
picks the jump's frame from the runner's own vertical speed and steps the dash with its timer.
"""
import os
import sys

import bpy

OUT = sys.argv[sys.argv.index('--') + 1]
JUMP, DASH = 101, 201
RUN_N, JUMP_N, DASH_N = 32, 32, 24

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
frames = ([(f'run_{i:02d}', 1 + i) for i in range(RUN_N)] + [(f'jump_{i:02d}', JUMP + i) for i in range(JUMP_N)]
          + [(f'dash_{i:02d}', DASH + i) for i in range(DASH_N)])
for name, f in frames:
    sc.frame_set(f)
    sc.render.filepath = os.path.join(OUT, name + '.png')
    bpy.ops.render.render(write_still=True)
print('EXPORTED', len(frames))
