"""Episode drivers shared by training and by experiments.

One definition of "run an episode and measure it", so a number produced by
``phantom.train`` and the same number produced by ``phantom.experiment`` cannot
quietly disagree.
"""

import statistics

from phantom.agents.tabular import TabularQLearner


def run_training_episode(env, learner, seed):
    """One episode with learning on.  Returns a metrics row."""
    obs = env.reset(seed=seed)
    state = TabularQLearner.discretize(obs)

    total_reward = 0.0
    contacts = 0
    first_contact = None
    pursuit = []
    done = False

    while not done:
        action = learner.act(state, training=True)
        obs, reward, done, info = env.step(action)
        next_state = TabularQLearner.discretize(obs)
        learner.observe(state, action, reward, next_state, done)
        state = next_state

        total_reward += reward
        pursuit.append(info["distance"])
        if info["contacts"]:
            contacts += info["contacts"]
            if first_contact is None:
                first_contact = info["decisions"]

    learner.end_episode()
    return episode_row(env, seed, total_reward, contacts, first_contact, pursuit,
                       epsilon=learner.epsilon, states=len(learner.q_table))


def run_eval_episode(env, controller, seed):
    """One episode with the policy frozen.  Returns a metrics row."""
    obs = env.reset(seed=seed)
    total_reward = 0.0
    contacts = 0
    first_contact = None
    pursuit = []
    done = False

    while not done:
        obs, reward, done, info = env.step(controller.act(obs))
        total_reward += reward
        pursuit.append(info["distance"])
        if info["contacts"]:
            contacts += info["contacts"]
            if first_contact is None:
                first_contact = info["decisions"]

    return episode_row(env, seed, total_reward, contacts, first_contact, pursuit)


def episode_row(env, seed, total_reward, contacts, first_contact, pursuit,
                epsilon=None, states=None):
    """One row of the per-episode metrics log (roadmap 2.1).

    ``decisions_to_first_contact`` is None when the chaser never reached the
    player. That has to stay None rather than becoming the episode length:
    a censored observation quietly recoded as a real one biases the mean
    towards whatever the cap happens to be.
    """
    summary = env.episode_summary()
    # Contacts as a *rate*, not a count.  The raw count saturates: the player
    # has 200 HP and loses 20 per contact, so almost every episode ends at
    # exactly 10 whatever the chaser did, and counts above 10 mean the player
    # was shielded — i.e. a higher count can mean hitting someone invulnerable.
    # Per minute of survival, the number says how hard the chaser pressed.
    minutes = summary["sim_seconds"] / 60.0
    row = {
        "seed": seed,
        "contacts_per_minute": (round(summary["contacts"] / minutes, 3)
                                if minutes > 0 else None),
        "return": round(total_reward, 4),
        "contacts": contacts,
        "decisions_to_first_contact": first_contact,
        "mean_pursuit_distance": round(statistics.fmean(pursuit), 2) if pursuit else None,
        "min_pursuit_distance": round(min(pursuit), 2) if pursuit else None,
        "reached_player": first_contact is not None,
        **summary,
    }
    if epsilon is not None:
        row["epsilon"] = round(epsilon, 5)
    if states is not None:
        row["states_visited"] = states
    return row
