# lore

A survival and exploration game in a high fantasy world, written in Python. One planet, far larger than Earth, grown from a
single number and kept in whole numbers all the way down, so that a server and everyone on it agree on every step, blow and
drop of water.

![On wings of a rune, into the evening](documents/pictures/sunset.jpg)

| | |
|---|---|
| ![A house by the starting place, with a mountain 75 km high on the horizon](documents/pictures/home.jpg) | ![Wings of a rune, over a slab of spirit force that somebody jumped off](documents/pictures/wings.jpg) |
| ![Rowing across a lake](documents/pictures/boat.jpg) | ![An engine laying its own rails of light](documents/pictures/engine.jpg) |
| ![A blimp with friends aboard](documents/pictures/blimp.jpg) | ![An old mine, with a lantern still burning](documents/pictures/mine.jpg) |
| ![Evening over a field of grass](documents/pictures/dusk.jpg) | ![Night: one of the two moons, and gas between the stars](documents/pictures/night.jpg) |
| ![A storm, with a mountain behind it](documents/pictures/storm.jpg) | ![Jungle](documents/pictures/jungle.jpg) |
| ![A named ghoul and its company, at night](documents/pictures/named.jpg) | ![A shark, in deep water](documents/pictures/shark.jpg) |
| ![Runes over an anvil](documents/pictures/runes.jpg) | ![Ghost stairs, raised by a staff](documents/pictures/stairs.jpg) |
| ![At a pole: ice, and three that have names](documents/pictures/pole.jpg) | ![Wagons before a gatehouse of steel, one of them hanging from its sail](documents/pictures/wagons.jpg) |
| ![Volcanic slimes high on the volcano, by a pool of magma and one of water](documents/pictures/volcano.jpg) | ![Sprites on the ice, one of them throwing a bolt](documents/pictures/sprites.jpg) |
| ![Deer, and two wolves that came to have a look](documents/pictures/herds.jpg) | ![Glass, clear through a pane and green along its edge](documents/pictures/glass.jpg) |
| ![Magma let into a pool: steam, and rock where they met](documents/pictures/flow.jpg) | ![Building with keys and outlines](documents/pictures/menu.jpg) |

- **Fight by timing.** Every weapon has a counter of its own on one key: a sword blocks with the blade, a wand raises a bubble, a tide staff
  a wall of water. Every blow is announced ahead, so a counter is fair at any distance from the server.
- **Nobody picks a class.** You become what you do. A title and a sign over your head are yours to choose, and no rule reads them.
- **Sit still and the spirits come.** Follow one kind, leave alone what it cannot bear, and one of them may stay with you.
- **Gather, forge and build together.** Put down the outline of a hall and let anyone bring the planks, or rob it. Lock your door with a row of
  five spirits, and put it in a wall of steel. What is too heavy to carry goes in a wagon, or in one that flies.
- **Boats, blimps, and engines that burn spirits.** Row across a lake. Steer a train anywhere, a metre off the ground: its rails of light lay themselves
  ahead of it and fade behind. Or hang in a blimp and look for the height where the wind blows your way. Friends ride along.
- **The world is large, and stays large.** The fastest blimp takes 66 hours to a pole. Load a wagon, take friends, and bring lamps for the way back. At the poles something with a name waits on every patch of ice.
- **Old mines and what they were after.** Galleries run through the great mountains, with gems in their walls. Now and then something you forge comes out magical, with
  slots to put them in, and no two turn out the same.
