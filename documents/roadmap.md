# Roadmap

What is decided, in the order it is likely to come. **Plan** is what to accomplish. **How** is a suggestion for
building it, and **Settle** is what has to be decided first.

**The way there.** The first version goes on GitHub as it stands. After that, basic systems go in side by side. Only there does everything get a second pass that makes each of the systems deeper, and that is the version for Steam. Whatever comes up and does not fit
the pass at hand is written down here.

**Built since this was begun,** and no longer listed below: trees and all else that grows, materials, crafting and forging with a first set of ores, armour,
building by outline with locks and theft, bow, daggers, greatsword and three staves, bare hands, a counter for each, blows between players, the menus, titles and looks,
keys that can be changed, survival beside the tutorial, a server for others with chat, and fluids. How each works is in `how-it-is-built.md`.

## 1. The creator

**Built.** A title, one of sixteen signs, eight colours and three species. No rule reads the first three.

**Plan.** The look of your cells: hair, faces, builds.

**Settle.** How many cells of the body may be changed, so that nobody makes themselves too small to
hit.

## 2. Where players begin, and how dangerous it gets

**Built.** Six starts, all on grass: two that face each other over a sea, and four on other faces. A new player chooses one on a map of the planet, which also shows the country round it and the levels
to come with.

**Plan.** The game is freeform: Minecraft fused with The Lord of the Rings and myths from many cultures. From a start the land gets harder the
farther one goes.

**No walls.** A high zone is a risk, never a barrier. A level 1 fireball is still a blast of burning force and hurts anything it hits.
What sets high creatures apart is their toolkit: harder patterns to read, and evolutions that seem unfair. The kind of monster decides
how strong it should be and its range of levels, and it is put where it belongs. The premise sets the balance: hardcore, never arbitrary.

**How.** The planet has six faces, so one start on each. A creature's level never enters the damage rules, and does not today. A level
says how much of its toolkit a creature knows, how large it is and how it thinks. Everything it does is still announced ahead and stats are normalized, so
the hardest pattern can be read by someone quick enough and skill rewards dedicated players.

**Built.** Skeletons, ghouls and bats come at night, a couple of packs at first and one more every night they are left alone, until wolves and wardens thin them out. They are as strong as the map says the land is, and show no level. Some have a name, a level and a purple glow, are hashed in the world state, and always leave something. A great bat, a great ghoul and a great shark turn up at random and will remain until they're slain.

**Built.** The poles: ice over the seas with an elite on every patch, from level 250 up, behind an ocean. Any kind that walks or flies in the dark lives there. Sprites live there too, and at the north a volcano with slimes that have levels. Rabbits join once they have some, and frost giants would suit it well.

**Next.** Toolkits: ghouls that wait, bats that scream. Knock-back. Monsters for each land and each hour, and bosses with more than one way to fight. More that lives in the water.

**Decided.** Faces are 67,000 km across, near three months of running without a rest, and **there are no portals**. Friends who carelessly begin apart from each other have
to traverse the distance: see *Getting about*.

## 3. Things, and what they hide

**Plan.** Everything one can pick up has something to find out about it, and finding out is a way to play by itself. Players begin by inspecting whatever lies around: kinds of wood, herbs, ores, anything natural. That teaches *Identification*, a skill of its own, and Wisdom with it. A find that somebody understands may also show them a recipe it belongs to.

**Built: what a thing can be.**

- **Stuff.** Six tiers from wood to mithril, and seven metals of the deep above them, each with its own worth and its own wear. What is worn out can be mended.
- **Quality.** Magical, rare, unique, legendary and mythic. Each has room for more modifiers than the one before, and makes more of them.
- **Modifiers** in the manner of Path of Exile: flat, increased and more, as prefixes, suffixes, unique and mythical ones.
- **Gems.** One to three slots in whatever is magical: diamond, ruby, sapphire, emerald, amber for Power, quartz for critical hits. What a gem does in a piece is drawn when it goes in.
- **Crystals** out of what one fells, any number of them thrown at a piece. **Runes**, beaten on an anvil in a game of their own, and now and then a **unique** one among them: a slab to jump off in the air, wings, Power, and three infinite defences.
- **Critical hits,** that only the server rolls.
- **Recipes** that nobody sees until they have held the first part.

