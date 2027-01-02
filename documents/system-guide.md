# System guide

How to play. How it is built is in `how-it-is-built.md`.

## Starting

    python -m world_base.view

The first page asks where to go. **Tutorial** hands you skills and gear one after another. **Survival** gives nothing and explains nothing. Each is a
world of its own, and you come back to where you left it. A new one first asks where to begin: see *Six starts*. **Join** and **Host** are for playing with others: see *With others*.

What follows the command skips that page:

| Add | To |
|---|---|
| `--survival` | play survival |
| `--start 3` | begin at another of the six starts, if you are new there. 7 is the valley, in a world of your own |
| `--join 100.64.0.7 --name Joe` | go straight to someone's server. `--password` if it has one |
| `--dev` | be the admin: see *The admin*. The rest of this table with a star needs it |
| `--fresh` * | begin a new world, and yourself with it |
| `--species Human`, `Shelled` or `Avian` * | choose who you are. Your levels stay if you change |
| `--at home`, `cave`, `mine`, `edge`, `corner`, `north`, `south` or `volcano` * | start somewhere else |
| `--throwaway` | play in a world that is not saved |
| `--lag 150` | feel a server 150 ms away, each way |

## Keys

All of these can be changed on the Settings page (Tab).

| Key | Does |
|---|---|
| Mouse | look |
| W A S D | move |
| Shift | run |
| Space | jump. In the air: a slab under your feet, or wings, if your gear has them. See *Unique runes* |
| **Left click** | hold the weapon back, then throw it: see *The sword*. Bow, wand and staves: hold to gather, let go |
| **1 to 0, wheel** | what you hold |
| **Right click, held** | shield, while a hand is free for it. With a moss staff: a cloud that heals |
| **C** | counter. Everything you hold has its own: see *Counters* |
| **E** | hold it on what grows to take it, on an outline to bring what it needs, on water to drink, on bare ground to dig. Doors, chests, beds and work places open |
| **Q** | take what lies in an outline. On a body or a wagon: pull it, or let go |
| **B** | build. **R** turns a piece, the wheel lifts it |
| **R** | when you are not building: set up a totem. Choose which on the page *Yourself* |
| **Backtick** | under Esc. While you build: pieces join what is there, or go anywhere |
| **X, held** | take a piece down. While you build: press it to take away the golden outline, hold it for all of yours near by |
| **Z** | lock a piece, or say a lock its row. On a body: look through it |
| **Left Alt** | do what a unique piece can do |
| **H, held** | let a staff pour |
| **M** | sit and meditate, or get up |
| **Comma** | at a helm: hold course, or let go of it |
| **Period** | throw a charge. Choose which in your bag |
| **Backslash** | the map, and where your navigation orb goes |
| **J** | get into a boat, onto an engine, into a blimp or in with a friend, or off |
| **U** | your condition: food, water, breath, poison, warmth, and what is in the air |
| **G** | call another of your legends, or none |
| **Tab, I, K** | the menus, your bag, crafting |
| Enter or Y | say something to everyone |
| V | see yourself from outside. From within, look down to see your body |
| T | your light, on and off |
| N | sound on or off. The Settings page has it too, and on a desktop with the installer it has two sets of sounds to choose from |
| O | depth in the ground near you and half of the grass, on or off. Off is easier on the graphics card |
| Esc | close what is open. With nothing open: help, and the way out |

These are the admin's:

| Key | Does |
|---|---|
| **/** | type an order |
| F | fly or walk. Flying, Space goes up, Ctrl goes down and Shift is faster |
| P | blast where you look. Hold it and turn the wheel to set the energy |
| L | colour the land by its level of detail |

## The admin

Start with `python -m world_base.view --dev`, press **/** and type. Enter does it, Esc closes, Tab finishes a word,
Up brings back the last line. The first letters of a name are enough.

| Order | Does |
|---|---|
| `help`, `help spawn` | the list, or more about one |
| `reset` | a new world, and a new you. The last one is kept beside it as `before` |
| `anew avian` | only you begin again, as whoever you like |
| `level all 20`, `level wisdom 5` | skip to a level. A skill wakes if it was asleep |
| `unlock` | every quest done and every skill awake |
| `fill`, `give spirit 500` | all bars full, or so much of one |
| `stock iron` | all gear of one tier |
| `stock materials` | 200 of every material. That is twenty tons, so it slows you to a quarter |
| `thing steel sword`, `thing plank 50` | anything there is. `thing magical steel sword` has three empty slots |
| `safe on`, `safe off` | nothing hurts and nothing runs out |
| `guardian wolf`, `guardian dragon` | any beast by name, legends too |
| `drawn ember 40000`, `clicks ember 999999` | how much of a kind is drawn to you, or was ever touched |
| `spawn slime 5 3`, `spawn skeleton` | rabbit, slime, volcanic (the slimes of the volcano), sprite, skeleton, ghoul, bat, shark, wolf, warden, sheep or deer: so many, and how many metres wide. `spawn frost`, `infernal` and `spectral` are the deer of the poles. Those of the night stay for 20 minutes, by day too |
| `thing rare iron coat` | one as the world would make it: rare, unique, legendary or mythic |
| `rune wings`, `rune infinite deflection 127` | a rune by the name of its modifier, and how strong, up to 127. 64 is usual |
| `elite ghoul 14`, `elite bat 20 boss` | one with a name and a level, and with `boss` a very large one |
| `duel swordsman 4`, `duel archer 9` | a skeleton to fence with: swordsman, greatsword, rogue, archer, frost adept, brawler or hammer, rated 1 to 10. It stays by day. Near a start on a server it only fights once you have struck it |
| `duel fallen` | whoever lies nearest gets up as a skeleton, with a copy of the weapon and armour on them. The body stays as it is |
| `pool 5 60` | a pool in front of you, 5 m wide, that overflows in 60 seconds |
| `clear` | no creatures and no pools near you |
| `go giant`, `go cavern`, `go mine`, `go jungle mountains` | a place, or the nearest land of a kind |
| `time dawn`, `time midnight` | go on to the next time it is that late: midnight, dawn, morning, noon, evening, dusk, night. `time dusk` again and again is a night more each time, for whoever wants to see what is out there grow |
| `weather storm 300`, `weather own` | clear, cloudy, rain, storm or toxic, for so many seconds. Own lets the sky go its own way |
| `go lake`, `go great lake`, `go ravine pool`, `go start 3` | water, and the other starts |
| `go 0 500 80` | so many metres east, north and up |

To test how something is *earned*, `anew` first and leave the rest alone.

## Six starts

**The first two face each other over an ocean,** each a few kilometres from its own shore. It is 101 km from one to the other, 83 of them water, with islands on the way: about two hours in a rowing boat, and some minutes in a blimp. On foot it would be more than 200 km round, if there is a way at all. In between there are reefs and kelp. The other four lie on four more of the planet's six faces. All six are on grass. The map shows the planet unfolded, the 120 km round the start you point at,
and how hard that country is: green for anyone, red for level 30 and up. **Nobody is kept out of anywhere.** The levels are only advice.

Except for the first two, the starts are months of running apart, and there are no portals. To play with a friend, begin where they did, or across the water.

**The seventh place is a valley.** It lies by a lake 64 km across, with snow mountains on every side, most of them over 10 km high, and no way out below 11 km. The shore is forest, with trees cleared away where you come in. Grass and its rabbits begin within two kilometres, and the wide meadows are up on the cliff behind you. You can begin there in a world of your own. A server may have it as its only start, and then everybody lives round the lake.

## The land

- **Lakes** lie in the hollows, from ponds to a few kilometres across, more of them where it is wet. Ravines hold pools behind sills of rock. You swim in
  them, and wade out where it is shallow.
- **The great mountains** stand alone, up to 85 km high. You can see one from home. They wear snow up to where the
  weather ends, and above that they are bare. On foot it is a journey of many hours.
- **It gets cold with height,** by 18 degrees a kilometre. From about 700 m up lakes are frozen in the cool lands, and from 1,900 m everywhere. You can walk on them.
- **Jungle and forest** are bumpy, full of bulges and pits. Desert is smooth.
- **Caverns** open beside some of the caves, and are large enough to get lost in. Some have no way out but digging, so bring
  a light (T). Slimes like them.

- **Old mines** run through the great mountains, two galleries deep, with frames, rails and lanterns that somebody left burning. Whoever dug them laid ore and
  gems bare along the way.

## Staying alive

**U** shows all of it. Small gauges in the corner at the bottom right show what needs looking after, and get a red edge when it is urgent.

| | Goes | At the end of it |
|---|---|---|
| **Food** | in 10 days of doing nothing, and two of doing all you can. Cold makes it faster | in survival you lose health |
| **Water** | in half that time: 5 days, down to one. Heat makes it faster, most of all while you work | in survival you lose more |
| **Breath** | in 40 seconds under water, or longer where less than half the air is good: in steam, in bad air, and from about 10 km up | you lose health fast |
| **Poison** | away by itself, 10 points a minute | over half, it hurts |
| **Heat or cold** | toward what the air is like, over a minute or two | over half, it hurts. Before that it slows you: see below |

A day is half an hour of real time. **What you do sets the pace:** every bit of stamina you spend, on whatever, is paid for in food and water.

