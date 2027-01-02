# Changes

A server and everyone on it need the same release. Worlds carry over from one to the next, unless it says otherwise.

## 0.4.39

- **A valley to begin in.** With `valley = yes` in `server.properties`, or `--valley`, a server has one start in place of six: on the shore of a lake 64 km across, in a valley some 320 km wide that snow mountains close in on every side. Nearly all of them stand over 10 km above the water, and the lowest way out is 11 km up. No river leaves it.
- **The first thing to see is the lake.** For 200 m each way from that start no tree stands, and one looks at the water on coming in.
- **Homes lie round that one start** twice as far out as round one of the six, and there is room for some 500.
- **It is a world of its own.** It is kept in `hosted-valley` or `hosted-survival-valley`, so a server that had another world before still has it, and gets it back with `valley = no`.
- **In a world of one's own it is the seventh place to begin,** or `--start 7`. `go valley` brings an admin there. Whoever hosts from the first page can choose it there too.
- The six starts are as they were.

## 0.4.38

- **Rivers.** From a pool in the heart of every giant two to eight of them run down the lowest way there is, meet, and end in a sea. They are 700 m wide on the plains at least, and 14 km at most. What stands in their way is cut through, so there are **canyons** with green floors.
- **Great lakes.** A river that reaches no sea makes one: up to 72 km across and 150 to 700 m deep. Their water is black over the deeps, and down there it gets dark and one sees only a few metres.
- **The water runs,** at 1 to 6 m a second, by how much of it has to pass and how much room it has. It carries swimmers and boats. It is white where it falls, and never freezes.
- **A loading page** shows while rivers look for their way. The first start of a new version takes some 10 seconds longer for it, and half a minute if the game has to compile itself as well. They are kept on disk after that, and what lies ahead of somebody is found before they get there.
- The land is another one wherever a river comes through, and small lakes near one are gone. None of the six starts is near enough to change.
- No oak or pine stands inside a great mushroom any more where an autumn forest meets another.

## 0.4.37

- **Mountains with caves are smooth.** Over a mountain full of them 95 pictures of 100 take less than 14 ms now. It was 47 ms. One in eight took more than 20 ms, and now it is one in a hundred.
- **Caves are there in time.** What is cut out of the ground is compiled: 20 ms for a column in place of 96, and a dozen at once no longer wait for each other.
- **Plants no longer stop the picture.** Sorting what grows round somebody took 29 ms every few steps. It takes 1 ms, and most of what the graphics card has of them stays as it is.
- **The land itself is compiled,** all but the poles: five times as fast. New worlds find their starts in half the time.
- It is the very same land, to the last bit. With a new version the first start compiles for some 20 seconds on the side. One can play meanwhile.

## 0.4.36

- **Autumn has red maples and yellow birches with white bark** between its orange oaks, and the ground is deep in fallen leaves.
- **Spring has real cherry blossom,** oaks in fresh green, and a meadow with flowers in the grass.
- **In winter grass looks through where the snow lies thin.**
- The floor of every forest has patches of moss, needles and twigs.
- `python -m world_base.view.sheets` can take leaves that have no material: it guesses how high they stand.

## 0.4.35

- **Three new forests, each with a season that never ends.** In an **Autumn Forest** the oaks are orange and leaves lie in drifts. A **Winter Forest** has snowy oaks and pines, snow on the ground, ice on its lakes, and it is cold. A **Spring Forest** is in pink blossom. From the first start the nearest autumn is 5.5 km away. There is no calendar: each is a place.
- **Giant mushrooms grow in Autumn Forests,** in groves, some as tall as a small tree. In the middle of a few groves stands one of 20 m, with a hollow foot and a door. An axe takes them, and they give mushrooms and fibre.
- **All leaves are new,** with real gaps to look through: oak, pine, jungle, acacia and mangrove each have their own.
- A tree with several trunks can be felled from any of them.
- `python -m world_base.view.sheets` mends sheets of leaves, too, and finds the holes between them.
- Trees stand in other places than before where a forest has a season now. Worlds from before go on, but may miss a tree or have one in the way.

## 0.4.34

- **Sound comes from all round.** With a 5.1 or 7.1 device one hears what is behind, and bangs and thunder go to the deep speaker as well. Nothing has to be set. The Settings page can go back to two speakers. A browser does up to 5.1.
- **Every sound carries as far as it should.** A sword is heard for 25 m, a clash of metal for 110 m, an explosion for 380 m. All of them ended at 45 m before.
- **What is far off sounds far off:** duller, and later. An explosion 200 m away is heard more than half a second after one sees it.
- Thunder comes from one side, and is fainter and deeper the farther the lightning was. Rain falls all round.

## 0.4.33