- **Look after yourself.** Food, water, breath, poison, warmth. What hangs in the air has a strength and a density, and hurts or heals by both.
- **Days, moons and weather.** A day is half an hour. Two moons wax and wane over it, and the stars are drawn from the same number the planet grew from. Rain, storms and snow drift over the land, and when the sky turns green, find a roof.
- **Nights belong to others.** Skeletons, ghouls that drink what they draw, and bats of every size, as strong as the map says the land is. A few glow purple: they have a name and a level, stay the same one for good, and always leave something behind.
- **The dead stay where they fell.** Your body lies there with everything you carried, for anyone with the time to undo the straps, or to drag it off. It rots to bones within five hours, and what was made to last waits in them. Only mythic pieces stay with you, and some have a spirit in them that stands guard until then.
- **Make gear that is yours.** Throw crystals from what you fell at it, as many as you like. Or beat runes on an anvil and choose. Flat, increased and more add up differently, and a few pieces do things no number can: swords that throw fire, staves that raise stairs out of nothing. The rarest runes let you jump off the air, spread wings, or shrug off any blow however hard.
- **Everything is counted in joules,** a blade as well as a fireball or a shaft full of gas. Metal turns blows aside, leather keeps heat off.
- **No open fire in the mines.** Gas gathers by the sulfur in old mines. Set it off, and the shafts carry the blast.
- **Fly to the ends of the world.** Oceans of 1,400 km keep the poles apart from everything else. A navigation orb takes a blimp there by itself, while you sleep in the basket. On the ice wait sprites that throw
  lightning, and a volcano with slimes full of ore.
- **From a browser, too.** A server hands out the game as a web page. Whoever plays there and whoever plays on a desktop stand on the same ground, by the same rules, since it is the same code.
- **Find others, or be found.** The first page lists the servers there are. Yours is on it with one flag. Every connection is encrypted, and a name is yours on each of them.
- **Nobody logs off to get away.** Whoever leaves lies asleep where they were, with all they have, and what hunts at night may find them. Guardians stand watch. So build a wall round your bed, or bring a charge to somebody else's.
- **Dig anywhere, pour anything.** The ground is cells wherever it is broken. Staves give water, magma and sap. Magma burns wood until its
  heat is spent, and then it is rock. Catch it first and it is glass.
- **Heat goes somewhere.** Magma near water makes it steam, and at a touch it boils while the magma turns to rock. The steam is a real cloud, metre by
  metre, and scalds whoever stands over the pot. In the desert it is a wisp, in the snow a bank of fog. Below zero, water is ice.

## Play

