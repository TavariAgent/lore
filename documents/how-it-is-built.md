# How it is built

An integer planet that is generated, never stored. Land is laid down in layers of integer noise, grown in segments around a player, with a
signature both client and server can agree on. Everything on it that people do or change is a rule that both sides run on whole numbers.

How to play is in `system-guide.md`, what is still to come in `roadmap.md`, the story in `lore.md`.

    python -m world_base.view --dev          # as the admin: press / and type help
    python -m world_base.view --throwaway    # a world that is not saved
    python -m world_base.view --lag 150      # with the server 150 ms away, each way
    python -m world_base.host                # a server for others, on port 4477
    python -m world_base.world               # no window: stand, fly, walk over an edge, print timings
    python -m world_base.pack                # once, for the bought sounds: see The kit

**Where to add things.** Almost everything is a row in a table, and the menus, the tests and the admin's orders read the same tables:

| To add | Write a row in |
|---|---|
| a material, gear, a recipe | `things.py`: `MATERIALS`, `FAMILIES`, `RECIPES` |
| what a plant gives | `things.GIVES`, and the plant in `plants.KINDS` with a shape in `shapes.py` |
| a piece to build | `works.PIECES` |
| a weapon | `things.FAMILIES`, `combat.MELEE` or `CASTERS`, `combat.COUNTERS`, `figures.IN_HANDS` |
| a skill, a quest, a creature | `life.ATTRIBUTES` or `skills.py`, `quests.QUESTS`, `creatures.KINDS` |
| something a player can do | a `@confirm` function in `actions.py` or `crafts.py`: see *confirm* |
| a key | `view/keys.DOES` |
| a page of the menu | `view/pages.py`: a function that gives columns, and its name in `Menu.columns` |
| an admin's order | `admin.ORDERS`, `view/console.COMMANDS` |

## The numbers

| Thing | Value |
|---|---|
| Face of the planet | N = 2^20 - 1 tiles across (about 67,000 km). There are six |
| Around the planet | 4 N tiles, 268,435 km. Six faces hold 53 times the surface of Earth |
| Tile | 64 m = 2^16 steps of about 1 mm |
| Quad | 4 m, 16 to a tile: the finest ground, and the unit of noise, mesh and collision |
| Position | `tile << 16 \| local`, one integer per axis; x also carries the face |
| Brick key | face 3, x 20, y 20, height 20 = 63 bits |
| Segment | 31 x 31 quads = 32 x 32 corners, at every level |

A tile is 16 quads, so the first levels step by 4. Beyond a tile the levels are built
from the factors of N = 31 x 3 x 5 x 5 x 11 x 41:

| Level | Mesh quad | Segment width |
|---|---|---|
| 0 | 4 m | 124 m |
| 1 | 16 m | 496 m |
| 2 | 64 m | 2 km |
| 3 | 192 m | 6 km |
| 4 | 960 m | 30 km |
| 5 | 4.8 km | 149 km |
| 6 | 52.8 km | 1,637 km |

Each level covers a face with nothing left over and nests exactly in the next.

## The planet

`planet.py` folds six square faces into a closed world:

- **Every tile is a true 64 m square.** Flat ground folds over an edge without stretching,
  so digging, building, caves and walking work there exactly as anywhere else.
- **Crossing an edge is at most a quarter turn**, which is exact in whole numbers. The
  grain underfoot may turn; the player's view does not.
- **Straight on is home again** after four faces, from anywhere, in any direction along the grain.
- **x carries the face**: `x = face * 2 * size + place along the face`. The spare half on
  either side means a neighbour is plain addition, even past an edge. `home(x, y)` gives a
  place its proper name, and is only needed to look something up.
- **The eight corners** are where three faces meet instead of four, so they cannot lie flat.
  Each is sunk under 3,000 km of level ocean, where the fold cannot be seen.
- **Land shares its edges.** Each face has its own noise, and within 33 km of an edge the
  two fade into each other. Both sides give the same integer there.

What is drawn is a true ball. What is stood on is the flat, exact ground, and the two
agree to far below 1 mm within 100 m. The compass, the map and the sun come from the ball.
Until there is a day it is afternoon everywhere.

Caves keep 100 m clear of the edges.

## The land

Sea level is exactly 0. `terrain.py` lays the land down in this order. The first step's
noise is kept in `Fields`, and every later step reads it instead of hashing its own:

1. **Surface**: sine and Perlin over everything, bent sideways, with scattered points
   pushed up. Plates and faults come from here too.
2. **Humidity**: weather, then the ground's say. Coasts and basins hold water, heights
   and crests shed it.
3. **Features**: each biome's own small noise. Dunes in deserts, lumpy floors in forest
   and jungle. Then **bumps**: two layers of scattered points, 104 and 36 m apart, each a bulge or
   a pit, up to seven times as tall in jungle as in desert. `BUMPS` sets how much.
4. **Mountains**: sharp simplex ridges in belts along the faults, wherever the ground is
   already lifted. No biome is asked, so any biome can have them.
5. **Giants**: a few lone mountains, 14 to 78 km above the land they stand on. See below.
6. **Oceans**: where the ground sinks, the surface runs again upside down and falls away
   exponentially, to about 10 km.
7. **Ravines**: the carve grows from the hashes of the scattered points. In its own dry
   humidity zone it spreads outward. It never cuts below the sea. `WINDS` bends its lines, `VARIES` makes it wide or narrow, deep or shallow.
8. **Lakes**: water that stands above the sea. See below.

Caves come last, and are holes, not heights: see below.
Sizes and heights are the constants at the top of the file. Cell sizes are in quads.

`biomes.py` names the result:

| Humidity | Biome |
|---|---|
| under 28% | Desert |
| 28 to 42% | Savanna |
| 42 to 58% | Grassland |
| 58 to 72% | Forest |
| over 72% | Jungle |

Altitude overrules it for Deep Ocean, Shallows, Beach, and Tundra above 900 m. Mountains
and ravines are features and take their biome's name: Jungle Mountains, Savanna Ravine.

**Forests of one season.** `seasons.py` lays a lattice over the land, 8 km from point to point. Each point is of spring, autumn, winter or none, and they fade into each other. Where that is at least half, Grassland and Forest are called
Spring, Autumn or Winter Forest. It is worked out from the place alone, so nobody has to be told, and nothing of it is in the packed climate. The screen does the same sum in the shader (`SEASONS` in `view/shaders.py`), and `test_seasons.py` compares the two.
Trees come from `_TREES_IN` in `plants.py`, and where two meet they stand mixed. Winter counts as a third of a pole for the warmth of the air (`CHILL`), and freezes lakes. Nobody begins in a winter.
**Giant mushrooms** stand in groves (`_groves`), and a great one has a ring of stems for a wall with a gap for its door, and nothing else within 8 m.

### Compiled

The dearest of it runs as loops compiled by Numba: noise and cliffs in `kernels.py`, the shaping of the land and lakes in `shaping.py`, rivers in `rivers.py`, caves and digging in `hewing.py`, and which plants
are drawn in `view/gather.py`. Beside each stands the same with NumPy, for browsers and for whoever has no Numba. Both have to say the very same, to the bit, or people fall through the
ground, and `test_kernels.py` holds them to it. So whoever changes a rule of the land changes it in both. Only light and shade in caves may differ in the last place of a float.

- What is compiled is kept on disk. Its name says which numbers and which other kernels went into it, so a new number in `terrain.py` is never met by old code.
- `bluffs.ready` has all of them compiled aside when a game or a server starts. Until that is done everybody has the NumPy. A new kernel has to be called there too, with the kinds of arrays
  it gets later, or the game stands still when it is first needed. A test in `test_cliffs.py` looks for that.
- Not compiled: the poles, the volcano and what two faces share, which few places have, which plant stands where (`plants.plot`), and the looking about of `coasts.py` itself.

### Lakes

`lakes.py`. `Land.water` says how high water stands at every corner, 0 being the sea's own level, and it shows wherever the ground is lower. Whoever
asks about water asks `ground.water(x, y)`: swimming, boats, flames, fluids, what grows, where creatures go, caves.

- Each of four `SORTS` (great lakes, lakes, ravine pools, ponds) divides a face into squares, and a square holds one or none. It looks for the lowest
  ground in its square, asks the land on two rings around how low it gets, and lies half a metre under that. So nothing has to hold it in.
- A ravine has no rim along its length, so its pools get a sill of rock at either end. Rivers that step down from one to the next were tried for
  0.3.5 and left out: floors here fall too steeply and unevenly for a bed on corners 4 m apart, so a tenth of the water stood over its own banks.
- A smaller lake gives way to a greater one. All keep clear of the seams, so there is nothing to mix there.
- Finding out about a square costs some 60 places, and is remembered. Round a player that is little. Places scattered over a country would each pay
  for it, so whoever only glances asks `grow(..., wet=False)`.

The land's own mesh draws the water a second time, at the height each corner says, so the shore is the ground's at every distance.

### Rivers

`rivers.py`. A face is laid out in countries of 1,856 km, four giants wide. All rivers of a country are found together, from the seed alone, and none comes near its border. So a place asks one
country, and there is no seam.

- **The way** is found backward, on a net of 2 km: from every sea up, always the lowest spot next. So each spot knows its way down, over the lowest gaps. Inside a giant each river has a slice to itself, from the pool to the foot.
- No river cuts deeper than 1,200 m through what closes a valley. It ends there instead, in a great lake, so closed valleys stay closed.
- **The flow** is what the giants give, added up where rivers meet, and the width, the depth and the current come from it.
- **The level** only ever falls, and is under the ground on both sides. Where the ground is lower all the same, a bank is raised.
- **Carving** (`carved`) is done for each place of a piece of land: the bed, a flat floor, walls. It is the last step of `terrain._face`. Land coarser than 960 m from corner to corner has none, so from very far away rivers do not show yet.
- The level of running water is odd, in steps, and that of still water even. That is how everybody knows which it is: `ground.runs`, the ice, the shader.
- `grow(..., wet=CUT)` is the land with its rivers and without lakes, for whoever asks where the ground lies. With `wet=False` there are no rivers either, and a canyon may be 10 km deep. So only whoever looks over whole countries may do that.
- Every machine has to find the same ones: no sine, no `hypot`, only what IEEE 754 fixes.

`waters.py` has them ready. A country takes 1 to 3 seconds, and then lies in `world_saves/rivers`, under a name that changes with the rules of the land. Games and servers ask for those within 200 km of whoever plays.
Those needed at once are found behind a page (`view/waiting.py`). A browser cannot compile, and would take minutes: it gets the files from its server at `/rivers/`. That looks for one it has not got only if whoever asks is in the game, and answers 202 until it is there.

### Ground for ruins

`ruins.site(seed, x, y)` says which ruin a place belongs to, if any: its middle, how wide it is, which way it faces, and a number to build it from. It only asks the land, so both
sides know the same without a word. A face is divided into squares of 2 km. Less than half of them hold a site, on dry and fairly level ground, never over an edge.
Nobody but an admin puts anything down there: `crafts.may_build` says so, to the rules and to whoever draws the outline. Digging is allowed.

### Under the sea

`plants._below` picks what stands on the bed, down to 500 m: five sorts of coral in reefs while there is light, seaweed where there is no reef, by the same noise upside down, and ore. Ore gets richer down to `RICH_M`, and coral a little. What is in `WEEDS` sways as a whole: the vertex shader leans it by its height. On a beach, below 2 m, `plants._washed_up` picks what the sea has left.

### Starts

`starts.py` finds six. Two face each other over a sea on face 0, and the others are on the four faces that are mildest: grass, no ravine or mountain within 2.4 km, a giant in sight if there is one. It takes a minute or two, so those of our
seed, and the picture of the planet, come with the game in `world_assets/world_maps`. **After changing the land**, raise `GENERATOR_VERSION` and run
`python -m world_base.view.chart` to make them again. A test fails until you do.

`valleys.py` finds a single start for everybody, as an offer beside the six (`open_host(valley=True)`). Nothing is changed in the land for it: a valley that is closed by more than 1,200 m ends its rivers in a great lake, so there are many. It looks at the lakes of the countries round the middle of face 0, the nearest first: how high nine tenths of the wall stand, how much of the land round each shore is good for homes, whether there is a way out below 1,000 m over the water (`rivers.drained`, asked from the lake outward, on carved land), and then for the door. That one wants even ground 64 to 190 m from the water, nothing wild within 600 m, and the lowest grass within 2 km. Where there is no such door it may lie farther off. Ours comes with the game as `valley_2026_v9_1.json`. Another world needs up to 40 seconds, and if it has none, its valley is the first of the six.

What is different in such a world goes over in `Welcome`: `rings`, since homes go 16 squares out and not 8, and `cleared`, round which `Ground._cleared` lets no tree stand for 200 m. A client knows from `commons` where people begin (`valleys.told`).

`coasts.py` finds the two. From afar, one spot every 4 km, it lays the shore over itself, moved 28 to 88 km in 24 directions, and keeps what has only sea between. Each end is then gone over closely: a door on grass, at most 7 km from the water, with land for homes on at least 55% round it. A line from door to door has to cross 15 km of open water in one piece. It has to be an ocean: half of all within 48 km of its middle is sea, and nobody gets round it over land in 200 km. If there is no such pair nearby it looks farther out, up to some 14,000 km, eight areas at a time, and without any there is one start on each face, as before. `RULE` goes up when starts are chosen in another way, since they are kept in a file.

`LEVELS` says which levels to come with, for each kind of land. Only the map reads it.

### Giants

Each 464 km square of a face has room for one, and its hash and the land there say whether it stands.
Small ones are far more common than great ones. It
keeps clear of the planet's edges, so it is never cut by one.

- **Shape.** A cone that steepens toward the top, 45 to 145 km from middle to foot, ribbed by seven sizes
  of the same folds as any mountain.