- **The whole world has new textures, and they are our own:** grass with separate blades, rippled sand, crusted snow, slabs of slate on cliffs, bark, planks, stone blocks and thatch. Each has true heights, so light falls into its cracks and joints.
- **The desktop and the browser have the same textures now.** The bought ones are gone, and the installer is 7 MB smaller. The sounds, effects and icons of the desktop are still bought ones.
- What lies low is darker. So grass and rock keep their look far off, where the relief ends.
- `python -m world_base.view.sheets` reads the zip of a material as it was downloaded, colours and heights together.

## 0.4.32

- **Trees have new bark, with deep ridges,** and the beds of rock in ravines and cliffs are new, too. They are from a sheet of our own. Grass, sand and all the rest stay as they are.
- **Without the bought textures, and in a browser, the ground is much richer:** grass, sand, rock, planks, blocks and thatch come from that sheet, four times as many dots as before.
- `python -m world_base.view.sheets` takes a sheet as an image AI made it, and mends it: it finds the lines, cuts off what neighbours left at the edges, evens out the light and makes each tile repeat. One tile can be changed on its own.

## 0.4.31

- **The noise that makes the land is compiled too,** and so are the cut edges and triangles of rock, for cliffs, caves and whatever is dug. Land comes in nearly three times as fast. It is the very same land, to the last step.

## 0.4.30

- **Three times as many great mountains, and walls between them.** Where two stand close, a wall of mountain goes from one to the other, a little lower than they are. Many of them close a ring round a valley.
- **Biomes lie closer together.** From wet land to dry it is less than half as far as it was.
- The sides of great mountains are smoother: they used to go up in small stairs.
- **High up, less is drawn that nobody sees.** All the land of a great mountain was sent to the graphics card, whichever way one looked. Now it is left out behind one's back like all other land.
- Nothing of a cliff's rock is compiled in the middle of play any more, whatever the land looks like.
- There are new places to begin, and a new map. The first two still face each other over a sea.
- **The land is another one** (land 9), so worlds from before do not go on in this version.

## 0.4.29

- **The rock of cliffs is compiled, with Numba.** It comes in about twice as fast again, and processor cores no longer hold each other up over it. The first start takes some seconds longer to do so, aside from everything else. Later ones find it on disk.
- **It needs one more package:** `pip install -r requirements.txt`. Without it, and in a browser, the same rock comes out of NumPy.
- The land under cliffs is worked out once for each 128 m, and all sizes of blocks share it.

## 0.4.28

- **Cliffs come in sooner, and hold the picture up less,** when one walks or runs over a mountain. Their rock takes about half the time to be worked out, and far less memory. It is the very same rock.

## 0.4.27

- **What stands under water is seen from above,** dimmed by the water over it: corals, kelp, what people build, and whoever swims there. Before, the water hid all of it but the tips.

## 0.4.26

It does not play with older releases. Two of the six starts have moved, so begin a new world: in one from before, homes are no longer where the starts are.

- **Two starts face each other over an ocean.** They are the first two on the list, each a few kilometres from its own shore, and 101 km apart, 83 of them water with islands in it. Row across in about two hours, or fly. There is no short way round on foot. The land by both is mild.
- There are still six. The other four are on other faces of the planet, and the one with the hardest land round it is gone.
- **Homes by the sea:** squares that are all water are left out, so they use up nobody's place.
- On the map where you choose, a white dot shows the start across the water.

## 0.4.25

It does not play with older releases.

- **Beaches are no longer bare.** The sea leaves driftwood on them, bleached and broken, and heaps of seaweed, most of it near the water. Both can be taken: driftwood for wood and sticks, by hand or faster with an axe.
- **Seaweed under water.** Seagrass stands in the shallows down to 14 m. From 7 m to 45 m there are forests of kelp, up to five metres tall, and all of it sways with the sea.
- **Five sorts of coral instead of one:** antlers, domes, tables, fans and tube sponges. They are larger, and stand close together in reefs. Below 30 m there are more fans and sponges.
- **Seaweed is a new thing to carry.** It can be eaten as it is, and does not keep for long. Sponges and seagrass give fibre.

## 0.4.24

It does not play with older releases.

- **The blocks of cliffs are solid,** every one of them, for people, creatures and blimps. Nobody can hide in them any more, on foot or flying. You stand on what you see.
- So cliffs can be climbed: a shelf up to 60 cm high is a step, and a higher one takes a jump.
- **Corners are cut off.** Where three sides of a large block meet there is a flat face of slate now, half a metre to two and a half along each edge. Nothing small grows over it.
- The thin rock past the edge of a cliff can be mined too. It belongs to the patch beside it.

## 0.4.23

It does not play with older releases.

- **Cliffs grow out of the slope now,** the way the walls of caves are made, only outwards. Blocks of a quarter, a half, one, two and four metres lie over each other, small ones nearly everywhere and large ones here and there. Before, each patch of 8 m was a flat plate with a blunt end.
- **The rock runs on past the edge of a cliff** by a metre and a half in full, and then thins out into single blocks over some metres more.
- **It is slate:** thin sheets that dip a little, run on from block to block and break off in shelves. The cells are only on the bare slopes between.
- What you mine leaves bare ground, and ore is never grown over. You mine it as before.
- On a mountain this costs the graphics card about half a millisecond more than before.