**Next: what a thing hides.** Today a piece shows all it has the moment it is picked up. The other half is that it does not:

- **Inspecting.** Look closely at anything, in the land or in the bag. The first of each kind teaches the most, so whoever has been to every land knows more than whoever stood in one field.
- **Unknown pieces.** Legendary and mythic ones keep their suffixes to themselves. A piece like that works at half strength, and without any effect that nobody has found out yet. It can still be used by anybody.
- **Seal-breaking.** Bringing out what is hidden. It takes Identification, or a blacksmith who is good enough. So there is a reason to bring a find home, and to know somebody.

**Then: more to find.**

- Unique modifiers for what has few: a shield that carries whoever stands on it, a pick that hums near ore.
- Modifiers that ask for something, such as harm while hurt. Those are what builds are made round: see *World skills*.
- Chance and unique effects between players. Runes for whole sets.
- Three gems: **opal** for dusk, **topaz** for dawn, **amethyst** for poison and whatever else lingers in a body.

**How.** A thing is one number, and whoever holds it can read all of that number. So a sealed piece must not have its secrets in there. The number only says *sealed*, the server keeps the rest beside the save, and breaking the seal turns the piece into the full one, as an inlaid gem does already (`Turned`). Otherwise a changed game could read every seal in the world.

**Settle.**

- May a seal be broken badly, and what is left then?
- Is a piece known to everybody once one player knows it, or does each have to find out for themselves?
- Should the ceiling of the infinite runes creep up very slowly with the level of whoever strikes, so that an elite of level 1,000 still frightens somebody in the best there is? For now it is flat. Concussion joins *suppression* once there is any.

### What grows

**Built.** Oak, pine, kapok, mangrove, acacia and cactus, and under them bushes, flax, herbs, mushrooms, greens and brambles, each in the lands that suit it. All of it is grown out of cells. Trees that stand close grow toward each other, and what is taken is back after an hour and a half.

**Next.** Reasons to look twice:

- **Kinds of wood.** Every tree gives the same wood today. Each should give its own, so that inspecting one means something: a wood that bends for bows, a hard one for hafts, a light one for blimps.
- **Herbs by name,** each good for something in a cauldron. That is where alchemy begins.

**Later.**

- **By the water:** lilies, reeds, and vines that hang where it is wet.
- **Magic trees** that bend hard, few and far apart. A place that has some should be worth walking to.
- **Growing with the weather.** Rain brings things on, and a toxic one leaves something else behind.

**How.** A plant is a row in `plants.KINDS` with a shape in cells, and a wood is a row in `things.MATERIALS`, at the end. A recipe that asks for any wood has to take all of them, so that comes first. None of this changes the ground.

### The land under it

**Built.** Bulges and pits, more of them where it is wet. Giants up to 85 km with an air to match. Fractal caverns, old mines two galleries deep, lakes, pools in the ravines, ice at the poles and a volcano. See `how-it-is-built.md`.

**Later.**

- **Biomes up the side of a giant,** so that a climb goes from jungle through forest and snow to bare rock, and takes a different kit at each height.
- **Something at the top,** for whoever gets there. It is the hardest place to reach on foot, so it has to be worth it.
- **Lands under the ground.** Caves that differ as the country above does: wet ones where things glow, dry ones, hot ones near magma, each with what lives there.
- **Rivers,** out of the pools the ravines hold already: see *Fluids*.

**How.** Humidity picks the biome today. On a giant, height would shift it in steps before it is asked, so the same lands come in the right order by themselves. Things that only stand in a place, such as whatever waits at a summit, need no new land at all.

**Settle.** Whatever moves the ground also moves it under what people have built, and the main server is not to be reset. So changes to the land are best gathered into one large update, announced well ahead. Or new land only goes where nobody has been yet.

## 4. Building, what is left

**Plan.** A place that several people raise together, that is worth living in, and that has to be taken seriously by whoever wants in.

**Built.** One puts down outlines for nothing, and anyone brings what they need. There are over fifty pieces, out of wood, thatch, earth, rubble, brick, volcanic rock, glass, ice, iron and steel, each with its own strength, and light, fire, stations, chests and beds. Doors, chests and outlines lock with a row of five spirits. Whatever lies about can be stolen, a wall can be battered, and charges break the strongest.

**Next,** in this order:

1. **Mending.** A wall that somebody battered stays battered. Whoever may build there should be able to bring stuff and make it whole, as an outline is filled.
2. **Holding up.** Each piece needs a way to the ground, and each material carries only so far: wood a little, stone downward, iron far. What loses its way falls. Today a piece only has to touch something when it is put down, so a tower stays up whatever is taken from under it.
3. **More pieces.** Slopes, fences, half floors, round things out of triangles and bevels.
4. **Defences.** Spikes and pits, a horn that calls when somebody breaks in, ballistas, and gargoyles out of what lives in mythic pieces.
5. **Blueprints.** Whatever someone has built can be saved as a plan of their own, and given or sold as an item. So a good builder has a trade, like a smith.

**Fire.** Magma burns wood, for as long as its own heat lasts. Burning wood does not light the wood beside it. If it ever should, what it gives off has to be paid for as well, or one spark would take a town.

**What the skill is for.** *Building* grows with every plank somebody brings, and gives nothing yet. It should: more carried to an outline at once, pieces that stand stronger for whoever raised them, a farther reach for iron. See *Making things*.

**How.** A piece is one row in `works.PIECES`, and mending is a `Mark` that takes back what a blow did. *Holding up* is the same question as *Ground that breaks off*: find what has no way to the ground any more, and let that go. So both should use one answer. A blueprint is a list of outlines, counted from its first piece, and costs a server no more than the outlines do.

**Settle.**

- Does what is there already have to hold itself up on the day the rule comes? Better that it stands until somebody touches it.
- What becomes of a house whose owner never comes back? If it stays forever, the country round a start fills up.
- Do defences know friend from foe by the lock, by the owner, or by a party?

## 5. Getting about

**Built.** A boat, an engine that is steered anywhere over the ground or auto-piloted, lays its own rails of light, and runs on spirits out of lamps or on whoever meditates at the
helm, and a blimp that hangs in currents of air. Twelve ride along in the carriages and five in the blimp, each in a seat. A **deck** comes next: a body counted from the vehicle and not from the ground, so that friends can walk about in the carriages.

**Plan.** Players build their transit: larger blimps, magic aircraft, walkers in the manner of da Vinci, and rovers. Prefabs made of cells, with
wheels rounded by the triangles and bevels that broken ground already has, and magic engines that push like jets.

**How.** A vehicle is a figure, as every body here is: parts made of cells, on joints. So a wheel turns, a leg steps and a rudder swings with what
is there already, and an engine throws the same fire a wand does. What it does comes out of what it is made of, in whole numbers: the gas in a blimp lifts
so much and its cells weigh so much. Whoever steers sends the helm, never the place, and both sides fly it alike.

| | Good for | Seventy thousand kilometres at |
|---|---|---|
| Walker, rover | carrying, rough ground, a base that moves | weeks. It is for one continent |
| Engine, built | land and coasts, with twelve friends | 750 km/h: four days |
| Blimp, built | crossing seas in company | 1,000 km/h: 70 hours |
| **Jet** | reaching the far side in an evening | up to 10,000 km/h: 7 hours |

**Built.** Navigation orbs: a blimp that finds its own way to a place on the map, with its owner asleep in it. So a trip no longer needs anyone at the helm.

**Jets wait.** They go in once there is a reason for them: people who want to raid each other, and something that shoots back. So first come defences against what flies (**AA**: a ballista on a tower, a beam out of a spirit lamp, a warning horn), then a fight in the air between blimps, then jets.

**Decided.** Trains and blimps stop at 750 and 1,000 km/h, so that the world keeps its size and no convoy can raid all of it. **Only jets go faster, up to ten times, and they can be shot down.**

*How.* A jet is a third kind in `rides.py` with a health of its own, that announced harm lowers as it does a player's. The land ahead is read by a scout already (`Ground.scout`); at 10,000 km/h it needs the coarse levels only, high up. What shoots one down: a long bow, a ballista on a wall, another jet, a dragon.

**Wagons, built.** A hand cart, a spring cart and an air screw. Next: wagons that hook onto one another and onto an engine, a beast to pull them, and da Vinci's armoured one, with people inside.

**Settle.** Orbs for engines? A train has to see what is before it, and a server would have to grow all the land it goes through. And walking about on something that moves is new: a body aboard has to be counted from the deck, not from the ground.

