"""Pack export_game.py's frames into the game's skin sheets: one strip per character, run_00..23
then rise, apex, fall, land, dash, each cell at twice the game's size with the road at a fixed point.

    python pack_skins.py <frames_dir> <assets/skins dir> [char ...]
"""
import os
import sys

from PIL import Image

RENDER, ORTHO = 360, 2.9                     # the Blender camera: 360 px across 2.9 units
ORIGIN = (155.17, 304.2)                     # where the root (the road, under the body) renders
UNIT = 38                                    # game px per Blender unit: the droid's height
SS = 2                                       # cells are stored at twice the game's size
CELL = (92 * SS, 90 * SS)
ANCHOR = (49 * SS, 80 * SS)
ORDER = [f'run_{i:02d}' for i in range(24)] + ['rise', 'apex', 'fall', 'land', 'dash']


def cell(path):
    k = UNIT * SS / (RENDER / ORTHO)
    size = round(RENDER * k)
    k = size / RENDER
    img = Image.open(path).convert('RGBA').convert('RGBa').resize((size, size), Image.LANCZOS).convert('RGBA')
    out = Image.new('RGBA', CELL, (0, 0, 0, 0))
    out.alpha_composite(img, (round(ANCHOR[0] - ORIGIN[0] * k), round(ANCHOR[1] - ORIGIN[1] * k)))
    return out


def main(src, dest, chars):
    os.makedirs(dest, exist_ok=True)
    for c in chars or sorted(os.listdir(src)):
        sheet = Image.new('RGBA', (CELL[0] * len(ORDER), CELL[1]), (0, 0, 0, 0))
        for i, name in enumerate(ORDER):
            sheet.alpha_composite(cell(os.path.join(src, c, name + '.png')), (CELL[0] * i, 0))
        sheet.save(os.path.join(dest, c + '.png'), optimize=True)
        print(c, os.path.getsize(os.path.join(dest, c + '.png')) // 1024, 'KB')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