## 0.4.22

It does not play with older releases.

- **Far land is painted once for each dot of the picture.** First the graphics card finds out which spot of land each dot shows, then it paints those spots, and nothing that is hidden. Land takes it a sixth to a quarter less time again. It looks the same but for the finest grain.
- **Low-end mode,** in the settings under "If it is slow". Land beyond 12 km is a size coarser with it, and from 600 m on four dots share one spot, which is softer. Without it, far land is as fine as it was before 0.4.21.

## 0.4.21

It does not play with older releases.

- **Land costs the graphics card about half as much.** Each dot of it was painted nearly seven times, mostly with the far sides of hills that stood behind others. Those are left out now, and the sky is painted only where it shows. It looks the same as before.
- **Land beyond 12 km is a size coarser,** and a third fewer pieces of land have to be worked out. Which pieces are is decided again only every 7 km, so nothing flickers when you walk to and fro.

## 0.4.20

It does not play with older releases.

- **The small blocks of a cliff are one skin now,** as the walls of caves are: edges that stick out are cut, notches are filled, and nothing is drawn where two blocks touch. That is a quarter fewer triangles on a mountain.
- They stand out further, so that less bare ground shows between them, and so does the ore.

## 0.4.19

It does not play with older releases.

- **Cliffs are made of blocks now, and can be mined.** Small jagged ones cover nine tenths of every side. On them lie ledges, crags and a few giants up to eleven metres wide, in clumps, and the larger the rarer. They take the colour of the cliff.
- **Ore in cliffs:** some clumps have coal, copper, tin or iron in them, and mithril where it is high enough. One clump has one kind.
- What you mine grows back after an hour and a half, as everywhere. No rock closes the way into a cave or a mine.
- The cells painted on the rock between them are 80% larger and calmer.

## 0.4.18

It does not play with older releases.

- **Cliffs.** What is steeper than about 47 degrees is a rock face now, broken into large blocks of smaller ones. In ravines they keep the colours of their beds.
- **Nothing but ore stands on ground of 45 degrees and more:** no trees, no bushes, no loose stones.
- **A tenth of the boulders** in mountains and ravines. There is less to gather up while you walk, and the cliffs cost the graphics card next to nothing.

## 0.4.17

It does not play with older releases.

- **Void crystals** glow dark violet in the walls of caves and mines, under at least 60 m of rock, about as rare as diamonds. They take a pick of bronze. At a bench one becomes two heaps of void dust.
- **The void is a new kind of modifier,** and both the crystal and its dust draw it:
  - **Faded,** on armour: what lives out there notices you from less far, 9% for a usual one on each piece and 60% at most. Once it is after you that is no help any more.
  - **Hollow,** on blades: gives back part of its harm as mana, 4% for a usual one.
  - **Of the void,** on armour and shields: a *Magic Diffusion Rating,* 4% for a usual one. It adds up with that of orichalcum, to 40% at most.
- **Mistral** makes all of these on it twice as strong.

## 0.4.16

It does not play with older releases.

- **Your light has to be made, and it burns something.** Nobody has a lantern for nothing any more.
  - **A hand torch:** two of them from 2 cotton, 1 jelly and 2 sticks, by hand. Each burns for 10 minutes, and goes out in water.
  - **A slime lantern:** 2 steel and 2 glass at a bench, Crafting 15. It burns jelly, 5 minutes for each.
  - **A crystal lantern:** an ember crystal, 4 steel and 4 glass at a bench, Crafting 30. It is the brightest, and burns ember crystals, an hour for each.
- **T** lights the one you used last, or else the best you have, and puts it out again. The next of its fuel is taken from your bag by itself, and what is left in it keeps while it is out.
- **Everybody sees it:** a torch is in your hand, or on your back while both are full, and a lantern hangs on your belt. A small gauge shows how long you still have light.

## 0.4.15

It does not play with older releases.

- **Hold works in the tutorial, for whatever is in your bag.** It only let you have what your quests had woken, and said nothing about it. What the quests lend is still there as well.
- **Hold takes the piece you click.** With a sword in hand, a better sword was never taken up. And a piece that is worn out says so.

## 0.4.14

It does not play with older releases.

- **Armour of the new metals does something of its own.** This is for a full suit, and each piece brings a quarter of it:
  - **Instral** and **mistral:** you are shoved 40% less far, 40% less of a blow goes into bones and head, and 5% comes off the energy of every attack.
  - **Orichalcum:** *Magic Diffusion Rating: 10%.* So much is taken off what a spell does as it hits you. And it disturbs your own magic: mana and focus are 40% smaller.
  - **Resonium:** you lose 12% less health, stamina and magic, whatever takes them.
