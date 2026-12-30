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
Checked first, and it outranks them: **does thinking pay, and is there more than one good way to play?** No line here asked it, and two
judges found the hunt failed it. Droids taken by scripted players (`python tools/hunt_curve.py`, 30 Dec, once a hunt ended on your health and not on a clock), 6 hunts each, so a figure can move by several droids from one batch to the next:

| | Random mashing | DASH, whatever it wears | SHOOT then DASH, no tricks | The three in turn, never looking | STEALTH then DASH | Reading, baiting and choosing the trick | DASH only when it would land, timed to the frame |
|---|---|---|---|---|---|---|---|
| EASY | 11.5 | 10.0 | | | | **28.5** | |
| NORMAL | 10.2 | 6.8 | 8.8 | 10.5 | 13.5 | 22.3 | **39.0** |
| HARD | 6.7 | 6.5 | | | | **17.7** | |

A NORMAL hunt lasts them 53 s to over 5 minutes, by how well they play; on the clock it was about 90 s for nearly everyone. **SHOOT then DASH is no longer enough**: it was as good
as everything the best player knows (19.5 against 19.6) while a dodged DASH cost only seconds, and is now well under half of it. The first three droids (five on EASY) cannot
hurt you, so nobody's hunt is over before every move has been tried. The answers further down were measured on the clock, and are kept as they were written.

How does someone do who knows the rule and is a little late? The twentieth judge asked, and this table had no such player: it is most people. Pressing DASH at a droid
with no outline, SHOOT at one with, and TRICK whenever it is full, all on what was there a quarter of a second before, takes 10.3 droids on NORMAL (28 hunts); two
presses of DASH in three land, and one in ninety is dodged. What was wrong: a DASH went up after an open droid and never down, and ledges stopped it. It now does both, through the ledges.

Do the words work when a person obeys them? The seventeenth judge asked, and it was the largest gap: NOW was said while the droid was still
dashing away, and a DASH pressed 0.2 to 0.3 s after it missed 20 times of 20. NOW is said now only if a DASH pressed that much later
would still land. In real hunts one pressed 0.3 s after it is a clean hit 80% of the time, from 53%.

Is there something to do between strikes? The same judge timed waits of 9 to 20 s spent trailing. Close behind the droid, on its level and where it sees you, DASH
now comes back twice as fast: worth holding on for, against the shot it takes at who does. The longest wait in a hunt is still 9 to 19 s for the
best scripted player, so this is not closed. Pressing blindly in turn still takes over half of what the best player does on NORMAL.

What stops you, and are you told? The fifteenth judge asked, and it was the largest gap left: apart from your own hits you were staggered
12 to 13 times a minute on NORMAL and nine of those had no word: the droid's shot at you on its tail (3.8), and the rubble of
walls it broke, which you could not see coming (3.3). Then it was six to seven, all said; the twentieth judge counted 10 to 14 for players who press more, which are mostly their own missed moves. The rubble no longer trips you, and on its tail the droid takes
aim for about half a second first: JUMP and the shot goes under you, its blaster spent. (54 minutes, two scripted players.)

Can you read it at speed? The sixteenth judge asked, and no line here had. The droid carried a stack of small words. Now its dash is an outline round
its body, there or not; how it plays is named for two seconds and is then a sign; one thing is said at a time, what to press first; and the
page before a hunt is three buttons and one rule. A droid hit clean was also hidden for the whole freeze of the hit; now it is
struck white and tumbles out ahead, 60 px or more further than it was. Nobody has yet timed how long a newcomer needs to read a droid.

Is one answer enough for every droid? SHOOT then DASH nearly was. A shot now draws each droid's dash out once; after that it jumps it, and only a trick, its
habit or its panic will. A droid with its dash spent that jumps your shot has it start over, as if it had landed.

Is minute two different from minute one? The twelfth judge asked it, and no line here had: a droid took about as long whenever it came.
Now the street runs 5% faster after each quarry, four times over, and the tenth droid is the ACE. Seconds per droid for the best scripted
player on NORMAL (32 hunts), quarries in brackets: 4.5, 7.5, (11.8), 8.2, 10.4, (18.9), 12.0, 12.6, (17.0), then the ACE, 21.5.

Does your own body obey you? The thirteenth judge asked it, and it was the largest gap of all: a DASH that passed its droid turned round
and threw you off the screen, the buttons were lit while you could not act, and a PHASE SHIFT could come up 160 px from its mark. Now a
DASH never turns, no stagger is longer than 0.4 s, buttons are dark in one, a press just before it ends is kept, and a PHASE SHIFT comes up
where its marker said as you pressed, beside spikes too (the fourteenth judge saw it snap 96 px there). The droid is over 800 px ahead 1.3% of the time, from 4.5%.

