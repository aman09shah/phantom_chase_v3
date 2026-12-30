# The chase and the HUNT, side by side

What makes the chase the chase, and where the HUNT stands on each. It picks what is worked on next.
It never decides whether either one is fun: only people playing them do.

**How it is kept**
- Every line is **Same**, **Mirrored** (the same idea from the other side), **Different** (on purpose,
  with the reason) or **Missing**. A gap is closed only when the line says what the player would gain.
- At most 40 lines and 12 numbers. Only the **top three gaps** are worked on at a time.
- `python tools/compare_modes.py` writes the numbers; `--pictures` takes the pictures again.
- A weak spot of the chase is marked as one. The chase is never changed just to match: Aman decides.
- An outside judge plays both and scores first, and reads this afterwards.
- If two rounds of using it change nothing that can be felt in play, it goes.

## The top three gaps now
On 30 Dec, after about twenty rounds of additions, HUNT had a rulebook of its own (clean hits, baits, habits, quarries, an ACE, your own pips),
and the person playing it could not say what was happening, why, or why it ended. All of that is gone. **A line here is now closed by using the
chase's rule, not by adding one.** The findings of those rounds are in this file's history.

Checked first, and it outranks them: **does thinking pay?** How far the droid ran before its last pip went, by scripted player
(`python tools/hunt_curve.py`, 31 Dec with the slower street and the rests in, middle of 9 hunts, less is better):

| | Runs and jumps only | Random mashing | DASH only | SHOOT only | Any button that is lit | Does what the cue says | Reads the droid |
|---|---|---|---|---|---|---|---|
| EASY | 1,450 m | 423 m | 715 m | 504 m | 275 m | 235 m | 164 m |
| NORMAL | 0 of 9 caught | 1,071 m | 3 of 9 caught | 1,329 m | 491 m | 440 m | 349 m |
| HARD | 0 of 9 caught | 1 of 9 caught | 0 of 9 caught | 2 of 9 caught | 642 m | 544 m | 655 m |

Where fewer than five of nine were caught, a hunt was stopped at four minutes.

1. **How often you are stunned**: 6 to 11 times a minute, against 4 to 10 for the Phantom in a chase. Closer than it was, and still to be played.
2. **It may never end for someone who uses one move**: on NORMAL, DASH alone caught it in 3 hunts of 9 inside four minutes, mashing in 6.
   The three who use all seven took 44 to 60 s.
3. **Pressing whatever is lit is nearly as good as reading the droid**: 491 m against 349 m on NORMAL, and no worse on HARD.

## Aman's verdict
| Said | Mode | Where it stands |
|---|---|---|
| 28 Dec: the droid "literally acts like a bot", the hunt is "random stuff happening" | Hunt | Remade on the chase's bodies, speeds and rules |
| 29 Dec: "a good foundation to work with, still far away from being posted as an update" | Hunt | What the list below is for |
| 29 Dec, what felt most unlike the chase: "the non-uniform behavior, the randomness", controls that "didn't really feel like they mattered for long", "random actions with no order" | Hunt | The droid's answers have no dice left in them (line 19) |
| 30 Dec: "why do I get shot out of rage?", "there's no Heli Bomber and Cyber Gun" | Hunt | Lines 15, 18 and 19 said Same because the code was there. **A line is Same only once it has been counted in play**: the numbers below now count it |
| 30 Dec: runs are short, NORMAL "felt like easy", three controls are "boring, repetitive, flat" | Hunt | More armour, a Reversal, and seven moves: "quite an improvement" |
| 31 Dec: "too fast paced suddenly", the Reversal "very abrupt", the cooldowns in boxes at the bottom, its pause and end unlike the chase's | Hunt | Slower street and rests (line 11), a warning and a hold (line 19), the chase's HUD, pause and end card (line 25). **To be played** |
| 30 Dec: "I don't understand anything that's going on", "no uniformity in the rules", no telling why it ends | Hunt | Its own rulebook taken out; every pip, stun and ending is named. **To be played again** |