## 6. Making things

**Plan.** Mining, smithing, fletching, crafting and more, enough work to fill many evenings. Making is a way to play, and not a chore between fights: somebody should be able to be the smith that a whole country walks to.

All levels and skills work in every mode. Only what is handed over differs:

| Mode | Skills | Gear | Quests |
|---|---|---|---|
| Survival | by the deed alone | made by hand, the first being a wooden sword. No reward is ever gear | none by themselves. A line begins once its requirement has been met. Rewards are consumables, or a drop from a table |
| Tutorial, without an end | handed over | handed over, to use the skills with | one leads to the next |
| Dev | anything | anything | for testing |

Nobody has to make a sword. Whoever never does has simply gone another way.

**Built.**

- **Both modes,** as two worlds on the first page.
- **From the hand to the anvil.** Wooden gear by hand, then a campfire, a bench, a furnace, an anvil and a cauldron. Five metals, glass out of magma, leather, canvas, bricks.
- **Skills** for gathering, woodcutting, mining, crafting, smithing, fletching and alchemy. They make the work quicker, open recipes, and raise the odds that a piece comes out magical. A mythic one may come to anyone, at wild odds.
- **What is worked in.** Hides of the poles, crystals, gems and runes: see *Things, and what they hide*.

**Next: a skill for every craft.** Leather, jewels, glass, cooking and the rest hang on *crafting* today. Each is to get a skill of its own, so that a jeweller and a tanner are two people who need each other. What a level gives, in every one of them:

1. Better odds of a magical piece, then of a rare one, then of what is above. Today only magical and mythic ones come off a bench.
2. An extreme cap on the best that players can make, with always the odd lucky one long before the top.
3. A better chance with unique materials.

**Unique materials** give the groups of stats that no gem has, for gear of a high level. Working with them can **fail**: the material is gone, and what is left is an ordinary piece. So for a great sword early on, one needs a real blacksmith, or makes do with what is at hand, or takes the risk.

**Later.**

- **A kitchen worth the name.** There are two dishes. Food should last, and a good meal should do something for an evening.
- **More kinds of ore,** some of them only where it is dangerous: the poles, the volcano, the deep of a mine.
- **Tables of what may drop,** so that a reward in survival is a surprise and never gear.
- **Games of their own** for more crafts, as the runes have on the anvil.

**How.** `gems.forged` rolls on the server already, from the level of the skill that a recipe names. It needs a row for each quality with its odds by level. A new craft is a field in `Life`, a word in `ATTRIBUTES`, and that word in its recipes. A failure is a `Turned` into the plain piece.

**Settle.**

- When *crafting* is split, does everybody take what they have learned into each of the new ones? They should, since nobody can have it twice anyway.
- Should a piece carry the name of whoever made it? Then a smith gets known.

## 7. The soul-stone

**Plan.** Something that players craft and look into. It opens the menu where skills are chosen, changed, and unlocked with
stored wisdom, once what they depend on is done: a passive tree, behind a thing you had to make.

**How.** Each skill lists the deeds it needs, and the server has already seen them all.

**Settle.** Wisdom sets how long the mana bar is, so spending it would shorten the bar. Better that every bit of wisdom
gained also puts a bit into the stone, and only the stone is spent.

## 8. More skills on keys

**Plan.** The left hand covers everything, and each key keeps one kind of skill, loosely, the way League of Legends
does it. Players choose what sits on each, and all of it can be set again.

| Key | Kind | For example |
|---|---|---|
| Q | attack | skill shots |
| E | defense | |
| R | charged and special attacks | |
| T | beams | |
| G | grenades | |
| F | mobility | a roll, a dash, a sidestep, a short flight that costs stamina, a teleport |

**C is the counter, whatever is in hand.** That is settled, and built. Later it gets boosts and skills of its own, so that whole builds can be made
round countering with any weapon.

Mages have a skill that unlocks more keys, and one that puts any of their spells on left click.

**How.** A key is only a place that holds the number of a skill. The server is told the skill, never the key, so setting
them again is each player's own business and changes no rule. All keys can be changed already.

**Settle.** Q, E, R, T, G and F hold taking, using, turning, the lantern, the legends and an admin's flight today. Which of those move away once there are
skills to put there?

## 9. World skills

