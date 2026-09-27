# Phantom Chase - Complete Game & Technical Summary

> **Purpose of this document:** A practical summary of the game you built and how it works. It keeps the **game, architecture, algorithms, controls, simulation, tooling, determinism, performance, and testing** that matter for understanding/presenting the project, while leaving out the extra research-phase results and claim-by-claim analysis from the original guide.
>
> **Source:** Your uploaded *Phantom Chase - Project Guide* (39 pages). The descriptions below follow the terminology and implementation details documented there.

---

## 1. What Phantom Chase is

**Phantom Chase** is an **endless runner** (a game where the world keeps moving forward and the player survives as long as possible) built as both:

1. a playable 2D action platformer/endless-runner, and
2. a controlled environment in which different enemy **chaser** behaviours can operate under exactly the same game rules.

The player moves through an endlessly generated city while a **Phantom** chases them. The important design idea is that the chase is not just scripted animation: the Phantom can make decisions such as moving, jumping, dashing and shooting.

The current project has three chase modes:

| Mode | How the Phantom behaves |
|---|---|
| **Rookie** | Hand-written rule-based behaviour. The rules directly decide what the chaser should do. |
| **Hunter** | A trained reinforcement-learning chaser. It observes the chase, estimates the value of available actions, and chooses actions from what it has learned. |
| **Adaptive** | A scripted difficulty controller that changes the challenge based on the player's recent performance. |

### Key idea in one sentence

> **The game provides one controlled world; the chaser is the component whose decision-making strategy changes.**

This is why keeping the physics and environment consistent is important: otherwise a change in the game itself could be mistaken for a change in chaser behaviour.

---

## 2. The core gameplay loop

A normal run works roughly like this:

**Start game -> generate the run -> player moves through the city -> hazards/collectibles appear -> Phantom makes decisions -> player survives/gets hit -> score/progression updates -> run continues or ends -> repeat.**

The game starts with an intro/arrival moment, then the world begins moving. The player starts with a jump and the available moves/actions appear during the run.

### Three important distances / moments documented in the guide

The route contains scripted events at increasing distance, including moves such as:

- **Anti-Gravity Boots** - jump/launch event.
- **Phase Dash** - burst of speed/invulnerability.
- **Neural Blaster** - fireball/attack event used against the Phantom.

The exact timings/distances are part of the game's designed progression.

### What the player is managing

The game combines:

- movement and jumping,
- collision with platforms and barriers,
- attacks and defensive abilities,
- hazards,
- collecting coins,
- score/progression,
- district changes, and
- the behaviour of the chasing Phantom.

---

# 3. The three Phantom modes

## 3.1 Rookie - rule-based baseline

**Baseline** means a simple reference implementation used as a comparison point.

Rookie is a **hand-written rule-based controller**. Instead of learning from data, the programmer explicitly defines the conditions under which the Phantom should advance, sprint, jump, dash, shoot, etc.

Think of it as:

> **"If this situation happens, perform this predefined action."**

It is deterministic and easy to inspect, because the rules themselves are visible in code.

---

## 3.2 Hunter - the learned chaser

Hunter is the project's **reinforcement-learning** chaser.

**Reinforcement learning (RL)** = a learning approach where an **agent** learns by interacting with an environment and receiving rewards/penalties instead of being given the correct answer for every situation.

- **Agent** = the decision-making entity. Here, the Phantom is the agent.
- **Environment** = the game world the agent interacts with.
- **State/observation** = the information the agent receives about the current situation.
- **Action** = one thing the agent can choose to do.
- **Reward** = a numerical signal telling the agent whether the outcome was useful or harmful.

Hunter uses **DQN (Deep Q-Network)**.

**DQN** = a neural-network-based version of Q-learning. Instead of keeping one giant table of Q-values, a neural network estimates the value of actions.

The guide documents a network with **two hidden layers of 128 units each**.

### What Hunter sees

The chase observation contains **24 features** describing the current situation, including information such as:

- relative player/chaser position,
- body velocities,
- relative velocity,
- how close the player is,
- player speed,
- distance to the next barrier,
- ability cooldowns,
- stun timer,
- grace-period information,
- grounded state,
- barrier state, and
- ability readiness.