- **Your days are counted.** The same page shows how much water you took in and lost, and how much food you ate and burnt, today and the day before. Below that is how steadily you have had enough of both, and how good what you ate was.
  Nothing depends on those two yet.
- **Well fed and watered** (over 70), everything you get back from meditating is a quarter more. Under 25 it is less and less. In the tutorial nobody starves, but that still counts.
- **Eat and drink** on the same page, or from your bag. Berries, mushrooms, herbs and **greens** grow: greens are broad leaves close to the ground, and the low tangles red with berries give the most. Rabbits and deer leave **raw meat**: roast it over a **campfire**, or make a stew. Raw, it
  makes you ill. Herbs take poison out.
- **Drink from a lake** with E, which fills every **flask** you carry. The sea is salt. Off a frozen lake a pick breaks **ice**, which is a drink too.
- **You are at ease from 8 to 32 degrees.** Armour keeps warmth in, leather most and cloth next: a full suit of it is good for 16 degrees more. A campfire or magma near by warms you.

### Cold, heat and wounds

**U** says what you have, what it came from and what helps.

| | Comes of | Does | Helps |
|---|---|---|---|
| **Cold** | air of about 2 degrees or less, without warm clothes | nothing for 5 minutes, then you walk a tenth slower, and after 15 minutes two fifths | clothes, a fire, somewhere warm. It goes ten times as fast as it came |
| **Heat** | hot air, a desert at noon | at rest you need up to twice the water, and for work the more the hotter it is | shade, night, water |
| **Bleeding** | a blow that takes a quarter of all your health, from a blade, claws, teeth or a blast. Not one your shield met | up to a quarter of a point of health a second, for a minute and a half | a **bandage**, from 4 plant fibre |
| **Deep wounds** | daggers, arrows, horns and teeth, even light hits. Each adds some seconds of bleeding, up to a minute and a half | the same as bleeding | a bandage |
| **A broken arm** | a crushing blow that takes a quarter of all your health: guardians, large slimes, blasts, a very hard greatsword | swings and draws take half as long again, and swings are a quarter weaker, for ten minutes | a splint |
| **A broken leg** | the same, or a fall of some sixteen metres | you can't run, and walk at half your pace, for ten minutes | a splint |
| **Dazed** | the same, on the head | your view sways, for a minute | sitting down: it goes four times as fast |
| **Concussed** | another one while you are dazed | it sways more, and your hands take a third longer, for four minutes | the same, healing air, or a **red draught**, which takes one level away |
| **Badly concussed** | and one more | your feet are slower too. It doesn't pass by itself | meditate for two minutes, healing air, or a red draught |
| **A sprain** | a fall of some seven metres or more. Water breaks it | you can't run, and walk at 70 percent for five minutes | a **splint**, from 2 sticks and a cord |

**How a weapon spends its force,** of a hundred. The page of a weapon in your bag says it too:

| | Cuts | Gouges | Breaks | Shoves |
|---|---|---|---|---|
| Sword | 75 | 10 | 5 | 10 |
| Greatsword | 60 | 5 | 15 | 20 |
| Daggers | 30 | 65 | | 5 |
| Bow | 15 | 75 | | 10 |
| Fists | 40 | | 30 | 30 |

Magic gives a small push that is always the same. Metal stops cuts best, and only half as much of what goes for the bones. A shield stops the harm and not the shove. After a broken bone or a blow to the head, four seconds pass in which there is no other. If a swaying view makes
you ill, choose *Darkens the edges instead* in the settings.

You make bandages and splints by hand (K), and use them on page U or from the bag. **However much comes together,** wounds, cold, a full bag and a wagon, a quarter of your pace is always left. In the tutorial nobody bleeds to the end.

### What is in the air

Whatever comes at you from outside is an **emission**. It has a **strength**, how hard any of it pushes, and a **density**, how much of it there is where you stand. What it
does each second is both together. So a wisp of boiling steam is harmless, and so is a thick bank of cool fog.

| | Does | Comes from |
|---|---|---|
| **Heat** | burns | steam over boiling water, and magma near by, even without touching it |
| **Toxic** | poisons | toxic rain, and bad air in old mines |
| **Life** | heals, and washes poison out | the moss staff |

### Days, nights and weather

- **A day lasts half an hour.** The sun rises in the east, wherever that is from where you stand, and it is night on the far side of the planet. Nights are a little shorter than days, and colder, most of all where it is dry. **U** shows what time it is.
- **Two moons** light most nights: the Old Moon takes nine days from full to full, the smaller Ember Moon five. Now and then both are dark. Then take a light (T).
- **It rains** more often where the land is wet, in showers of some minutes. Below zero it snows. Rain makes you colder. A roof or a cave keeps all of it off, a tree more than half.
- **Toxic rain** is rare, and doesn't last long. The sky turns green before it falls: that is your time to find a roof. Out in the open it takes two minutes or so to do harm. Herbs take the poison out again.

### Water, and under it

**Ctrl dives,** Space comes up, and under water you swim where you look. Let go, and you drift up slowly. Your breath lasts 40 seconds. Shift is faster, and costs stamina. You cannot come up through ice.

### Bad air in mines

Where sulfur lies bare in the wall of an old mine, a yellow gas hangs in the cut before it. It poisons, and there is nothing in it to breathe. Take the **sulfur** with a pick, holding your breath, and the gas thins out.

**Keep fire away.** Anything that burns within a metre of the gas sets it off: a flame in flight, magma, a campfire, a tree on fire, a creature on fire. The walls keep the force together: the blast runs down the shafts, round corners, and lights whatever other gas it
meets. A wide hall lets it go. **What lit it counts:** a spark burns badly, and a full fireball makes all of it go off more than twice as hard. Close by and without armour that kills. You feel it coming a moment ahead, so a shield, armour and a few
corners between you and it are what saves you.

### Steam

Steam is strongest where it is made. A few metres up it has spread and cooled, and is only fog. A wall keeps the glow of magma off. **Armour keeps part of an emission off,** 3% for every piece
of any kind against heat, and more with the right gems. One gem even drinks what it keeps off, as mana.

## The screen

- **Red bar:** health. A pale strip shows what you just lost.
- **Green bar:** stamina. It turns grey when you are winded.
- **Blue bar:** mana, once Wisdom has woken. While you gather a flame, the pale part is its price.
- **Gold bar:** focus, which comes awake together with mana.
- **Pale green bar, on top:** spirit. It has no end, so it is only as long as what you have.
- Bars grow longer as you grow. The numbers are under Tab.
- **Dot:** where you aim. It turns orange when a swing would meet something.
- **Line:** the way your blade will go. Broad and orange is hard, thin and pale is weak.
- **Ring:** something is about to hit you. It closes in as the blow comes, and turns **green when
  a counter will land**.
- **Top right:** your quests.
- **Title bar:** where you are and which way you face.

## Health and stamina

| | |
|---|---|
| Everything | **comes back only while you meditate** |
| Meditating | after a second, 8 stamina, 3 mana and 2 health a second. Moving, fighting or being hurt gets you up |
| Knocked out | you wake at your bed, or where you first began, with a quarter of your health. For 20 seconds nothing hunts you, unless you raise a hand first. **What you carried lies where you fell:** see below |
| Running | costs 2.5 stamina a second |
| Shield up | costs 1 a second, and more when it is hit |
| Swing | costs 1 to 3, by how hard it is |
| Counter | costs 3. One that lands gives back 6 |
| Winded | at zero stamina you cannot run, swing, block or counter until a quarter is back. A Shelled can still block |

### What you leave behind

**Your body stays where you fell, with everything you carried on it.** That is so in the tutorial too. A mark with the distance shows you the way back.

- **Undoing it takes time.** Hold **E** on the body. A coat takes over three seconds, a helmet or a sword one or two, what is loose in the pockets less than one. **Z** opens a page to choose from. So may anyone else: nothing is ever locked.
- **It can be moved.** **Q** takes hold of a body and lets go of it. You walk at half the pace and cannot run or fight meanwhile. If something guards it, that comes along.
- **It rots.** After an hour it shows, **after five there are only bones,** and after 24 the ground begins to close over them. What was on it goes too: food within an hour, wood, cloth and leather within some hours, bronze to steel in a day or two. Gear lasts as long as it is sturdy.
- **Some things last for good:** stone, ore, glass, gems, crystals, mithril, anything that has 2,400 uses in it when new, and whatever is mythic. So a pile of old bones may be worth a look. Bones with nothing on them are dust after 48 hours.

These are hours of a server that is running.

**Within 100 m of a start you lose nothing.** Fall there, and you wake with all you carried. Nothing new comes to hunt you there either, by night or by day. What you strike still strikes back, and what was after you already stays after you.

**Only mythic pieces stay with you.** In more than half of them lives a spirit, and the bag says of which kind:

- **It guards.** A beast steps out and stands by your body until you are back, or **until the body is bones.** Then it lets go, and what lies there serves whoever comes and takes it. Until then it fights whoever it sees, and only if they beat it are your things free before that. It has only two eyes, looks round slowly, and goes to see when something bursts within 45 m. So friends with fire can draw it away while one comes from behind.
- **It raises you.** You lie where you fell for ten seconds, and get up again with half your health. Your things lie open in a heap beside you all that time, and come off that at once. Then it rests for ten minutes.
- **It sleeps.** Nothing happens.

