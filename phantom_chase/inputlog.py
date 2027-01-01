"""The last seconds of what a run was given and what it did, kept so that dead controls can be explained.

"Stuck, and the controls were not registering" can be the pad, its link, a frame that took too long or the
game, and nothing said which.  Each frame that differs from the one before is noted in memory; a pause, or the
end of the run, writes them to a file on this computer.  Nothing is sent anywhere.
"""
import collections
import datetime

from phantom_chase import paths

FILE = paths.resolve('phantom_chase_input.log')
KEEP_S = 30                     # how far back it goes
KEEP_RUNS = 6                   # how many pauses and ends the file holds
SLOW_S = 0.1                    # a frame that long can hold a whole press
HEAD = '=== '


class InputLog:
    def __init__(self, witness=None):
        """*witness*: what Windows itself says of the pads (winpad.Witness), beside what the game read."""
        self.lines, self.was, self.witness = collections.deque(), None, witness

    def look_again(self):
        """A pad was plugged in: the witness has one more to find."""
        if self.witness is not None:
            self.witness.look()

    def frame(self, now, took, inputs, player, extra=''):
        """One frame of a run: when, how long it took, and what was held and where the droid was after it."""
        held = ','.join(sorted(c for p in inputs.pads() for c in p.held_controls())) or '-'
        sticks = ' '.join('{:+.1f},{:+.1f}'.format(*p.stick('l')) for p in inputs.pads()) or 'no pad'
        if self.witness is not None:
            extra = f"{self.witness.says()} {extra}".rstrip()
        state = (held, sticks, inputs.last_device, player.on_ground, player.jump_count, round(player.vx), extra)
        if state != self.was or took > SLOW_S:
            self.was = state
            self.lines.append((now, f"{took * 1000:4.0f} ms  held {held:24} stick {sticks:12} {inputs.last_device:8}  "
                                    f"x {player.world_x:.0f} y {player.y:.0f} speed {player.vx:.1f} "
                                    f"{'ground' if player.on_ground else 'air   '} jumps {player.jump_count} {extra}"))
        while self.lines and now - self.lines[0][0] > KEEP_S:
            self.lines.popleft()

    def note(self, now, what):
        self.lines.append((now, what))

    def write(self, why):
        """Put it in the file, after the last few; True if there was anything to put."""
        if not self.lines:
            return False
        last = self.lines[-1][0]
        block = HEAD + f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {why}\n" + ''.join(
            f"{t - last:7.2f} s  {line}\n" for t, line in self.lines)
        self.lines.clear()
        self.was = None
        try:
            try:
                with open(FILE, encoding='utf-8') as f:
                    kept = [HEAD + b for b in f.read().split(HEAD)[1:]][-(KEEP_RUNS - 1):]
            except (OSError, UnicodeDecodeError):
                kept = []
            with open(FILE, 'w', encoding='utf-8') as f:
                f.write(''.join(kept) + block)
        except OSError:                         # a read-only folder is no reason to stop
            return False
        return True