For the Hunter state, the project also includes **3 action-history values**, giving a total of **27 inputs**.

**Feature** = one measurable input given to the model. For example, "distance to the player" is one feature.

### The six-action space

The chaser's decision space contains six discrete actions. In simple terms, the Phantom repeatedly chooses one action from a fixed menu such as moving forward, sprinting, jumping, dashing and using attacks.

**Discrete action space** = the agent must choose one item from a finite list; it cannot output an arbitrary continuous value such as "move 0.63 units per second".

### How a DQN learns

The important mechanism is **Q-learning**.

**Q-value** = the model's estimate of how useful an action is in a given state, including the future reward expected from that action.

At decision time, Hunter:

1. looks at the current observation,
2. feeds it into the network,
3. gets a score/value for each available action,
4. chooses an action using an exploration strategy, and
5. stores the experience so the network can learn from it.

---

## 3.3 Exploration vs exploitation

Hunter uses an **epsilon-greedy** decision rule.

**Epsilon (epsilon, e)** = the probability of trying something exploratory instead of always taking the currently best-known action.

- High epsilon -> more **exploration** (trying different actions).
- Lower epsilon -> more **exploitation** (using the action currently estimated to be best).

The guide also documents **epsilon decay**, meaning epsilon gradually decreases over training.

Example:

> Early in training, the Phantom may deliberately try different actions to discover what works. Later, it increasingly uses the actions that its network already thinks are valuable.

---

# 4. DQN components you need to understand

## Experience replay

**Experience replay** means storing past interactions and training on sampled old experiences rather than learning only from the immediately previous step.

An experience is conceptually:

**state -> action -> reward -> next state**

Why it matters:

> Consecutive game frames are highly similar. Randomly sampling older experiences gives training a more mixed set of situations.

## Target network

The DQN uses a separate **target network**.

**Target network** = a delayed copy of the main network used to produce the learning target. It reduces instability caused by changing the answer you're trying to learn from at the same time as the model itself is changing.

The guide notes that the target network is synced periodically rather than after every single update.

## Bootstrap target

The learning target includes the estimated future value from the next state.

**Bootstrapping** = using the model's current estimate of future value as part of the target it is learning toward.

That is why a Q-learning target is not simply "the reward you got right now"; future value is included too.

## Q-table vs DQN

A **Q-table** stores a separate value for each state-action pair.

A **DQN** uses a neural network to approximate those values.

For a small, fully discrete problem, a table can work. For a richer game state with many combinations of positions, velocities, cooldowns, and flags, explicitly listing every possible state becomes impractical, so the network is used as a function approximator.

---

# 5. The player model

The project also contains a learned **player model**.

Its job is different from Hunter's job.

### Hunter

> Predict: **"What should the Phantom do?"**

### Player model

> Predict: **"What is the player likely to do next?"**

The documented player-model task uses a short recent history of player perception fields and predicts the player's next action.

The action labels are:

- none,
- jump,
- dash,
- shoot.

The guide describes several model families being compared, including one-step models and sequence/recurrent models.

### MLP

One of the model types is an **MLP (Multi-Layer Perceptron)**.

An MLP is a standard feed-forward neural network: information moves from input -> hidden layers -> output without an internal memory state.

**Feed-forward** = the current input is passed through the network to produce an output; the network does not itself keep a hidden sequence history unless that history is explicitly included as input.

### GRU

Another model family is a **GRU (Gated Recurrent Unit)**.

A GRU is a recurrent neural-network architecture that can retain useful information from earlier time steps.

Easy example:

> An MLP can look at the current snapshot. A GRU can also use the recent sequence, such as "the player jumped, then dashed, then approached a barrier." 

### Why model the player?

The Phantom is not only reacting to its own position. The system can also represent the idea that the player's recent behaviour contains information about what they may do next.

---

# 6. Adaptive difficulty controller

The **Adaptive** mode is not the same thing as Hunter.

Adaptive is a scripted controller that changes the difficulty based on how the player is performing.

### Main signal: hit rate

The controller looks at the player's recent **hit rate**.