- **Astral-steel makes what is on it stronger:** every modifier on a piece of it counts half as much again, on weapons and tools too. And armour of it shines, so faintly that you only see it once your light is out.
- It all stands on each piece in your bag, and the sum of it on the page about yourself.

## 0.4.13

- **The anvil and the bench show one metal at a time.** Click a metal, and below it stands all that is made of it: a dozen things or so, where there were a hundred and more. What has no metal in it is under "Everything else" at the bench. The anvil begins with the best metal you carry bars of.

## 0.4.12

It does not play with older releases.

- **Seven new metals,** each with its own colour: orthralite, instral, mistral, orichalcum, resonium, astral-steel and darksteel. Tools, weapons, shields and armour can be made of every one. Orthralite is the next step after mithril, then instral, then mistral or orichalcum, and resonium or
  astral-steel at the very top, four times as good as bronze.
- **Four of them come from the fire as something new.** Mistral is instral and mithril, orichalcum is orthralite and instral, astral-steel is astral and steel, and darksteel is steel and the dust of a void crystal.
- **Their ores don't lie in the ground yet.** That comes with the deep caves. Until then an admin can hand them out. What each armour does besides protecting comes next, one after another.
- **What you meet carries mithril at best.** Anything above has to be made.

## 0.4.11

It does not play with older releases.

- **A furnace has a real fire.** It is cold until you lay fuel in, and wood will do: a log burns for 30 seconds, charcoal for 60, coal for 120. Ore only takes ore now, and the heat it needs comes out of the fire. All in all a bar costs about what it did, and mithril less. Steel
  still wants coal, which goes into the metal. The page of the furnace shows how long it burns, and so does a look at it.
- **It goes out.** Then it gives no light and no warmth, and doesn't keep away what comes at night. Furnaces from before are cold until somebody lights them.
- **The fire on your land is yours.** Others can't smelt with it, or lay anything in, unless you let them in.

## 0.4.10

- **There is room for more metals, hides and cloth.** Gear could be made of ten kinds of stuff at most, and six were taken. Now it is forty. Nothing new is in the game yet. A world from before is put right when it is opened, with every piece as it was, and older releases can't open it after that.

## 0.4.9

- **There is room for many more things.** Materials had numbers up to 99, and nearly all were taken. Now they have them up to 999. Nothing new is in the game yet. A world from before is put right when it is opened, with every piece as it was, and older releases can't open it after that.

## 0.4.8

It does not play with older releases: what a piece teaches is a rule that both sides go by.

- **A piece teaches Building once, when it stands.** Every load you brought to an outline was paid for together with all that lay there already. So six planks in a chest taught more than three times as much one by one as at once, and an outline could be filled and emptied for as long as you liked. Now whoever brings the last of it learns by what the piece costs.
- **From the source you need Python 3.14.** It said 3.12, and there the game does not start.

## 0.4.7

It plays with 0.4.0, both ways round: you can join a server of the other release. The server gets most out of it.

- **Pulling a cart no longer costs you frames,** nor anybody else. Each half metre that a cart rolled counted as a change of the whole world, so all grass and trees round everybody on the planet were looked at again, nine times a second. The same went for every tree that somebody felled and every wall that somebody put up, however far away. Now only what is near you counts, and a cart or a chest not at all.
- **One player can no longer take the server away from the others.** Somebody with a changed game could keep it busy with plants on the far side of the planet, or with one plank in and out of a chest thousands of times a second. What is out of reach is turned down at once, everybody hears of a chest or a cart sixteen times a second at most, and once a second if they are far off. And each player gets a fair share of the server's time: whoever wants more has to wait, and the others don't.
- **A server that stood still for a moment throws nobody out any more.** All that people had done meanwhile came in at once, and that looked like a flood. Now it is taken in a little at a time.
- **People can come into an old world without everybody noticing.** All that was ever built was written down anew for each of them. Now it is written once. If many come at the same time, they take turns.
- **And they can come in at all.** Once enough had been built, some 40,000 pieces, the welcome was larger than what the game read at one go, and it waited for the rest for ever. For such a world you need this release yourself.
- **Something that goes wrong in the world no longer ends it for everybody.** The server says what it was and goes on.
- **A server forgets old news.** It kept every hole and every piece it had told anybody of for as long as they stayed.

## 0.4.6

- **A server uses more than one core.** It checked what everybody did one after another, and wrote to them one after another too. Now several threads of Type Sister do both at once, for all who can't be in each other's way, and it comes to exactly the same. 75 busy players, in one town or each at home, get nearly all of the sixteen pictures a second, and an answer in about a fiftieth of one. At 100 it is thirteen or fourteen pictures, and an answer in a tenth. That was measured on a processor with eight cores, of which the server had four.
- **Checking costs little more than half of what it did,** also on a machine with few cores, and in your own world. Walking, digging and standing on what was built are worked out with less asking twice. The rules are the same, to the last step.