**Plan.** This is where builds come from. An attribute grows with use, and everybody has all of them. A **world skill** is what the world makes of somebody for how they have lived. It sees what they do, and one day it gives something back that fits. Nobody picks it from a list, and nobody is told that it is there.

So two players with the same sword turn into two different fighters. A build is then a way of playing that somebody found, others hear about, and the next one sets off on purpose.

**Built.** Three of them, each woken by a quest: *Fleeting* for countering, *Predation* for cutting slimes, *Wisdom* for continued sitting when there is nothing left to rest from (meditation). They have levels, every creature has a skill to teach, and what one does counts while the skill still sleeps, so it can wake already grown.

**What may wake one:**

| It sees | For example |
|---|---|
| how far somebody went | **Walking Feet,** for some 500 km on foot: mana that is left over carries the legs |
| how they fight | countering with one weapon again and again, until the counter itself changes |
| how they kept their body | **Magic Shelled Turtle,** for a mage who was seldom without mana: see *The body* |
| what they lived through | **Hardened,** for bones broken again and again |
| what they are | the same deed wakes a little more in the species it suits |
| what they never did | a **pure build,** for whoever left every other way alone |

**How they make a build.** One skill leaves something over, and another adds its own half, then any of them can feed from those multilaterally depending on attributes/player state to supply the requirements for more skills. Wisdom gives mana, Walking Feet turns what is left of it into breath and whoever runs longer corners more. Gear joins in with modifiers that ask for something: see *Things, and what they hide*. No single one of them has to be strong. The strength is in what somebody can coerce their player to become while they play.

**Decided.**

- **Only Fleeting is part of the way in.** Every other one can be left alone, and is only ever offered to somebody who has done the thing by choice.
- **Titles stay free,** and no rule reads them. What somebody is called and what they have become are two things.
- **They level like all else,** and stop doing more at around 1,000.
- **There is no limit to how many are awake at once.** Somebody who does everything may have all the common ones in the end.
- **Whoever stays pure gets what nobody else can.** A path that somebody has kept to for so many levels gives focused skills of its own, and better ones the longer they keep to it. If they break it, the ones further along that path are locked. So one player is broad and another is sharp, and both are builds.

**How.** In this order:

1. **Count first.** A life can only ask about what was counted, and only from the day the counting began. There are counts for time lived, bars kept, falls, blows and what was felled. Missing are how far somebody ran, swam, climbed and flew, nights spent outside, what they made and built, and whom they healed. These cost next to nothing and should go in **before any skill needs them,** since the main server is not reset.
2. **One row for each skill:** what it asks, what it grows from, and what it changes. For what it changes it should use the same words as the modifiers on gear (`mods.total`: flat, increased, more). Then a build adds up in one place, and *Yourself* can show the sum.
3. **Keep the hidden ones hidden.** The code is public, so a condition written in it can be read by anybody. It should only say what kind of thing is asked. How much of it, each server draws from its own secret key. So nobody can look it up, and what holds on one server is a little different on the next.
4. **The moment it wakes.** Only the server knows, and tells it as a `Lesson`, as it does with what creatures teach. It wants a sound and a few words of its own, and not a window. `lore.md` still asks how it feels.
5. **The soul-stone** is where one looks at them afterwards, and may change them.

*To begin with:* the counts, then Walking Feet as the first hidden one, then one for the counter of each weapon.

**Settle.**

- How much does the world give away? Nothing at all, a feeling that something is near, or a hermit who half knows it.
- What are the paths, and at which levels does each give something?
- What breaks one? A single blow with another weapon, or a level gained in what does not belong to it? Health and Endurance grow in everybody who lives, so they cannot count.
- Do the focused skills somebody has earned already stay after a break, with only the next ones locked? And is somebody warned before they break it?

## 10. Trances: bards, monks and priests

**Plan.** Someone supporting makes a **trance** that anyone can join. With a bard, a monk and a priest in one, spirit magic
gets crazy.

| | In a trance |
|---|---|
| **Priest** | more room for spirit, and faster heals |
| **Monk** | spirit and focus come faster, and all damage players do is greater |
| **Bard** | mana and stamina, and *spirit shields*: each takes a part of any loss of focus or spirit, up to so much |

The bard supports in odd ways, and all of a bard's best is locked behind a trance they made. Tribal drums fit the bard.

