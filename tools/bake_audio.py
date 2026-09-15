"""Bake the game's synthesised sound effects and music into OGG files.

    python tools/bake_audio.py                 # writes assets/audio/{sfx,music,boot}/*.ogg

The game loads these at start-up instead of synthesising with numpy, which costs
start-up time and is not something the browser build can count on. Synthesis
stays in the game as the fallback when any file is missing: change a sound
there, then run this again. Seeded, so baking twice produces the same audio.
Needs ffmpeg with libvorbis on PATH (or pass --ffmpeg).
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SAMPLE_RATE = 44100


def _write_mono_wav(path, samples):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(samples.astype("<i2").tobytes())


def bake(out_dir, ffmpeg, quality=6):
    import numpy as np

    from phantom.headless import game as g

    pg = g.pygame
    if pg.mixer.get_init() != (SAMPLE_RATE, -16, 2):
        raise SystemExit(f"mixer is {pg.mixer.get_init()}, expected ({SAMPLE_RATE}, -16, 2)")
    np.random.seed(0)
    sounds = g.SoundManager(audio_dir=None)
    boot = g.BootScreen(audio_dir=None)
    if sounds.source != "synthesised" or not boot.sounds:
        raise SystemExit("synthesis failed; nothing baked")

    clips = {f"sfx/{name}": sounds.sounds[name] for name in g.SFX_NAMES}
    clips["music/menu"] = sounds.menu_music
    clips["music/game"] = sounds.game_music
    clips.update({f"boot/{name}": boot.sounds[name] for name in g.BOOT_SOUND_NAMES})

    out = Path(out_dir)
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        for rel, sound in clips.items():
            stereo = pg.sndarray.array(sound)
            if not (stereo[:, 0] == stereo[:, 1]).all():
                raise SystemExit(f"{rel}: channels differ; bake it as stereo instead")
            wav = Path(tmp) / (rel.replace("/", "_") + ".wav")
            _write_mono_wav(wav, stereo[:, 0])
            ogg = out / f"{rel}.ogg"
            ogg.parent.mkdir(parents=True, exist_ok=True)
            # bitexact: no random Ogg stream serial or encoder stamp, so an
            # unchanged sound re-bakes to a byte-identical file (a clean git diff).
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(wav),
                            "-c:a", "libvorbis", "-q:a", str(quality),
                            "-fflags", "+bitexact", "-flags:a", "+bitexact", str(ogg)], check=True)
            size = ogg.stat().st_size
            total += size
            print(f"  {rel:22s} {len(stereo) / SAMPLE_RATE:6.2f} s  {size / 1024:6.1f} KB")
    print(f"baked {len(clips)} clips, {total / 1024:.0f} KB, into {out}")
    return clips


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "assets" / "audio"))
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg"))
    ap.add_argument("--quality", type=int, default=6, help="libvorbis -q:a, 0-10")
    args = ap.parse_args(argv)
    if not args.ffmpeg or not os.path.exists(args.ffmpeg):
        raise SystemExit("ffmpeg not found: install it (winget install Gyan.FFmpeg) or pass --ffmpeg")
    bake(args.out, args.ffmpeg, args.quality)


if __name__ == "__main__":
    _main()