Does each trick go in and come out in one movement? The fourteenth judge asked: a PHASE SHIFT begun in the air vanished and was under the street
250 px lower one frame later. Now you plunge there over ten frames. STEALTH and RAGE begin with the chase's own wind-up.

Does doing what the screen says teach the game? A cue over the first three droids (five on EASY) now names the button for the
moment, SHOOT and TRICK as well as DASH. Following it, and then doing what it taught, takes 7.0 droids on NORMAL; it was 3.2, below pressing blindly.
A cue left alone now stays up 0.4 s or more (123 of 127 did, with a player who presses nothing); the judge counted 35 of 80 gone in under 0.2 s before, some because their move was made.

What does each move add now? The best scripted player on NORMAL, 32 hunts: 8.8 with everything, 8.1 without SHOOT, 6.9 without TRICK.
Every third droid, the quarry, ignores shots, so that tricks are needed; on HARD the same player takes 7.2, and 6.1 without them.
Before the street sped up: without DASH 2.7 droids, without TRICK 8.0, against
9.6 with everything (48 hunts). SHOOT is the weak one: 10.0 with it and 8.9 without, over 144 hunts. On the faster street it is
back to nothing for that player (8.1 with, 8.2 without, 32 hunts); the twelfth judge's own player lost 1.8 droids without it. The same player on the same level still takes anything from 5 to 14 (eight hunts in ten).

Reading its lights was worth no more than pressing whatever is lit until PHASE SHIFT became yours to steer: pressed blindly it
now lands about one time in fourteen, and brought up with an eye on the droid about one in two. The scripted reader knows exactly when to come up, which flatters it.
Holding nothing takes 1.6 on EASY: the Phantom catches what it runs into there, as in a chase. That is a D.

Does one hunt open like the last? The ninth judge took NORMAL's first droid the same way on 8 seeds of 8: STEALTH at once, then DASH.
No hunt opens with a trick ready now, and habits come in a different order each hunt, from NORMAL's second droid on: the first has only its dash, to learn on.

The fourth column was missing until the sixth judge tried it: DASH when the gold marks light and TRICK whenever it is full took 10.6
droids on NORMAL and beat thinking. The marks now show for the first three droids only, to learn by, and the first five of an EASY hunt.

Is the droid where you can reach it? The eighth judge found it in the air 61 to 65% of the time, against 38 to 43% for most chase
players, and no line here had asked. It jumped at things it had already passed, about 25 times a minute. Now 45%, 69% for the
one that keeps hopping, and a DASH climbs to an open one in the air up to 150 px above you. One on a ledge is out of its reach: That was then: a DASH now goes up or down 200 px, through ledges, and SHOOT is for one higher still.

Does a move work when it is used right? A DASH at a droid with its dash spent pressed while the marks say NOW lands about 85% of the time, and 62% from 60 to 140 px on its level without them: an arrow by its lights now says when it is above or below you. A PHASE SHIFT
is played, not watched: you run under the street, a droid that feels you beneath it bolts, and TRICK again brings you up. What each is for, against a droid whose dash
is lit: SHOOT makes it spend it (and brings one down out of the air), RAGE goes through it, STEALTH hides from it, and PHASE SHIFT scares it out from beneath and comes up once it is spent. SHOOT knocks one off a ledge too.

Can you always move? The fifth judge found you could be stuck between two ledges for the rest of a hunt (4 hunts in 40). Now
not once in 160 hunts: the longest stop was half a second. The chase's Phantom was held for over a second twice in 40 chases.

Do you feel like the Phantom? The eighteenth judge asked, and no line here had: "efficient, not frightening". The chase's own fear is now the droid's: its
heartbeat quickens and the screen's edge burns red as you close in, more with every pip it has lost, and on its last pip it stumbles as it lands. Under
the street your claws cut along the top and your eyes show through. Nobody has yet said whether that frightens anyone.

Is a droid you read right ever refused you? The nineteenth judge asked, and it was the gap no line here had: with the marks gone after the first droids,
its DASHes at a droid with no outline missed 27 times of 70, and one that broke a shield was called a miss and cost 3 s. Now the gold brackets light round every droid when a
DASH pressed a moment later lands, a DASH that breaks a shield is free, ready again and leaves the droid open, and a blinking droid is faded and never gone.
Reading the lights now takes 9.2 droids on NORMAL (24 hunts), from 7.7; pressing in turn without looking is still at 5.5.

Is every button worth having? The best scripted player on NORMAL (18 hunts) takes 14.4 droids with everything, 11.4 without SHOOT, 11.6 without TRICK and 7.1 with neither. SHOOT now has a job
of its own: a droid off its feet cannot jump it, whatever it knows, and comes down with its dash gone. It takes no pip there: SHOOT opens a droid and DASH wears it down.