- **Walls.** Two giants in squares beside each other, at most 500 km apart, are joined by a wall of mountain. Its crest is at 78% of the line from peak
  to peak, and lower in the middle. It swings to and fro in waves made of parabolas: our noise is too coarse for something that long, and put steps of 20 m
  in its sides. For the same reason the distance from its middle is counted in sixteenths of a quad. `bedrock.py` does the same sums on the graphics card, to the bit.
- **Valleys.** Where walls close a ring there is a valley with no way out. One face has some 500 of them.
- **Air.** It thins by e every 16 km and is clear for 110 km, both about twice Earth's, so a giant shows from a thousand
  kilometres off. Snow ends where the weather does, about 30 km up. The air itself ends at 400 km.
- **From afar.** `giants()` says which tops stand over the horizon, and `plan` covers those as `landmarks`, however far
  they are, with a finer outline than other land. Nothing pops up as you come near.
- **From below.** `lid()` says how high anything can stand at a place without working out what does.

Home is green lowland with a giant on its horizon, the nearest such place to the middle of face 0.

Seams cannot open: neighbours ask for the same quad corners and get the same integers.
Far levels leave out grain too fine for them to show, and skirts hide the small step
where two levels meet.

## The flow

1. **Plan** (`segments.py`): altitude gives the horizon. Segments cover that disc
   once each, listed in a spiral from the player outward.
2. **Generate** (`surface.py`): addresses become integer corner heights, then
   signatures. This is a pure function of seed and address.
3. **Agree**: client and server signatures are compared. A mismatch is refused.
4. **Prop** (`stream.py`): agreed segments come out in reverse, horizon first.
   Old land retires as soon as what replaces it stands, piece by piece, and not before.

**Flying fast** must never pile up work. Only a few jobs are under way at once (`Runner.room`), and each is chosen when there is room for it: first wherever
nothing stands, then outward from the player, all sizes at once. So land that was wanted somewhere they have left is never begun. The land is planned anew
once the player has gone a whole segment, or has left their **band** of heights by a quarter (`segments.band`), so nothing flips to and fro at any height. And
whoever is fast gets coarser land underfoot, by where they will be in half a second (`LEAD_S`).

**The broad land on the graphics card** (`view/bedrock.py`): surface, humidity, mountains, giants and seas once more, as a shader, for hundreds of segments at one stroke. It gives the
same whole numbers as `terrain.base` to the bit, in browsers too, and `Bedrock.agrees` asks a card whether it does. The game asks once at the start (`trusted`). What NumPy says is what counts:
bodies, digging and the server never ask a card. **Whoever changes a step of `terrain.py` that belongs to the base changes it there too:** the numbers are taken over, the steps are not, and
`tests/test_bedrock.py` says so if it was forgotten.

**How land arrives** (`Streamer.lays`), where the card counts right. Elsewhere all of it is made by jobs, as above, and it comes a little later.

1. **Everything in the plan is laid at once** as a base, wherever nothing finished stands. There is never a hole.
2. **Jobs finish it, the nearest first.** Large segments of ordinary land are complete with their base (`stream.complete`), so they need none. Those at a pole or at an edge between faces do.
3. **What is finished takes a slot of its own and glides there from its base** in half a second, in the vertex shader (`in_glide`), but at once where somebody stands. Until its neighbours are
   finished too, skirts hang 500 m deeper and take their look from the land above them, so the step between the two does not show.
4. **The faster one goes, the less is worked out** (`stream.pace`). From 200 m/s on, land is a size coarser and half as many jobs are under way. From 900 m/s on, for whoever goes three times their
   height in a second, none is begun but for the segment right below. One has to slow down by a quarter to get it back, and then it goes on from right below.

- **What a picture costs is dots, not triangles.** The shader of the land writes its own depth, so the card cannot tell beforehand what will be hidden, and paints it all. **Measured** at 1080p on a mountain: 6.7 runs of the shader for each dot. So the far sides
  of hills are left out (`Scene.one_sided`), but not those of skirts: where two sizes of land meet one looks at them from behind, and without them the sky shows through. The sky comes after the land. 3.9 runs are left, and 2.8 ms of 4.6.
- **Far land is painted by spots** (`view/slices.py`). A cheap pass writes down for each dot which spot of land lies in front. The paint then runs once for each spot, and the land takes its colour from there. It is the same text as the
  paint of near land (`_GROUND` in `shaders.py`), so the two cannot drift apart. A dot that finds no spot as far off as itself is painted the old way, so nothing smears. Nothing is kept from the picture before. Near land only skips what is hidden.
  **Measured** at 1080p: 2.9 to 2.2 ms on flat land, 3.2 to 2.4 from 300 m up, 2.4 to 2.0 from 3 km up. It takes 85 MB of the card's memory at 1080p, and four times that at 4K.
- **Low-end mode** (`low_end` in `pages.py`) does two things. From `MERGES_M` on, four dots share a spot. That saves little: 0.02 ms at 1080p and 0.13 at 4K, and painting no far land at all would save 0.2 and 0.8.
  The other is worth more, 0.3 to 0.5 ms, and a third fewer segments to work out:
- **Far land is coarse sooner** in it (`COARSE` in `segments.py`), from 12 km on and not nearer: on coarse land nothing is steep, so rock turned to grass. What is left of that is made up for in the shader. `far_from` lags behind by up to 7 km, so nobody can walk to and fro over the edge.

Trees stand on finished land only (`Streamer.whole`), since a base is off by up to 270 m where there are ravines. A browser compiles the shader on the side while somebody types their
name (`aside` in `site/boot.js`), or it would stand still for more than a second.

**One segment at a time.** Arrays over 16 KB come from a part of Windows' memory that all threads share one lock for, and land then took three to nine times as long on 16 cores. The arrays of one
segment have 9 KB, so on a desktop a job goes through its segments one by one. Whoever writes a job with large arrays should measure it on all cores at once, and not only alone.

**Jobs** (`world/runner.py`) are functions marked `@job()`. That certifies them with Type Sister once, and each goes into the pool by its row in the
base table, without being checked again. `@job(urgent=True)` is the fast lane, for what takes a moment and would wait half a second behind the land.
Whoever submits one may say how to tell whether it is still `wanted`, and what is not is never begun.

Trees go the same way (`view/woods.py`), in the fast lane: what is far away by the time a job starts is dropped, and makes room at once for what lies ahead. A plot always
comes out the same, so nothing is lost by it. Caves are asked about in the job and never by the
frame, and a plot is only begun when the caves below it are known. Everything is put on the land **as it is drawn there**, coarse or fine, so nothing floats.

**A plot has two jobs** (`world/plots.py`): one for what grows on it, and one for what lies below, ore and what miners left. The first takes 15 ms. The second takes 0.1 s under a mountain
full of caves and three times that in a browser, but it shows only within 90 m, so it is asked for within 150 m and the trees do not wait for it. Both see the land as nature made it. What was
taken or dug since then is known to the one who draws, and is taken off when the job comes back, so nothing done in the meantime is missed. What a job found is handed to the `Ground` too
(`learn`), since hands and gas ask for the same veins. In a world of one's own they wait until `ground.mapped` says that those are known.

## The view

Keys are in `view/keys.py`, and on the Settings page. With `--dev`, `/` types an order, F flies or walks, P blasts where you look, P and the
wheel set how hard, and L shows the LODs (colour per level, thin lines per quad, thick per segment).

- Flight speed follows height, so one control covers jogging pace to continents.
- Every segment is an instance of one 32 x 32 mesh: one draw call for all land.
- The shader wraps the flat land over the ball, so the horizon is already the true one.
  Collision stays on the flat face; the bend is far below 1 mm within 100 m.
- **The ground** has eleven coverings: grass, dry grass, dirt, rock, sand, snow, rock in beds for ravines and the walls of holes, and for forests fallen leaves, a meadow, a mossy floor and thin snow. `view/soil.py` has a row for each: how tall its relief is, how often
  it repeats, how it shines. And which tile of our sheets it is,
  and the colour that it is drawn to, so it goes with all that is painted. What lies low is darkened a little: far off that is all that is left of the relief.
- **Sheets of pictures,** `view/sheets.py`: 4 or 16 tiles in one file, and their heights in a second. An image AI paints them, and another reads the heights from that (`basecolor.png` and `height.png` in the zip that comes out).
  Those never come out quite right, so `python -m world_base.view.sheets outdoors layer.zip` mends one and keeps it in `world_textures/sheets`.
  It finds the lines, cuts off what a neighbour left at the edges, evens out the light, and sews each tile to itself where that shows least. With names after it, it changes only those tiles: the best of several tries can be mixed. The pictures as they came stay out of the repository.
- **Its relief** is worked out from the heights: which way each dot leans, for light on one side of it, and within 34 m the look is followed down into it (parallax occlusion), so blades, ripples and
  cracks have depth. **Farther off the pictures grow:** four times as wide for every four times the distance from 26 m on, one size melting into the next, so a plain never shows its tiles. Where one covering meets another, what stands higher comes through first. A shore is dark and shines, because it is wet. **O** turns the depth off.
- **What grows and is built** has pictures and relief of its own, `view/skins.py`: ours are painted from a row of numbers each, and their heights with them. Those in `LARGE` have a
  large picture instead, from our sheets, drawn to our colours. Leaves are in `LEAVES`, and their sheets have a third file, `_solid.png`, that says where the holes are. `FORMS` says how tall each stands, how it shines and whether it glows. Relief is followed down within 16 m.
- **Frozen lakes** are a bit in each corner of the land (`FROZEN_FROM` in `ground.py`), so what looks like ice is what carries you.
- **What is let go of.** Things on the graphics card are released by hand. Under that is a net (`gl._net`): what nobody holds any more is found by Type Sister's `cleanup()` and
  released between two frames, on the thread that draws. L prints what the net had to catch, and each of those is something to put right. Python's own search for rings of things that hold
  each other waits for a moment when one stands still or has a menu open (`Game._tidy`).
- **Without the GIL.** Everything we use leaves it off in Python 3.14t, ModernGL 6 included. The first line the game prints says if something has turned it back on.

## The cube-field

The ground is empty of data until something is removed. Then only the removal is kept, a
ball with a place and a size, and everything else is worked out from it:

1. **Cells** (`cells.py`): what is left is covered by cubes from 16 m down to half a
   metre. The largest cube whose average is close enough to whole takes the wall, and
   smaller ones fill in around it. Overlapping removals are free, and their order never
   matters, so a client and a server agree. `CELL_BITS` sets the finest size. `carve` looks only at the box
   round each ball and at the cubes that are not settled yet. That is four times as fast as looking at all of
   them, and its arrays stay small. `test_field.py` has the rule written out plainly, and both must agree.
2. **Edges** (`edges.py`): each wall face pulls back from every edge that is not flat, and
   the gap is stitched shut. On an outer edge the stitch is a bevel. On an inner edge it
   is a triangle that fills the notch. The surface has no holes, whatever cells meet.
   Where a hole breaks the surface, its rim slides onto a smooth line, and crust too thin
   to stand falls in.
3. **Field** (`field.py`): ground wakes in columns 16 m square. The land stops drawing the
   4 m quads a hole broke through, and the column draws them instead. It also counts what
   came out, soil and rock, and never counts the same ground twice.
4. **Impact** (`impact.py`): energy in, a hole out. Soil costs 0.4 MJ a cubic metre and
   rock 3 MJ, so twice the radius costs eight times the energy. A pickaxe, a bomb and a
   spell differ only in where their energy came from.

## GAO, global ambient occlusion

Every surface starts black, and only light may add:

    seen = colour x (sky light x sky x corner + sunlight x sun + every lamp)

`shade.py` measures the three factors inside every hole, from the cells themselves:

- **sky**: twenty-one ways up are followed out of each open cell. Deep shafts fade, sealed
  caves are black.
- **sun**: whether the sun reaches it. This is the shadow a rim throws.
- **corner**: how crowded it is close by. This darkens creases.

Occlusion only holds back the light it blocks. A lamp is not held back by missing sky, so
lighting a corner is how it clears, and no lamp can ever darken anything. Open land gets
a light version from its own shape: hollows see less sky than crests.

It is measured in the world, not on the screen, so it stays put when the camera moves.

## Saving

`store.py` keeps one SQLite file per world in `world_saves`. A new one is empty: the land
is grown, so only what players changed goes in, one row for each hole and one for each
player's place. Copy the file to back a world up. `reset`, or `--dev --fresh`, begins again and keeps the last one as `before`.

- A hole is written the moment the server confirms it. A crash loses none.
- A player's place is written every 5 seconds and on leaving.
- Nothing refused is ever written.
- A profile has a seal: a keyed BLAKE2 hash of its row, with a key from `seal.key` beside the save. A row that somebody changed by hand no longer fits it, and the server says whose it is. It is still used, since the likeliest reason is a host who meant it. A name itself is proven by its player's own key (`net.py`).
- **`SAVE`** in `store.py` is the number of how things are written, and it is kept in the file. **Raise it when an older release could no longer read all of it:** a new row at the end of `KINDS` or `PIECES`, a new field of `Life`. An older one then refuses the file. Otherwise it would leave out what it does not know, and write the rest down without that.
- `SAVES` is `world_saves` beside the game, or what `LORE_SAVES` says.
- The generator's version is in the file's name. When the land changes a new file begins,
  because old holes would hang in the air. The old file is left alone.

## Caves

`caves.py` scatters one point to each 96 m cell under the ground. A point lives only in a
mountain or in a ravine's edge, above the sea. The edge is the 80 m around a ravine's bed.
Its hash gives it a volume, and two neighbours join when their hash says so and their
volumes together reach. The way between is a fractal, halved six times. Some points also
find the lowest ground in reach and break out there as a mouth, if the hill is steep enough.

**Caverns.** Some points are *singular*. Where there is rock enough overhead, a hollow 24 to 42 m across opens
beside one, larger still inside a giant, and then it breaks: five hollows out of its sides, four out of each of those, three
out of each of those. Every one begins inside the hollow it broke from, so a cavern is always a single space, 70 to 180 m
across. If one may not be, for the sea or for want of a roof, nothing that would have come out of it is there either.
Twelve checked cell by cell held one loose crumb of rock between them.
**Tune it** with `SINGULAR`, `HOLLOW`, `GREAT` and `BREAKS`.