**How.** It has begun: whoever sits within 12 m of someone in the spirits' game is already drawn in. A trance is that, and
each player in it adds what their skills give. It goes by skills, never by the title, since titles are free and no rule reads
them.

**Settle.** Spirit has no ceiling to raise. More room could mean that it leaves more slowly, or that much of it still
gains well. And do two bards count twice?

## 11. Archery

**Built.** Bow, arrows, Fletching, Ranging.

**Plan.** An arrow with weight, that falls as it flies. What it is made of decides how it flies and what it does.

## 12. Fluids, what is left

**Built.** Whole-number water, magma and sap in cells of half a metre, in NumPy and in Warp. Magma has heat, spends it on what it burns, and is volcanic rock when it runs out.
Water holds heat too, boils, and gives off steam as real clouds that go by how warm the air is.

**Plan.** Pressure, so that water climbs in a second pipe. Rivers: the ravines hold pools behind sills already, and those are to be joined. Springs. Currents that carry a body. Magma Bolt. Magma that thickens as it cools.

**Other things in the air.** A cloud does not care what made it. A new one is a row in `clouds.GASES`: how it rises or sinks, spreads and lasts, and which emission it is: heat, toxic or life. Sulfur gives off one already. Next: smoke from burning wood, and breath in the cold. Charges out of a cauldron are built, and go off by the same rule as the gas (`damp.Blast`).

**Settle.** Swimming in poured water has to be a rule both sides know, and only the server knows where it is. So it has to be announced ahead, as blows are. In lakes and seas one swims and dives already.

## 13. Oceans

**Plan.** A massive part of the game: they are already wider than Earth. Amphibian species, water
breathing, ships and subs. There is a rowing boat, and lakes to try it on.

**Built.** Diving, in lakes and in the sea, with forty seconds of breath.

**How.** It needs light that fails on the way down, pressure, and something that lives there.

## 14. The body

**Built.** Food, water, breath, poison and warmth, and a page for them. Water and food are counted for each day of a life, with how steadily somebody had enough and how good it was. That is the measure the rest of this can stand on. What comes out of the air has a strength and a density, and gear keeps some of it off.

**Plan.** Sub-attributes of health: how each limb is, how poisoned you are, what you have been eating.
They change how you grow. Bones broken again and again could wake *Hardened*, which keeps limbs
from breaking at all: see *World skills*. Food and drink could set your weight, and weight how you move: slower, and with less
stamina, when there is too much of it. Someone who looks after all of it gains from it, late in the game most
of all.

*Magic Shelled Turtle*: a mage who spent more than 33% of their time with 33% or more of their mana, and has
reached Magics 100, wears a cloak of their own mana that protects them while it is full. It works
better for the Shelled.

**How.** All of these are questions about a whole life, so the life has to have been counted from its first day.
Counting has begun: seconds lived, seconds with a third or more of health, stamina, mana and focus, and
falls, all of them under the seal (`bars.reckon`). The Turtle needs nothing more. Broken bones and food join
when they exist.

### How far levels go

**Decided.** Skills are to stop doing more at around level 1,000, though they never stop counting. What all of them add up to, shown on the page *Yourself* as *All together*, has no end. The room at the top opens in stages, each balanced against the elites that have grown meanwhile.

**Settle.** What the levels past the cap give, that is worth having and changes nothing: signs, looks, a name for it.

## 15. More for the guardians

**Plan.** Some of them carry their player: a Pegasus, a Griffin, a Hippocampus once there are seas. The spirits are
the best of the minigames, so more is to grow out of them.

The spirits' game stays as it is. Later it gets longer rounds the longer it lasts, and co-op: people work on one ring together and all
gain the same.

**How.** Riding is a second way to `walk`, with the speed and the reach of the beast. A name of your own and
a way to let one go belong in the menus.

**Settle.** May a rider fight? And is a guardian that dies gone for good, as it is now, or could a monk call it back? Legends only rest, already.

## 16. Alchemy, sleep and the other bars

**Built.** A cauldron, with four charges out of what sprites leave. Physique, from carrying a lot on a full stomach.

**Next.** More out of sprites: a flask to throw at gas, oil that makes a blade spark, a lamp that never needs a spirit. Charges with a longer fuse, or one that others can put out.

