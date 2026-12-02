"""Rebuild the character sheets in assets/skins from the Blender sources in this folder.

    python tools/skins/bake.py [character ...]        (all of them by default)

Needs Blender 4.5 (set BLENDER to its executable if it is not in the default place).  For each
character: scene.py + motion.py + its characters file are put together into one Blender script,
which models, keyframes and renders it (run 1-32, jump 101-132, dash 201-224) and saves the
.blend; export_game.py re-renders every frame of that with the body's travel taken out; pack_skins.py packs those into the sheet phantom_chase/skins.py reads.

    scene.py         the camera, cel shading, outlines, and part(): a shape parented to the root
    motion.py        rim light, groups, easing, and root_motion(): the body's bob, jump and dash
    chars_hover.py   pulse, pixel, wisp: the floating ones (and the designs cut from them)
    chars_street.py  courier, shade, glide, stomp: legs solved against the street (IK), and volt (cut)
    chars_rigged.py  stride, spray: each one modelled mesh on an armature, weighted, with shape keys
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BLENDER = os.environ.get('BLENDER', r'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe')
SOURCE = {'pulse': 'chars_hover.py', 'pixel': 'chars_hover.py', 'wisp': 'chars_hover.py',
          'courier': 'chars_street.py', 'shade': 'chars_street.py',
          'glide': 'chars_street.py', 'stomp': 'chars_street.py',
          'stride': 'chars_rigged.py', 'spray': 'chars_rigged.py'}


def read(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as f:
        return f.read()


def blender(*args):
    run = subprocess.run([BLENDER, '-b', *args], capture_output=True, text=True)
    if run.returncode != 0 or 'Traceback' in run.stderr:
        sys.exit(run.stdout[-2000:] + run.stderr[-2000:])


def script_for(name):
    """A character's Blender source: a rigged body is built on the street runners' legs (their gait
    and IK), so that file goes in ahead of it."""
    if SOURCE[name] == 'chars_rigged.py':
        return read('chars_street.py') + read('chars_rigged.py')
    return read(SOURCE[name])


def bake(name, work):
    script = os.path.join(work, f'build_{name}.py')
    with open(script, 'w', encoding='utf-8') as f:
        f.write(read('scene.py') + read('motion.py') + script_for(name))
    frames, game = os.path.join(work, 'render', name), os.path.join(work, 'game', name)
    blender('--factory-startup', '-P', script, '--', name, frames)
    blender(os.path.join(frames, name + '.blend'), '-P', os.path.join(HERE, 'export_game.py'), '--', game)


def main(names):
    sys.path.insert(0, HERE)
    import pack_skins
    with tempfile.TemporaryDirectory() as work:
        for name in names:
            print('baking', name, flush=True)
            bake(name, work)
        pack_skins.main(os.path.join(work, 'game'), os.path.join(ROOT, 'assets', 'skins'), names)


if __name__ == '__main__':
    main(sys.argv[1:] or list(SOURCE))