The result is a list of balls, the same thing digging makes, so cells, walls, light and
collision treat both alike and you can dig out of a cave. Nothing is stored or sent. Every
machine works out the same caves from the seed. Walls are built within 160 m of the player.

**Known or not.** Caves come in patches of 960 m, and one takes 0.1 to 0.5 s to work out. `Caves.patch` answers in full, however long that takes, and if somebody is at that patch already it
waits for theirs. Bodies, tools and servers ask that way. Whoever only draws first asks `ground.known(x, y)`. If the answer is no, a job is begun that finds the patch and hands it over
(in a browser from a worker), and what hangs on it is drawn a little later: grass, plots of trees, the walls of caves, the shade on a body. `ground.seems` is `footing` for them. From 3 km up the
game asks ahead for what lies below, so that it is known before anybody lands. In a world of one's own the server lives on the thread that draws, so there new creatures wait for the same.
Without somebody who draws, everything counts as known. A patch is grown in portions of 2,048 places, for the same reason as segments are made one by one.

## confirm

Everything a player does is a function in `actions.py`:

    @confirm
    def dig(who: Person, east: int, north: int, up: int) -> bool:
        """Strike the ground in reach, the way the player looks."""

Call it, and that is all. It runs at once on the player's machine. The calls are bundled
eight at a time, sealed with a hash and sent by themselves. The server runs the same
function on its own world, and `Server.confirm(packet)` returns True or False.

- **The packet says what was tried, never what came of it.** `dig` sends a direction, not a
  place or a crater. There is no result in it to lie about.
- **The seal** hashes the calls, where the player stands after them, the holes they made,
  and the seal before. One matching number vouches for everything since they joined.
- **False** puts that one player back to the last seal that held and fills in their holes.
  Nobody else notices.
- **A refusal is flagged only if an honest player could not have sent it.** If someone else
  changed the ground nearby and the news had not arrived, the player is put right and
  nothing is noted against them.
- **Time is spent too.** Ticks come out of a budget the server's clock fills, so nobody
  walks or digs faster than time.
- `link.when_true(then)` runs something once all that was done so far is confirmed. Use it
  for whatever must not happen on a guess, such as handing out loot.

A new action needs whole numbers for arguments, must change nothing when it returns False,
and must touch only `who`. If it changes something new about a player, add that to
`Person.state`, or the seal will not cover it.

What it cannot do: the client has the seed, so it can work out where every cave is. Anything
that must stay hidden, such as loot and dice, has to live on the server alone.

In a world of one's own the server runs inside the game, behind `LocalPost`. With others it is `RemotePost`: see *The network*.

## The admin

`admin.py`. An order (skip to a level, wake every skill, spawn a pack, go somewhere) is one more `@confirm` rule, so it is
hashed and agreed like anything else, and testing with it tests the real thing. The server decides who is an admin: `Server(dev=True)`
makes everyone who joins one, and `--dev` does that. A game that only believes it is an admin is refused and flagged.
Flying and blasting are the admin's too.

`view/console.py` turns what is typed into orders. **To add one:** a function in `ORDERS`, a row in `COMMANDS`. Each new part
of the game should get one, so that it can be tried without playing up to it.

On a server for others, admins are the names given with `--admin`.

## Lives, species and attributes

`life.py`. Nobody picks a class. A species is one row of numbers and a gift, plus a body:

| Species | Gift | Health | Stamina |
|---|---|---|---|
| Human | learns a quarter faster | 100 | 100 |
| Shelled | a raised shield costs nothing | 120 | 90 |
| Avian | a counter in the air becomes a glide | 85 | 115 |

Attributes grow by doing. A level costs more each time: 20, 80, 180 points learned.

| Attribute | Learned by | Gives, each level |
|---|---|---|
| Attacking | striking | 5% damage |
| Defending | countering and blocking | a longer counter, more turned back, less pain |
| Health | being hurt | 5 health |
| Endurance | running | 5 stamina |
| Trapping | cornering | corners from a quarter metre farther |
| Ranging | shooting | 5% damage |
| Gathering, Woodcutting, Mining | taking what grows | 5% quicker |
| Crafting, Smithing, Fletching | making things | recipes that ask for a level |
| Building | bringing materials | nothing yet |
| Magics | throwing flames, pouring | 5% damage |
| Meditation | sitting while something comes back | 5% faster |

### Levels, learned and raised

`Life.level` is what somebody has learned. What a level **allows** asks for that: recipes, quests. `Life.able` is the same with everything on top, and what a level **does** asks for that one. A new rule takes one of the two. On top come, in this order:

1. gear: the modifiers whose word ends in "level" (`mods.levels`). Tools add theirs only to their own work
2. a draught (`tonics.RAISES`): 6 levels for 15 minutes, and only the last one counts
3. for Wisdom, a clear head: up to half as much again, by how full Focus is
4. later, last of all and once, what multiplies everything

`STAGE` is how far levels go for now: 50. Past it levels follow `eased`, except for what the bars grow with (`ENDLESS`): S x (L / S) ^ 3/4, where L is the level it would have been. The curve has no step in it and no end, and when `STAGE` rises nobody loses a level. `asks` is the way back, exact to the point.

### Bars

`bars.py`. Health, stamina, mana and focus follow two laws, and so will rage and any other:

- **No ceiling.** How much there can be comes from levels, and levels have no end. Past `STAGE` it grows slower, by the same curve (`life.easing`): twice the level is 1.68 times the bar.
- **Nothing comes back by itself.** Only sitting in meditation fills them: 8 stamina, 3 mana and 2
  health a second to begin with. A counter that lands gives 3 stamina more than it cost. Being
  knocked out leaves you with a quarter of your health, so it is not a way to get well.

With nothing coming back, what things cost had to come down: sprinting is 2.5 a second, a swing
1 to 3, a counter 3, a shield 1 a second. A new bar is a field in `Life` and a row in `BARS`.

Every number in a `Life` is under the seal, so nobody can give themselves any of it. A save
keeps lives by name, so new attributes can be added without breaking old worlds.

## World skills

`skills.py`. A world skill sleeps until a quest wakes it, then has levels like an attribute.

| Skill | Woken by | Taught by | Does |
|---|---|---|---|
| Fleeting | Read the Horn | horned rabbits, 5 points | running costs 64 / (64 + 8 x level) of its stamina |
| Wisdom | sitting on in meditation, 30 seconds past being rested | the mana it gathers | gives you mana: 80, and 20 more a level |
| Predation | Cut Down to Size, offered after the first cut | slimes cut with a sword, 3 points a piece | 5% more sword damage a level |

Every `Kind` of creature names the skill it `teaches`. Everyone who had a hand in felling it
learns. The points count while a skill still sleeps, so it can wake already grown.

Only the server knows that a creature fell. So it sends a `Lesson`, set for a tick a second
ahead on the player's own clock, just as an attack is, and both sides learn it at that tick.
A hidden skill can arrive the same way, with its conditions kept on the server.

**Pure builds.** Fleeting is the only skill the tutorial leads to. A warrior who gets up when rested
never wakes Wisdom, and never sees a mana bar. Every other one has to be
refusable: its quest opens only once a player has done the thing by choice, and only that way
of doing it teaches. Slimes teach Predation to whoever cut them with a sword, and nobody else, so
other weapons and counters leave a player without it. What a pure build gains is still to come.

**To add a skill:** a field in `Life`, a row in `skills.py`, a quest that `gives` it, a creature
that `teaches` it, and `skills.level(life, SKILL)` in the rule it changes.

## The first loop

`creatures.py` lives on the server alone, so it may use chance and no client can work out
what comes next. The horned rabbit only runs. It is cornered when every way out is blocked or
leads back past you, or when it has run itself breathless with you close. Then it lunges.

`combat.py` makes that fair at any distance. The server does not say "you were hit". It says
"this strikes at tick 5012", a second ahead, counted on that player's own clock. Both sides
live toward the same tick, so a counter is judged exactly, lag or none.

- **Counter (C)** turns back 50 to 100% of the blow, doubled. Half of what is above 50% is timing. The other half is your Defending
  against its defence. Every weapon has one: a row in `COUNTERS` says how long it stays up, what it costs, how much of that it gives
  back and what else it stirs. The sword blocks for 16 ticks, the wand's bubble stands for 28 and gives back less, the beads turn half into
  spirit. Changing weapons drops it. What it looks like is `poses.ward_with` and `view/ward.py`. **For a build round countering,** put boosts where
  `turned_back` and `window` are worked out, and every weapon has them.
- **Shield** lets a fifth through and costs stamina for the rest.
- **A sprint** aside, once it has leapt, is a dodge. A walk is not.
- **Some aim ahead** (`Threat.share`, in percent, from `elites.leads`: `LEADS` says how much for which rank, `WAVERS` how much it varies). The server picks the share, and both sides work out the place as it leaps (`_take_aim`). `Life.trod` keeps where somebody was at the last three
  eighths of a second, and how far they came since, times the leap, times the share, is how far ahead of them it goes. If a wall is in between it tries half of that, and then none. Whoever went faster than `FASTEST` was put somewhere and did not run, so nothing leads them.
  A blow that leads has an aim of its own (`led`), so that a common one close by does not change it: `aim_of` gives either, for the rule, the creature and the picture. It reaches less far than it leads (`_reach`), or stopping would not help. A share of 0 is what there was before.
- **A swing** is judged by where the player saw each creature, not where it has got to since.
- Knocked out means waking where you first began, no worse off. Within `HAVEN` (`ground.py`) of a start one keeps one's things as well (`Ground.haven`; the starts come with `Welcome`), and there no creature begins to hunt anyone (`Wild.leaves`).

### A swing

`blade.py`. A swing is two looks and the ticks between them. `hold_back` notes the first,
`swing` gives the second, and both sides work out the same arc:

- **Force** is how far times how fast. 80 degrees in 0.3 s is the hardest there is, and beyond
  that neither adds anything. The time is counted in ticks the server saw go by.
- **Damage** is 8 for the sword, times 0.5 for no force up to 1.75 for all of it. A stab, two
  clicks in one place, does 6 to one creature.
- **It meets everything** in the sheet between the two looks, in the order it gets there.
  Each body takes a third of what it cost to cut out of the blade.
- **Flow** is the combo. A swing within a second of one that met something, and going another
  way, is 15% stronger, three times over. Swinging the same way twice means bringing the blade
  back first, so it starts again. So does meeting nothing.

`view/grip.py` turns the mouse into those two looks, by click, swipe, click or by a drag.
Another weapon is another `Weapon` row.

**Parry, planned.** The arc, its force and its tick stay in the `Life` after the swing, sealed.
So two swings can be compared by either side: walk both blades along their arcs over the same
ten ticks, and if they come within a hand of each other before either has reached a body, and
both still have force, they bounce. Each is then left where it bounced, off its line, and the
weaker the farther, which is where its next swing has to begin. Players' ticks differ, so the
server has to announce the other blade ahead, as it does a creature's leap.

### Slimes

A slime is one cell, 0.45 to 3 m across, mostly small. Nobody is sent any: `nests.py` gathers
packs of 2 to 5 where it is dark and wet, and they wait there. Shade times water gives a place its
gloom, and that is the chance of a nest in each 96 m: most of all in caves, then jungle, swamp,
forest, and the beds of ravines. Open dry grass has none. An emptied nest fills again after
ten minutes. The luck is the server's own, so no client can work out where they are.

They hunt the nearest player or rabbit and take turns: landings on one player are at least 32
ticks apart, so each can be answered.

A blow takes away volume: half a cubic metre for 8 points of damage. What is left comes apart
into 2 pieces, 3 from 24 points and 4 from 48, and anything under 0.45 m across is nothing. They
fly the way the blade was going.

Cutting a slime ends its leap. The cut and the news of the leap can cross on the way, so both
sides keep the last twenty slimes cut in `Life.struck` and look there when a leap is due.

When an attacker dies some other way, by fire or by someone else's hand, the server announces its
end half a second ahead, as a `Calm`, and its leap never comes. One already closer than that lands.

### Flame Blast

`magic.py`. Hold to gather, let go to throw: up to a second and a half makes 12 damage 2 m wide into
48 damage 5 m wide, for 5 to 20 mana. Throwing it is a rule like any other, so nobody casts what
they cannot pay for. After that the flame belongs to the server, and flies there among the
creatures as they really are, players too. The player's own machine flies a copy at once, so nothing waits.

Fire boils a slime smaller instead of cutting it apart, and goes on burning it for two seconds,
half as much again. Walls shelter. It teaches no Predation. It hurts other players, but not whoever threw it.

**What others see of it.** `Server._wields` puts into each `Passer` which way a weapon is held back (`held_at`), and for a moment the last swing (`stroke`): its tick, both ends of the arc and how hard it was. `people._Actor.wields` plays each once, by the same curve as one's own (`poses.flown`). So nobody sees another arc than the one that is judged. `lower` takes a weapon down that was held back and not thrown.

Bow and staves use the same rule with a `kind`: an arrow flies twice as fast, falls (`FALLS`, and up to `LIMP` times that from a bow that is hardly bent), bursts small and costs an arrow instead of mana, an ember
hits harder than the wand, tide and moss less, and those two set nothing alight.

It bends. While it gathers, the places the mouse slid through are kept, 16 of them. In flight it is
pushed aside by that trail, and always drawn back in toward what it was aimed at, so the push is
nothing at the hand and nothing at the mark. A flick makes an arc, a circle a loop. The trail is
the player's own to choose, so the server only checks its size.

`view/fire.py` draws it: embers are cells, and fire is a light like the lantern, so a cave is lit by
what burns in it. Scorches are only drawn, and fade in a minute and a half.

### Spirits

`spirits.py`, `kinds.py`. The meditation game. Which kinds are there, where each one is and what tricks they play all
come from a hash of the last ring and the tick, so both sides know them, and a touch is judged by the way the
hand pointed at that tick, like a swing. The circles run on a table of whole-number sines. The screen, the blur
(`view/blur.py`), the disguises and the laughing decide nothing.