## Joules

Everything that hurts has a kind of energy and an amount of it. A blade, a claw or an arrow is **force**, and a clean blow with a sword is some 300 J. A flame is **heat**, up to 72 kJ, since most of it goes past you. The tide staff is **cold**. Gas that goes off is **blast**.

- **Metal turns the first joules of every blow aside,** so light ones glance off steel. Of the rest it stops force and blast well, and heat badly.
- **Leather turns nothing aside,** and is far better than metal against heat and cold.
- **A raised shield** turns some more aside, and lets a fifth of the rest through.

The bag (I) shows under *Worn* what comes through of each.

## The sword

1. **Click** where the blade should start. It is held there.
2. **Swipe** the mouse the way it should go. The view turns only half as far, so you keep sight of
   what you swing at.
3. **Click again** to throw it. Or do it in one stroke: press, swipe, let go.

- **Far and fast hits hardest.** Only the swipe is timed, so you can hold the blade and wait.
- **It cuts everything in its way,** in order, a little weaker after each.
- **Go back the other way** within a second for **Flow**: up to three times, each 15% stronger.
  The same way twice, or hitting nothing, starts it over.
- **Two clicks without a swipe** is a stab at one creature.
- **Right click or C** lets go of a held blade.

## Critical hits

Now and then a blow does **twice as much.** Whether it does nobody knows before it is struck. This is for the far end of the game: at first you will hardly see one, and nobody comes to many without looking for them.

**The weapon in your hand is the base.** Bare hands have none, so nothing can be made of them.

| | Of wood | Of mithril | Of resonium or astral-steel |
|---|---|---|---|
| Bare hands | 0.00% | | |
| Sword, greatsword, daggers | 0.30% | 0.50% | 0.66% |
| Bow | 0.20% | 0.40% | 0.56% |
| Wand | 0.00% | 0.20% | 0.36% |
| Staves, and with beads the guardians that strike for you | 0.00% | 0.10% |

All else builds on that number, and it matters how:

1. **Added** goes onto the base itself. There is little of it, a fifth of a percent at a time, and nothing is worth more.
2. **Increased** adds up with every other *increased*, and all of it together counts from the base. Each level of the weapon's skill (Attacking, Ranging, Magics or Meditation) is 1% increased.
3. **More** multiplies what is there by then, each one by itself. So these are the rare ones.

*A mithril sword at 0.50%, with 0.20% added, 250% increased and once 18% more: 0.70 × 3.5 × 1.18 = 2.89%.*

| | Chance |
|---|---|
| level 250, a plain mithril sword | 1.75% |
| the same, all of it rare | about 6% |
| a mythic sword, the rest rare | about 11% |
| everything mythic | about 22% |
| level 1,000, a plain mithril sword | 5.5% |

It never goes past 75%. **How hard** a critical hit is starts at 200%, and has its own *increased* and *more*. It makes everything in the blow larger: force, fire, cold, poison, and what **Power** made of them. What you have, and how it came about, stands under **Yourself** in the menu.

**They do it too.** An ordinary creature hits you that way once in 200 blows or so, more often where the land is hard. The ring glows red and there is a sound when such a blow is on its way, so a counter is worth all the more then.

## Counters

Press **C** just before a blow lands, when the ring turns green. It costs 3 stamina, and one that lands gives back 6. One that meets nothing
leaves you open for a moment.

| In hand | C is | Stays up | Gives back |
|---|---|---|---|
| Sword | a block with the blade | a quarter second | all of it, up to double the blow |
| Wand | a bubble | nearly half a second | five eighths of what a sword would |
| Beads | a ring of beads | a quarter second | half of what a sword would, and half the blow becomes spirit |
| Bow | an arrow into the blow itself | under a fifth of a second | a little more than a sword |
| Daggers | both blades crossed | a fifth of a second | two thirds. It costs least, and you are free again soonest |
| Ember staff | a ring of embers | a little longer than the sword | all of it |
| Tide staff | a wall of water | two fifths of a second | half. It costs nothing |
| Moss staff | bark | nearly half a second, the longest | three eighths, and some becomes spirit |
| Greatsword | the flat of the blade | a sixth of a second, the shortest | nearly twice what a sword would |
| Bare hands | a catch | a fifth of a second | five eighths |

Defending keeps each of them up longer. Beside a pool, with nothing about to hit you, C with the beads takes time off the pool instead.

## Other weapons

In the tutorial, countering once brings the bow, the daggers and the greatsword, and three flames of the wand bring the staves. In survival you hold what you made.

| Weapon | Is |
|---|---|
| Greatsword | twice the blow of a sword, farther, slower, and dearer. It takes both hands |
| Daggers | half the blow, close, and twice as fast. The second one takes the place of the shield |
| Bow | hold for three quarters of a second to bend it all the way. No mana. In survival it needs arrows. **They drop:** bent all the way about 40 cm at 20 m and a metre and a half at 40 m, and four times that if you hardly bend it. So aim higher the farther it is |
| Bare hands | what survival begins with |
| Ember staff | the wand, a quarter harder |
| Tide and moss staff | softer than the wand, and they set nothing alight |

### Pouring

Hold **H** with a staff in hand. It costs 4 mana a time.

- **Tide gives water.** It runs downhill, fills holes, and puts out whatever burns.
- **Ember gives magma.** It creeps and heaps up, burns whoever stands in it, and sets fire to wooden walls, trees and bushes. **Its heat runs out.** You see it go
  dark, and then it is volcanic rock. A deep pool stays hot much longer than a puddle. Three pours from a bronze staff burn about one wall. Stone, glass and volcanic rock
  do not burn. Near home on a hosted server it does not come at all.
- **Moss gives sap,** which sets into blocks of wood where it comes to rest.
- **Water cools magma at once,** and boils. Pour one into the other and you have a bridge, a dam or a wall of volcanic rock.
- **Magma warms water before it touches it.** Within a metre and a half the water begins to steam. Water that was warmed stays warm for minutes. Near the
  boil it seethes and turns white.
- **Steam is a cloud,** and hides what is behind it. How much of it there is depends on the air: over the desert it is soon gone, in the snow it fills a valley. It rises,
  drifts apart, stops at walls and gathers under roofs. Fog on a lake is the same thing: the air there is colder than the water just now, and that passes.
- **To keep the rock,** give it a hole or a frame to fill. A block gives its rock back when you take it down. Thin crust gives nothing.

- **Water freezes** where the air is below zero, from the top down. Ice carries you, can be built on and broken for ice, and is water again when the weather turns.

### The healer

**Right click with a moss staff** lets life out where you look, up to 12 m away, for 5 mana. It is a cloud that heals whoever stands in it for a few seconds and takes poison out of them, friends and foes alike. Magics makes it
stronger, and so does an emerald in the staff.

## The wand

It needs mana, and mana needs Wisdom: **sit with M, and when you are fully rested, stay there** for
half a minute.

- **Hold left click** to gather a flame, up to a second and a half. **Let go** to throw it.
- The longer it gathers, the wider it bursts, the harder it burns and the more it costs: 5 to 20
  mana.
- Fire goes on burning for two seconds. It shrinks slimes instead of splitting them.
- **Slide the mouse while it gathers** and it bends the same way, then comes back to what you aim at
  when you let go. A flick curves it round a corner. A circle makes it loop.

## Totems

Once you have **Wisdom**, **R** sets one up a step ahead of you, when you are not building. It costs 30 mana and stands for ten minutes. You have one at a time, it helps everyone within 8 m, and anyone can break it. Not on the shared ground at a start.

| | |
|---|---|
| **Ward** | takes a fifth off every blow. If you leave at rest beside yours, your shield is half as large again, and it stays for a day |
| **Hearth** | gives back 1 health and 2 stamina a second |
| **Watch** | gives light, and what hunts notices you only from half as far |

## Meditation

Sit with **M**. Everything comes back, and once **all of it is full**, three spirits come. It takes Wisdom to be
found by the first ones.

1. **Point at one and click.** That is the kind you follow now. The world begins to blur, and your cursor
   comes loose.
2. **Click another before the world is gone.** The one you follow is always among them, and there are
   more of them as you go on, up to five.
3. Run out of time and the chain is over. More come after three seconds.

**They come in rounds of ten.** Between rounds you get a breath, and then they are faster. The top right shows how fast.

- **Each spirit in your streak** makes everything 1% faster. A hundred in a row is twice as fast.
- **Each round you win with time to spare** makes the next one faster by a flat step: 25% if you were very quick, less if
  you were not. This stops where you have half as much time again as you take. If you get quicker, so does it.
- There is no top speed. The streak catches everyone in the end. Lose, and half of that speed stays with you as long as you sit.

| Touching | Does |
|---|---|
| **The kind you follow** | builds a streak. A long streak draws that kind up to four times as strongly |
| **Any other kind** | is fine, and you follow that one now. The streak starts over |
| **The one it cannot bear** | costs 8 focus and a tenth of what you have drawn, and your head spins |

| Kind | Looks like | Cannot bear |
|---|---|---|
| Ember | orange, a flame on its head | Tide |
| Tide | blue, fins | Ember |
| Moss | green, two leaves | Gale |
| Gale | pale, wings | Moss |
| Dawn | pink, a crown | Dusk |
| Dusk | violet, horns | Dawn |