## 0.4.5

- **More people can be at home at once.** Every animal and monster looked at every player and every other creature on the whole planet, sixteen times a second. Now it only looks at those around it, and does exactly what it did before. 35 busy players, each on their own land, get all sixteen pictures a second, where the server used to choke on them.

## 0.4.4

- **Twice as many people fit into a town.** What others see of you and of every creature was worked out and written down again for each of them. Now it is done once and everybody gets the same. Fifty busy players in one town get nearly all of the sixteen pictures a second, and an answer in about a twentieth of one.

## 0.4.3

- **Nobody disappears when a line hesitates.** A fifth of a second without news, and every creature and player was gone from the screen until it came back. Now they stand still where they last were.
- **A server with too much to do shows you the present.** It used to work through everything it had missed first, and that made it later still. With 35 busy players in one town an answer came after more than a second, and now after a tenth. Creatures and players may move less smoothly then.

## 0.4.2

- **Digging stays quick, however much is dug in one place.** The ground was worked out anew from every hole ever made there, with each new one. Now only what is new is looked at. The ground itself comes out exactly the same.

## 0.4.1, for servers

Only the server's side changed: whoever has 0.4.0 plays on it as before, and nobody needs to download anything.

- **The limits on addresses hold for IPv6 too.** One line there has more addresses than anybody can count, and each of them passed for somebody else. Now they count as one, for connections, for new names and for bans.
- **Land is not used up by names that nobody plays.** A home that nobody touched is free again after a day, if whoever got it played for less than ten minutes. Come back later than that and you get another one, and begin there.

## 0.4.0, a home of your own

The rules changed, so it does not play together with anything before it: a server and everybody on it need 0.4.0. The land is the same, and worlds of 0.3.5 and 0.3.6 carry over with everything in them. An older release no longer opens a world that 0.4.0 has played in.