**Hit rate** = how often the Phantom successfully hits the player over a recent window.

The guide describes:

- a target hit-rate band,
- a rolling recent window,
- an adjustment when performance moves outside the band, and
- limits on how much the target/controller can change at once.

This produces a basic feedback loop:

```text
Player performance
       |
       v
Measure recent hit rate
       |
       v
Compare with target band
       |
       v
Adjust difficulty
       |
       v
Phantom challenge changes
```

**Feedback loop** = a system where the output is measured and then used to adjust the next input/control decision.

---

# 7. Player movement and game-feel systems

The project includes several movement/physics details intended to make the platformer responsive rather than purely mechanical.

## Coyote time

**Coyote time** = a very short grace period after the player has already walked off a platform during which a jump is still accepted.

Example:

> You run off the edge, realize it a split-second late, press jump, and the game still allows the jump.

This makes the controls feel more forgiving.

## Jump buffer

**Jump buffer** = a short window in which a jump press made slightly before landing is remembered and executed as soon as the player becomes grounded.

Example:

> You press jump just before touching the next platform. The game stores the input for a moment, then jumps immediately on landing instead of making you press again.

The project also uses collision and movement handling designed around reliable platform interactions, including AABB-style collision checks and sub-step handling.

**AABB collision** = collision detection using axis-aligned rectangles (rectangles whose sides stay parallel to the x/y axes).

**Sub-step** = splitting one large physics update into smaller pieces so fast-moving objects are less likely to pass through thin geometry.

---

# 8. The world: city, districts, hazards and progression

The game world is a **300 m city** split into five districts in a repeating cycle.

Each district has its own visual identity, landmarks and hazards.

| District | Visual / gameplay identity documented in the guide |
|---|---|
| **Neon Row** | Original mix; billboard/lattice-sign skyline. |
| **The Stacks** | Rooftops and ledges; water tanks and aerials. |
| **The Foundry** | Spikes and underpasses; smoking chimneys. |
| **Skyway** | Gaps in the road; suspension pylons with cables. |
| **Blackout** | Walls in the dark; leaning ruins and window silhouettes. |

### World generation

The game contains a **level/world generator** that creates the scenery and gameplay structures as the run proceeds.

Important point:

> The world is not simply a collection of pre-drawn screenshots. The project draws the scenery, platforms, obstacles, skyline elements and other objects from code/runtime systems.

### Terrain / route rules

The guide describes platform/terrain generation with constraints so the level remains playable. A documented rule is that generated platforms must respect jump reachability; the world is allowed to become harder while still maintaining a valid route.

---

# 9. Hazards, combat and collectibles

## Main hazards

- **Cyber Gun** - a ranged threat that charges and fires at a player who has gone idle.
- **Heli Bomber** - drops bombs with a warning/target marker before impact.
- District-specific environment hazards also appear as part of the route.

## Health

The player has **six health pips**.

Each hit removes a pip, and the system provides a quick visual health count. Reinforced Armor can increase the available health.

## Progression

The guide documents progression systems including:

- score,
- coins,
- shop upgrades,
- rewards,
- daily runs,
- ghost runs, and
- missions.

### Score / coin logic

Score is awarded with distance/progression and coins can be collected during runs. The shop can provide movement and utility upgrades such as armor, tokens, a coin magnet, score multiplier and similar progression items documented in the guide.

**Progression system** = mechanics that make later runs/upgrades different from an unmodified starting run.

---

# 10. Daily runs, ghosts and missions

### Daily Run

A daily run uses one seeded level and the same set of moves for everyone for that day.

**Seed** = a starting number used by a pseudo-random generator so that the same random choices can be recreated later.

### Ghosts

A **ghost run** is a previously recorded run that can be replayed as an on-screen reference/opponent.

### Missions

The game can activate several missions at once. They include one-run objectives or running totals, and finishing one pays XP/coins and raises the next mission.

---

# 11. Why the simulation is separated from rendering

One of the most important engineering decisions in the project is the **headless simulation**.

**Headless** = running the game logic without opening a visible game window and without spending time drawing the scene.

The normal game loop has to:

1. update the world/physics,
2. decide actions,
3. draw the scene,
4. play/process audio, and
5. repeat at the target frame rate.

For large numbers of automated runs, drawing every frame is wasted work. So the project can run the same simulation/physics without rendering.

### Fixed simulation clock

The game simulation is locked to **60 steps per second**.

That gives a frame/step budget of about **16.7 ms per step**.

This matters because the headless simulator and the visible game are intended to use the **same underlying game physics** instead of creating a second simplified set of rules for experiments.

**Simulation** = advancing the game's internal state (positions, velocities, collisions, actions, rewards, etc.) over time.

**Rendering** = turning that state into visible pixels on screen.

Separating the two means the same gameplay state can be simulated quickly without paying the graphics cost.

---

# 12. The code architecture

The guide describes four main code areas that hold the project together.

## 12.1 `phantons_assassin.py`

A large single-file game layer containing the game's main behaviour and classes.

This layer holds systems such as:

- game state,
- player,
- Phantom/chaser logic,
- player character behaviour,
- world generation,
- districts,
- hazards,
- scoring/progression,
- menus/HUD,
- save/input/sound logic, and
- the actual drawing/game loop.

## 12.2 `phantom_chase/`

The game's modular support layer. The guide lists modules for areas such as:

- frame/render infrastructure,
- caching,
- sprites,
- skyline/district visuals,
- animation,
- audio,
- Hunter,
- input/observation handling,
- gameplay utilities, and
- tests/support code.

**Module** = a separate source-code unit responsible for one part of the system.

The point of the split is to keep the reusable logic, model/harness code, and presentation/game code separate enough that each can be tested and changed without rewriting everything.

## 12.3 `phantom_obs/`

This is the experiment/simulation harness.

A **harness** = the surrounding software that runs controlled experiments or simulations and records what happened.

It contains components for:

- environment setup,
- agents/controllers,
- player models,
- dynamic difficulty,
- evaluation utilities,
- statistics,
- reporting,
- replay/reproduction, and
- seeding.

This is not the visible game itself; it is the machinery used to run the game logic in a controlled way.

## 12.4 `tools/`

Development and debugging tools used to inspect or package the project, such as:

- frame/render cost measurement,
- drawing/performance inspection,
- capturing frames,
- comparing consecutive frames,
- simulating a player's first-hour experience,
- audio generation,
- exporting Hunter checkpoints, and
- building a test package/installer.

**Checkpoint** = a saved copy of model parameters at a particular training point, so the trained model can be loaded later.

---

# 13. Important technical design: fixed-resolution coordinate system

The game uses a **fixed 1280 x 720 coordinate system** internally.

That means game logic is written against a stable virtual canvas instead of changing its physics based on the player's actual display resolution.

The visible screen is then used as the final rendering surface.

### Why this helps

Suppose the player is at `x = 500` in the game world.

That value means the same thing every run because the simulation uses the same coordinate system. The display can then scale the finished scene to the actual window/screen.

This separates:

- **game coordinates** -> stable physics/logic
- **screen pixels** -> final presentation

---

# 14. Determinism and reproducibility

This is another major engineering feature of the project.

**Deterministic** = given the same initial conditions and seed, the program produces the same sequence of results.

The guide says the project isolates randomness by subsystem, rather than letting everything draw from one uncontrolled random stream.

The important idea is:

```text
Same seed + same initial state
             |
             v
      Same random choices
             |
             v
       Same game run
```

The visual effects also use a separate random stream so a rendering change does not accidentally change gameplay randomness.

The simulation does not use the real wall clock to decide the game's progression.

### Why this matters

Without determinism, you can rerun the same seed and still get a different route, different obstacles or different decisions, making debugging very difficult.

With determinism, a bug or strange behaviour can be replayed from the same starting conditions.

---

# 15. Reproducibility as a command

The project includes a reproduction workflow that can rebuild results from committed logs and validate the generated tables/figures against what was recorded.

A key principle from the guide is:

> **The data-producing command should be repeatable, rather than manually typing numbers into a report.**

The guide also provides a direct determinism check by running the same seeded episode twice and asserting that the outputs match.

---