**They are awake.** Hold your cursor near one and it jumps aside, up to three times. Come in one quick movement and
it never sees you. Later on they play tricks: two change places, all of them turn round, yours
shrinks, or **the wrong one wears the right colour**. Its shape still tells, and the colour slips. If they laugh,
look twice.

Every touch gives focus, a little spirit, and much more practice in Meditation than sitting does.

**Together it is better.** Everyone sitting within 12 m of someone who touches a spirit is drawn in for ten
seconds. They recover a quarter faster for each spirit in that chain, up to four times as fast, gain a little spirit, and
are called themselves, tired or not, wise or not.

### Guardians

Each touch adds to a sum for that kind, and the sum never fades. You see it under Tab. Now and then, from 100 on,
**one of them stays**. Then its sum starts over. Legends come by a way of their own: see below.

- **When** is luck: often before 1,000, sometimes past 10,000, and never later than 50,000.
- **What** comes depends on the sum. Early it is a beast, later a constellation, late a myth.

| Kind | Beast | Constellation | Myth | Legend | Its gift |
|---|---|---|---|---|---|
| Ember | Rooster | Lion | Phoenix | Dragon | your flames burn harder |
| Tide | Crab | Dolphin | Hippocampus | Leviathan | meditation gives back faster |
| Moss | Goat | Great Bear | World Tortoise | Behemoth | it takes more of each blow |
| Gale | Hare | Eagle | Griffin | Pegasus | running costs less |
| Dawn | Hound | Swan | Unicorn | Qilin | you stir up more spirit |
| Dusk | Raven | Wolf | Nine-Tailed Fox | Cerberus | it bites harder |

- It follows you, takes 12 to 31% of every blow on itself, and goes for whatever you fight, every two seconds.
- It heals while you meditate. **If it dies, it is gone for good.** Being knocked out does not take it from you.
- Up to three can follow at once, but never two that cannot bear each other. One of the same kind only
  comes if it is greater, and takes the other's place.

### Legends

There is one for each kind, and only clicks count for it: every spirit of that kind you ever touched, one by one.

- For you, and for each kind, a number between **1 and 1,000,000** was drawn once. At that many clicks its legend
  comes. Every number is as likely as every other. Nobody can see it, and it never changes.
- **Touching what the kind cannot bear moves the beginning of the range up,** and your number with it: by 1,500, or by
  4,000 if it wore the right colour. **Leaving it alone moves it down again,** by 100 each time, or by 2,300 for one in
  disguise. Below 1 it does not go. Tab shows where it stands.
- **If the beginning reaches the end, that legend turns away,** and someone will look at how you play. That is
  hundreds of wrong touches that were never made good. Someone wrong one time in fourteen never gets there. One in ten, for
  tens of thousands of clicks, can.
- **A legend is bound to you.** It cannot die. If it is beaten it is spent, and back after ten minutes of play. It walks
  beside your other three, whatever their kinds.
- With more than one, **G** chooses which of them walks. They share one strength.

### Spirit

A strength that never stays. Each blow you give, block or take, and each spell, spends an eighth of what you have and is
the better for it: you hit harder, or are hurt less. With 80 spirit the first blow is 40% stronger.
Half of it is gone in three minutes. There is no most, but the more you have the less is added.

## Meeting a blow

| You | What happens |
|---|---|
| **Counter** | you take nothing, and it takes 50 to 100% of its own blow, doubled |
| **Shield** | you take a fifth |
| **Sprint aside as it leaps** | it misses. Walking is too slow. From a big slime, be running before it jumps |
| Nothing | you take all of it |

A counter stays up for a quarter of a second. The closer to the blow, the harder it lands. One
that meets nothing leaves your hands busy for half a second, so do not guess.

**Those with a name aim ahead.** A common one leaps at where you are, so whoever runs on is gone when it lands. One that glows purple leaps about half the way to where you will be, and one that is far larger than it should be nearly all of it. **Running straight on
does not save you from that one.** Turn, stop or run back just as it leaps, or counter. A tight circle does it too, and a wide one doesn't.

## Complete the Counter

The first quest. It is there when you start.

1. **Find a horned rabbit.** They live on grassland and savanna, a few at a time.
2. **Corner it.** It runs when you come within 11 m, and it runs well for about 5 seconds. Then it
   is out of breath, and if you are close it turns on you. Or leave it no way out: a ravine
   wall, a cave, or a pit you dug.
3. **Watch it gather itself.** It draws back, and the ring appears.
4. **Press C when the ring is green.** The horn is strong and the rabbit is not, so one counter is
   enough.

## After that

Quests turn up when they fit. What one brings waits under **Quests** (Tab) until you take it, and says there what it weighs.

| Quest | Do | Brings |
|---|---|---|
| Catch Your Breath | sit with M for five seconds | |
| Be Still | turns up if you stay in meditation past being rested. Stay 30 seconds | **Wisdom** |
| First Flame | throw three flames | |
| Five Spirits | once you have Wisdom, touch five in a row | the beads |
| Clean Water | cleanse a pool | |
| Empty Pockets | find four different things with E | a stone axe and pick |
| Timber | fell a tree | planks |
| A Place to Be | build something | ore and charcoal |
| Fire and Metal | make bronze, and put on armour | draughts and arrows |
| One That Stays | turns up after twenty spirits in a row. Have one of them stay | a guardian |
| Behind the Shield | hold right click through a lunge | |
| No Way Out | corner ten | |
| Read the Horn | counter ten | **Fleeting** |
| After Dark | turns up with the first thing you beat at night: three skeletons, a ghoul, five bats | |
| One With a Name | best one of those that glow purple | |
| Cut Down to Size | turns up when you first cut a slime. Cut them with your sword 20 times, and leave nothing of ten | **Predation** |

## Slimes

They do not come to you. They wait, two to five together, wherever it is dark and wet: caves most of
all, then jungle, swamp, forest and the bottoms of ravines. Never on open grass. They are always
hungry, and jump on whatever comes near, rabbits too.

From home, the nearest ravine is about 3.6 km away and the nearest cave 4.9 km. `--at cave` starts
you at one.

- **They take turns.** Watch the ring, not the pack.
- **Cutting one splits it.** The pieces are smaller, and hit less hard. The smallest just burst.
- **Cutting one that is about to jump stops it.**
- **A counter is worth many cuts.** The bigger the slime, the harder it falls on its own weight.
- **Sprinting gets you away.** Walking does not.

## At night

By day the land is quiet. Once the sun is down, a few others come up, 35 m off or farther. Whatever burns or glows keeps them 24 m away: a campfire, a torch, a lamp. At first light they are gone.

| | It | Mind |
|---|---|---|
| **Skeleton** | fences, with weapons and armour of its own, rated 1 to 10: see below | a blade slips between bones. Blasts and hammers do not |
| **Ghoul** | runs, leaps from 5 m, and drinks: more than half of the harm it does heals it | fire. Counter or block it, or it does not end |
| **Bat** | comes in flocks, half a metre to a metre and a half wide. It circles, swoops, and is off again | the ring tells you when |

**A couple of packs on the first night, and more the longer they are left alone.** The world is counted in squares of 8 km. The first night somebody spends out in one, two packs are there: a skeleton, or two or three bats. Each night brings one more, or two in hard country. Those that nobody fells come again every night, and their packs grow. The longer one is left alone, the likelier somebody with a name leads it.

- **Fell them and they are gone.** Whoever deals with what comes has quiet nights for good.
- **Six packs are too many.** You are told, and word gets round: wolves come four times as often, and **wardens** walk there by night, in twos and threes, in green. They hunt what hunts people, and nothing you do hurts them. Some evenings you hear that they have been, and only two packs are left.
- There are never more than ten, or a few more in hard country, and nights that nobody spends there don't count.

**Skeletons fence.** Seven classes, and ten ratings:

| Rated | | A fair match at about level | Weapon | You see a sword coming for | One blow every | In a row |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Loose Bones | 0 | wooden | 0.9 s | 1.0 s | up to 3 |
| 2 | Conscript | 2 | wooden | 0.8 s | 0.9 s | up to 3 |
| 3 | Footman | 5 | stone | 0.7 s | 0.9 s | up to 4 |
| 4 | Soldier | 9 | bronze | 0.7 s | 0.8 s | up to 4 |
| 5 | Sergeant | 14 | bronze | 0.6 s | 0.8 s | up to 4 |
| 6 | Fencer | 20 | magical iron | 0.6 s | 0.8 s | up to 4 |
| 7 | Veteran | 27 | rare iron | 0.5 s | 0.7 s | up to 5 |
| 8 | Captain | 34 | rare steel | 0.5 s | 0.7 s | up to 5 |
| 9 | Champion | 42 | unique steel | 0.4 s | 0.7 s | up to 5 |
| 10 | Blademaster | 50 | legendary mithril | 0.4 s | 0.6 s | up to 6 |

- They reach exactly as far as their weapon does. A step back is as good as a step aside, but they step after you, and the next blow is on its way. So keep moving, and strike when the row is over.
- They cannot strike and hold their shield up at once. What is up lets less than a fifth of a blow through, from the front only, and each costs them stamina. Without any they stand there bent over for some seconds.
- Hold a weapon back and don't strike, and a good one lowers its shield again after two seconds.
- From Soldier on they may hold their blade out when you run at them. Don't run on.
- Heavy weapons are slower than that and light ones faster. Archers and frost adepts let fly about as often, and back away from you. What they let fly can be dodged, and hits whatever is in its way.