**In a browser**, open **[play.loregame.online](https://play.loregame.online)** and press Play. Any other server with a name on the web works the same way. Nothing is installed. Chrome, Edge and Firefox on a computer with a keyboard and a mouse are what it is made for.

**On Windows**, get the installer, `lore-<version>-setup.exe`, from the [latest release](https://github.com/TavariAgent/lore/releases/latest). It looks and runs best that way. The game comes with all it needs, sounds and finer ground included, and with a shortcut. It asks for no administrator, and a
newer one goes over an older one without touching your worlds or your name. Run it again to remove the game, or do that under *Apps* in the settings of Windows: your worlds stay unless you say otherwise. It is not signed, since that costs money every year, so Windows says that it does not know it: choose *More info*, then *Run anyway*. You need Windows 10 or 11 and a graphics card with OpenGL 3.3.

**From the source**, on Windows or Linux, you need Python 3.14 or newer and the same kind of graphics card.

    git clone https://github.com/TavariAgent/lore
    cd lore
    python -m venv .venv
    .venv\Scripts\activate            (on Linux: source .venv/bin/activate)
    pip install -r requirements.txt
    python -m world_base.view

The first page asks where to go:

- **Tutorial**: skills and gear are handed over one after another, and quests lead from each to the next. It never ends.
- **Survival**: bare hands. Nobody tells you what there is.
- **Where to begin**: a new world asks you to choose one of six starts on a map of the planet, and shows how hard the land round it is.
- **Find a server**, join a friend by address, or **host** a world yourself.

**Tab** opens the menus: yourself, your bag, crafting, building, quests, looks, settings and help. Every key can be changed there.
How everything works is in the [system guide](documents/system-guide.md).

The sounds in this repository are our own simple ones, made in code. The textures are our own too, painted with an image AI and mended in code. The sounds, icons and effects in the installer are bought, so they stay out. Its players can switch between both sets of sounds, under Settings. Everything runs
without them. The pictures here were taken without them too.

There is a release every week or two. Worlds carry over unless [CHANGES.md](CHANGES.md) says otherwise, but **a server and everyone on it need the same release:** the game says so if they do not. What is new stands there too.

## Host it

From the first page, or without a window:

    python -m world_base.host --admin YourName --password something      # or without flags, as world_saves/server.properties says
    python -m world_base.host --survival --peaceful --bind 100.64.0.7

Others join with your address and port 4477, on the first page or like this:

    python -m world_base.view --join 100.64.0.7 --name Ann --password something

**Over a VPN** only people you let in can reach the game, and your router needs no change. Then `--bind` the address it gave you. With **Tailscale**, the way that shows the least of your machine is to share it, not to
invite people into your network:

1. Install Tailscale on the machine that hosts, and sign in. `tailscale ip -4` says its address. Host with `--bind` and that.
2. In its admin page open the menu of that machine, choose **Share**, and send the link. A player needs an account of their own and accepts it.
3. In the access rules let those who were invited reach port 4477 and nothing else.
4. They join with that address.

ZeroTier, Radmin and the like work as well: everyone installs the same one and joins your network. They can reach whatever else your machine shares on it, so use the VPN's own rules to allow only port 4477.

### Open it to everyone

    python -m world_base.host --survival --public "The Long Night" --pia --admin YourName

That puts it on the list that *Find a server* on the first page shows. `--pia` takes the way out through Private Internet Access, so that people see its address and not yours. Your router or a rented machine do as well.
How to set each of them up, how to keep a list of your own, and what keeps it safe is in the **[hosting guide](documents/hosting.md)**.

### Does my machine do?

Very likely. A server without a window, measured on one 2.3 GHz server core, everyone running about in sight of everyone else, which is the worst case:

| Players | One core is busy | Sent and received, together |
|---|---|---|
| 1 | 4% | 10 KB/s |
| 4 | 7% | 50 KB/s |
| 8 | 9% | 90 KB/s |
| 16 | 21% | 210 KB/s |
| 30 | 46% | 470 KB/s, near 4 Mbit/s |

- **Memory** stays under 100 MB. Cores do not matter: it uses one, and a little of a second.
- **Fluids** cost more than players do. With four players round three deep pools of magma and water it was 21%, and 170 KB/s.
- **What runs out first at home is the upload.** Eight friends need about 1 Mbit/s, thirty about 4.
- **Over Tailscale** look at `tailscale status` once. *direct* is what you want. *relay* works, but everything takes a detour. Letting UDP port 41641 through to the host usually cures that.
- **A slow line is fine.** Every blow is announced a second ahead, so up to a few hundred milliseconds nobody loses a fight to it.

What a player's game sends is only ever what they *tried*. The server works out the rest itself, so a changed game cannot give itself
anything. It can still see through walls, since everybody's machine knows the whole planet.

All the flags are in the [hosting guide](documents/hosting.md#flags).

## Develop

| Read | For |
|---|---|
| [How it is built](documents/how-it-is-built.md) | the numbers, the planet, the rules both sides run, and how to add things |
| [System guide](documents/system-guide.md) | how to play |
| [Hosting](documents/hosting.md) | servers for friends or for everyone, PIA, and the list of servers |
| [Roadmap](documents/roadmap.md) | what is decided and what is still open |
| [Lore](documents/lore.md) | the world's story |

    pip install -r requirements.txt pytest mypy pyright
    python -m pytest                    # about fifteen minutes
    python -m mypy --strict --exclude tests world_base
    python installer/build.py           # the installer for Windows, into build/. It wants NSIS
    python -m world_base.view --dev     # as the admin: press / and type help

The Python 3.14 without the GIL (`python3.14t`) lets land grow on all cores while you walk. Install the same requirements there, and that is all.

## Licence

The code, the textures and the pictures are under the [MIT licence](LICENSE). The sounds, icons and effects we play with are from the HoaKit packs, by Hoa Pham. The two typefaces of the first page, Grenze Gotisch and Alegreya Sans, are under the Open Font License, which lies beside them.
They are not in here, only in the installer. Without them, and in a browser, the game uses sounds of our own and plainer effects.

lore is made by Tavari.

## Known limits

- What is built does not fall down yet, whatever is taken from under it.
- Fluid falls and levels out, but does not climb back up a pipe, and it is not saved.
- At an edge of the planet's six faces, trees on the far side appear once you have crossed.
- Of all that could live in water there are only sharks. Ravines hold pools, not rivers yet.
- Whoever rides along sits still. Nobody can walk about in a carriage yet.
- Rain fills nothing and puts nothing out yet, and creatures do not mind it.
- Shadows inside holes and caves are worked out once, so they do not turn with the sun.