**Plan.** Potions for health and mana come out of a deep alchemy, and are all or nothing. Elixirs
give lasting effects, like skills of a lower level. Sleeping restores, as meditation does. Rage, and any
bar after it, all without a ceiling.

## 17. Spells that meet

**Plan.** The fireball becomes a thing in the world. It bounces off walls, and spells turn each other aside or throw
each other back when one is aimed at and hits the other. Melee gets the same, starting with parries.

**How.** A flame is already flown in whole numbers by the server. A bounce needs the side of the wall it hit, which the cells know. Two
spells that touch are two bodies with a weight and a speed, so what comes of it can follow the one law of magic: the
force is not lost, it goes somewhere. Only the server can say that two of them met, since each player sees the
other's a moment late.

**Settle.** Whose is a spell that was thrown back: does it hurt the one who cast it, and who learns from it?

## 18. The schools of magic

**Plan.** Full high fantasy, over time and never all at once. The basic ones come first. The harder ones each get a large
update of their own, with their skills and their way of getting better in one piece, once the game is public.

- **Natural magics**: wind, water, fire, earth
- **Enchanting**
- **High alchemy**
- **Infusion magic**: put into attacks, for mixed builds and support
- **Spirit magic**
- **Divine notary**, the oath-maker
- **Mind-mage**: illusions, and going unseen
- **Abominable, or dark, magic**
- and more

What makes it work: the server looks at what a skill depends on, and whoever does something related to it gets EXP for it.

**How.** Each skill lists the deeds it grows from, and the server already sees every deed and agrees to it. So a new
school is a list and its spells, not a new system.

**Settle.** Mind-mage needs allies who can be betrayed, so parties come first, and a way to keep two friends from
betraying each other all day for the EXP.

**What it stands on already.** A guardian has a way it looks, walls hide whoever is behind them, and whatever bursts draws it away. An illusion is one more thing it can see: a figure that is not a player, which `fiends._may` would count. Going unseen is a smaller angle and a shorter distance in `fiends._sees`, for the one who casts it.
The same two would work on skeletons and ghouls once those look before them too.

## 19. Music

**Plan.** Tribal drum and bass: the tribe music of a world with high beasts. Perhaps made by ourselves, for the
spirits' game to begin with.

**How.** The world runs at 64 ticks a second, so a beat of 22 ticks is 174.5 beats a minute, right where drum and
bass lives, and one of 24 is 160. On either, every beat falls on a tick that the game knows, and spirits could come on the beat. The same
drums at half time are calm enough to walk to, and full time is for a fight. In the game each spirit in a streak
could bring in another drum, and the notes they already play become the tune on top. The mixer is NumPy, so the drums can
be made in code as well.

**Settle.** The spirits speed up without end, and music cannot. Either it climbs in steps, or the spirits come on ever
smaller parts of the beat.

## 20. Ground that breaks off

**Plan.** Cells that lose their hold come loose, fly by the force that hit them, fall, and fracture where they land. What small pieces are made of can be picked up. A shovel takes the ground out clean instead, with nothing flying.

**How.** Under *Flying cells, planned* in `how-it-is-built.md`. It is the same question as *Holding up* for buildings, so both should come at once: find what has no way to the ground any more, and let that go as one body.

**Settle.** How large a piece may come down at once, and whether it hurts whoever stands under it. It should: a mountain side is a weapon then, and has to be announced like any blow.

## 21. Days, moons and weather

**Built.** A day of an hour, two moons, stars, clouds, rain, storms, snow and toxic rain.

**Plan.** Rain that fills basins, puts out fires and waters what grows. Snow that lies. Lightning that strikes, and may be called. Creatures that keep hours. Hail, sandstorms, and warm rain that heals: each is a row.

**How.** Rain into a basin is `fluids.pour`. Weather by magic is an `Omen`. A storm wind for blimps would come from the same lump as the storm.

**Settle.** What the moons do: something for magic, or for tides.

## 22. What the dead leave behind

**Plan.** **Nothing is ever locked to anyone.** Whatever lies there can be picked up and used, by anybody. But a piece that is bound to a player may have **spirits that protect it**, so whoever died can go back and find it still there.

At the far end of the game this grows teeth. Fighting there should cost a lot to take on and want serious thought, so that only those who mean it do it. Gear dropped by someone of a high level sometimes calls up a **boss that fends off thieves** until its owner is back. So the only way one player takes
from another up there is by strategy, and by beating a mythical beast that came out of an item. Later the same beasts can be set up in a base as its defence, like gargoyles.