- **Rounds.** Ten rings under one `Deal`, with a seed of the server's own, so a ring cannot be known before its round. Speed is
  `rate * haste * (100 + streak) / 100`. `rate` goes up by a flat step after a round with time to spare, up to where a ring lasts
  1.5 times what the player takes for one. Nothing limits it but them.
- **Slow clocks.** The server also times each round by its own clock. If a player's time ran at half speed, `haste` doubles
  the next one, so slowing the game down gains nothing.
- **The hand** is told every four ticks while a ring is there (`loom`), and a touch by a hand that was not seen does
  not count, so the dodging cannot be switched off by keeping quiet. A game may still lie about where the hand is. Then all it has is a
  very quick player, who gets very quick rounds.
- **Together.** A touch is news to everyone sitting within 12 m, announced a second ahead like an attack, so
  their own machine applies it at the same tick as the server.
- **Spirit** is added as `60 / (60 + what there is)` of what was earned, never nothing, and leaves by 1/256 a
  second. `lend` and `shelter` spend an eighth of it on what is done or suffered.
- **Rites.** Feeding a fire and stilling a pool are sealed as what they cost. Which pool, and what comes of
  it, only the server says. Several monks add to one fire, which halves every two minutes. The fire is not
  saved; the time taken from a pool is.

### Guardians

`guardians.py`, `beasts.py`, `view/company.py`. A touch adds 1 to 4 to its kind's sum, by the streak. From 100 to 50,000 the chance of
being answered as a sum grows from `a` to `b` is `log(b/a) / log(50000/a)`: every doubling is equally likely to be the one. The
rank is how far along that way the sum is, with some luck. This gives beasts, constellations and myths.

- **Legends** are apart. For each player and kind the server draws one number, once (`fates` in the save, never sent). It is a
  place in the range from `low` to 1,000,000, and `met`, the plain count of touches, has to reach it. Wrong touches raise `low`,
  right ones lower it. The amounts are chosen so that people drift to 1 and stay there, while something that sees only
  colours (fooled by half of the masks) or nothing (a fifth of all touches wrong) climbs to the top. There the
  legend is cancelled and the player goes into `reviews`: see `world_base/review.py`.

- **Only the server rolls.** If both sides could, a player's machine would wait for the tick that wins. It comes as an
  `Oath`, a second ahead.
- **What it does** is in the rules: its share of each blow, its bite, its gift. **Where it walks** is only in the
  picture, so it costs the server nothing.
- **A life is counted** as well, once a second, for skills that will ask about all of it: `bars.reckon`.

### Pools

`pools.py`. Three in ten of the places where slimes would gather are pools instead: a basin 2.5 to
7 m from middle to edge and about a metre deep, dug by the world the first time somebody comes near,
and saved like any other hole.

- **Life.** Five minutes to a week, as often minutes as hours, as often hours as days. The water
  darkens as its time comes.
- **Waves.** 6 to 10, evenly spread, of one monster, then two, then three. They come up in the middle
  and walk out. The later, the larger.
- **Overflow.** Twice as many as there were waves, and a few more for a wide one, all at once. The
  pool is gone, and never comes back there. Everything it ever let out and nobody felled goes looking
  for people. In a cave they first follow it to its mouth, ball by ball, along the caves' own
  tunnels.

It runs on the world's clock, whether anyone is near or even playing. Nothing ticks for that: what
was missed is worked out when someone comes back. No more than 40 are out of one pool at a time, or
24 when you return to one, which is also what keeps it from burying anybody.

`quests.py` reads the tutorial straight off a life, so there is nothing to send. What a
quest brings waits (`waiting`) until somebody takes it with `claim`, all of it or nothing. Quests turn up at the side of the screen when they fit.

**People walk** by `poses.gait`: one leg straight on the ground, the other forward with its knee bent, and the body as low as that takes. `poses.Pace` measures how fast and which way from where somebody is
drawn, never from the body itself, which moves 64 times a second and seems to stand still in most frames of a fast screen. In first person `cast._below` is the same body without head and arms, a little behind the eye.

**To add a creature:** a `Kind` in `creatures.py`, a figure in `figures.py`, a pose in `poses.py`.

## Bodies

`figures.py`. A figure is parts, and a part is boxes of cells on a joint, meshed by the same
code as the walls of a hole. Armour, weapons and hair are parts too:
`human.wearing(helmet, sword)`. A cell holds the number of a palette slot, not a colour. So a
character or forging screen only ever edits boxes and palettes, and never touches movement.

## The kit

Sounds, pixel effects and icons are from the HoaKit packs, by Hoa Pham. They are CC0, so they may be
used, changed and shared, in a repository too. He asks only that nobody uploads or sells an unchanged pack as an asset pack. We keep them out of the repository all the same. So `python -m
world_base.pack` takes only the files named in `view/kit.py` out of the bought zips in Downloads and
puts them in `world_assets/hoakit.bin`, about 2.5 MB, which `.gitignore` leaves out. Ship that file with
a build. Without it the game runs with sounds of our own, and plainer effects.

**To use another:** name it in `SOUNDS`, `SHEETS` or `ICONS`, and pack again.

### Drawing

`view/gl.py` is the only file that knows ModernGL, version 6. It reads out of a shader what ModernGL wants to be told, and keeps to what WebGL 2 can do, so desktop and browser share everything else. Shaders say `#version 330 core` and are written
for the stricter language of browsers: a test puts every one of them into it. The land's corners lie on a sheet of whole numbers (`corners`), where OpenGL 4 would have had a storage buffer. A frame is drawn on a sheet of its own and put into the window at the end.

### Sound

`view/sound.py` mixes in NumPy and plays through miniaudio, which leaves the GIL off. It asks the device how many speakers it has, and mixes for 2, 6 (5.1) or 8 (7.1). The Settings page can hold it to two.

`view/hearing.py` says what distance and side do to a sound. `CARRIES` has how many metres each is heard: to change that, change the number. All fade in the same way over that. Beyond 15 m a sound is duller, and it comes at 343 m a second.
All round, a sound is shared by the two speakers it lies between, as loud altogether as it would be from two. What is right above comes from everywhere. `DEEP` names those that the deep speaker, the .1, has a share of.

`view/made.py` has a sound of our own for every name in `SOUNDS`: sums of sines and sifted noise, made in half a second at the start, the same every time. They play wherever the bought
file is missing, and wherever a player has chosen them on the Settings page (`Sound.choose`, kept in `world_saves/sound.json`). To change one, change its function. The last number in `_EACH` is how loud it is over its loudest twentieth of a second. A new name in `SOUNDS` needs one here too, and a test says so.

In a browser the page mixes. `browser/speaker.py` hands every sound to `site/sound.js` once, and after that only says which one, how loud in each speaker, how fast, how dull and how late. It goes up to 5.1 there: browsers have no order for eight that all agree on. So a slow frame never makes it
stutter. Browsers are silent until somebody clicks, and pressing Play is that click. A tab nobody looks at is silent too.

## Collision

`ground.py` answers "how high is it here?" from the same corners and the same two
triangles the GPU draws, in integers. Near a hole it asks the cells instead: the floor
below, the wall ahead, the roof above. Walkers step up onto broken cells of half a metre. `body.py` moves a body from player intent at
64 ticks a second, also in integers, so a server can run the same file and agree.

## Rules

- Nothing that feeds a signature may use a float, NumPy float math, or Warp. The one exception is the floor of `np.sqrt` of
  a whole number below 2^53, which every machine rounds the same way.
- Change what `terrain.grow` returns: bump `GENERATOR_VERSION`.
- A signature or a seal catches a mismatch, not a cheater. The server always works out the
  answer itself; the hash only compares.
- Import the engine as `engine_tools.type_sis` everywhere. A second name would load a
  second copy with its own pools.
- Jobs are pure. Only the thread that owns the `Streamer` touches its state.

## Files

In `world_base/world`, which never needs a GPU (`world_base/view` does):

| File | Holds |
|---|---|
| `ring.py` | the numbers, positions, brick keys |
| `planet.py` | six faces and how they join; compass, map and sun |
| `segments.py` | levels, horizon, spiral, plan |
| `noise.py` | integer sine, Perlin and scattered points |
| `terrain.py` | the layers of the land |
| `lakes.py` | water above the sea |
| `rivers.py`, `waters.py` | rivers, their lakes and currents, and having them in time |
| `biomes.py` | names for the land, and a gentle place to start |
| `seasons.py` | where it is always spring, autumn or winter |
| `ruins.py` | where a ruin goes: ground that is kept free, though nothing stands there yet |
| `starts.py`, `valleys.py` | the six places to begin and how hard each land is, and the one in a closed valley |
| `coasts.py` | the two of them that face each other over a sea |
| `surface.py` | segments, signatures, agreement |
| `runner.py` | the threading seam: Type Sister's `<I>` pool, or inline for tests |
| `cells.py`, `edges.py`, `field.py` | the cube-field |
| `impact.py` | energy to crater |
| `shade.py` | how dark the ground makes itself |
| `ground.py` | exact ground height at any point, and what holds you up |
| `body.py` | walking, jumping, swimming, flying, from intent |
| `caves.py` | where the caves are |
| `kept.py` | what is worked out once and remembered, however many threads ask |
| `plots.py` | the jobs that find what stands on a plot, and what lies in the walls below it |
| `confirm.py` | packets, seals, the server, and putting players back |
| `actions.py` | everything a player can do |
| `things.py` | materials, gear, recipes, bags |
| `crafts.py` | gathering, crafting, building, locks, pouring |
| `works.py` | the pieces people build |
| `lots.py` | everybody's own land, and the home that stands on it at first |
| `wagons.py` | wagons, and what things weigh |
| `orbs.py` | navigation orbs: how far, how long, and the way they fly |
| `sleepers.py` | those who are not playing |
| `totems.py` | what somebody sets up for whoever is near |
| `tallies.py` | what everyone has done, and deeds |
| `charges.py` | what is thrown and goes off |
| `rides.py`, `winds.py` | boats, engines, blimps and who sits in them, and the air they hang in |
| `heavens.py`, `weather.py` | the hour, the sun, two moons and the stars; clouds, rain, snow and toxic rain |
| `fog.py` | where water stands, for the fog over it |
| `grass.py` | where grass grows, and how thick |
| `damp.py` | gas in old mines, and how it burns |
| `energy.py` | joules: kinds of energy, what armour turns aside and what it takes |
| `herds.py` | deer, sheep, wolves and wardens |
| `nights.py` | how many come at night: the packs of a square, and what becomes of them |
| `blows.py` | what a blow does beside the harm: the table of cuts, gouges, breaks and pushes, and how far a shove goes |
| `arms.py` | what a swing or a shot is worth, for players and for whatever fights as they do |
| `duelists.py` | skeletons that fence: classes, ratings, and what they do with them |
| `points.py` | the end of a blade that is held out, and whoever runs onto it |
| `injuries.py` | bleeding, sprains, broken bones, concussions, cold in the legs, and the one floor under all that slows |
| `fiends.py` | what hunts at night, sharks, and guardians of the dead |
| `elites.py` | those with a name: levels, strength, what they leave |
| `wards.py` | bodies, how they rot, and the spirits in mythic pieces |
| `mods.py`, `runes.py` | modifiers, Power, critical hits and crystals, and the forging of runes |
| `leaps.py` | slabs to jump off in the air, and spirit wings |
| `needs.py` | food, water, breath, poison, warmth, and what emissions do |
| `gems.py` | gems, and what they do in a piece of gear |
| `veins.py`, `mines.py` | what lies in the walls of caves, and the mines that were dug after it |
| `shapes.py`, `plants.py` | what grows: its cells, and where |
| `flow.py`, `flow_warp.py`, `fluids.py` | fluids: the rule, twice, and the basins with their heat |
| `air.py`, `clouds.py` | how warm the air is, and what hangs in it |
| `wire.py`, `net.py` | bytes, sockets, names |
| `safe.py` | the locked line |
| `lists.py` | lists of servers: keeping one, being on one, asking |
| `text.py` | the door for words: names, chat, addresses |
| `pia.py` | the port PIA forwards |
| `web.py` | HTTP and WebSocket |
| `store.py` | the save file |
| `admin.py` | what an admin may order |
| `life.py` | species, health, stamina, attributes |
| `combat.py` | attacks on their way, and what meets them |
| `creatures.py` | what lives on the server |
| `blade.py` | a swing, from two looks |
| `nests.py` | where slimes gather |
| `bars.py` | health, stamina, mana, focus, spirit, and meditation |
| `magic.py` | flames, in flight and as they burst |
| `pools.py` | pools, their time, their waves, and the fire that cleanses them |
| `spirits.py` | the meditation game, focus and spirit |
| `kinds.py` | the six kinds of spirit, and the beasts of each |
| `guardians.py` | spirits that stay: how they come and what they do |
| `beasts.py` | what they look like, in cells |
| `quests.py` | the tutorial |
| `skills.py` | world skills |
| `figures.py`, `monsters.py` | bodies made of cells |
| `stream.py` | the live land around one player, camera-relative offsets |

## Things

`things.py`. A thing is a number: below 1,000 a material, from 1,000 on gear, which is a family times forty (`STUFFS_MOST`) and a tier. So the menus, the
pictures and the bodies all read the same number, and a new tier or family is one word in a tuple.

- **The fire in a furnace** is `Work.fire`, in seconds. `stoke` lays fuel in (`FUEL`), `craft` takes `Recipe.heat` out of it, and the server counts it down, `BURNS` at a time (`_burn_down`), so nobody's own clock matters. It is told and written down like what lies in a
  chest: now and then, and only how it is. The seconds are left out of the seal (`_agreed`), since news of them is always a moment late, and whoever smelts is told what is left as well. **Whether something gives light is `Work.glow`,** not `Piece.glow`: the second says what it would give. `looks_the_same` says when a change is worth drawing, and a fire is only as it goes on or out.