# 16. Procedural visuals and audio

## Procedural generation

**Procedural** = generated by rules/code rather than hand-placing every visual element.

The guide states that the repository contains no traditional image-file dependency for the main world presentation. Instead, sprites/buildings/skyline elements/particles are generated or drawn from code during execution.

### Why use procedural generation here?

- keeps runs lightweight,
- makes the world easy to regenerate from a seed,
- allows many visual variations,
- supports reproducible runs, and
- avoids a large collection of manually edited scene images.

## Audio

The project also uses runtime/synthesized audio rather than depending entirely on a large collection of recorded assets.

**Synthesized audio** = sound produced from generated waveforms/instructions instead of simply playing a pre-recorded sound file.

The guide describes NumPy-based synthesis and generated sound/music assets.

---

# 17. Rendering and performance

The target is **60 FPS**.

At 60 frames per second, each frame has roughly **16.7 ms** available.

The project therefore treats rendering cost as a budget.

Documented performance techniques include:

- caching fonts,
- caching text,
- caching slow-to-create surfaces,
- building/reusing scene pieces rather than redrawing expensive objects from scratch unnecessarily,
- separating rendering from simulation, and
- measuring individual screen/render stages.

**Caching** = storing something expensive that has already been computed so it can be reused instead of recomputed.

Example:

> If the same district sign texture is drawn hundreds of times, recreating the expensive surface every frame would waste time. A cached surface can be reused.

---

# 18. The test suite

The guide documents a large automated test suite with **874 tests across 59 files**.

The tests are grouped around areas such as:

- world/levels/gameplay and playability,
- simulation/determinism and related infrastructure,
- the game shell/UI/modes/missions/daily run/ghost functionality, and
- art, sound, rendering and visual rules.

### What automated tests mean here

An **automated test** is a programmatic check that runs without a human manually inspecting every case.

Examples of useful checks for this project include:

- a generated platform is reachable,
- the same seed reproduces the same run,
- a collision behaves correctly,
- a mode loads properly,
- a game command produces expected output, and
- the render/audio pipeline does not break.

The test suite is therefore part of the engineering of the game, not just an afterthought.

---

# 19. The most important tools/commands to know

The guide's command appendix includes workflows for running the game, rebuilding logged outputs, running the runner, generating the demo, and using development tools.

### Run the game

```bash
python phantons_assassin.py
```

### Install project dependencies

```bash
pip install -r requirements.txt
```

### Run the simulation/reproduction utilities

The project includes `python -m ...` module commands for reproducibility, running policies, generating the demo, and exporting/saving model-related outputs. The exact switches are documented in the guide's command appendix.

### Development tools

Representative tools include scripts for:

```text
measuring draw time
capturing frames
comparing consecutive frames
simulating player feel
synthesizing audio
exporting Hunter checkpoints
building a package/tester
```

The exact filenames and options are listed in the project's command appendix.

---

# 20. Key terminology, explained in context

Rather than treating these as a detached glossary, here is the mental model they belong to:

### Agent
The entity making decisions. In your RL setup, the **Phantom is the agent**.

### Environment
The world the agent acts inside. Here, the **game simulation is the environment**.

### Observation / state
The information presented to the agent at a given moment, such as positions, velocities, distance and cooldowns.

### Feature
One individual input value, such as "distance to player".

### Action
A choice made by the agent, such as jump or dash.

### Reward
A numerical signal describing whether the recent behaviour was useful.

### Policy
The rule used to choose actions from observations.

**Policy** = basically, "given what I see right now, what should I do?"

### Q-value
The estimated long-term usefulness of taking a particular action in a particular state.

### Q-learning
A reinforcement-learning method that learns action values.

### DQN
A Q-learning system where a neural network estimates Q-values instead of storing them only in a table.

### Neural network
A layered mathematical model that transforms inputs into outputs using learned weights.

### MLP
A feed-forward neural network with one or more hidden layers.

### GRU
A recurrent neural network that can keep useful information from earlier time steps.

### Hyperparameter
A training setting chosen by the developer rather than learned directly from the data, such as learning rate, discount factor or network size.