**Red ones are of the embers, pale blue ones of the frost.** They hurt with heat or cold, hardly mind their own kind and mind the other all the more. Most live in deserts, and in the cold and the mountains.

They carry no level. How strong they are follows from the land, just as the map of the planet says: mild on grass, hard in a jungle or on a mountain.

## Cloth, robes and sheep

**Cloth** is made at a loom: 2 out of 3 cotton, 3 out of 2 wool, or 1 out of 6 fibre. **Cotton** grows wild, white tufts on thin stalks, most of it in the savanna and some in grassland.

**Sheep** graze there too, in flocks of three to six. They let you come close. Have a sword, daggers or an axe with you, look at one and **press E**: that gives 2 to 4 wool, more from those of a high level, and it has its wool again after ten minutes. Strike one, and the whole flock runs. A sheep you fell leaves meat, bone, a hide, and only one wool.

| Robes, from the loom | Cloth, and a cord each |
|---|---|
| Hood | 2 |
| Robe | 6 |
| Skirt | 4 |
| Shoes | 2 |

- **Each piece gives 5 % more mana and focus,** so 20 % for all four. That wants Wisdom, like both of those bars.
- They stop less than leather, weigh next to nothing, and keep you nearly as warm. They have the colour of your clothes, see *Looks*.
- They can be magical, and take gems, like any other piece. The loom mends them, with a cloth.

## Deer and wolves

They mean you no harm, and each has a level that fits the land it lives in, everywhere. The higher it is, the tougher they are and the more they leave.

**Deer** go about in small herds and are off as soon as you come within 19 m, sooner once one of them was hit. A bow helps, and so does a friend on the other side.

| Deer | Lives | Leaves, besides meat and bone |
|---|---|---|
| **Earthborn** | in any land | plain hide |
| **Frost** | on the ice of the poles | frost hide, for cold |
| **Spectral** | on the ice | spectral hide, for lightning |
| **Infernal** | on the volcano, seldom on the ice | infernal hide, for fire |

What the last three are good for stands under *Hides with something in them*.

**Wolves** come in packs of 3 to 15, spread wide, most of them around seven, and most often in forests, mountains and cold country. They come to have a look at you, and sit down. **Whatever hunts people, they hunt.** Strike one, and its pack is after you for twenty seconds.

## Those with a name

Now and then one of them **glows purple**. It has a name, a level and a bar over its head, and there is only one of it. Leave, and it is there again another night, near where you last saw it. **Each player it fells makes it a level stronger.** There is no end to that, and the higher the level, the better what it carries. Whoever
beats it finds a magical piece or better on its body, gems and crystals, always.

**What it is good at stands under its name.** The first is always some way of landing critical blows, and at levels 50, 250 and 600 it has one more: harder ones, more health, more harm. The best of them land more than every other blow like that, and never more than 60 in 100.

A few are far larger than they should be: a **great bat**, a **great ghoul**, and in deep water, by day too, a **great shark**. They leave rare gear or better, and one time in ten something mythic.

## The poles

At either end of the world lies ice, 10,000 km across, over sea and land alike, with snow on all of it. **An ocean goes all the way round each**, 1,400 km wide, so nobody walks there. From a start it is some 66,000 km: 66 hours in a blimp at its fastest.

**Something with a name lives on every patch of it,** a hundred metres apart, by day as well as at night, and nothing else does. They begin at **level 250** at the edge and pass 1,000 at the pole. Whoever fells one has that patch to themselves for three hours, and then others have moved in. A light keeps new ones from coming close.

It is 34 degrees below zero. Bring food, fuel for the way back, and somebody to sleep beside.

### Sprites

**Sprites** live on the ice of both poles, and nowhere else. One is a knot of light that hangs in the air, and it fights from afar:

- **Its bolt is announced** like any blow, with a second of warning, and reaches 32 m. Meet it with a counter, or be behind something.
- **What hits, stuns.** For a second you can neither walk, jump nor guard. After that no other bolt stuns you for four seconds.
- **Metal conducts.** An iron coat stops hardly any of it. Leather and cloth do better.

| Kind | Leaves | What else |
|---|---|---|
| Sprite | bottled sprite | |
| Sulfuric | bottled sulfuric sprite | a yellow cloud when it falls, that burns and is bad to breathe |
| Calcite | bottled calcite sprite | cold |
| Thermite | bottled thermite sprite | fire |

You need an **empty flask** on you to keep any of it. What to do with it stands under *Charges*.

## The volcano

One mountain at the north does not freeze. It stands on the ice some 3,000 km from the pole, 40 km from foot to foot, with a lake of magma in its crater. The rock is ash, and warmer the higher you climb. By the lake it burns.

**Volcanic slimes** gather there. They carry a level, beginning around 250, and split like the others, but it takes a great deal more to cut one: at level 400 fourteen times as much. Fire does nothing to them, cold a lot, and what touches you burns.

**What they are made of stays behind:** ore, up to mithril, gems and crystals. The larger, the more.

**Pools** lie on the slopes as well, some of water and more of magma. They work like any other, and what comes up has the level of the mountain. Do not wade into the red ones.

## Pools

Wide, shallow water in the same dark, wet places. Monsters climb out of the middle: one, then two,
then three, until its time is up. **Then everything left in it comes at once**, and looks for you. In
a cave, they pour out of the mouth.

- A pool lasts from five minutes to a week, and its time runs while you are away.
- **Teal is young. Purple is close.** You are warned when one near you is about to overflow.
- Felling what comes out keeps the horde down, since whatever is left joins it.

### Cleansing one

Follow **five spirits in a row** and the **beads** are yours. Take them with 3 and stand within 10 m of the
water.

| | Costs | Does |
|---|---|---|
| **Click** | 20 mana, 5 focus | feeds a spirit fire over the pool |
| **C** | 15 focus | takes an eighth of its time away. Waves that would have come then never do, and the horde is smaller for it |

- **The fire has to grow large enough,** and it burns down by half every two minutes. The price doubles with
  every metre: 80 mana for a pool 3 m from middle to edge, 320 at 5 m, 1,280 at 7 m.
- So one monk can clean a small pool. A wide one takes a few, and a few more meditating to
  keep them going.
- **Everyone who fed it learns from it.**

## Gathering and making

**Fields of grass** can be mown: hold E for a bit of fibre, more with a blade in your hand. A swing that meets nothing else cuts it too. It grows again like everything.

**Hold E** on herbs, flax, bushes, mushrooms, branches and loose stones: those only take hands. **A tree wants an axe,** a kapok one of stone or better. **Ore, boulders and the blocks of a cliff want a pick.** Coal, copper, tin, iron and
mithril sit **in the walls of caves**: look in ravines and mountains, where the caves are. Shallow caves are rich, and gems need 25 m of rock overhead. In the open there is only a piece here and there, on mountains, in ravines and by lakes. Any pick will do for coal, copper and tin, stone
or better for iron, bronze or better for mithril. What you take is back after an hour and a half. Creatures leave hide, bone and jelly.

**Under the sea** coral and ore stand on the bed, from 2 m down and more of it the deeper you go. Coral comes off by hand, and gives bone and sometimes stone, a tube sponge fibre. Where there is no reef there is seaweed: seagrass down to 14 m gives fibre, and kelp, in forests from 7 m to 45 m, gives seaweed. Seaweed can be eaten and does not keep for long. More of it lies on beaches, with driftwood that gives wood and sticks without an axe. Look for a place 10 to 15 m deep: that leaves breath to work with.

**K** shows what can be made, and at an anvil or a bench one metal at a time: click the one you want. A recipe turns up once you have held the first thing in it. By hand you make planks, sticks, cord, arrows and wooden gear, axe, pick and shovel among it. A branch or two gives the wood for the first axe.
For the rest, build:

| | For |
|---|---|
| Campfire | roast meat, stew, and warmth |
| Bench | stone gear, bows, staves, bricks, draughts, leather armour |
| Tanning rack | leather, from a hide and 2 fibre. It takes 8 sticks and 3 cord |
| Loom | cloth, canvas, and robes. It takes 6 planks, 4 sticks and 4 cord |
| Furnace | charcoal, metal, and the glass that staves are made round |
| Anvil | everything of metal |

**A furnace has a fire.** It is cold when it stands. Press E on it and lay fuel in: a log of wood burns for 30 seconds, charcoal for 60, coal for 120, and 20 minutes are the most it holds. It burns whether you use it or not, and all that
you smelt takes some of it besides: a bar of copper as much as two logs give, three bars of bronze or one of iron four, mithril eight. Only while it burns does it give light and warmth, and keep away what comes at night. On your land nobody else can use its fire.

**Bronze** is two parts copper to one of tin. **Iron** and **steel** take more skill at the furnace, **mithril** most. Steel wants coal besides, which goes into the metal. Skills grow by doing: woodcutting,
mining, gathering, crafting, smithing, fletching.

**Beyond mithril** come the metals of the deep. Their ores don't lie in the ground yet, so for now only an admin can hand them out.