- **A bag** is a row of numbers, thing and count by turns, inside `Life`, so it is under the seal with everything else. Nobody can have
  what they did not come by.
- **Tiers** are wooden, stone, bronze, iron, steel and mithril, and then the metals of the deep. A piece knows its stuff by the place in `TIERS`, so new ones go last, and **the place says nothing about which is better: that is `RANK`.** Two
  of the same rank are a choice, and darksteel, the last in the row, is no better than steel. What asks for better or worse asks for `rank_of`. What asks for looks, worth or wear asks for `tier_of`. A new stuff is one more number in `TIERS`, `STUFF`, `RANK`,
  `SMITHING`, `WORTH`, `LASTS`, `figures.STUFFS` and `wagons._GEAR`, and its recipes go to the end of `RECIPES`, which are known by their place as well. `FOUND_MOST` is the best that anybody but a player carries. `WORTH` is what a weapon does in each, in percent of bronze. In the
  tutorial nothing is worse than bronze, so what it hands over never has to be made.
- **What a metal does by itself** is in `metals.py`, one row for each in `NATURES`, in thousandths for a full suit. A rule asks `metals.less(life.worn, word, amount)`. What goes a few grains at a time, as running does, asks `less_of`, or it would be rounded away.
  **Mana and focus are only spent by `Life.spend_magic`,** and stamina by `Life.spend`, so nothing goes past them. `Threat.magic` says whether a spell did it: what flies and is not an arrow, a bolt, and what a spirit lent to claws or a blade. Lava, gas and bombs are not magic, however hot.
- **The rock of cliffs** grows as trees and ore do, from the hash of its cell of 8 m (`plants.py`), so mining it, keeping that and growing it back needed nothing new. It comes in layers, from small to large (`CLIFFS`): a patch
  of small blocks for nine cells in ten, then ledges, crags and tors round points of chance (`_clumps`). That is what one mines.
- **How it looks** is worked out apart from that, in `world/bluffs.py`, the way the walls of caves are (`edges.wall`), only outwards. Space is cut into cells. In each of five layers (`LAYERS`, 0.25 to 4 m) a block stands or does not, by its hash, and
  reaches out of the slope as far as its luck goes. They lie in rows that point out of the cliff, so nothing floats. Ledges, crags and tors are put into the same cells, so all of it is one skin. Past a patch the rock goes on, in full for 1.5 m and thinning out to 6 (`BEYOND`), but never over
  a hole or a yard (`closed`), and large blocks keep off ore. The hill itself lies in the cells as well, but so far down that none of its steps shows on a slope.
- **Its corners are cut off** where three sides of a block of 1 m and more meet in the open (`_blocks`, `_boxes`). The cells of a pyramid are taken away (`_cut`), and the steps that leaves are pushed onto its plane (`_flatten`, `shift` in `edges.wall`), so it is one flat
  face and still one skin. Nothing under 1 m grows before such a face, nor farther out in the same row, for that would float (`_bare`). Cuts are known 2.5 m past a square, or two squares would not meet.
- **It is solid:** `Ground.shell` has the cells of 0.25 m of each patch of 8 m, and they are the very cells that are drawn close by. Both sides make them from the same few numbers (`bluffs.tell`), and a test compares what the view tells with what the ground does. `height` and `earth` know nothing
  of this rock: `footing`, `barred`, `solid` and `fits` ask for it. Who is stuck in something may go anywhere but farther into a cliff (`Ground.within`). One patch takes 14 ms, so nobody waits for it if they need not. The drawing side hands over what it made (`learn_rock`), a server works ahead
  of whoever walks there (`rock_ahead`), and where something was mined the old rock holds until the new one is there.
- **Four sizes of square,** 8 to 64 m with cells of 0.25 to 2 m, stand round the player (`view/bluffs.py`). A large one stays until its four small ones are there. Whether one is still of use goes by the square it is part of, as asking for it does: by its own distance, some were made and let go for ever.
  Each plot has a stamp (`Woods.stamp`), so only squares near a change look again. The land's own shader paints it (`v_cut == 2`). **Measured** at 1080p, whole picture: 3.1 ms at a mountain and 3.4 in a ravine, before 2.8 in both. A square takes 15 to 60 ms in the background.
- **Its slate** is drawn and not built: `sheets` in the ground shader, one layer of thin sheets and one of thick beds for afar. They are counted in whole numbers from the quad and the height, so they run on from block to block.
- **The cells on bare slopes** are drawn and not built. `blocks` in the ground shader is cell noise in three directions, hashed from the quad and the height, so it neither stretches
  nor shows a seam. It looks at eight cells and not at twenty-seven, and the layers of grass and soil a cliff hides are not looked up, which pays for it. It begins at about 47 degrees (`bluff`). `plants.CLIFF` ends what grows
  at 45, so that the two do not overlap: a test compares them.
- **The void** is a theme like the others: three rows in `mods.MODS` with the tag `void`. `metals.lifted` makes them stronger on mistral. Whatever asks how well somebody is hidden asks `mods.unseen`, which the server
  works out twice a second into `Wild.faint`, and a creature looks with `Wild.notices`. What a spell loses is `mods.diffusion`, metals and modifiers together.
- **The light one carries** is in `lights.py`, one row for each in `LIGHTS`. `Life.light` says which burns, and a field for each how many seconds it still has. `needs.live` counts them on both sides, so the
  server knows who has a light. The others get it in `Passer.light`. How bright it is matters only to the eye.
- **Armour** takes its share by `40 / (40 + guard)`, so more always helps and never makes anyone safe.
- **A piece of gear is still one number.** Its plain self is the low 12 bits. Above them, by turns, lie its quality, its slots, up to three gems with what each turned out to do and how strongly, and its
  wear (`Make`). So a magical sword goes through bags, chests, wire and save like any other. `make_of` takes it apart, `.number` puts it together, and `real` says whether there can be such a thing.
- **What comes out magical** only the server knows. `craft` and `inlay` leave a `Rite`, and the answer comes a second later as a `Turned`: this piece is that one now. It looks the piece up by all but its wear, because it may have
  been used in the meantime.
- **To add a gem,** put a row in `gems.GEMS`, at the end: what it is, what is written on it, and which `EFFECTS` it may roll. Rolls that do not fit a kind of gear never come up there. Opal, topaz and amethyst
  are meant to be just that. Then it needs a recipe or a vein (`veins._KINDS`), a skin, and a picture.
- **Tools.** `plants.Kind` says which one each thing wants, and how good. `actions._dug_with` says it for soil and rock.
- **A recipe** shows itself once its first part has been held. `Life.found` is a bit for each material.
- **Pictures** (`view/pictures.py`) of gear are painted from the very cells that make it up in somebody's hand.

## Works, and other deeds

`works.py`, `crafts.py`. What people build is never merged into the ground, since removals from it may come in any order. Every
piece is one `Work`: cells, on a grid of half a metre and to quarter turns, with a number that comes from its kind, place and turn. So the same
piece cannot be there twice, and both sides name it alike.

What a rule changes outside the player is a **deed**: a `Mark` (this piece became that, from this) or a `Taken` (this plant is gone).
`who.do(deed)` does it at once and puts it under the seal. If the server refuses, deeds are undone backwards, each only if nothing else has
happened there since, and never where the server has spoken of the same thing meanwhile. If it agrees, everyone else hears of it, and it is written down.

- **Outlines** are free, 240 to a neighbourhood. `bring` pays in what is missing from anyone's bag, and what lies there can be robbed.
- **They go again** by `unplan`, up to 16 in one call and all or none of them, from as far off as `outline` puts them down (`FAR_PLAN`). One's own, or anybody's for an admin, and never what stands. What was brought goes into
  the bag of whoever takes the outline away, and if there is no room for all of it, nothing happens. An outline does not know who brought what, so one that has something in it goes only from within reach of an arm, like everything that is taken.
  Else its owner could empty it from outside the house it is in. `why_not_unplan` says what is in the way, to the rules and to the screen.
- **Locks** are a row of five spirits out of six kinds. Only the server ever knows it. An attempt goes there as a `Rite`, and the answer
  comes back a second later as a `Key`, set for a tick ahead like an attack. Five wrong rows, and that lock is deaf to that player for five minutes.
  There are 7,776 rows, so guessing takes days.
- **Walking.** `ground.footing` and `ground.barred` ask the works as well as the cells. `ground.earth` is the ground alone, which is all that digging can hit.
- **What grew** and was taken is there again after an hour and a half, unless something was built there or someone stands near.

`view/homes.py` draws them with the shader of the woods, all in one call.

**Joining** is the screen's business alone: the rules take a piece anywhere on the grid. `view/joints.py` tells from the boxes of a piece what it is (`sort_of`: floor, wall, roof, stairs, post, block, leaf, torch), and `_joints` has where one of
these goes at another, and where one has to look to have it there. So a new row in `PIECES` joins by itself if it has the measures of the others: 3 m long, 3 m high, its foot in the middle. What is a station, a chest, a light or a wagon stands where one likes.

- `hands.planned` takes the joint that is nearest to the look, on its whole way to the ground, so one can look through the outline of a wall at the edge behind it. A joint that several pieces offer counts as nearer, which is why a roof goes over the
  room and not beside it, and one that wants the piece turned as a little farther. Each has to pass `held_up` and `may_build` and must not be taken, or the next one is tried. With none left, or with the key for it off, the piece hangs where one looks, as it always did.
- A floor on walls has its top level with theirs, so that the walls of the next storey stand on both, and all storeys are 3 m.
- Everything near is gathered into arrays once (`Around`), and again only when `works.version` changes or one has walked on 4 m. A picture then costs a few sums over them.
- Nothing joins across the edge of a face, where the grid turns.

`view/plans.py` is what else goes on with a piece before us: which outline is marked, the key that takes it away and is held for all, and the words for it.

## Veins and mines

- **`veins.py`** looks at every cube of 8 m under the ground that a cave or a mine passes through, and by a hash some have something in the wall: most of them (`SOME`), and fewer deep down (`FEWER`), where there is so much more cave. It begins at one of the open cells and takes the first solid one beside it. In the open there is next to nothing (`plants.OPEN`). A vein is a `Plant` like any other, named by
  its cube, with `place` counted on from `PLACES`, so gathering, regrowth and saving needed nothing new. `_KINDS` has the chances, and how much rock has to lie over each.
- **`mines.py`** lays a mine out in patches of the giants (`CHANCE`): a way in where the slope is right, a main gallery, side galleries, a shaft and a second level below. It gives back balls, the same that
  caves are made of, so cells, light and walking treat it as one more cave. Beside them it gives **props** (frames, rails, lanterns), which are only drawn, and **lodes**: cubes where the miners laid a vein bare.
- **`damp.py`** is the gas by the sulfur in them, on the server alone. When somebody comes within 56 m of a lode of sulfur, `look` fills what is open round it, up to 11 m along the mine, with a cloud that lies still (`Cloud.still`). It goes when the vein does, so a spent pocket is back with the sulfur, after an hour and a half.
- **A blast** is a front of cells, one metre each, that moves two metres a beat into whatever is open. Its heat is what the gas on its way held, less a fortieth for each metre, **shared by the cells the front has at that moment**. That one line is why a shaft carries it and a hall does not: walls keep the front small. A cell pushes harder
  for each wall beside it. Every pocket it touches adds its heat. Whoever stands in the front gets a `Threat`, a moment ahead like any blow, and the flames (`Burst`) are shown as it lands. `HEAT`, `LOSES` and `HARMS` set how far and how hard.
- `caves.nearest_mine` finds the nearest way in. An admin types `go mine`.

## Rides

`rides.py`. What somebody rides is part of their `Life` (`riding`, speeds, and which way an engine points), so it is under the
seal, and `walk` hands the tick to `carry_on` while it is set. The boat, the engine or the blimp stays in their bag.

- **An engine** points one way, as two whole numbers `way_x, way_y` of length 65,536, and turns toward where the driver looks, less the faster it goes. It floats a metre over whatever
  is highest within the next 40 ticks of its way: ground, water, walls, trees. It climbs at 14 m/s and sinks at 8.
- **What feeds it.** `touch` fills a lamp every `LAMPFUL` in a row. A lamp becomes `steam`, which is steps left to go. Whoever sits at the helm feeds it by meditating
  (`_stoke`), and burns no lamp.
- **The rails** are only drawn (`view/rides.py`): from where it has been, and ahead from where it is pointed. So are the carriages. Others see both from two bits of `Passer.doing`.

- **A blimp** has the same helm. What it adds is `winds.wind`: air goes from dry land to wet, by the humidity 2 km apart, with a hash on top, and every 150 m up it points an eighth of a turn farther right. Whole numbers, so both
  sides drift alike and nothing is sent.
- **Passengers.** `join_ride` takes a seat in the ride of somebody seen at a beat, and from then on `carried(beat)` puts the passenger where that ride was at each new beat. Both sides have seen the same beat, so
  they agree, however late it is. If two sit down in one seat at once, the one who came into the world later moves up. The screen does better than sixteen steps a second: it sets the eye into the carriage as it draws it (`Rides.seat`).

What is still missing is a deck: a body that is counted from the vehicle and not from the ground, so that people can walk about aboard one.

**How fast.** An engine reaches 750 km/h and a blimp 1,000 (`ENGINE_FAST`, `BLIMP_CRUISE`). An engine only goes as fast as it can see: it looks at the land 1 to 40 ticks ahead, and climbs in time or slows down. A blimp needs `_THIN` metres under it. Going faster burns more a second and less a kilometre (`_burnt`). Somebody that fast comes to new land every few ticks, so once a
second `creatures.py` asks a runner beside the server to work out what they will be over in three to ten seconds (`Ground.scout`). Nothing depends on that but the wait.

### Orbs

`orbs.py`. An orb is a rule of the ride, not a program beside it. `Life` keeps which orb is set, its `charge` in steps, and where it goes. `_hang` asks `orbs.helm` whenever nobody touches the helm, so both sides fly it alike and all of it is under the seal.