## Movement and physics
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 1 | The droid's body | `Player`: run, jump, double jump, dash | The same `Player`, held by a bot through a person's keys; it runs off ledges, taps over what is low and jumps your shots, as a person does | Same |
| 2 | The Phantom's body | `ChaserEnemy`, played by the game | The same `ChaserEnemy`, played by you | Same |
| 3 | You run by yourself | Always; HOLDBACK slows you, and it leaps only when you press | The same: jump held for height, once more in the air, forgiven a moment early or late | Same (30 Dec: until then the Phantom leapt walls by itself, about 16 times a minute) |
| 4 | The dash | Fast, through danger, on a cooldown | The droid's own dash, from the press, and its shop's first cooldown | Same |
| 5 | The Phantom's top speed | 3 times its run when it is behind | The same | Same |
| 6 | Staggers | Full length | Six tenths as long, and nothing stuns you again for a second and a half | Different: here it is you who cannot move |
| 7 | The camera | On the droid, near the left | On both, the droid further right, changing pace half as sharply as it did | Different: you need to see what you are chasing |

## Rules
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 8 | What you want | Get as far as you can | Catch it before it gets far | Mirrored |
| 9 | What ends it | The droid's pips run out: six, and what armour is bought | The droid's pips run out: six, and one, three or four of armour on EASY, NORMAL and HARD | Same |
| 10 | Risk that pays | The perfect dash, leaving it late | Going for it while its dash is ready, or waiting for it to be spent | Mirrored, and thinner |
| 11 | It gets harder | New threats, faster street | The same ones for you both; the street gets faster at a quarter, a third or half of the chase's rate. After a pip or a stun there is a rest: the droid only runs, and no gun fires | Different: at the chase's rate the street ran twice as fast by the end of a hunt, with no rest in it |

## The street
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 12 | Coins | Yours to spend | Yours: the droid leaves them, and a hunt pays some more | Same |
| 13 | Power-ups | A choice of routes | The droid's, as in a chase | Same |
| 14 | Walls, pits, spikes, pads | Yours to get past | The same street for both of you, its pads and vents too, and the rubble of a bulkhead it breaks trips you | Same |
| 15 | Laser gates | HOLDBACK on the strip opens them; the Phantom behind is zapped | The same, from about 100 m on; the droid dashes one if you are on its tail | Same, and sooner: a hunt is over before the chase's 300 m |
| 16 | Districts | Five looks, clear street as each begins | The same street and looks | Same |

## Threats
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 17 | The other one's tricks | STEALTH, RAGE, PHASE SHIFT and shots, against you | The same four, yours, each on a button and a clock of its own; PHASE SHIFT is yours to steer | Mirrored |
| 18 | The city's guns | The Cyber Gun, the Heli Bomber and an ambush in each district | The two guns, from about 50 and 145 m, at the droid; a shot it jumps flies on at you. The ambush and the split are yours, for a meter that pips and coins fill | Same, and sooner; the set pieces are mirrored |
| 19 | The other one hits back | The droid's blaster, trap, shield and perfect dash stun the Phantom | They stun you, by fixed rules, its shot aimed first where you can see it, and never in your RAGE, which it answers with its dash. Its Reversal fills with time; near and seen, it gathers itself for half a second, which STEALTH calls off, and the world holds as it turns on you; it gains on you half as fast as on the chase's Phantom, which slips ahead when passed | Same |

## Feel
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 20 | A hit lands | A blast, a blink, thrown back | The same, with a short hold and a gold flash | Mirrored: red is for what you lose, in both |
| 21 | The end of someone | The run stops on you | The droid breaks apart, and it is said what took the last pip | Same |
| 22 | A close call | It misses you by a hair, and you know | IT DASHED CLEAR, the first three times | Mirrored |
| 23 | Being chased, or chasing | It is behind you, often off the screen | It is in front of you nine tenths of the time or more; once past it you ease off until it is ahead again | Different |
| 24 | You know why it went wrong | Not always said | What stunned you is named over your head for as long as it holds you; every pip is said with what took it and how many are left; the card adds both up | Different: **the chase is weaker here** |

## Screen and sound
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 25 | What you are told | Pips, dash, ammo, distance, score, coins | The same HUD: your seven moves where the droid's are, filling as they come back; its pips and its Reversal where the coins are; how far it has run in the middle | Mirrored |
| 26 | The music | Its own in each district | Its own in each district | Same: missing until 29 Dec, found by this sheet |
| 27 | Sounds | Its own for each event | The chase's, none of its own | Missing |