**Built.** Everything drops in a heap that anyone may take, but for what is mythic. A spirit in such a piece may stand guard over the heap, or raise its owner where they fell.

A guard belongs to the body and stays until it is bones, five days, also over a restart. Then it lets go.

**Next.** Guards that grow with their owner, up to a boss with a toolkit of its own. The same beasts on the walls of a base.

**Decided.** The tutorial drops everything too, so that it can show later what falling means. Bodies rot, and what lasts stays for whoever finds it. Elites never stop growing.

**Next.** A lesson about falling in the tutorial. Graves, for whoever wants to bury a friend. Old bones that were there before anyone came.

## 23. Sleeping in the world

**Built.** Nobody can leave to get away: whoever quits lies asleep where they were.

Monsters find those who sleep in the open, walls and fire keep them off, and guardians stand watch.

**Settle.** How long does somebody lie there who never comes back? Forever, as it is.

## 24. Animals that belong to somebody

**Built.** Earthborn, frost, infernal and spectral deer, and wolves that are on the side of people. All have levels, everywhere.

**Plan.** Every creature that is not hostile can be **tamed, bonded and bred**: for food, for war, for work, or to ride. Horses come with it.

- **Bonding.** A tame belongs to whoever bonded with it, and by default to nobody else. So two people's animals never get mixed up.
- **Eggs.** All of them breed by eggs, whatever they are. They do so only inside a **stable**, where they sit and graze, and eggs turn up on the ground. An egg hatches bonded to whoever warms it.
- **Farming.** A **hoe** tills a field to flat farmland, at the cost of fertilizer. Then seeds, crops, and food automation.
- **Together.** Tames and spirits work the fields: more from a field, or sooner, each kind in its own way. What the animals leave in the stable is the fertilizer.

**How.** Under *What taming needs* in `how-it-is-built.md`. The order: the save first (an animal with a number and an owner), then taming a wolf, then riding, then stable and eggs, then the hoe. Till each field as one `Work`, as floors are, so that nothing has to be dug flat cell by cell.

**Settle.** What wins an animal over: food, time spent, or a game of its own like the spirits'? How many can one have before a server feels it? What becomes of a tame whose owner sleeps: it should guard the bed, as guardians do.

## 25. Hermits (later)

**Plan.** Soon after the first release: a very light tie to a language model. **Hermits** live in huts, or in a whole town of them, and talk. They hear what is said near by and spin it on, half sense and half not, which is just what a hermit would do. They have no hold on the game: no orders, no knowledge of it, only a
source of odd words that fill the world with story. The models can be our own small ones, raised on high fantasy.

**How.** The server keeps a list of who is near each hermit and the last few lines said there. It hands those to a module of its own process, over a queue, and says whatever comes back as a `Said`, in its own time. If nothing answers, the hermit mumbles from a table of phrases. So a server without a model runs the same game.
What players write is only ever text to it, and what it writes goes through `_plain` like any chat.

**Settle.** Which model, and whether it runs on the server's machine or on another. How a host turns it off. How often one hermit may speak.

## The browser

It is the whole game already. Still to come, in this order:

- **Land on the graphics card.** The noise it grows from gives the same bits in a shader as here, tried on 78 million places, and faster than on a processor. The ground near a player stays with the rules. Before it is trusted, one patch is compared at the start.
- **Trees by workers.** They are the one large job that is still done in between, and now and then a frame takes 40 ms for it.
- **A code to carry a name** to another browser or to a desktop, since the key is lost with the browser's data.
- **The list of servers on the page.** Community servers with a name on the web get on the list of the main one by themselves already, and a desktop shows them. The page should too. If there are many, a server should first be let on by whoever keeps the list, and a list could be kept apart from any server, for somebody else to look after.
- **Better sounds.** We have one of our own for everything (`view/made.py`), and they are simple. Music is missing altogether.
- **Fingers.** It wants a keyboard and a mouse now.

## Whenever they fit

Parries, blade against blade. Times in the log of a server, how many looked at its page and how many came in, and `service log` to read it. The time to each server on the list, and which of them friends are on. Reporting somebody to whoever hosts. A ban that several servers share.