- **The law.** `charge` never goes above `reach(orb)`, and every tick takes at least the steps flown, or `IDLE`. So time and distance can only turn out less than the tier says.
- **While its owner sleeps** the server flies it: tick by tick if somebody could see it, and otherwise once a second in one long step (`far_on`), with the same bill. A thousand blimps on their way cost next to nothing.

### A home for everybody

`lots.py`. Round each start lies a board of 17 x 17 squares. `Lots.square` says which one a place is in and how far from its edge, by `apart` from the start, so there is no list of borders anywhere. `Lots.at` is whose land it is, and `Lots.bars` which lot keeps a player from changing something. Both sides have the same `Lots`, so every rule (`actions._strike`, `crafts._find`, `gather`, `mow`, `may_build`, `pour`) can ask, and a server refuses a packet that did not. What is nobody's action, a blast or fire, the server asks by itself: `_spared`, `_run_charges`.

**What a home begins with is never sent and never saved.** `lots.begun` works out all 140 pieces from where the yard is and how the ground lies, on both sides alike. That keeps 200 homes from being a megabyte for each newcomer. `Welcome` has the lots, those pieces that are *not* as they began (`works`), and the numbers of those that are gone (`razed`). The save has the same two. So **changing `begun` changes homes that already stand:** what somebody took away or changed is known by its number, and that is made of its kind and place. After a release it needs a new version beside the old one, and a lot that says which it has.

A server puts up every home. A player's machine does so for those within 3 km, and at once within 1.2 km (`Ground.furnish_near`, from `Link.listen`). A piece that is changed before its home is put up is in `works` or in `Lots.gone` by then, and is left alone.

`lots.spot` looks at a square every 8 m for a yard of 64 m that is dry and even, rather in the middle, and then makes sure of it: no lake, no ruin, no hole. It takes 0.1 to 0.5 s, once for each newcomer. `Ground.stands` knows that nothing grows in a yard. A change of land is a `Grant`, a deed like any other, so letting a friend in can be refused and taken back.

**When two pieces share a face,** both are as near to the eye, and the screen would show now the one and now the other. So `homes.rank` gives every piece a number from its kind and place, and the shader draws it that many tenths of a millimetre nearer. Pieces beside each other hardly ever have the same number (`test_no_two_pieces_of_a_home_flicker`). Nothing has to be cut away for it, and it holds for whatever players build into each other.

A piece with `says` has words on both sides, as thin boxes (`homes._letters`). What is `grain` gets its picture along each of its parts, so that a post has its lines upright.

### Those who sleep

`sleepers.py`. After `FADES`, two weeks, a sleeper is no longer there, only in the save (`_fade`). Whoever leaves is taken out of `guests` and becomes a `Sleeper` with the same `Person` and number. On a start of the server everyone in the save is put to bed (`_put_to_bed`). `join` picks them up again. They are sent to others like any `Passer`, with the bit `SLEEPS`, and blows on them are judged by the server alone, since nobody is there to counter.

**What finds them.** Near somebody awake, `Wild.abed` holds the sleepers and everything that hunts sees them. Elsewhere nothing lives, and a world for each sleeper would be too much, so `visitor` asks every twenty seconds for each: is it dark, is there no light, is there a way in (`sheltered`, a walk outward from the bed in half metres), and does the die say so? Then `fight` works it out in one go. That costs microseconds for each, and the way in is only looked for when something would come.

**Leaving at rest.** `rests` says how somebody would leave now, and `leave` and `close` write that to `Life.camped`, with a `shield` that `_hit_asleep` uses up first. Both are saved, so they outlast a restart, and `join` clears them. Tougher walls have to be known to both sides, as `batter` runs on both. So the server tells everyone a `Rest` (whose, where, how many percent), which goes the way of a `Mark`, and `Ground.withstood` divides harm by it: a tool's, a fire's and a blast's.

**Striking back.** `_strike_back` sends a player who hits a sleeper a `Threat` like any other, so they can counter it.

`totems.py`. A totem is a piece that passes, like a ghost step. `raise_totem` runs on both sides and `Life.totem` remembers the one that is out. The server takes it away (`_date`), unless `_watched`.

### What is counted

`tallies.py`. The server alone counts, from what a packet changed (`_count`), so nothing of it is in a `Life` or on the wire. The sums are in `/status.json` under `world`, without names. Deeds, for others and against them, are counted too, once a day for each two. `karma` is one less the other, and nothing asks for it yet.

## Wagons, and weight

`wagons.py`. A wagon is a `Work` like any other whose piece `rolls`: it has slots, bears so much, and once it stands it is `open`, so nobody bumps into it. `drag` takes hold, and `follow` runs with every step of `walk`, on both sides. As it moves ten times a second, such a change neither redraws the houses (`Work.moves`) nor goes into the save at once (`_settle_down`, once a second).

- **Aboard.** Whoever gets on a ride with one behind them has it `aboard`: it is still in the world with all that is in it, but out of everyone's reach. `Life.hitched` remembers which. `unload` puts it down beside them, also after a fall or a restart.
- **Weight** is a table (`WEIGHS`), in tenths of a kilogram. `burden` and `hauling` are percentages of the pace that is left, and `walk` multiplies them.

`view/carts.py` draws them, with wheels that turn by how far they went.

## The poles

`terrain._poles` presses the land down into a ring of sea round the middle of the two faces at the ends (`POLE_SEA`) and gives every place a `cold` from 0 to 31. All that asks how warm, how frozen or what grows takes it from `Ground.clime`. The land outside the ring is bit for bit what it was.

`fiends.dweller` says who lives on a patch of 96 m, by a hash of the patch and of how many times six days, three hours, have passed (`MOVES_IN`). So millions of them need no row in the save. Only those that fell are written down, until the next move, and one that felled a player, since that one keeps its level.

### The volcano

`terrain.volcano(seed)` is one place on the north face, chosen by the seed. `_volcano` lays a cone over the ice there, and the crater's lake is ordinary water of its own level that `Ground.molten` says is magma. `Ground.ashen` is what everything else asks: nothing freezes there, and slimes have levels. `stoked` adds the warmth.

### Sprites

A `Kind` in `creatures.py` with kins of its own, as the fire slimes have. The bolt is a `Threat` with `stuns`, in beats, so shield, counter and lag needed nothing new. A stun is two fields of `Life`: until when, and until when no other can. `view/sparks.py` draws all of it in one shader, added to the picture as light.

### Charges

`charges.py`. A charge flies on the server alone. Its end is a `damp.Blast`, the same as gas has, with a kind of energy: joules in one cell, shared by whatever open cells the front reaches. `_between` stops it at walls thinner than a cell. What it met of buildings is counted, and `confirm._dent` turns joules into harm to the piece. Cold goes to the fluids instead, and freezes them.

## Joules

`energy.py`. There are five kinds of energy, and each has a price in joules for a point of harm (`PRICE`). With it harm and joules say the same thing, so weapons and spells kept their points, and blasts, which come in megajoules, meet them on one scale. The price is high where most of the energy goes past a body: 40 J for a
blade, 1,500 for a flame. `lands` is the one way in for everything that hurts: armour turns the first joules aside, then takes a part by what it is made of. A new kind is a name and a number in each table. A `Threat` says its kind, and creatures have a percentage for each (`Kind.bears`).

**What lights a gas.** Everything on fire asks the 27 cells of a metre round it for a gas with `burns`, which is joules in a unit of it (`Damp.light`). The blast takes the gas as it goes (`Cloud.take`), so nothing burns twice. `drive` is the multiplier: 100% for a spark of 1 kJ, 20 more with every doubling, 300 at most. All of it
goes on from cell to cell, shared by however many the front has, and one part in 200 of what goes through a cell goes into a body in it. In a real mine that is some 45 points at its worst from a spark, and 130 from a full fireball.

## Those that hunt people

`fiends.py`. A `Kind` with a `manner` walks, flies, swims or guards, and is lived a beat at a time by `live`. All strike alike: a `Threat` a second ahead, with how long the leap takes and how wide it hits, so counters, shields and lag needed nothing new. Between one that strikes and the next there is the same wait as with slimes.

- **`gather`** runs once a second for each player. By night it lets one of the packs come whose hour it is, 34 to 75 m off, on dry ground, away from light and from the starts, and no more than two at once. By day they are taken away, without a lesson for anyone.
- **How many there are** is counted in nights.py. A `Host` is a square of 8 km: the last night somebody was there for, and the numbers of its packs with the night each came. That is all the save holds (`nights`). What a pack is, how many and at what hour follow from the seed, the square and the number, so it is the same pack every night. `dusk` adds to them once a night, and now and then takes all but two away. `Creature.comes` says which pack one belongs to, and with the last of it the number goes (`fiends.beaten`), whoever felled it. One that was left behind may come again after four minutes.
- **A warden** is a `Kind` that is a `friend`: players can't hurt it. It has a `Fighter` like a skeleton that fences, goes about like a wolf (herds.py), and is drawn as a person.
- **Strength** follows from `elites.fair`, the same levels the map shows. A plain one is stronger by that and shows no level.
- **An elite** is a row in the save (`elites`), and only sometimes a creature. `wake` puts it where it was last seen, `asleep` writes that down again. Its name comes out of a number, on both sides.
- **A skeleton that fences** is a `Build` (duelists.py): a rating, the level of its skills, and the numbers of its things. `alive` makes a real `Life` of it, so `arms.swung`, `energy.lands` and every modifier work on it as on a player. `built` makes one up from a class, a rating and a seed, `named` from the name and level of an elite, so nothing more is saved, and `fallen` reads one off a body. Its blows are `Threat`s with an `arm`: they come from where it will stand by then, reach that far, and nothing leaps. In a row each is told `Rank.every` ticks after the last, before that one has landed, from a place nearer to whoever gave way. Others see it by `Glimpse.kit`. Which way a swing goes is only for the eye, and follows from its tick (`poses.fences`). What it shoots is launched with its number below nothing, and `_shot` in confirm.py tells whoever is hit.
- **A blade held out** (points.py): each of the two brings `m v v / 2` for how fast they come nearer to the other, and a quarter of that goes into the wound. Speeds come from `Life.trod`. What leaps says what it `weighs` on its `Threat`, so there the rule is part of the landing, the same on both sides. Between two who run only the server knows both: `_run_points` looks every beat and tells it ahead, as a `Threat` aimed all of the way ahead, so whoever stops or turns is out of it.
- **Something heavy** has `heft` in `combat.MELEE`: its force comes from how long it was held back (`blade.throw`), not from how fast the swipe was. The war hammer's family is number 21, the last, since bags know pieces by number. So what can be in a hand is a dictionary, `IN_HAND`, and no longer the first ten.
- **Theirs** are rolled as the blow is announced (`elites.savage`) and stand on the `Threat` as `keen`, so everyone sees it coming. `traits` gives an elite what it is good at, out of its name and level.
- **A guardian** looks along its heading, sees some 70 degrees to either side and nothing behind a wall, and asks `Wild.noises` where something burst.

`Glimpse` carries level, name and health for those that have them.

**Not only people.** Between creatures no player's clock is in it, so nothing is announced: `_other` picks what just bit it (`Creature.foe`) or somebody asleep, and `_tear` settles it on the server. `Wild.barred` asks the walls between two steps, since they are thinner than a stride.

## Deer and wolves

`herds.py`. A `Kind` with the manner `roams`. A deer is what a rabbit is, with more breath and without a lunge, and its `kin` says which: the numbers are those of `creatures.KIN`. A wolf looks for whatever is `hostile` and bites it. `PACK` is how many come, the smaller of two throws, and `SPREAD` how far apart. When a player strikes an animal, everyone in its pack has a `grudge` and is `sore` for a while: deer keep farther away, and wolves use the same `Threat` as everything else.

**Sheep** go about as deer do, but mind people only while they are `sore`. Shearing is a rule on the client's side that knows nothing: `crafts.shear` leaves a `Rite`, `herds.shear` on the server looks whether that one is near and has wool, and what it gives comes back as a `Gift`, as with a bucket of water. `Creature.shorn` is the beat at which the wool is back, and `Glimpse.bare` tells everybody who sees it.

**What taming needs.** An animal that belongs to somebody has to be written down: a number, an owner, a level, who its parents were and what it is bonded to. The nearest thing there is to that is a wagon, a `Work` that moves. An egg is a `Work` that does not, with a time in it. So the way is short: the animal is a `Creature` while somebody is near, and a row in the save otherwise, as an elite is.

**Hides.** `craft` takes a lining, and the server's roll (`gems.forged`) has it added. `mods.lined` then makes sure one modifier has a tag of the hide's.

**Cloth is the first tier of armour.** Leather was always the second, and nothing had the first, so robes are no new family and no save had to change. `things.is_cloth` asks for it, `bars.ROBED` is what each piece adds to mana and focus, `figures.ROBES` is how it looks: in the wearer's own colours, not in those of a metal.

## What the dead leave

`wards.py`. Falling is part of the rules, so both sides work out the body: it is a `Work` of the kind *pile*, which nobody can build, with everything in its bag that is not mythic. Three numbers say what it is: `look` (whose), `size`, and `fell`, how old the world was then. Only the server knows that, so it writes it on
a second later.

- **`strip`** undoes one thing at a time, in tugs of three eighths of a second (`steps`). How far along that is stands in the life, as with trees.
- **`drag`** holds on to a body. `pull` runs with every step of `walk` and moves it when it is two metres behind. A piece keeps its number wherever it goes, so its guardian finds it again.
- **A guardian** is written on the body as one number (`ward`, see `sworn`), so it outlasts the server. The creature itself is only there while somebody is within 60 m: once a second `fiends.gather` lets those step out that are missing. Whoever fells one frees the body for good (`Wild.freed`), and at the stage of `BONES` it lets go.
- **`decayed`** says what is left at an age. When exactly a thing goes comes out of a hash of the body and the thing, so nothing about it is stored. The server asks every 20 seconds and sends what changed. The view asks `stage` for how it looks, and draws it with the figure of whoever it was, and what armour is still on it.

