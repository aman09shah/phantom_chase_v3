"""Pack export_game.py's frames into the game's skin sheets: one sheet per character, a row each for
the run loop, the jump and the dash (skins.ROWS), each cell at twice the game's size with the road
at a fixed point.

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
ROWS = (('run', 32), ('jump', 32), ('dash', 24))           # as phantom_chase/skins.py reads them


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
        cols = max(n for _, n in ROWS)
        sheet = Image.new('RGBA', (CELL[0] * cols, CELL[1] * len(ROWS)), (0, 0, 0, 0))
        for r, (row, n) in enumerate(ROWS):
            for i in range(n):
                sheet.alpha_composite(cell(os.path.join(src, c, f'{row}_{i:02d}.png')), (CELL[0] * i, CELL[1] * r))
        sheet.save(os.path.join(dest, c + '.png'), optimize=True)
        print(c, os.path.getsize(os.path.join(dest, c + '.png')) // 1024, 'KB')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
