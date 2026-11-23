"""Bake the game's synthesised sound effects and music into OGG files.

    python tools/bake_audio.py                 # writes assets/audio/{sfx,music,intro}/*.ogg

The game loads these at start-up instead of synthesising with numpy, which costs
start-up time and pulls in a dependency a packaged build would rather not. Synthesis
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

# How loud each sound effect should be at its loudest 50 ms, in dBFS RMS, by what it
# is for: what lands loudest, what you do next, what you collect, what warns you, and
# the menu quietest.  Measured before this pass the effects spread over 27 dB (the
# dash, a core action, at -30.5; the countdown's GO the loudest thing in the game).
# Short clips are measured this way because loudness in LUFS needs 0.4 s or more.
SFX_TARGET_DB = {
    'damage': -13, 'enemy_hit': -14, 'stun_stack': -14, 'stun_lock': -12, 'perfect': -13, 'explosion': -14, 'death': -13, 'smash': -15,
    'jump': -18, 'double_jump': -18, 'dash': -17, 'shoot': -17, 'land': -24, 'launch': -15,
    'coin': -20, 'powerup': -17, 'level_up': -16, 'purchase': -15,
    'phantom_tell': -16, 'phantom_charge': -16, 'stealth': -18, 'phantom_near': -19, 'heartbeat': -17,
    'click': -22, 'static_click': -26, 'beep_high': -17, 'beep_go': -15,
}
PEAK_CEILING_DB = -1.0


def loudest_rms_db(mono):
    import numpy as np
    win = SAMPLE_RATE // 20
    starts = range(0, max(1, len(mono) - win), win // 2)
    rms = max(float(np.sqrt(np.mean(mono[i:i + win] ** 2))) for i in starts)
    return 20 * np.log10(rms + 1e-9)


def balance(name, mono):
    """Scale a sound effect to its target loudness, never letting its peak pass the ceiling."""
    import numpy as np
    target = SFX_TARGET_DB.get(name)
    if target is None:
        return mono
    gain = 10 ** ((target - loudest_rms_db(mono)) / 20)
    peak = float(np.abs(mono).max()) or 1.0
    gain = min(gain, 10 ** (PEAK_CEILING_DB / 20) / peak)
    return mono * gain


def designed_sfx(pg, sounds):
    """The impacts, redesigned: the synthesised sound with a pyfxr layer over it.

    pyfxr's presets draw from the random module; each is seeded, so baking twice
    gives the same sounds.  Without pyfxr the synthesised ones are kept.
    """
    import random

    import numpy as np
    try:
        import pyfxr
    except ImportError:
        print("  pyfxr not installed: impacts stay as synthesised")
        return {}

    def fx(preset, seed):
        random.seed(seed)
        return np.frombuffer(getattr(pyfxr, preset)().build(), dtype=np.int16).astype(float) / 32768

    def base(name):
        return pg.sndarray.array(sounds.sounds[name])[:, 0].astype(float) / 32768

    def mix(*parts):
        out = np.zeros(max(len(a) for a, _ in parts))
        for a, w in parts:
            out[:len(a)] += a * w
        return out

    return {
        'damage': mix((base('damage'), 0.6), (fx('hurt', 11), 0.9)),         # a crunch under the thump
        'enemy_hit': mix((base('enemy_hit'), 0.5), (fx('laser', 7), 0.8)),   # the stun: a falling zap
        'perfect': mix((fx('powerup', 5), 0.8), (fx('pickup', 3), 0.5)),     # bright, rising, rewarding
    }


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
    if sounds.source != "synthesised":
        raise SystemExit("synthesis failed; nothing baked")

    # Sound effects as mono arrays: the designed impacts in place of their
    # synthesised versions, then every effect balanced to its target loudness
    designed = designed_sfx(pg, sounds)
    clips = {}
    for name in g.SFX_NAMES:
        mono = designed.get(name)
        if mono is None:
            mono = pg.sndarray.array(sounds.sounds[name])[:, 0].astype(float) / 32768
        mono = balance(name, mono)
        pcm = (np.clip(mono, -1, 1) * 32767).astype(np.int16)
        clips[f"sfx/{name}"] = pg.sndarray.make_sound(np.column_stack((pcm, pcm)))
    # The coin's scale and the other takes (audio.SFX_VARIANTS): each as loud as what it varies
    for name, takes in sounds.variants.items():
        for i, take in enumerate(takes[1:], 1):
            mono = balance(name, pg.sndarray.array(take)[:, 0].astype(float) / 32768)
            pcm = (np.clip(mono, -1, 1) * 32767).astype(np.int16)
            clips[f"sfx/{name}_{i}"] = pg.sndarray.make_sound(np.column_stack((pcm, pcm)))
    clips.update({f"music/{name}": sounds.music[name] for name in g.MUSIC_NAMES})
    from phantom_chase import intro_sound
    for name, wave in intro_sound.sounds().items():
        pcm = (np.clip(wave, -1, 1) * 32767).astype(np.int16)
        clips[f"intro/{name}"] = pg.sndarray.make_sound(np.column_stack((pcm, pcm)))

    # Nothing gets baked flat-topped.  Clipping is what made the music burst: a run of
    # samples pinned at the rails is a square wave, and a track that plays under the
    # whole game was doing it 210 times a loop.  Catch it here rather than by ear.
    for rel, sound in clips.items():
        mono = pg.sndarray.array(sound)[:, 0].astype(float) / 32768
        pinned = np.abs(mono) >= 0.999
        runs = int(np.sum(pinned[2:] & pinned[1:-1] & pinned[:-2]))
        if runs:
            raise SystemExit(f"{rel}: clipped -- {runs} samples sit in a flat top at full scale. "
                             f"Give it headroom in the synthesis instead of clamping it.")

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
