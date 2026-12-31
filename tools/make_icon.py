"""Draw the game's icon from the game's own art, and write the files a build needs.

    python tools/make_icon.py

Writes assets/icon.png (256x256, for pygame.display.set_icon) and
assets/icon.ico (16 to 256, for the window, the taskbar, the shortcut and the
installer).  The droid is the real runner sprite drawn at eight times its size,
so the icon is the thing the player looks at for the whole run rather than a
separate drawing that has to be kept in step with it.

Pillow is not needed: an .ico may hold PNGs directly, which pygame can write.
"""

import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from phantom_chase import draw as gfx
from phantom_chase import sprites

VOID = (10, 10, 22)
NEON_CYAN = (0, 255, 255)
NEON_PINK = (255, 0, 128)
BODY = (18, 18, 34)
SIZES = (256, 128, 64, 48, 32, 24, 16)
OUT = ROOT / "assets"


def art(size=256):
    """The icon at one size: the droid mid-stride over a dark tile, with speed behind it."""
    gfx.set_scale(1.0)
    sprites.clear_caches()
    tile = pygame.Surface((size, size), pygame.SRCALPHA)

    # a rounded tile of the night the game is set in, with a neon rim
    pad = max(1, size // 32)
    body = pygame.Rect(pad, pad, size - pad * 2, size - pad * 2)
    radius = max(2, size // 6)
    pygame.draw.rect(tile, VOID, body, border_radius=radius)
    pygame.draw.rect(tile, (0, 90, 110), body, width=max(1, size // 42), border_radius=radius)

    # three streaks of motion, so the icon reads as running even at 16 pixels
    for frac, alpha, length in ((0.42, 130, 0.34), (0.56, 160, 0.50), (0.70, 100, 0.30)):
        streak = pygame.Surface((int(size * length), max(1, size // 20)), pygame.SRCALPHA)
        streak.fill((*NEON_PINK, alpha))
        tile.blit(streak, (int(size * 0.08), int(size * frac)))

    # the runner itself, built big and fitted inside the tile
    gfx.set_scale(max(1.0, size / sprites.RUNNER_H * 0.88))
    sprites.clear_caches()
    runner = sprites.runner_frame(NEON_CYAN, BODY, NEON_PINK, "run", 1)
    pixels = pygame.Surface.get_size(runner)
    tile.blit(runner, ((size - pixels[0]) // 2, (size - pixels[1]) // 2))
    gfx.set_scale(1.0)
    sprites.clear_caches()
    return tile


def write_ico(path, images):
    """An .ico holding one PNG per size (the format every Windows since Vista reads)."""
    blobs = []
    for size, surface in images:
        tmp = path.with_suffix(f".{size}.png")
        pygame.image.save(surface, str(tmp))
        blobs.append((size, tmp.read_bytes()))
        tmp.unlink()
    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries, data = b"", b""
    for size, blob in blobs:
        side = 0 if size >= 256 else size          # 0 means 256 in this format
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
        data += blob
    path.write_bytes(header + entries + data)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    images = [(size, art(size)) for size in SIZES]
    big = dict(images)[256]
    pygame.image.save(big, str(OUT / "icon.png"))
    write_ico(OUT / "icon.ico", images)
    print(f"wrote {OUT / 'icon.png'} and {OUT / 'icon.ico'} "
          f"({', '.join(str(s) for s in SIZES)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
