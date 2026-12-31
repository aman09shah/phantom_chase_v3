"""Rebuild the pictures of the Cyber Gun, the Heli Bomber and its bomb in assets/threats.

    python tools/threats/make.py [gun] [heli] [rotor] [bomb]        (all of them by default)

Needs Blender 4.5 (set BLENDER to its executable if it is not in the default place).  models.py models and renders
each in Blender, with no window; this packs the frames of each into one sheet, a row of them, as threat_art reads them.
"""

import glob
import os
import subprocess
import sys
import tempfile

import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BLENDER = os.environ.get('BLENDER', r'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe')
sys.path.insert(0, ROOT)

from phantom_chase.threat_art import SHEET_SS, SHEETS  # noqa: E402

SAMPLES = 128


def main(names):
    with tempfile.TemporaryDirectory() as work:
        jobs = {name: subprocess.Popen([BLENDER, '--background', '--factory-startup', '-t', '3', '--python-exit-code', '1', '--python',
                                        os.path.join(HERE, 'models.py'), '--', work, name, str(SHEET_SS), str(SAMPLES), '1'],
                                       stdout=subprocess.DEVNULL) for name in names}
        for name, job in jobs.items():
            if job.wait():
                sys.exit(f'Blender could not make the {name}')
        for name in names:
            frames = [pygame.image.load(f) for f in sorted(glob.glob(os.path.join(work, f'{name}_*.png')))]
            w, h, n = SHEETS[name]
            assert [f.get_size() for f in frames] == [(w * SHEET_SS, h * SHEET_SS)] * n, name
            sheet = pygame.Surface((w * SHEET_SS * n, h * SHEET_SS), pygame.SRCALPHA)
            for i, frame in enumerate(frames):
                sheet.blit(frame, (i * w * SHEET_SS, 0))
            out = os.path.join(ROOT, 'assets', 'threats', name + '.png')
            os.makedirs(os.path.dirname(out), exist_ok=True)
            pygame.image.save(sheet, out)
            print(name, n, 'frames', os.path.getsize(out) // 1024, 'KB')


if __name__ == '__main__':
    main(sys.argv[1:] or list(SHEETS))