### Learning rate (alpha)
How strongly the network/model changes when it learns from an update.

### Discount factor (gamma)
How much future reward matters relative to immediate reward.

### Epsilon
The exploration probability in an epsilon-greedy policy.

### Epsilon decay
Gradually lowering epsilon as training progresses so behaviour shifts from more exploration toward more exploitation.

### Experience replay
A memory of previous interactions sampled for training.

### Target network
A delayed copy of the DQN used to calculate a more stable learning target.

### Baseline
A simpler reference method used to show what a more complex method is doing relative to a known starting point. In the game, **Rookie is the rule-based baseline**.

### Ablation
Removing one component to see how much it contributes.

### Bootstrap
Using an estimate of future value as part of the current learning target.

### Determinism
Same starting conditions/seed -> same run.

### Reproducibility
Being able to rerun the process and recover the same outputs.

### Headless
Game logic runs without drawing the visible window.

### Procedural generation
Game content is created from code/rules during the run.

### Feedback loop
Measure the outcome, then use that measurement to change the next control decision. This is the core idea behind Adaptive difficulty.

### Frame budget
The maximum time available to finish one frame. At 60 FPS, it is about 16.7 ms.

---

# 21. What is actually happening inside one Hunter decision?

This is the easiest way to understand the whole AI/game connection.

```text
                 GAME SIMULATION
                       |
                       v
        +-----------------------------+
        | Observe current situation   |
        | position, velocity,         |
        | distance, cooldowns, etc.   |
        +-----------------------------+
                       |
                       v
                 27 input values
                       |
                       v
                  DQN / Neural Net
                       |
                       v
             Q-value for each action
                       |
                       v
              Epsilon-greedy choice
                 /              \
             explore           exploit
          try another        choose the best
             action          known action
                 \              /
                  +------------+
                       |
                       v
               Phantom acts
                       |
                       v
                 Game updates
                       |
                       v
                  Reward + next
                     state
                       |
                       v
             Experience replay
                       |
                       v
                  DQN learns
```

The important distinction is:

> **The game does not ask the network to draw the game or control every pixel. The network is used for the decision-making part of the Phantom.**

---

# 22. How the current build fits together

A useful mental architecture is:

```text
                       PHANTOM CHASE
                              |
              +---------------+---------------+
              |                               |
          GAME LAYER                     SIMULATION/
       visible playable game               AI HARNESS
              |                               |
      +-------+--------+              +-------+-------+
      |                |              |       |       |
   Player          World/Physics   Rookie  Hunter  Adaptive
      |                |                      |
      +-------+--------+                      |
              |                         Player Model
              v                               |
         Rendering/Audio                  Training/
              |                          evaluation tools
              v                               |
          60 FPS UI                     Logs/results
```

In plain English:

- **Game layer** makes the actual game.
- **Physics/world systems** decide what physically happens.
- **Rookie/Hunter/Adaptive** decide how the Phantom behaves.
- **Player model** estimates the player's next move.
- **Simulation harness** can run the same underlying environment without the graphics overhead.
- **Tools/tests/reproduction** make the system inspectable and repeatable.

---

# 23. What changed in the improved/current version

The project guide describes an earlier learning-enemy setup that had important weaknesses, then lays out the more controlled/current architecture.

The important engineering changes to understand are:

### 1. Chasing became a defined six-action decision problem
Instead of an ad-hoc learning enemy, the Phantom now operates in a clear action space.

### 2. Player behaviour became explicitly represented
A player model is trained separately so the system can reason about likely next player actions.

### 3. Hunter uses a proper DQN structure
The learned chaser uses neural-network Q-value approximation, experience replay, a target network and epsilon-based exploration.

### 4. Adaptive difficulty became a separate controller
The difficulty-adjustment logic is separated from the learned Hunter rather than being mixed into the same mechanism.

### 5. Simulation and rendering were separated
The same game logic can be run headlessly, making large numbers of runs practical without rendering every frame.

### 6. Determinism was treated as a core requirement
Randomness is controlled with seeds/subsystem separation so runs can be reproduced.

### 7. Automated checks became part of the project structure
The game includes a substantial test suite covering gameplay, reproducibility, presentation and support systems.