Which spirit is in a mythic piece is a hash of the piece, without its wear. Whoever is raised lies there with `Life.down` set, and `confirm` refuses every action but walking, which then only passes the time.

## Modifiers

`mods.py`. A piece is still one number: above its wear there is room for eleven modifiers of 14 bits, which one and how well it turned out. So bags, saves, chests and packets needed nothing new.

- **A row in `MODS`** has a word that rules ask about, how it adds up (flat, increased, more), how much at best, what it fits, what draws it, and its place. New rows go last. `total(life, word)` adds up all they wear and hold into flat, increased and more. A new word needs a rule that asks for it.
- **`honed`** makes a blow out of a base: force, fire and cold each by themselves. Creatures take each part by what it does to them (`Kind.bears`, and `KIN` for those of the embers and of the frost).
- **`infused`** is what comes of throwing things at a piece, `blessed` what a piece is born with. Only the server rolls, and tells it as `Turned`.
- **Unique ones** are asked for by name with `unique`, wherever they do what they do. Those with `struck` set come only on runes: `pool` leaves them out, and `runes.offered` lets one in now and then.
- **Power** (`power`) is a factor on the base and on everything flat, before the rest. Amber, and a rune.
- **Critical hits** (`critical`) begin with a chance that belongs to the weapon (`CRITICAL`, in thousandths of a percent), then *added*, *increased* with a percent for each level of its skill, and *more*. `Keenness` keeps the steps apart so that the page can show them. The player's game does not roll. It could not without everyone knowing beforehand, so it reports a plain blow, and the server makes it worse as it applies it (`Server._ruin`) and tells everyone near with a `Keen`. That is only for the eye and the
  ear. Nothing is under the seal but the plain blow.
- **The infinite ones** go through `capped`: `harm * most // (harm + most)`, so the ceiling is never reached. Only the strongest of each counts (`STRONGEST`).
- **`allowed`** is what `things.real` asks: too many in one place, or one that does not fit, and no server takes the number.

`runes.py` is the forging game. `lay` puts the metal down, the server answers with a `Sheet`, and from its number and the tick follows where each rune is, so a `strike` is judged alike on both sides, as with the spirits. `made` rolls over the whole range, once and then again for the true strikes, and keeps the best.

## In the air

`leaps.py`. `leap` runs in `walk` before the body moves. `Life.leapt` remembers whether the jump key was down the tick before, so both sides see the same press.

- **A slab** is a `Work` of a wild piece, like ghost stairs, with its upper side at the feet. The body counts as standing for that tick, and `advance` jumps off it by itself. The server draws how long it stays and takes it away (`_ghosts`). Whoever stands on one as it goes may have a packet refused, since they could not know.
- **Wings** set the `glide` of the intent, as an Avian's counter does, with a pace of their own. A beat sets the body's `rise`.

`view/wings.py` draws them: one sheet of points for a wing, bent by the vertex shader, and feathers that are only in the fragment shader. All of it is light added to what is behind, so nothing has to be sorted. For others it follows from a bit in `Passer.doing`, and when somebody beats them is seen from how they rise.

## Players against players

A blow at another player is a `Threat` like a creature's, told to them 26 ticks ahead and set on their own clock, so it can be countered,
blocked or stepped out of exactly. The attacker's side only says "I swung there": who was in the way is judged from where the
attacker saw them. What flies is flown by the server. `Server.pvp` turns all of it off, and within `HAVEN` (100 m) of a start it never happens
on a hosted server.

## Needs and emissions

`needs.py`. Five numbers in every `Life`, each up to 100 points: `fed`, `watered`, `breath`, `toxin`, and `chill`, which is below zero for cold. `live` moves them four times a second on both sides.

**Food and water** go by what a body does. `Life.spend` is the one place where stamina goes, and it adds to `toil`. Once a second `_use` turns that, and the little that rest takes, into 64ths of a point, and keeps the remainder. `REST`, `WORK`,
`FOOD_LASTS` and `WATER_LASTS` set the pace. The same function counts what went out, and `_take_in` what came in: `eaten`, `burnt`, `drunk` and `lost` for this day of their life, and the same with `_was` for the last. `steady` is a slow average of having had enough, and
`diet` of how good the food was (`Food.worth`). They are under the seal and in the save, and no rule reads them yet: that is where conditions of the body can start.

**What stays with somebody** is `injuries.py`: `bleeding`, `sprain` and `numb` in the `Life`, all in seconds. `needs.live` counts them once a second, a blow or a fall sets the first two, and `needs.tend` undoes them with what `CURES` says. `numb` grows while the air pulls `chill`
below `FREEZES`; `SLOWS_AFTER` and `SLOWEST_AFTER` are the minutes until that slows. **All that slows goes through `injuries.pace`**, with one floor (`LEAST`) under it. A new thing that slows belongs there, too. Heat has no field: `dries` says how much more one sweats, by `chill`.

**What a blow does beside the harm** is `blows.py`: one row in `HITS` for each thing that hits, in percent of its joules. `marks` makes three numbers of it (`push` in joules, `gouges` and `breaks` in percent of the harm), and those travel in the `Threat` or the `Blow`, so neither side has to
know what the other one held. `combat._land` calls `shove` and `_wound` with them on the tick it lands, on both sides. A shove is a speed in the `Life` (`shoved_x`, `shoved_y`) that `actions.walk` uses up through `body.push`. Creatures take theirs in `Wild.shake`. Which bone breaks follows
from the tick and who struck, so nothing has to be rolled or sent. **Only `injuries.hands` may slow hands**, and `injuries.daze` is there for any skill that hits heads.

What comes at a body from outside is an **emission**, and has two numbers:

- **Strength**, how hard any of it pushes: for steam, how hot it is, which it loses as it spreads.
- **Density**, how much of it there is where one stands. A cell of cloud that is full counts 256.

`dose` is their product, in 64ths of a point a second. That is the one place where the air decides what it does to anyone, for harm and for healing. `EMISSIONS` has a row for each kind: heat, toxic, life.

**Who works out what.** The clouds are the server's. It reads the air for each player, by `needs.read`: how warm, how good to breathe, and what comes at them. When that has changed enough to notice (`differs`), it sends a
`Reading`, set for a tick ahead like a blow. From there on their own machine does the rest, by the same rule as the server: what their gear keeps off (`kept_off`), what it drinks in, and what is left. So a slow line changes nothing about
what the air does, only when.

**To add something to the air:** a row in `clouds.GASES` says how a gas rises, spreads and lasts, and which emission it is. `fluids.release` lets some out anywhere, as the moss staff does. A source that shines through the air without a cloud, as magma does, is
`fluids.shines`: it falls off with the distance, and walls stop it.

## Days, moons and weather

- **One clock.** The server counts beats, and a world remembers how many it has lived (`Server.age`, kept as the fact `age`). A player hears once how old the world was when this count began (`Clock`), and adds the beats after that. Nothing else
  about the sky is sent. While nobody plays, no time passes.
- **`heavens.py`** says where things stand. The hour of a place follows from how far round the planet it is, so noon travels. The path of the sun tilts with latitude, but no more than 46 degrees, and it goes a little higher than on a true ball, so days are longer than nights
  everywhere. A `Moon` is a row: how long its month is, how it tilts, how large and how bright. It is drawn as a ball lit by the same sun, so its phase needs no sum.
- **`weather.py`** says what the sky does. A smooth hash over space and time, in lumps of 5 km that drift east, is held against how humid the land is: over that it rains. A second, much wider and slower one makes it toxic now and then. Everyone gets the same answer from the same beat, and
  a test holds the shares. An `Omen` is weather by order, over some kilometres for some time: the admin's today, and a spell's one day.
- **What it does to a body** is in `needs.read`: rain cools, and toxic rain is an emission like any other, as dense as it falls hard. `weather.shelter` says how much of it a roof, rock or a tree keeps off.
- **The light** is worked out once a picture by `view/heaven.py`, as parts of a clear noon: `key` for the sun or a moon, `dome` for the sky, `airlight` for the air far off. `scene.aim` hands them to every program, and `gathered` in the shaders uses them, so what is lit in the usual way gets day and night
  by itself. The shade baked into holes keeps its fixed sun (`planet.sun_at`).
- **The stars** are painted once, by the graphics card, on a map of the whole sky (`HEAVEN_FRAGMENT`): three grids of hashed stars, a band with dust before it, and clouds of gas in hashed colours. The map turns with the planet. From high up one sees them by day.
- **`view/rain.py`** has a box of drops round the eye that all fall for ever, moved by the graphics card. It is told how high the roof is over each patch of 2 m. Rain and thunder are heard as well: `view/sound.py` makes both itself.

## Grass

`grass.py` counts it in patches of 2 m. `lush` says how much the land bears: its biome, how rocky and steep it is, and a smooth hash that makes fields of it. A mown patch is a `Taken` with the place `-1`, so sending, saving and growing again needed nothing new. `mow` is in `crafts.py`, and a swing
that meets nothing calls the same `cut_grass`.

`view/grass.py` only sends the patches round the eye, each with the heights of its corners and sixteen bits for which of its half metres still have ground on top (`Ground.turf`), so nothing hangs over a hole. When something changes, each patch stays as it was until it has been asked again, or fields would flash. The shader makes the blades of a patch out of its number, four cells to a blade, bends them in the wind and away from whoever walks there, and draws fewer and wider ones farther off.

## Swimming

`_swim` in `body.py`. On top of water a body stands on its surface, as it always did. Sinking (`Intent.up` below nothing) takes it under, and from there it moves any way it likes, and drifts up when it does nothing. A frozen lake is a roof. `ground.under` says whether a place is in a lake or a sea, on both sides, so breath needs no `Reading`.

## Fluids

`flow.py` is the rule, `fluids.py` is where it happens. Cells are half a metre, and a full one holds 256.

1. **Fall.** Layer by layer from the floor up, as much as the cell below has room for.
2. **Level.** Each cell with its neighbour, in pairs that never overlap: half of the difference moves over. First pairs one way, then shifted by
   one, then the other way.

What leaves one cell arrives in the other in the same line of code, so **nothing is ever made or lost by moving**, and the tests count it to the last unit.
Because pairs do not overlap they can all be done at once, in any order. So `flow_warp.py` does the same in Warp kernels, and agrees with NumPy to
the last unit. With 64 x 64 x 32 cells both take about 15 ms on two processor cores. On a graphics card it has not been measured.

- **Kinds** do not mix. Magma and sap move sideways only every third step, and need a steeper slope before they do, so they heap up.
- **Basins** are 32 m blocks round where something was poured. Only the wet part is worked on, and one that lies still rests.
  Every twenty seconds and at the end the save gets those that changed (`Basin.kept`). Walls and ground are looked up again. Steam is not kept.
- **Where it goes.** A film dries, water soaks away after four minutes at rest, sap sets into blocks of wood, and the sea takes whatever reaches
  it. Magma goes by its heat.

### Heat

Everything has heat, in whole numbers. Magma's is counted in units of its own, 64 to a fresh unit of mass. Water's is its mass times how warm it is, in quarters of a degree. One of magma's units warms a
unit of water by 14 degrees (`WARMS`), and boiling a unit off takes as much as warming it by 539 (`LATENT`). Heat moves with the mass, and what does not divide stays behind, so it is no more made
or lost by moving than the mass is. Both versions of the step agree on it too. `Fluids._cool` is the only thing that hands it on, every half second:

| From magma to | Goes |
|---|---|
| air | 10 a beat for each open side of a cell. So a thin film is rock in a quarter minute, and a deep pool stays hot inside |
| water within 3 cells | what it lost to the air, shared out over all that is within reach. Half is steam at once, half warms the water |
| water it touches | up to 2,048 a beat for each wet side, but no more than would boil that water away |
| a lake, or the sea | the same. Half of it makes steam, and the lake keeps the rest without getting any warmer |
| wood | up to 850 a beat for each burning thing, 160 for a point of harm. A wooden wall has 400 points, a wall of anything else never burns |
| ice | what it takes to melt it, and then it is water |
| what grows | 4,000 for each blow a bare hand would need |
| colder magma beside it | a third of the difference, so a fire is fed from behind |

Water evens out in the same way. What would be over 100 degrees goes off as steam instead. Warm water also fumes: by as much as the air right over it could hold more than the air around does.
Then it slowly becomes as warm as the air. Steam is counted in grains, 1,024 to a unit of water, and what is owed is kept (`Basin.owed`) until it comes to a whole unit. So no water is lost that did not go up.

**Ice.** Water that has given off all its heat goes on giving, into a store of its own (`Basin.frost`), always from the top cell down. When that comes to `FROST` for each unit in a cell, the cell becomes a piece, `ice`, like any block somebody
built, so it carries, breaks and is drawn with what was there. In mild air it goes back the same way. Lakes do not go through this: they are frozen where it is usually cold enough, on both sides alike.

**On a slope.** Cells are level and the land is not, so whatever lies on the ground is drawn down to it: `flood.surface` gets the height of the ground at the corners of
the lowest cells (`Flood._bed` keeps what it asked), and the thinner the film, the more its top lies along the slope. Two cells that are a step apart on a slope share an edge. What has set gets
roots, more of the same just below it (`view/roots.py`). Only the picture knows of this.

**Pictures.** The packet of a basin has how hot each cell is, in 16 steps. For magma that sets how far its plates of rock have closed and what colour shows between them, and its light falls with the fourth
power of its heat. For water it is how near it is to boiling: from about 80 degrees it seethes.

A cell with less than 16 a unit left is rock: a block if there was enough in it, else a thin crust. So **what a pour can burn is settled when it is
poured**: three from a bronze ember staff are about one wooden wall. A wall that burns down falls back to its outline, with whatever was kept in it.
`Server._spared` says what may not burn: anything near home, and on a peaceful server everyone's work but one's own.

`Sight.fires` tells players near what is burning.

### What hangs in the air

