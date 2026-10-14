"""Training the Hunter: the learned chaser, trained against the scripted players.

    python tools/train_hunter.py --decisions 20000000 --out results/hunter

:mod:`phantom.training.episodes` plays the game with a learning chaser and turns
what happens into transitions; :mod:`phantom.training.dqn` learns from them and
writes the weights the game loads (``phantom_chase/hunter_policy.json``).
"""
