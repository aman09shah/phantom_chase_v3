"""The screen the game is laid out on, the fixed simulation rate, and whether it runs in a browser."""

import sys

WIDTH, HEIGHT = 1280, 720   # every screen is laid out at this size; SCALED fits it to the window
FPS = 60                    # the world steps at this rate whatever the display does
WEB = sys.platform == "emscripten"   # a browser tab through pygbag: it cannot close itself