- **`air.py`** says how warm it is at a place and a moment: how humid the land is, how high it lies (18 degrees colder a kilometre), what time it is (up to 11 degrees either way in a desert, 4 where it is wet), and patches 6 km wide that drift between 7 degrees warmer and 7 colder within minutes. Everyone
  works it out alike from the planet's number and the beat, so nothing is sent. `holds` says how much vapour a cubic metre of such air takes up. That one curve is why the same pot is a wisp in the
  desert and a bank of fog in the snow.
- **`clouds.py`** has the clouds: 32 x 32 x 32 whole numbers, a metre to a cell, over the basin that gives them off. Four times a second a part of each cell rises, a part of every difference goes to the
  thinner of two neighbours, and the air takes its share from every cell. Walls and roofs hold it. The server moves it, and those near get it packed, twice a second (`Mist`).
- **Every cell also has a strength,** which mixes as the gas does and fades by itself. What it does to a body is in *Needs and emissions*. Another gas is a row in `GASES`. A test adds a poisonous one to see that it works.
- **`view/mists.py`** draws them as puffs, a metre apart and lit from above, on their way from one packet to the next. Fog over lakes uses the same puffs. It has no cells on the server: it lies
  wherever there is water and `fogged` says that the air is colder than the lake.

### Glass

`view/glass.py`. Every pane is a box, and each spot drawn knows which one. The shader bends the line of sight on its way in and follows it to where it comes out:
that length is how deep the glass is there. What gets through falls off with it, red first, so a pane is clear, its edge is green and a block is deep
green. The picture behind is multiplied by that, then reflections and rims are added. Neither cares about the order, so nothing is sorted.
- **Only the server moves it.** Everyone near gets the cells of a basin that changed, packed, four times a second.

It does not climb back up in a second pipe: there is no pressure yet.

## The network

`wire.py`, `net.py`, `host.py`. One TCP connection for each player.

- **`wire.py`** turns only a short list of our own classes into bytes and back, so a stranger's bytes can be nonsense but never code.
- **A name** belongs to the first who uses it. Their machine has a secret in `world_saves/my.key`, which never leaves it: the server gets a key
  made from it for this server alone, and after that only proofs. The password is proven the same way and never sent.
- **Limits** on size, number, rate and silence guard everything that comes in.
- **The line is locked** (`safe.py`) after two frames: the player's `Hello` with a fresh key, and the server's `Riddle` with its lasting key and a fresh one. Every frame after that goes through ChaCha20-Poly1305 with a number of its own.
  The proofs of name and password hang on a hash of that handshake, so none of them is worth anything on another line. A player's key for a name is made from the server's *public key*. An impostor who shows somebody else's cannot finish the handshake, and one who shows their own gets another key.
  With a new `server.key` the old keys of names mean nothing, so they are forgotten.
- **Words of others** go through `text.py` before they are shown, kept or logged. A name that doesn't fit is refused, and they are told why. In chat what can't be seen is taken out, so every language and emoji may be spoken. **Never log a player's own words any other way:** with a line end in them they could write lines of their own into the log.
- **What anyone may ask** without a handshake: `Ask` and `Here` (`lists.py`). They and `Hello` and `Refused` are the first in `carry`, and stay there, so that any two versions can tell each other that they do not fit.
- **The list** (`Directory`) believes nothing it is told but a port. It goes back to the address the call came from and asks there, in threads, once a minute. `Teller` is the other side. `known` reads `servers.txt`, and an https text it points to, but only one step far.
- **PIA** (`pia.py`) is asked every ten seconds through its own `piactl`. `Outside` in `host.py` opens a second door at the port it names, and closes the last. The first door stays, for whoever hosts. `Teller.sure` asks again right before every word to a list, since without PIA it would come from the home address.
- **A much-dug world** goes to newcomers in frames of 4096 holes that are packed once for everybody (`Dug`), with only the newest in `Welcome`. 400,000 holes cost the server 0.9 s for each newcomer before that.
- **Everyone's ground.** `Ground.commons` are the starts on a hosted world. `_strike`, `outline` and `pour` refuse there, on both sides alike.
- **To change the protocol**, raise `VERSION`.
- **`settings.py`** has each setting once: its flag, its line in `server.properties`, what it may be and what it is for. **For a new one add a line there** and use it in `host.py`. With flags and no `--settings` the file is not read. That is on purpose: the game starts servers for friends that way, and they must not come up as the main one.
- **What a server without a window tells** (`--by-file`): every second its main loop writes `alive` beside the save, with the release, its process, its port, since when, and how many play. If the world hangs, that stops. Orders come from `orders.txt`, and `stop` ends it with 0. `/status.json` has the release too, so that an open page notices when it changes.

### Browsers at the same door

`web.py`. A frame of ours never begins with `GET `, so one look at the first bytes tells a browser from a player, on one port. A question is answered from a short list of files read at the start (`Site`), or it becomes a WebSocket (`Talk`),
which carries the same bytes as any other line: `Pipe` alone knows of it. Our own lock (`safe.py`) stays on inside.

- **Who somebody is** behind a tunnel stands in a header, and everyone comes from this very machine. `who` believes the header only from here, and never lets anybody who came that way pass for the one at home, who may do more.
- **A page of somebody else** cannot open a line to us from a browser that happens to run here: `welcome` compares where it comes from.
- **`Site.front`** puts up the page for people who have only heard of the game (`site/home`), and the pictures from `documents/pictures`. It is at `/home/` everywhere, and is what `example.com` and `www.example.com` show if the game is at `play.example.com`. Links to the game are filled in when the server starts.
- **`Site.pack`** makes `lore.zip` out of the files this server runs, so a browser is never a release behind. What was bought (`hoakit.bin`) is not on the list of what goes in, and a test holds it to that.
- **An unseen list.** With `--web` a server opens no connection to those on its list, since that would show them where it is. It passes on what they say of themselves, and the address they called from.

**Nobody takes the server away from the others.** `Host.step` hears whoever has cost the least time first. Each player has a tenth of a second of it in every second (`SHARE`), and a little ahead; what they send beyond that stays on their side of the line until it is their turn again. It listens for `HEARS` seconds a step, and longer for as long as something is left over: with a set limit the rest only grew. Those who come in take turns too. A packet's price counts judging too (`Guest.cost`). Whatever names a place, like `gather`, asks `_beside` before it asks the land. A chest or a cart is told to those near it sixteen times a second at most and to all others once a second, always as it is last. A guest's old news goes after `REMEMBERS`.

**Who looks at the land again** asks `changes.Changes`, a short log of where something changed: `ground.log`, `works.log`, `field.log`. `Watch.look(x, y, far)` only turns when one of those is near. What merely moves or is filled does not count there.

## In a browser

The folder `browser/`, and `site/` for what is around it. It is the same game: `site/boot.js` brings Python for browsers (Pyodide), unpacks `lore.zip` and calls `browser/play.py` once for each picture. What is different there stands in four files:

| | |
|---|---|
| `wide.py` | whole numbers that nobody gave a size have 32 bits there. It makes them 64 again, or another planet would grow |
| `window.py` | GLFW, by the same names, out of a canvas and what the page hears |
| `elsewhere.py`, `site/worker.js` | the thread pool: workers with a Python of their own. A job has to be a function and its arguments, so that it can be sent. Jobs that are not are done in between, a few milliseconds in each frame. `boot.js` keeps a job until it is done and gives it only to a worker that has said it is ready, so a worker that breaks or never comes costs time and no land. What is not wanted any more is taken back, if nobody has begun it (`waive`) |
| `play.py` | the browser's own WebSocket as a `Wire`, and the loop |

- **`Game.frames`** gives the browser its time back after each picture. On a desktop `run` simply asks for the next.
- **The rules were held to it:** all their tests pass in Pyodide, and the land has the same hash bit for bit.
- **What it costs:** about 7 ms of Python for each picture, some 14 MB on the first visit, four seconds until one can press Play. Python itself comes from jsDelivr, not from the server's own line.
- **A name's key** is in the browser's own storage. Whoever clears that has lost the name.

## The menus

`view/board.py` paints a page of columns into one picture, and only when something on it changed. `view/pages.py` says what is on each page.
`view/front.py` is the first page of all. `view/hands.py` works out what a player looks at and could work on, `view/joints.py` where pieces join, and `view/plans.py` what goes on while one builds.

## Not here yet

Hidden world skills, collapse, vehicles one can walk about on. The order they come in is in `roadmap.md`.

### Flying cells, planned

When ground is cut off from the rest it should fall, not hang. The pieces for it:

1. **Find it.** After a removal, flood outward from the solid cells around the hole, through
   16 m chunks first and cells second. What cannot reach untouched ground is loose. The flood
   stops at a size limit: an undermined mountain stays up, a ledge does not.
2. **Cut it.** A loose piece becomes a removal like any other, so holes stay the only thing
   stored. Today a removal is a ball, so this needs a second kind: a set of cells.
3. **Fly it.** The piece is a figure with one part, so `bodies.py` can already draw it. It moves
   in whole numbers on ticks, and the impact that freed it gives it its push.
4. **Land it.** Where it strikes, its energy goes through `impact.py`: small pieces break
   up, large ones leave a crater. What is left settles as cells.

The server decides what is loose, since it alone knows every hole. Players see it fall a
moment before it is confirmed, as with digging. Bolts of magma and ice are the same thing with
another material and a residue.

## The launcher

It is for a server that keeps several versions of the game and goes from one to another. [Hosting](hosting.md) has its commands.

- **`python installer/build.py --folder`** makes a version in `build/`: a whole game with its Python, about 120 MB. With changes that are not committed it wants a name of its own, `--as 0.4.0-mine`. Plain numbers are for a release as it was committed, since the website links to the installer of that name.
- **`python -m launcher add <folder>`** copies it beside the others, and lets it check itself before it counts. It is there whole or not at all. Nothing in there changes any more: it is compiled when it is made, and runs with `-B`.
- **`launcher/` never imports the game,** and needs nothing but Python. It has to outlive every version.
- **The world is beside the versions,** in `world_saves`, and they share it. `forget` never touches it.

**The keeper** (`keeper.py`) is a process without a window that stays with the server. There is one for each home, since it holds a lock that the system lets go of when it ends, however it ends.

- **If the server breaks** it is begun again after 2 seconds, then ever more slowly, up to 5 minutes. So is one that has not come up after 2 minutes, or whose world has stood still for 2.
- **If the keeper is gone** the server goes on. The next `start` takes it over and doesn't begin a second one. `process.py` tells whether it is still the same one: the number of a process is used again, so when it began belongs to it.
- **If somebody says stop**, to the keeper or to the server itself, it stays stopped until `start`.
- It is asked through files in `asks/`, and says what it does in `state.json`. `launcher.log` has when and why, `server.log` what the server said.

**From one version to another** (`keeper.py`, and `worlds.py` for the copies). What is about to happen is written into `launcher.json` before it is done, as `switch`:

1. *asked.* The new version has looked at the world's save number and at the settings, and people are being told. Nothing is touched. Broken off here, the old one simply runs again.
2. *ready.* The old one has ended, the world is copied, and the name of the copy is written down. Broken off here, the world is brought back from it.
3. The new one is up and calls itself by the right name. `version` and `before` are written, and `switch` goes.

`test_switch.py` pulls the plug before and after every file that is written or moved on the way. If a world can't be brought back, a full disk say, nothing runs until `start` has managed it. Rather no server than one on half a world.

**Its own place** (`installed.py`). `setup` copies the launcher and the Python of a version into the home, so that no version and no working folder can take it away. `lore-server.cmd` there is all of its commands (`doing.py`), or the menu (`panel.py`).

What a version has to keep to. This is contract 1, `CONTRACT` in `release.py`. If an older launcher could no longer run us, it goes up:

- `version.json` has `name`, `release`, `protocol`, `land`, `save`, `contract`, `commit`, `changed` (made from files that were not committed) and `start`. That is the command, begun in the version's own folder, its first word a path from there. The server's flags come after it.
- `settings` in there is a program of its own for `server.properties`, since the launcher knows no setting. With the file it says what stands in it, with a name and a value it changes that, `--alone PORT` makes the server one that nobody else hears of, and `--flags LIST` takes over a `service.json`. Whoever adds a setting that makes a server known has to turn it off in `alone`. Without this program there is no `try`.
- With `--check` after the flags it says whether they and `server.properties` are right, ends with 0 if so, and opens nothing.
- `server.properties`, beside the worlds, is what it is started with. A setting it doesn't know is wrong, so an older version may refuse a newer one's file.
- `LORE_SAVES` says where the worlds are. In there it is `hosted*/world_<seed>_v<land>.db`, and `PRAGMA user_version` is the save number. A number higher than its own it refuses.
- `alive` and `orders.txt`, as told under what a server without a window does. Ended on purpose it ends with 0 and takes `alive` away. If it broke, `alive` stays: a keeper that did not begin it can't tell otherwise. Orders from before it began it throws away.

## The installer

`installer/build.py` fetches the Python that python.org makes for Windows, the one without the GIL, checks its hash, puts the packages into it, adds the game as git knows it, and lets NSIS pack that. It runs on Linux as well. `world_assets/hoakit.bin` goes in if it is there.

- **`python314t._pth`** beside that Python makes it look into its own folders and the game's, and nowhere else. Another Python on the same computer cannot get in its way.
- **`play.pyw`** is what the shortcut starts. There is no window for text, so what the game says is in `world_saves/last.log`, and if it breaks, a message says so.
- **It installs for one person,** into `%LOCALAPPDATA%\Programs\lore`, since `world_saves` is inside and has to be writable. An update empties every folder but that one. So it refuses a folder with anything else in it, and refuses while the game or a server runs. Run again, it asks whether to update or remove. Removing keeps `world_saves` unless one ticks it.
- **For a new release:** the number in `pyproject.toml` and in `world_base/release.py`, a heading in `CHANGES.md`, `python installer/build.py`, then a release on GitHub with the installer and `SHA256SUMS.txt` attached. If a rule changed, `VERSION` in `net.py`, too, and the main server gets the same files.