Can you see yourself when it matters? The twenty-first judge asked, and this sheet said 100% on the screen: it was 99.6%, and the rest was a PHASE SHIFT run far past the droid, once
as LAST CHANCE began. Now you are held near the droid under the street, and off the screen 0.03% of the time, a third of a second at the longest (42 hunts).

Does a wrong move cost enough? The same one on the same droid now costs double. Pressing in turn without looking takes 5.3 droids on NORMAL (18 hunts), 38% of what the best player does.

Does a long wait end? A droid you have not touched for 8 s trips, over it goes, its dash spent, once you are near enough to use it. It is one hit and pays no time: when it did,
waiting for trips and nothing else took 13.4 droids.

1. **The wait between strikes** (10). The longest in a hunt is still 9 to 22 s for scripted players.
2. **Something new arriving** (11, 18). The Cyber Gun and the Heli Bomber come in now; the ambushes do not.
3. **Sounds of its own** (27). The hunt uses the chase's.

## Aman's verdict
| Said | Mode | Where it stands |
|---|---|---|
| 28 Dec: the droid "literally acts like a bot", the hunt is "random stuff happening" | Hunt | Remade on the chase's bodies, speeds and rules |
| 29 Dec: "a good foundation to work with, still far away from being posted as an update" | Hunt | What the list below is for |
| 29 Dec, what felt most unlike the chase: "the non-uniform behavior, the randomness", controls that "didn't really feel like they mattered for long", "random actions with no order" | Hunt | The droid's answers have no dice left in them (line 19). A DASH it could dodge landed 49% of the time and one it could not 75%; now 1% and 80%. Clean hits in a row build up. **To be played again** |

## Movement and physics
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 1 | The droid's body | `Player`: run, jump, double jump, dash | The same `Player`, held by a bot through a person's keys; it runs off ledges, taps over what is low and jumps your shots, as a person does | Same |
| 2 | The Phantom's body | `ChaserEnemy`, played by the game | The same `ChaserEnemy`, played by you | Same |
| 3 | You run by yourself | Always; HOLDBACK slows you, and it leaps only when you press | The same: jump held for height, once more in the air, forgiven a moment early or late | Same (30 Dec: until then the Phantom leapt walls by itself, about 16 times a minute) |
| 4 | The dash | Fast, through danger, on a cooldown | The droid's own dash, from the press; a droid that still has its own dodges it, unless you are right behind it | Mirrored |
| 5 | The Phantom's top speed | 3 times its run when it is behind | 3.8 times | Different: you lose ground with every hit you land, and need it back |
| 6 | Staggers | Full length | Half as long | Different: here it is you who cannot move |
| 7 | The camera | On the droid, near the left | On both, the droid further right, changing pace half as sharply as it did | Different: you need to see what you are chasing |

## Rules
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 8 | What you want | Get as far as you can | Take down as many droids as you can | Mirrored |
| 9 | What ends it | Your pips run out | Your pips run out, as many as the droid has in a chase: a DASH it dodges, its shot, a gate, spikes, a downdraft or a bomb takes one, and nothing does for the first few droids. The ACE and a heal give some back | Same (30 Dec: until then a clock ended it, and there was too little time to try things) |
| 10 | Risk that pays | The perfect dash, leaving it late | The clean hit: two pips, once its dash is spent, or from STEALTH; a third pip from the third, one more for a droid whose dash you drew out, which a shot does once a droid; a shot at a spent one keeps its dash down, whether it lands or is jumped; a DASH at no one ends the run | Mirrored |
| 11 | It gets harder | New threats, faster street | Better droids with more kit, each with its rule said as it arrives; every third a quarry, never fooled by STEALTH, nor by a shot unless it is in the air, and worth double coins; later ones have two habits at once; the tenth the ACE, whose habit changes with every hit; the street 5% faster after each quarry; HARD's all take a pip more; from the second on NORMAL each has a habit (ignores shots, hits back sooner, spends its dash on you coming near, keeps hopping), named as it comes and then a sign over its head, in a different order each hunt; on its last pip any of them panics and spends its dash on you coming near | Mirrored, and thinner: no new threat arrives, only better droids and a faster street |

## The street
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 12 | Coins | Yours to spend | The street's are yours and bring your moves back sooner; you are paid for each droid at the end | Mirrored |
| 13 | Power-ups | A choice of routes | Whoever reaches one first: yours brings every move back | Mirrored |
| 14 | Walls, pits, spikes, pads | Yours to get past | The same street for both of you, its pads and vents too; you climb where you are too wide to hop, and the rubble of a wall the droid breaks does not trip you | Same, but for the rubble: you could not see it coming |
| 15 | Laser gates | HOLDBACK opens them | The same, or DASH through; a third as many | Different: you meet each one after the droid has |
| 16 | Districts | Five looks, clear street as each begins | The same street and looks | Same |