- **Everybody has a home.** On a server you begin on a square kilometre of land of your own, near the start you choose, half a kilometre up and down as well. A house with a bed stands on it, a warehouse with six chests, and a fenced field with lights, for the farms of 0.5.0. All of it is yours to change or take apart. Nobody else can dig, build, fell or take anything there, blast it or open your chests, and no player can hurt another on it. They can walk through, and at night monsters still come.
- **Let your friends in:** on the map (page M) you see your land, everybody else's homes, and who may do on yours what you do.
- **Land round the starts is kept for homes,** eight kilometres each way. You can dig and gather on what nobody has yet, but not build. **Out in the wilds** you may build anywhere, and nothing protects you there. A home that nobody ever touched goes to somebody else after thirty days away.
- **New to build:** a post fence, and a gable that closes the end of a house under its roof, of wood or stone. Posts, beams, doors and torches are of sawn wood now, and not of planks. **Pieces that lie inside each other no longer flicker.**
- **Those with a name aim ahead of you.** Until now, whoever ran straight on was never hit. One that glows purple now leaps some of the way to where you will be, and the far larger ones nearly all of it. Turn, stop or run back just as it leaps, or counter it. Common ones leap at where you are, as before.
- **Arrows drop.** Aim a little higher the farther it is, and bend the bow all the way: hardly bent, an arrow falls four times as much.
- **Heavy blows make you bleed,** for a minute and a half. A bandage from plant fibre stops it. **A long fall sprains your ankle:** no running for five minutes, or until you put a splint on it, from sticks and cord. Page U says what you have, and a click there sees to it.
- **Cold gets into your legs.** After five minutes in the snow without warm clothes you walk slower, and after fifteen a lot slower. A fire or a coat undoes it quickly. **In the heat you get thirsty faster,** most of all while you work. The first time, the game says what it is.
- **Nothing makes you crawl.** However much you carry, pull and suffer at once, a quarter of your pace is left.
- **Safe starts.** On a server, nothing new comes to hunt you within 100 m of a start, and if you fall there you keep all you carry.
- **Wolves come in real packs,** from three to fifteen, and spread out.
- **A day lasts half an hour** and not an hour, so nights are shorter and come more often. Hunger, thirst and rot go as fast as they did, by your own clock. The hour in your world will be another one, once.
- **Gear raises your skills.** Pieces you find or infuse can give levels: Attacking on blades and helms, Defending on shields and coats, Mining on picks, and so on for thirteen skills. A mythic one may raise every skill. *Yourself* (Tab) shows what you have learned and what comes on top. Recipes and quests still ask for what you have learned.
- **Five new draughts** from the cauldron raise skills by 6 levels for 15 minutes: for war, the hunt, the mind, work and the forge. Only the last one you drank works.
- **A clear head makes wise.** The fuller your Focus, the more Wisdom you have, up to half as much again, until you spend it. So sit down with the spirits before a hard place.
- **Levels go to 50 for now.** You can learn on past that without end, only each level takes a little more than it would have. Health, Endurance, Meditation and Wisdom go on as before, but past 50 the bars grow slower and slower. More levels come with more to do, and then you keep all you have.
- **Leave the game in meditation.** Sit for ten seconds and quit, or quit beside a bed, and you are much safer until you are back: a shield round your body takes the first blows, monsters find you a quarter as often, and what you built within 40 m is at least half as hard again to break. *Leave the game* says beforehand whether it counts. Not within half a minute of a wound.
- **Your guardians strike back** at a player who hits you in your sleep.
- **Totems.** With Wisdom, R sets one up when you are not building: a ward against blows, a hearth that gives back health and stamina, or a watch that gives light and hides you from what hunts. One at a time, for ten minutes and 30 mana.
- **What you pour stays.** Water, magma and sap are still there after the server was restarted.
- **A server counts** what everybody does together, and its web page says so. It also begins to count what players do for others and to them. Nothing follows from that yet.
- **Weapons do more than harm.** Each spends its force in its own way. Swords cut. Greatswords shove, and can break bones. Daggers and arrows go in deep, and what they hit bleeds, more with every hit. Magic gives a small push. Horns, teeth, slimes and guardians have theirs too, and it works on creatures as well as on you.
- **Shoves.** A heavy blow or a blast moves you, even through a shield. How far goes by what you weigh, with all you carry. A shove never takes your swing away.
- **Broken arms and legs.** A crushing blow that takes a quarter of your health can break one, and so does falling some sixteen metres. An arm makes swings and draws slower, a leg takes away running. A splint sets either.
- **Blows to the head,** in three levels. Dazed, your view sways. Concussed, your hands are slower too. Badly concussed, so are your feet, and that only passes while you meditate, in healing air or with a red draught. If a swaying view makes you ill, the settings darken the edges instead.
- **Three new things gear can have:** deeper wounds, more for the bones, and harder shoves.
- **Whoever fell while something leapt at them** could find it on dry land, at the height of their bed. No more.
- **You see others fight.** Their swords, daggers and greatswords swing along the very way they hit, and before that you see which way a weapon is held back, or that a bow is drawn. You hear it too. Until now their arms hung still.
- **Skeletons fence.** They come as swordsmen, with greatswords, as rogues, archers, frost adepts and brawlers, and wear what they fight in. Their weapons and armour do for them what they would do for you. Over their heads stands how good they are, from 1 to 10: the harder the land, the better. You see a weapon held back before it comes. Step out of its reach, step aside or counter it, and keep moving: a blow comes about every 0.8 seconds, and they step after you. The good ones raise their shield when you hold yours back, so wait until they strike, or go round it. A shield that takes too much breaks, and then they stand there out of breath.
- **Nights begin quietly.** A new home meets a couple of packs on its first night, and not a swarm. Each night one more finds its way there, and whatever nobody fells comes again and brings others. Fell them and your nights stay quiet. Leave them, and after some days it gets crowded.
- **Wardens.** Where the nights are crowded, wolves come more often, and people in green walk by in twos and threes and hunt what hunts you. Some evenings you hear that they have been through already.
- **A tanning rack and a loom.** Leather is made at the rack now, from a hide and fibre, and needs no jelly any more. The loom makes cloth, and canvas moved there from the bench.
- **Robes.** Hood, robe, skirt and shoes of cloth, in the colour of your clothes. They stop less than leather, but each gives 5 % more mana and focus.
- **Cotton and sheep.** Cotton grows wild in warm, open land. Sheep graze there in small flocks and let you come close: press E to shear one if you have a blade. The wool grows again.
- **Fixed:** two skeletons fought each other and forgot about you, once an archer's arrow had hit the other.
- **Water and magma lie on slopes** instead of hanging over them, and so does the rock, ice or wood they leave.
- **What a quest brings waits for you.** It no longer drops into your bag, where a pile of ore could slow you to a crawl. Take it under Quests (Tab) whenever you like: it says there what it weighs.
- **Long bars stop short of the weapons** at the bottom of the screen, and no longer run under them.
- **The war hammer.** From a bench or an anvil, or key 9 a second time. It cuts nothing: all of it goes into bones and into the shove, metal stops only half as much of it, and skeletons break under it. Hold it back for three quarters of a second, or there is hardly any force in it. How fast you swipe does not matter.
- **A blade held out is dangerous.** Whoever runs onto the end of a sword, a greatsword or daggers brings the wound along themselves, and so does whoever charges with one held out. The faster the two of you close and the heavier you are, the worse. Walking into somebody does nothing. Stop or turn in time, and you are not on it. What leaps at you from the wild lands on it too, once for each time you hold it back. Holding it costs a little stamina, and good skeletons know the trick as well.
- **A raised shield** is held before the chest, where others can see it.
- **A server that is told to stop stays stopped.** On Windows it could happen, very rarely, that it was started again.
- **The first web page** takes you along on the train, through five lands, and says how many are playing right now.
- **Toxic rain** is rarer, and over sooner.
- **Ore is in the caves now.** In the open there were hundreds of pieces wherever rock showed. Now it is one in 200 places there and by lakes, and the walls of caves have several times as much as they had, narrow ones in ravines most of all. So find a cave, bring light, and set up beside it. The sea bed is as it was.
- **Coming back to a server no longer makes you untouchable.** Whoever left and came back could not be struck by anything for as long as they had been there before.
- **No more standing still when you come down from a flight.** Where nobody had been yet, the picture could stop for up to several seconds, because the caves below you had to be found first. Now that is done on the side while you are still up there, and grass and trees come a moment later if they have to. The caves are the same.
- **Mines and mountains no longer bring a browser to its knees.** By a mine there were one or two pictures a second for 40 seconds and more, because the page looked for every vein of ore for 600 m around by itself. Helpers in the background do that now, only for what is near enough to see, and the trees no longer wait for it.
- **Trees by a mine stand there within seconds on a desktop too,** and rock is cut into cells four times as fast. Every cave, every hole and every vein is where it was.