| | From | Smithing | Worth, of bronze |
|---|---|---|---|
| Darksteel | steel and void dust | 24 | 165% |
| Orthralite | 3 ore | 38 | 250% |
| Instral | 3 ore | 48 | 285% |
| Mistral, 2 bars | instral and mithril | 62 | 330% |
| Orichalcum, 2 bars | orthralite and instral | 62 | 370% |
| Resonium | 4 ore | 85 | 400% |
| Astral-steel | 2 astral and steel | 85 | 400% |

The level is for gear. The bar itself takes a little less. A void crystal makes two of dust, at a bench. Mithril, for comparison, is worth 215%. Whoever you meet carries mithril at best.

**Some of them do more than protect.** This is for a full suit, and each of the four pieces brings a quarter of it:

| | |
|---|---|
| Instral, mistral | shoved 40% less far, 40% less of a blow goes into bones and head, 5% off the energy of every attack. On mistral, modifiers of the void are twice as strong as well |
| Orichalcum | **Magic Diffusion Rating: 10%,** which comes off what a spell does as it hits, and not off what burns on. Mana and focus are 40% smaller |
| Resonium | 12% less loss of health, stamina and magic, whatever takes them |
| Astral-steel | every modifier on the piece is half as strong again, on weapons and tools as well. Armour of it shines faintly, which you see once your own light is out |

**Glass** comes from magma. Make a **crucible** at a furnace, pour magma, and hold E on it: one crucible holds four. Then take it to the furnace. It needs no
fire, since it is hot already. Build with it like anything else: walls, windows, floors and blocks. It breaks easily and does not burn.

**Digging.** In survival a **shovel** goes through soil, which is the first two metres. Under that is rock, which takes a pick. Bare hands scrape soil away slowly, and do nothing to rock. In the tutorial
the tools are lent to you. Deep rock now and then has ore in it, and below 25 m a gem.

**Gear wears out.** The bar under it in your bag shows how much is left: 80 uses in wood, 520 in iron, 1,300 in mithril. Worn out, it does nothing until you mend it, at a bench or an anvil, with one more of
what it is made of.

### Cliffs

Whatever is steeper than 45 degrees is rock in blocks: small ones nearly everywhere, and on them ledges, crags and now and then a giant. All of them give stone, the large ones a lot. They come in clumps, and **three clumps in eight have ore in them,** all of one kind.

### Gems

They glow in the walls of caves and mines, under at least 25 m of rock, and diamonds under 60. Rubies, sapphires and emeralds take a pick of stone, diamonds one of bronze.

**Amber** lies where coal does, and **quartz** in deep rock. Both take a pick of stone.

**Void crystals** lie as deep as diamonds, and are as rare. They take a pick of bronze. They go into no slot: see *Crystals*.

**Now and then a piece comes out magical,** one in five or so, and more often the better you know the craft. It has one to three **slots**. Beside a bench, open your bag, choose the piece and set a gem in it. What
the gem does there shows a moment later, and is never quite the same twice:

| | In a weapon | In armour or a shield | In a tool |
|---|---|---|---|
| **Diamond**, always: *doubles how long it lasts* | harder blows | takes more of a blow | works faster |
| **Ruby** | burns, on top of the blow | keeps heat off, or keeps you warm | keeps you warm |
| **Sapphire** | chills, on top of the blow, and slows creatures | keeps cold off, or keeps you cool | keeps you cool |
| **Emerald** | keeps poison off. In a moss staff: heals more | keeps emissions or poison off, or turns them into mana | keeps poison off |
| **Amber** | 4 to 10% **Power** | 1 to 3% Power, whatever is in your hand. Not in a shield | |
| **Quartz** | 20 to 60% increased chance of a **critical hit** | 8 to 25% increased chance, or critical hits 4 to 12% harder. Not in a shield | |

**Power** makes the base of every kind of harm larger alike: force, fire, cold, and what a spell does. It comes before everything else and multiplies with all of it. It works on blows, arrows, spells, burning, what a counter gives back, and what a guardian bites. Not on magma that you pour, and not on healing.
A gem stays in. Two pieces of a kind: *Use this one first* in the bag says which.

### Hides with something in them

Choose a **frost, spectral or infernal hide** on the Craft page before you make a weapon, a tool or armour, and it is worked into it. The piece is then **far likelier to come out magical,** 40 more of a hundred, three times as likely to be mythic, and has at least one modifier of the hide's kind if there is one it can have.

Or throw them at a piece in the smithy, as you would crystals.

**Lightning** is new in gear: *Crackling* and *Thundering* weapons, and *of the calm* on armour against it. What lightning goes through stands still for not quite half a second, and cannot be held again for three. Sprites do not mind it at all.

### Modifiers

Anything with magic in it may carry modifiers. How they add up is what matters:

- **+4 fire** is added before anything else.
- **Increased** adds up: 20% and 30% increased fire are 50%.
- **More** multiplies, each by itself: 20% more and 30% more are 56%. So these are the rare ones.

| Quality | Prefixes | Suffixes | Unique | Mythical | Worth |
|---|---|---|---|---|---|
| Magical | up to 1 | up to 1 | | | 100% |
| Rare | 2 | 2 | | | 115% |
| Unique | 2 | 2 | 1 | | 125% |
| Legendary | 3 | 3 | up to 1 | | 145% |
| Mythic | 3 | 3 | up to 2 | 1 to 3 | 175% |

The last column is how much the same modifier does there. **Mythical** ones belong to what a piece is for: *more harm*, harm gained again as fire or cold and *more speed* in a blade, *more health* and *less harm of every kind* in armour, and so on.

**Unique** ones do something no number can:

| In | It |
|---|---|
| a sword, a greatsword, daggers | throws a ball of fire with every hard swing, for 4 mana |
| a staff | raises **ghost stairs**. Press **left Alt**: they climb the way you look, or fall, or go straight across, and stand for a minute. Anyone can use them |
| a wand or beads | shines white. Orange when something hungry or a pool is near, red when it is close |
| a bow | lets two more arrows fly beside the first |
| a coat | does not let you fall, once in ten minutes |
| a shield | gives back part of what it blocks |
| boots | carry you over water. Ctrl still dives |

These are only ever found. Others can only be forged: see *Unique runes*.

### Crystals

Now and then what you fell leaves a crystal: skeletons bone, ghouls blood, bats wing, sharks deep, slimes slime and horned rabbits horn. Those of the embers and of the frost leave ember and frost crystals besides, more often than not.

Under **Smithy** in the menu, beside an anvil or a bench, **throw them at a piece of gear, as many and as different as you like.** Each draws modifiers of its kind. The more there are, the better the odds of a higher quality, the more modifiers come at once, and the better they turn out. Ember and frost
together make fire and cold in one blade. Gems, sulfur, coloured glass, ice, bone and hide have a little in them too.

**Void crystals** come out of deep rock and not from creatures. They, and the dust one grinds of them at a bench, draw what hides and what swallows magic:

| | In | What it does |
|---|---|---|
| **Faded** | armour | What lives out there notices you from less far, 60% at most. Once it is after you that is no help any more, and wolves go by your scent |
| **Hollow** | a sword, a greatsword, daggers, a war hammer | Gives back part of its harm as mana |
| **Of the void** | armour, a shield | A Magic Diffusion Rating, which adds up with that of orichalcum, to 40% at most |

On **mistral** each of these is twice as strong.

A piece never gets worse in quality. Where it is full, its weakest modifier makes way for a better one.

### Runes

With a rune you choose. It takes an anvil, two bars of bronze or better, crystals, and a **blacksmith's hammer that is infused**: make a hammer, and throw crystals at it.

1. Under **Smithy**, choose the bars and what to throw on them. The page shows which modifiers may come. Lay it on the anvil.
2. Up to seven runes come round over it. **Click the one you want.** You have six seconds.
3. It comes round ten more times among others, faster each time. **Click only that one.** Stay by the anvil.

The rune then holds that very modifier. How strong it is has a far wider range than anything the world makes, from next to nothing up to nearly twice as much. Every true strike is another chance at the better end, and so is a better hammer. Throw the rune at a piece it fits, and it is in there, just as it is.

### Unique runes

Now and then one of the runes over the anvil is a **unique** one, and this is the only way to get these. How often follows from how much lies on the sheet: 10 in 100 with ten crystals, 40 in 100 with forty or more. Which ones may come follows from what you throw on, and the Smithy page lists them: wing, horn and slime crystals for the ghost slab, wing and horn for wings, bone, horn, ember and frost for Power, bone, horn and deep for deflection, bone, blood and deep for suppression, ember, frost and deep for emission.

| Rune | In | What it does |
|---|---|---|
| **The ghost slab** | boots | **Space again in the air:** a slab of spirit force under your feet, and you jump off it. 7 stamina, twice a second at most. It stays for a while that nobody knows beforehand, 2 seconds at least and 37 at most with a usual rune, up to 70 with the best. **Anyone** can stand on it, or jump off it |
| **Wings** | a coat | **Hold Space in the air to glide,** whatever species you are. **Each press beats them** and lifts you. Ctrl folds them, and so does running out of stamina. A usual rune glides at 10 m/s for 2 stamina a second and 3 a beat, the best at 13 for half of that |
| **Power** | a weapon | 10% Power in a usual one, 18% at best |
| **Infinite deflection** | anything worn, a shield, a weapon | the harder a **blow**, the more of it goes: see below |
| **Infinite suppression** | the same | the same for **blasts**, and your breath lasts longer. From a strength of 200 on you need none |
| **Infinite emission** | the same | the same for **heat and cold**, magma and steam too. From a strength of 100 on no climate harms you |

