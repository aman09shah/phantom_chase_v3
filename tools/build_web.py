"""Assemble the browser build and package it with pygbag.

    python tools/build_web.py              # build/web_src, packaged into build/web_src/build/web
    python tools/build_web.py --serve      # the same, then serve it on http://localhost:8000

Only the game goes in: phantoms_assasin.py, the phantom_chase package, the assets
and a main.py that runs the async main loop. The research code, logs and datasets
stay out, so the download holds the game and nothing else.
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "web_src"

MAIN = '''"""Browser entry point for pygbag: nothing may follow asyncio.run."""

import asyncio

# pygbag sets up only the packages this file imports; it never reads
# phantoms_assasin, so without this line pygame arrives as an empty shell.
import pygame  # noqa: F401

import phantoms_assasin


async def main():
    await phantoms_assasin.Game().run_async()


asyncio.run(main())
'''


def assemble(dest=SRC):
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    shutil.copy2(ROOT / "phantoms_assasin.py", dest / "phantoms_assasin.py")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "phantom_chase", dest / "phantom_chase", ignore=ignore)
    shutil.copytree(ROOT / "assets", dest / "assets", ignore=ignore)
    (dest / "main.py").write_text(MAIN, encoding="utf-8")
    size = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file())
    print(f"assembled {dest} ({size / 1024:.0f} KB of game)")
    return dest


def package(dest=SRC, serve=False):
    cmd = [sys.executable, "-m", "pygbag"]
    if not serve:
        cmd.append("--build")
    cmd.append(str(dest))
    print(" ".join(cmd))
    subprocess.run(cmd, check=True, cwd=dest.parent)


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--serve", action="store_true", help="serve on localhost:8000 after building")
    ap.add_argument("--assemble-only", action="store_true")
    args = ap.parse_args(argv)
    dest = assemble()
    if not args.assemble_only:
        package(dest, serve=args.serve)


if __name__ == "__main__":
    _main()