## 0.3.6, land without holes

The rules and the land are those of 0.3.5, so worlds carry over.

- **The land is there at once.** Your graphics card lays all of it to the horizon the moment you arrive, with its mountains and seas. Ravines, lakes and small hills grow out of it, the nearest first: on a fast computer in a second, where it took more than three. In a browser it takes about 5 seconds and not 7.5, and there are no more holes to look through.
- **Flying very fast,** you always have land below you. What you would only race past is left out until you slow down, and then it fills in right where you are.
- **It needs nothing from you.** The game checks at the start whether your card counts right. If it doesn't, the land is made as it was before.
- **Land is made several times faster on Windows,** card or not. All cores were waiting for each other.
- **Trees and stones keep up when you fly off.** While the land still loaded they came last, and at 1,000 km/h you flew over bare ground. Now they go first, and what you have left behind is no longer made.
- **Tidier over a long evening.** What the game no longer needs on the graphics card is let go of by itself, and Python clears up while you stand still or have a menu open.

## 0.3.5, a land to build on

**The land is another one, so every world begins anew, and so does everybody in it.** The old one stays in its file. It does not play together with anything before it: a server and everybody on it need 0.3.5.

- **Rougher ravines.** They wind, get wide and narrow, deep and shallow, with side cuts and broken walls.
- **More water in them.** Pools lie behind sills of rock along most ravines, more than twice as many as there were.
- **Under the sea there is something to find.** Coral stands in reefs, and copper, tin and iron lie on the bed from a few metres down. The deeper you dive the more there is, down to about 60 m, and mithril lies where hardly anybody gets. You have 40 seconds of breath.
- **More in the walls of caves:** half as much again of everything that lies there. The open rock of deserts has half the ore it had, since there was no reason to go anywhere else.
- **Kestrel Heath lies somewhere else,** some 7,000 km away: on open grass again, with a giant to be seen and a pond near it. The other five starts are where they were.
- **Some ground is kept free.** Ruins will stand there one day, so nothing can be built on it. It is less than one part in two hundred of the land, and the game says so if you try.
- **Pieces join.** Look at the edge of a floor, and the wall before you stands on it, turned to fit. At the end of a wall the next one goes on, and on top of it lies a floor or a roof. Doors find their doorways, posts their corners, stairs the next stairs, and a wall torch has its back to the wall. Outlines count like what stands, so a room is a few looks and as many clicks. The wheel and R do what they did, and **Backtick**, the key under Esc, lets pieces go anywhere again.
- **Think again, from where you stand.** With a piece before you, the outline you look at is golden, and **X** takes it away, as far off as you can put one down. Hold X, and all of your own near by turn red, and go two seconds later. Let go in time, and they stay. What you brought to one comes back to you, but for that you have to step up to it.
- **Easier to see what you build.** The piece in your hands is brighter than the outlines that are down already, the line under the crosshair has a shade behind it, and it says why a piece can't go somewhere.
- **Your legs walk again after you sat down.** Whoever had meditated, or sat in a boat or on an engine, stood up but never quite: from then on their legs stayed still and both arms swung together, until the game was started again. It was the same for everybody one saw get up.

## 0.3.4, less to draw

It was never released by itself. All of it is in 0.3.5.

- **Measure this computer.** If the game is slow, open Settings and click it. For about a minute you stand still while one thing after another is left out of the picture: the ground, trees, grass, bodies, water, rain and more. Then a table says what each of them takes, on your graphics card and in Python, and whether it is the screen or the browser that holds the pictures back. It rains hard meanwhile, but only for you. Esc breaks it off. You can copy the table, and it is sent nowhere.
- **A browser that does not use your graphics card** is told apart before you play. The page says so if it draws on the processor, which makes the game crawl, and names the card otherwise.
- **Less to draw.** Land and trees that are out of sight are left out, which is most of them. You see no difference, except that it is a little faster.