## Coming back
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 28 | What a run earns | Coins, missions, characters | Coins, and a best for each level | Mirrored: no missions |
| 29 | A goal in sight | The next district, your best | Metres to the next rank, your best | Mirrored |
| 30 | Learning it | A tutorial | One page of rules, and in your first two hunts a cue naming the button for the moment | Different: taught as you play; no tutorial |

## In numbers
Lowest to highest of four scripted players in each mode, on NORMAL. Who is playing moves some of these more than
the mode does, so read a difference only where the two ranges do not overlap. "Cannot act" counts the
Phantom's staggers, its own recoil from a hit among them; the droid is never held.

<!-- numbers: written by tools/compare_modes.py -->
| | Chase | Hunt |
|---|---|---|
| Droid's speed, px a frame | 5.7 to 7.1 | 6.2 to 6.8 |
| Phantom's speed, px a frame | 5.6 to 6.9 | 6.6 to 6.9 |
| Usual gap between them, px | 179 to 240 | 129 to 3410 |
| Time both are on the screen | 68% to 79% | 28% to 100% |
| Time the droid is in the air | 34% to 67% | 27% to 32% |
| Droid's dashes a minute | 1 to 12 | 2 to 16 |
| Phantom's hits a minute | 4.2 to 4.7 | 0.9 to 12.5 |
| Phantom staggered by something else, a minute | 4.2 to 10.3 | 6.2 to 10.6 |
| Time the one you play cannot act | 0% | 14% to 18% |
| Walls, spikes, gates and pads a minute | 28 to 35 | 32 to 37 |
| Laser gates, Cyber Gun shots and bombs met, a minute | 1.4 to 2.9 | 12.9 to 15.7 |
| Longest quiet spell between them, seconds | 8 to 13 | 5 to 10 |
<!-- /numbers -->

## In pictures
Each is the first such moment of a scripted run on the same street, the chase on the left. The frames
under it are 4 apart, about a fifteenth of a second.

### Running
| Chase | Hunt |
|---|---|
| ![Running, chase](chase-vs-hunt/running-chase.jpg) | ![Running, hunt](chase-vs-hunt/running-hunt.jpg) |
| ![Running, chase, frames](chase-vs-hunt/running-chase-frames.jpg) | ![Running, hunt, frames](chase-vs-hunt/running-hunt-frames.jpg) |

### A jump
| Chase | Hunt |
|---|---|
| ![A jump, chase](chase-vs-hunt/jump-chase.jpg) | ![A jump, hunt](chase-vs-hunt/jump-hunt.jpg) |
| ![A jump, chase, frames](chase-vs-hunt/jump-chase-frames.jpg) | ![A jump, hunt, frames](chase-vs-hunt/jump-hunt-frames.jpg) |

### A hit
| Chase | Hunt |
|---|---|
| ![A hit, chase](chase-vs-hunt/hit-chase.jpg) | ![A hit, hunt](chase-vs-hunt/hit-hunt.jpg) |
| ![A hit, chase, frames](chase-vs-hunt/hit-chase-frames.jpg) | ![A hit, hunt, frames](chase-vs-hunt/hit-hunt-frames.jpg) |

### A dodge: the droid's perfect dash
| Chase | Hunt |
|---|---|
| ![A dodge: the droid's perfect dash, chase](chase-vs-hunt/dodge-chase.jpg) | ![A dodge: the droid's perfect dash, hunt](chase-vs-hunt/dodge-hunt.jpg) |
| ![A dodge: the droid's perfect dash, chase, frames](chase-vs-hunt/dodge-chase-frames.jpg) | ![A dodge: the droid's perfect dash, hunt, frames](chase-vs-hunt/dodge-hunt-frames.jpg) |

### A trick
| Chase | Hunt |
|---|---|
| ![A trick, chase](chase-vs-hunt/trick-chase.jpg) | ![A trick, hunt](chase-vs-hunt/trick-hunt.jpg) |
| ![A trick, chase, frames](chase-vs-hunt/trick-chase-frames.jpg) | ![A trick, hunt, frames](chase-vs-hunt/trick-hunt-frames.jpg) |

### How it ends
| Chase | Hunt |
|---|---|
| ![How it ends, chase](chase-vs-hunt/end-chase.jpg) | ![How it ends, hunt](chase-vs-hunt/end-hunt.jpg) |