## Threats
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 17 | The other one's tricks | STEALTH, RAGE, PHASE SHIFT and shots, against you | The same four, yours, never the same one twice running: STEALTH fools each droid once, RAGE is shotproof, goes through a shield, loses nothing to a dodge and is good for one hit of two pips, PHASE SHIFT is yours to steer and to end, with where you would come up marked on the street; the screen's edges take the trick's colour, as the chase's go red when it is close | Mirrored |
| 18 | The city's guns | The Cyber Gun, the Heli Bomber and an ambush in each district | The Cyber Gun, from the same district, by one rule: a droid you have not touched for ten seconds is fired at. It dashes through the shot, or loses a pip, never its last. It never hits you. The Heli Bomber from the third district: its bombs are for the droid, and stagger you if you stand in the ring. No ambush | Mirrored: here the city is mostly on your side |
| 19 | The other one hits back | The Phantom catches you | The droid's blaster, trap and perfect dash stagger you, by fixed rules, its tail shot aimed first where you can see it, what it has lit and the habit that changes them named over its head | Mirrored. The chase's Phantom picks its moments with some chance in it, but always winds up first |

## Feel
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 20 | A hit lands | A blast, a blink, thrown back | A short hold, a gold flash and a burst on a clean hit, which throws the droid on; a plain one is white, and throws you back | Mirrored: red is for what you lose, in both |
| 21 | The end of someone | The run stops on you | The droid breaks apart and the next drops in | Mirrored |
| 22 | A close call | It misses you by a hair, and you know | Your DASH lunges at where the droid was, your hands cut the air, you skid in sparks and the pip it cost flashes | Mirrored |
| 23 | Being chased, or chasing | It is behind you, often off the screen | It is in front of you nine tenths of the time or more; once past it you ease off until it is ahead again | Different |
| 24 | You know why it went wrong | Not always said | A few words for every move that fails, and what each hit took, twice each and then no more; a DASH that met no one is called as it passes, by the droid, with its outline left where you passed it | Different: **the chase is weaker here** |

## Screen and sound
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 25 | What you are told | Pips, dash, ammo, distance, score, coins | Pips, droids, three moves; on the droid, an outline while it can dodge, its pips, and signs for how it plays | Different: fewer kinds, but beside the action and not in a corner |
| 26 | The music | Its own in each district | Its own in each district | Same: missing until 29 Dec, found by this sheet |
| 27 | Sounds | Its own for each event | The chase's, none of its own | Missing |

## Coming back
| | Essential | Chase | Hunt | |
|---|---|---|---|---|
| 28 | What a run earns | Coins, missions, characters | Coins for each droid (a quarry double, the ACE four times), a best for each level, and one of each droid to take | Mirrored: no missions |
| 29 | A goal in sight | The next district, your best | Droids to the next rank | Mirrored |
| 30 | Learning it | A tutorial | One page before the first hunt, and a cue on the first three droids, and on the first with each new habit, naming the button for the moment: DASH NOW, obeyed 0.3 s late, lands 84% of the time | Different: taught as you play; no tutorial |

## In numbers
Lowest to highest of four scripted players in each mode, on NORMAL. Who is playing moves some of these more than
the mode does, so read a difference only where the two ranges do not overlap. "Cannot act" counts the
Phantom's staggers, its own recoil from a hit among them; the droid is never held.

<!-- numbers: written by tools/compare_modes.py -->
| | Chase | Hunt |
|---|---|---|
| Droid's speed, px a frame | 5.7 to 7.1 | 6.6 to 7.6 |
| Phantom's speed, px a frame | 5.6 to 6.9 | 7.6 to 8.7 |
| Usual gap between them, px | 179 to 240 | 120 to 192 |
| Time both are on the screen | 68% to 79% | 100% |
| Time the droid is in the air | 34% to 67% | 40% to 48% |
| Droid's dashes a minute | 1 to 12 | 6 to 12 |
| Phantom's hits a minute | 4.2 to 4.7 | 6.3 to 8.5 |
| Phantom staggered by something else, a minute | 4.2 to 10.3 | 5.4 to 14.1 |
| Time the one you play cannot act | 0% | 4% to 10% |
| Fastest camera move, px a frame | 12 to 22 | 22 |
| Walls, spikes, gates and pads a minute | 28 to 35 | 39 to 44 |
| Longest quiet spell between them, seconds | 8 to 13 | 3 to 9 |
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
