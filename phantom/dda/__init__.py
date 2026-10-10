"""Dynamic difficulty adjustment: the engine behind Adaptive mode.

``signals``     what a controller may observe about a run, and why hits per minute
``dataset``     early-run features and later-run pressure, for the skill regressor
``skill``       the skill regressor (5.2) and the flow band (5.3)
"""