## 0.3.3, hands on the shafts

The rules changed, so it does not play together with anything before it: a server and everybody on it need 0.3.3. Worlds carry over.

- **Any name may come in.** On Windows, somebody whose name has a letter from another country stopped a server that runs without a window, and an emoji in the chat threw out whoever said it.
- **A page that is open when the server changes to a new release** loads it by itself. The link to the installer leads to the release that runs there.
- **Names are looked at more closely.** A new one can't have two spaces together, which looked like somebody else's with one, and needs a letter or a number. Whoever has such a name already keeps it. If a name is refused, the game says what one may look like.
- **Nobody can write into a server's log** by sending it nonsense, and an `orders.txt` in the wrong encoding no longer makes a server deaf to `stop`.
- **Bats come down before they bite.** They leapt from so high up that they could only miss whoever stood still. Now they find you in a ravine too.
- **No sword in your hand that lies beside your body.** After a fall you have what you still carry.
- **A bow needs breath.** Out of stamina the string goes slack, and no arrow flies.
- **"Your bag is full" only when it is.** Undoing the straps of a body says now if you are out of breath or too far away.
- **Your cart rolls after you smoothly,** its wheels turn the right way, and whoever walks slowly behind a load takes short steps instead of gliding.
- **Hands on the shafts.** Whoever pulls a cart or a body holds on to it, and only their legs walk. Everybody near sees it too. Strike, block or cast, and the hands let go for as long as that takes. If a cart is lost on the way, or left behind because an admin begins to fly, the game says so.
- **Easier to look at.** Several of the same name behind each other share one tag that counts them. The dead lie with their arms and legs spread. Rainy nights are a little lighter, and a sword at rest is held lower.
- **For whoever ships versions of a server: a launcher.** `python -m world_base.service install --versions` sets it up. It keeps several versions beside one world, goes to a new one and back again, and copies the world each time. If a new version does not come up, the old one runs again and the world is as it was. [Hosting](documents/hosting.md) says how. A server installed without `--versions` stays as it is.
- **For whoever hosts: `server.properties`.** Everything a server is started with stands in one file beside the worlds, with a line on what each does. A wrong line is named, and nothing starts. The order `reload` takes over players, password, per-address and about while it runs. A server that is installed already moves its flags in there by itself, and one that is started with flags works as before.
- `python -m world_base.service set players 64` changes a line of it. `LORE_SAVES` says where the worlds are, if not beside the game. `--check` says whether flags are right. A world that a newer release has played in is refused, instead of losing what this one does not know.

## 0.3.2, mown grass

It plays together with 0.3.0 and 0.3.1.

- **A server no longer dies of mown grass.** About an hour and a half after grass was cut, the server stopped, and stopped again every time it was started. A world this happened to needs nothing done to it: the grass grows back.
- **Tidier types,** for whoever reads the source: the strict check of the world and the view comes up clean.

## 0.3.1, sound and a body

It plays together with 0.3.0: a server and its players may have either.

- **Sound in the browser,** and for whoever runs the game from the source: a sound of our own for everything that happens. N turns it off and on.
- **Two sets of sounds on a desktop.** The page of the keys is called Settings now, and there you can switch between the HoaKit sounds and our own while you play.
- **Your own body.** Look down in first person and you see yourself: chest, legs, boots and whatever armour you wear.
- **A proper walk.** Legs have knees, take turns, and go the way you go, sideways and backwards too. On a fast screen they hardly moved before, seen from outside.

## 0.3.0, the first release

Everything there is so far. The [README](README.md) shows it, and the [system guide](documents/system-guide.md) explains it. In short:

- A planet far larger than Earth, the same for everyone from one number: six starts, lakes, caverns, old mines, giants 85 km high, and frozen poles behind oceans.
- Fighting by timing, with a counter for every weapon. Magic by gathering. Spirits that come to those who sit still, and guardians that stay.
- Mining, smithing, gems, crystals, runes and modifiers. Building, with locks, theft and siege.
- Water, magma, steam, weather, day and night, hunger, warmth and breath.
- Boats, engines, wagons and blimps, and orbs that fly a blimp while its owner sleeps.
- A volcano in the north, sprites on the ice, and charges out of a cauldron.
- Deer to hunt, and wolves that take your side.
- An installer for Windows, with everything in it.
- The whole game in a browser, in the same world as desktop players, and a first page that says what to expect.
- Servers for friends or for everyone, where everybody stays in the world when they leave. A list of them on the first page, that any server can keep and any can be on. Encrypted connections. See the [hosting guide](documents/hosting.md).