With both slab and wings: the first press is the slab, holding on opens the wings, and from then on each press is a beat.

**The infinite ones** have a ceiling that no harm gets past, however large it is. A small hit hardly notices, a huge one is hardly larger than a big one:

| What is left after your armour | 5 | 20 | 50 | 100 | 1,000 | ceiling |
|---|---|---|---|---|---|---|
| a usual rune in a unique piece | 4 | 12 | 20 | 24 | 31 | 32 |
| the best there is, in a unique piece | 4 | 9 | 13 | 15 | 17 | 17 |
| the best there is, in a mythic piece | 4 | 8 | 10 | 11 | 12 | 12 |

Of each of the three only your strongest counts, so two of the same are one too many.

A piece that takes a unique rune is unique from then on, or stays what it was if that is better. There is room for one such thing in it, and for two in a mythic piece. If it is full, the Smithy says so before anything is lost.

**Armour** goes on in your bag (I). **Draughts** fill all of a bar at once, and those from the cauldron raise skills for a while: see [Attributes](#attributes).

## Your land

On a server everybody gets a home, unless whoever runs it said `homes = no`. A world of your own has none: all of it is yours.

- **A square of 1,024 m, with a strip of 16 m all round that is nobody's,** so there is a road of 32 m between two. It goes 512 m up and down from the house. You begin in front of the house, and its bed is where you wake after a fall.
- **What stands there at first:** a house of 9 x 6 m with a bed, a chest and a bench, a stone warehouse of 12 x 6 m with six chests behind an iron gate, a field of 24 m with a fence, eight lights and a sign, and a fire. The field is for farms, which come with 0.5.0. You can take any of it apart, and get back what went into it.
- **Nobody else can change a thing:** no digging, felling, mowing, building, pouring or breaking, no blast does anything, and doors, chests and beds do not listen to them. Everybody may walk through. If somebody falls there, they can fetch their own things, and nobody else can fetch yours.
- **No player hurts another on anybody's land, nor from it.** Monsters come as anywhere.
- **Friends:** the map says who is here. Click a name, and they may do on your land what you may. Click again, and they no longer may. Up to sixteen.
- **Round each start 17 x 17 squares are kept,** and the nine in the middle are everyone's. That makes 280 homes at each start, and the nearest free one is yours. Where nobody lives yet, anybody can dig and gather, and nobody can build.
- **Beyond that are the wilds.** Build where you like. Nothing there is protected, so whoever finds it can break in.
- **Thirty days away,** and a home that was never touched is free again. If you changed anything at all, it stays yours.

## Building

**Anyone can build, anywhere but at the starts.** Nobody needs to be an admin for it. The first 40 m round each of the six starts are everyone's, so walk a little further out.

1. **B**, and choose a piece. It hangs before you as an outline. R turns it, the wheel lifts it, click puts it down. That is free.
   **It joins what is there,** outlines too. Look near the edge of a floor and a wall stands on it, near the end of a wall and it goes on in line, at its top and a floor or a roof lies on it. It turns by itself to fit. If you turn it, it stays as you
   turned it until it is down. **Backtick** lets it go anywhere on the grid, and back. Benches, chests, beds, lights and wagons always stand where you look, only a wall torch looks for a wall.
2. **Hold E** on the outline to bring what it needs. A few planks at a time will do, and anyone can help. Once it has everything, it stands.
3. **X** takes your own work apart and gives everything back.

**To take outlines away,** have any piece before you. The one you look at is golden, and X takes it away, up to 14 m off. Hold X, and all of your own that near turn red. Two seconds later they are gone, unless you let go. If something lies in one, step up to it first: you get back what is in it, whoever brought it.

**For a home of your own:**

1. Build a **tanning rack** (8 sticks, 3 cord). Beside it make 2 **leather**, each out of a hide (rabbits, deer, sheep) and 2 fibre. Make 4 **planks** out of wood. Then put down a **bed** and bring them to it.
2. **Press E on the bed.** From then on you wake there if you fall, and the map shows it.
3. Put walls, a roof and a door round it, and **lock the door** with Z.

| To keep others out | From | Holds |
|---|---|---|
| wooden wall, door | planks | an axe is through it soon |
| rubble or earth | what you dug, no bench needed | longer, and it does not burn |
| stone wall | bricks | four times as long as wood |
| **iron wall, floor, door** | 6 to 10 iron, some with stone | over fifty times: five minutes for a good axe |
| **steel wall, door** | 6 to 10 steel | over 150 times: a quarter of an hour, and all the while it can be heard |

**The light you carry** has to be made, and T lights it. It burns what is in your bag, one after another, and keeps what is left while it is out. Everybody sees it on you.

| | Made of | Burns |
|---|---|---|
| Hand torch | 2 cotton, 1 jelly and 2 sticks make two, by hand | itself, for 10 minutes. Water puts it out |
| Slime lantern | 2 steel, 2 glass, at a bench, Crafting 15 | jelly, 5 minutes for each |
| Crystal lantern | an ember crystal, 4 steel, 4 glass, at a bench, Crafting 30 | ember crystals, an hour for each. It is the brightest |

A night is some twelve minutes. Slimes leave jelly, and those with fire in them leave ember crystals.

**Light** comes from torches, wall torches, braziers and campfires, and whatever hunts at night keeps 24 m away from it. You can cook on a brazier.

**Whatever lies about can be taken.** Q empties an outline that is not finished, whoever filled it. A chest opens for anyone. A wall that is not yours can be broken
with X, and gives half of what went into it. Stone takes four times as long as wood.

**Wood burns.** If magma gets to it, what is left is the outline, and in it whatever was kept there. Bring planks and it stands again. Or build in stone.

**So lock it.** Z on a door, a chest or an outline, and choose a row of five spirits. Whoever knows the row says it once and has a key for good. Five wrong rows,
and the lock is deaf to them for five minutes. A lock does not make a wall any harder to break.

A **bed** is where you wake if you are knocked out: press E on it.

## What things weigh

You carry **150 kg** with ease, and 3 more for each level of Endurance. Past that every step is slower, down to a quarter of your pace, and you can neither run nor glide. Nothing is taken from you. Wood is 6 kg, stone and earth 4, a brick 3, ore 3, a bar 2.5. Boats, engines and blimps fold up and weigh nothing.

**So put it in a wagon.** Outline one and bring what it needs, like any piece. **Q** takes hold of it or lets go, **E** looks inside, **Z** locks it. An open one goes with whoever pulls it.

| | Holds | From | |
|---|---|---|---|
| **Hand cart** | 12 slots, 600 kg | 8 planks, 4 sticks, 2 cord | full, it takes nearly half of your pace, and one cannot run with it |
| **Spring cart** | 30 slots, 3,000 kg | 18 planks, 6 bronze, 6 cord | wound up like a clock, it pushes as you pull. One can run with it |
| **Air screw** | 10 slots, 400 kg | 10 canvas, 12 planks, 8 cord, 3 bronze | a sail wound round a mast. It hangs in the air and follows you over water, up cliffs, and when you glide |

**It travels with you.** Get into a boat, on an engine or into a blimp while you hold a wagon, and it is aboard, with all that is in it, until you get off.

## Getting about

Nothing goes faster than **1,000 km/h**, and an engine no faster than 750. The world is meant to be large.

**A boat** takes 12 planks and 4 cord. Get into water, press **J**, and row with W A S D. Shift rows harder. It glides on for a while when you stop, and will not go
where the water is shallower than half a metre. J again and you are swimming, with the boat back in your bag.

**An engine** goes wherever you steer it, a metre above the ground, over trees, walls and water. Its rails lay themselves before it and fade behind it.

1. **Make the engine** at an anvil: 6 bronze, 8 planks, 2 leather and a pane of glass.
2. **Press J,** anywhere with room for it. W drives the way you look, and Shift opens it up: 150 km/h among trees and hills, and up to **750 km/h** over open plains and water, where it has the room to see what is coming. S brakes. The faster it goes, the wider it turns.
3. **Feed it.** There are two ways:
   - **Spirits.** Make lamps at a bench, two from 2 glass and a copper bar, and carry them empty while you meditate: every fifth spirit of a kind you follow goes into one.
     One spirit drives 2 km at a crawl and more than 40 at full speed. The engine lights the next lamp itself.
   - **Yourself.** Press M at the helm and meditate. That drives it at 16 m/s, and faster the better you are at it: 2 m/s for each level of Meditation, and 2 more for every
     spirit of harmony in a row. You can still steer.

With neither, you push, at 3 m/s.

**A blimp** is made at a bench: 16 canvas, 12 cord, 10 planks, 4 bronze and 2 glass, and canvas is woven from flax at a loom. Press J under the open sky, or *Take off* in your bag if you also have an engine. **Space** rises, **Ctrl** sinks, at 5 m/s near the ground and 15 higher up. It hangs in the
air, and **the air goes somewhere**: every 150 m up the wind points an eighth of a turn farther to the right. So look for the height that blows your way. It blows from dry land toward wet, at 2 to 15 m/s, and the same way
every day, so the winds over a place can be learned. The propeller adds 9 m/s, or 15 with Shift, on the same spirits as an engine, or on you at the helm. **Higher up the air is thin:** with Shift, from 1,500 m over the land it reaches **1,000 km/h**, and one lamp lasts for some 700 km. To a pole and back takes about 200. Near the ground let go of W and hold Ctrl: that throws the anchor out.

**Comma holds course:** ahead at full speed until you press W or S. The mouse still steers.

**Friends ride along.** Stand near an engine or a blimp that has somebody in it and press J. There is room for twelve in two carriages, and for five in a blimp. You go where it goes, and may look about, eat and talk. J again and you
are off, wherever that is.

**An orb flies it for you.** A **navigation orb** is made at a bench: 6 glass, a spirit in its lamp, 4 copper and a sapphire, with Crafting 4. One is never less than magical, and what it turns out to be settles how far it goes:

| Orb | On one filling |
|---|---|
| Magical | 10 km |
| Rare | 100 km |
| Legendary | 1,000 km |
| Mythic | 10,000 km |

1. **Open the map** with Backslash, and click the orb to put it into your blimp.
2. **Let spirits in.** One is good for 700 km, but no orb ever holds more than its own distance. Meditating in the blimp fills it too.
3. **Click where to.** Get into the blimp, and it rises, goes there, and comes down to a rope's length over the ground.

**A filling is time.** At 1,000 km/h a mythic one is empty in ten hours. Going slower it lasts longer, but never goes farther. When it is empty the blimp hangs where it is and waits for a spirit. Your own hands on the helm always come first.

**It goes on while you are away,** with you asleep in the basket, for as long as the server runs. The ocean round a pole is 1,400 km wide, so only a mythic orb takes anyone over. From a start to a pole is 66,000 km, or seven fillings.

## Charges

A **cauldron** is built like a furnace: 8 iron, 4 stone and 4 charcoal. In it, what is left of sprites becomes something to throw:

| Charge | Out of | Does |
|---|---|---|
| Blasting charge, 2 | sulfuric sprite, 4 charcoal, canvas | digs, and breaks walls: iron with two, steel with four |
| Frost bomb, 2 | calcite sprite, a frost crystal, glass | cold: water near it is ice, magma is rock |
| Thermite charge | thermite sprite, 2 iron ore, canvas | burns where it lies, through metal above all: two for a wall of steel |
| Storm jar, 2 | bottled sprite, glass, copper | lightning. It hurts less, and stuns |

**Period** throws one the way you look. It goes off after two and a half seconds. A blast spreads through open air and is soon thin there, but in a mine or a hall it has nowhere to go. Walls stop it, for as long as they stand. Near the starts nothing goes off. Gas in a mine breaks walls now too.

## With others

- **Enter** to say something. Names, titles and signs are over everyone's heads. Yours are under Tab, Looks.
- **You can hurt each other,** and counter each other just as you would a creature. Not within 100 m of a start, not on anybody's land, and not at all if the host chose `--peaceful`.
- **In a browser** open the address of a server. Click to look around, and Escape lets go of the mouse. All keys are the same but one: to dive or sink is **F**, since Ctrl and W together would close the page.
- **Find a server** on the first page asks who is out there. Click one to join it. The dim ones run another release. An address you typed on the first page can be remembered there, and is asked from then on.
- **Hosting.** *Host* on the first page opens a second window that runs the world, with you as its admin. Others join with your address, or find it, if you say *On the list of servers: yes*. That button also says who then sees which address.
  Type `who`, `say`, `kick Name`, `ban Name` or `stop` into that window. Everything else is in the [hosting guide](hosting.md).
- **The six starts are everyone's.** On a server nobody digs, builds or pours within 40 m of one.

### When you leave

**Your body stays in the world.** Wherever you quit, you lie there asleep, with all you have, until you are back, or for two weeks. After that you are only written down. Other players can fell you and take what you drop. So sleep behind a door that locks.

**Leave at rest, and you are much safer.** That is: in meditation, once you have sat for ten seconds, or right beside a bed. Either way without a wound in the last half minute. The page with *Leave the game* says beforehand whether it counts. Then, until you are back:

- **A shield lies round you** and takes every blow first, until it is used up. It is as strong as a fifth of your health, and a hundredth more for each level of Meditation, up to three quarters.
- **What hunts finds you a quarter as often.**
- **What you built within 40 m takes half as much again to break,** and with Meditation up to twice as much. Fire and blasts do less to it too.

Being knocked out ends all of it. If the server stops while you rest, that counts as leaving at rest.

- **Nobody touches you** within 100 m of a start, on anybody's land, or on a server that is `--peaceful`. Nor does any monster, near a start.
- **Monsters come in the night,** to whoever lies in the open: about every fifth night in a meadow where little is about, every other one where the nights are crowded, more often in hard country, and at the poles all the time. **Walls all round keep them out,** and so does a fire or a torch within 24 m. The first visit rarely is the end of you, but nothing heals while you sleep.
- **Your guardians stay awake.** They stand round your bed, take every blow for you as long as they live, go for whatever comes near, a player who strikes you too, and are whole again after ten minutes. One of the third rank ends what comes to a meadow by itself.
- **You hear about it.** When you are back, the chat tells you what happened.
- **You need nothing** meanwhile: no hunger, no thirst, no cold.
- **In a ride** you stay in your seat. If its owner goes somewhere, you wake up there.

A server that was stopped puts everyone back to bed where they were. In a world of your own, time stops when you quit, and nobody comes.

## World skills

The title bar shows the ones awake in you. They grow when you fell what teaches them.

| Skill | Grows from | Each level |
|---|---|---|
| Fleeting | horned rabbits | running costs less |
| Predation | slimes you cut with a sword | 5% more sword damage |
| Wisdom | the mana you gather | 20 more mana |

Only Fleeting is part of the way in. Every other skill is yours to leave alone: never cut a slime with
a sword, and Predation is never even offered.

## Species

| Species | Gift | Health | Stamina |
|---|---|---|---|
| Human | learns a quarter faster | 100 | 100 |
| Shelled | a raised shield costs nothing | 120 | 90 |
| Avian | counter in the air, and glide | 85 | 115 |

## Attributes

You learn by doing. Each level costs more than the last.

| Attribute | Grows when you | Each level gives |
|---|---|---|
| Attacking | strike a creature | 5% more damage |
| Defending | counter or block | a longer, stronger counter, and less pain |
| Health | are hurt | 5 health |
| Endurance | run | 5 stamina |
| Trapping | corner something | corners from farther away |
| Magics | throw flames, or feed a spirit fire | 5% more fire damage |
| Meditation | sit while something comes back, or touch spirits | 5% faster, and 20 more focus |

**Levels go to 50 for now.** You can learn on without end, only each level past that takes a little more than it would have: what would have made you 100 makes you 84. When the 50 rises, you keep every level and get some on top. Health, Endurance, Meditation and Wisdom are never slowed down. There the bars follow that curve instead: level 100 counts as 84.

**Three things raise a skill further.** Tab, *Yourself* shows them as "12 +6":

- **Gear.** Pieces can have levels in them, such as Attacking on blades and helms, Defending on shields and coats, Mining on picks, Smithing on hammers. A mythic one may raise every skill.
- **Draughts,** brewed at a cauldron. Six levels for 15 minutes, and only the last one you drank works.
- **A clear head.** The fuller your Focus, the more Wisdom, up to half as much again. It is gone once you spend it.

| Draught | Raises | Of |
|---|---|---|
| War | Attacking, Defending | 4 mushrooms, 3 bones, 3 herbs |
| Hunt | Ranging, Trapping | 6 berries, 3 greens, 3 herbs |
| Mind | Magics, Meditation | 6 herbs, 4 jelly, Alchemy 1 |
| Work | Gathering, Woodcutting, Mining | 5 berries, 4 mushrooms |
| Forge | Smithing, Crafting | 3 charcoal, 1 sulfur, 3 herbs, Alchemy 1 |

Each also takes a full water flask and makes two. Recipes and quests only ask for what you have learned yourself.

### Physique

Physique is not learned, it is lived. **Every hour you walk about with more than half of what you can carry, and have eaten and drunk, makes you 1% stronger:** 1% more to carry with ease, and 1% more harm with blades and bare hands. There is no end to it. Only the seconds count in which you really get somewhere: not standing, not running against a wall, not in a ride. What lies in a wagon does not count either.

**Hunger eats it.** While food or water is low it goes at least four times as fast as it came, and faster the more there is. Tab, *Yourself* shows it, and whether it is growing.

## Saves

Worlds are in `world_saves`: the tutorial there, survival and hosted worlds in folders of their own. Copy the file to keep a backup. `my.key` in it proves that your
name is yours on other servers, so keep it to yourself. `reset`
begins again.
**Every profile is sealed.** What you have and what you can do is hashed with a key that lies beside the save, `seal.key`. If somebody changes a profile with another program, the server says so when it starts. Whoever moves a world has to take that file along.

Holes and buildings are saved the moment they are made, and your place every few seconds and when you quit.

## For whoever runs the world

Close the game, then:

    python -m world_base.review                      # who is waiting to be looked at, and why
    python -m world_base.review --pardon joe Ember   # it was a person: their range begins at 1 again