---

# 24. What you should be able to explain in a viva/presentation

## Game

**Q: What is Phantom Chase?**

A: It is an endless 2D runner/platformer in which the player is chased by a Phantom. The Phantom can operate using a rule-based controller, a learned DQN controller, or an adaptive difficulty controller.

## AI

**Q: Why Q-learning/DQN?**

A: The Phantom has to repeatedly choose actions based on the current game situation. Q-learning gives a way to learn the value of those actions, and DQN lets a neural network approximate those values for a richer state space.

## Exploration

**Q: What controls exploration vs exploitation?**

A: Epsilon in the epsilon-greedy policy. Higher epsilon means more exploration; lower epsilon means more exploitation.

## Hunter input

**Q: What does Hunter observe?**

A: The documented state contains chase features describing relative positions, velocities, closure, player speed, barrier distance, cooldowns, grounded/ability status, plus three action-history values for the 27-input Hunter state.

## Adaptive

**Q: How does Adaptive work?**

A: It measures recent player hit rate and adjusts the difficulty target/controller when performance leaves the desired band.

## Player model

**Q: What does the player model do?**

A: It predicts the player's next action, with labels such as none, jump, dash and shoot, so player behaviour can be represented explicitly.

## Performance

**Q: Why headless simulation?**

A: Rendering is expensive and unnecessary when running many automated game steps. Headless mode keeps the same game simulation while skipping drawing.

## Determinism

**Q: Why are seeds important?**

A: They make procedural choices reproducible. The same seed and initial state can recreate the same run, which is essential for debugging and repeatable testing.

## Physics/game feel

**Q: What are coyote time and jump buffering?**

A: Coyote time lets a player jump for a tiny period after leaving an edge; jump buffering remembers a jump pressed just before landing and triggers it when the player lands.

---

# 25. The project in one complete explanation

**Phantom Chase is a deterministic 2D endless-runner/platformer built around a fixed 1280 x 720 game coordinate system and a 60-step-per-second simulation. The player runs through a procedurally generated multi-district city while a Phantom chooses from a fixed action space. The Phantom can be a hand-written Rookie controller, a DQN-based Hunter learned through reinforcement learning, or an Adaptive controller that adjusts difficulty from the player's recent performance. Hunter receives a compact observation of the chase, uses a neural network to estimate Q-values for the available actions, balances exploration and exploitation with epsilon-greedy behaviour, and learns using experience replay plus a target network. A separate player model predicts likely player actions. The project separates simulation from rendering so the same game logic can run headlessly, uses deterministic seeding for reproducibility, generates much of the world/audio procedurally, and includes extensive automated tests and developer tools for measuring, replaying, validating and packaging the game.**

---

## 26. What NOT to confuse

### Hunter vs Adaptive

**Hunter learns a policy from reinforcement learning.**

**Adaptive follows scripted rules to adjust difficulty from measured player performance.**

### Player model vs Hunter

**Player model predicts the player.**

**Hunter controls the Phantom.**

### Simulation vs rendering

**Simulation updates what is happening.**

**Rendering draws what is happening.**

### Q-learning vs DQN

**Q-learning is the value-learning method.**

**DQN is the neural-network implementation used to approximate those values.**

### MLP vs GRU

**MLP is feed-forward.**

**GRU is recurrent and can carry information across time steps.**

### Determinism vs performance

**Determinism makes runs repeatable.**

**Headless simulation makes many runs fast.**

Both are engineering features, but they solve different problems.

---

## 27. The shortest mental model to remember

```text
PLAYER
  |
  | actions + movement
  v
GAME WORLD / PHYSICS  <---- fixed seed / deterministic simulation
  |
  | observations
  v
PHANTOM
  |
  +--> Rookie   = rules
  +--> Hunter   = DQN / Q-learning
  +--> Adaptive = scripted difficulty control

Separate PLAYER MODEL -> predicts next player action

Separate HEADLESS SIMULATION -> same game logic, no rendering

TOOLS + TESTS + SEEDS -> measure, replay, debug, reproduce
```

That is the structure you need to keep in your head when explaining the project.
