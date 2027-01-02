# Hosting

Three ways, from the smallest to the most open. In all of them you start it with `python -m world_base.host` and some flags, or from the first page. What is said between a player and a server is encrypted.

| For | Start it with |
|---|---|
| friends in the same house | `--admin YourName` |
| friends over a VPN | `--admin YourName --bind <the address the VPN gave you>` |
| everyone | `--survival --admin YourName --public "The name of your server"`, and one of the ways out below |

Stop a server by typing `stop`. Then everything is written down. It lives in `world_saves/hosted` (tutorial) or `world_saves/hosted-survival`, with `-valley` after it if all begin in the valley: **copy that folder now and then.** In it, `server.key` is what makes this server the one people know. Give it
to nobody, and do not lose it: with a new one, every name on the server is free for whoever comes first.

`world_saves` lies beside the game. To have it somewhere else, say where in the environment variable `LORE_SAVES`. A world that a newer release has played in is not opened by an older one, so copy it before you update if you may want to go back.

## Open to everyone

People have to be able to reach your machine. There are four ways to that. The first is the one for a main server.

### Behind Cloudflare Tunnel, and for browsers

A small program of Cloudflare's on your machine calls out to them, and they bring people in by a name of your own. Your router stays closed, your address stays unseen, floods meet them first, the address never changes, and **the game is a web page there**: whoever
opens the name can play at once. Desktop players join the same world by the same name.

You need a domain that is on Cloudflare. The free plan does.

1. In Cloudflare's dashboard open **Networking**, then **Tunnels**, and choose **Create Tunnel**. Give it a name and choose your system. It shows a command with a long token in it. Install `cloudflared` from their downloads page, open a command prompt **as administrator**, and run that command.
   From then on the tunnel is a service that starts with the computer. **The token is a key: give it to nobody.** The page should say *Healthy*.
2. Open the tunnel, and under **Routes** choose **Add route**, then **Published application**. Hostname: `play` and your domain. Service URL: `http://localhost:4477`. Then look at your domain's **DNS** page: there should be a `CNAME` named `play`. If there is none, add it, with `<the tunnel's ID>.cfargotunnel.com` as its target, and *Proxied*.
   **For the first page**, which says what the game is, do the same twice more, with `www` as the subdomain and with none (its record is named `@`). The server sees by which name somebody comes, and shows the page or the game. Nothing else has to be set.
3. Start the server:

       python -m world_base.host --survival --public "The Long Night" --web play.example.com --list --admin YourName

4. Open `https://play.example.com`, and `https://www.example.com`.

| It shows | Because |
|---|---|
| the site cannot be found | there is no `CNAME` for that name, or your computer remembers from before that there was none: wait half an hour, or `ipconfig /flushdns` |
| error 1050 | your Cloudflare account blocks every name that has no access rule. Under **Zero Trust**, **Access controls**, **Access settings**, put the name under *Hostnames to Exempt* |
| error 502 | the tunnel works, and the server is not running, or the service URL is wrong |
| error 1033 | `cloudflared` is not running |

With `--web` the server listens to this machine alone, so nobody gets past Cloudflare. Write **http://** in step 2 and not tcp://: only then does the server hear who somebody really is, and bans and limits work. Leave Cloudflare's *Access* and its bot checks off for that name, or nobody gets in.

Cloudflare closes long connections now and then, when they renew their own servers. A browser comes back by itself. A desktop game goes to its first page, and one click brings it back. play.loregame.online runs this way.

**Without a window, and whenever the computer starts:**

    python -m world_base.service install --survival --public "The Long Night" --web play.example.com --list --admin YourName
    python -m world_base.service start

From then on `python -m world_base.service who` does what `who` does in the server's window, and so do `say`, `kick`, `ban` and `stop`. `remove` undoes it. What you install with goes into `server.properties`: see Settings. It begins when you sign in to Windows, so set the machine not to sleep.

### Through Private Internet Access

Your own address stays unseen: people see the one PIA gives you.

1. In PIA's settings, under **Network**, switch on **Port Forwarding**.
2. Connect to a place **outside the United States**. PIA forwards no ports inside it. The nearer the place, the shorter the way for everyone.
3. Start the server:

       python -m world_base.host --survival --pia --public "The Long Night" --admin YourName

4. If Windows asks whether Python may be reached, say yes, for public networks as well.

`--pia` asks PIA's own program for the port and listens there. The port and the address may be different each time PIA connects. The server notices within seconds, moves, and tells the lists. While PIA is not connected it tells
nobody anything, since that would show your own address. If you use PIA's split tunnel, Python has to go through the VPN.

You yourself join `127.0.0.1`, with the name you made admin. PIA itself has only been tried here by a stand-in that gives the same answers, so watch the first start: it should say *The world finds this server at ...*

If every player comes in from one and the same address, the VPN hides theirs. Then add `--per-address 0`, or the limits against strangers will shut out your guests.

### Through your router

Let TCP port 4477 through to the machine (*port forwarding* in the router's pages), and leave out `--pia`. Everyone who looks at the list then sees the address of your home.

### On a rented machine

The steadiest: its address never changes, nothing else of yours is on it, and it runs while you sleep. The smallest one there is will do, see the table in the [README](../README.md#does-my-machine-do). `requirements.txt` is all it needs. It takes no graphics card.

## The list of servers

*Find a server* on the first page asks every address in `servers.txt` two things: who are you, and who else do you know? Any server can know others. Start it with `--list`:

    python -m world_base.host --survival --pia --list --public "The Long Night" --admin YourName

**To be on a list,** a server needs nothing but `--public "Its name"`, and that list in its `servers.txt`. It says "I am here" there every minute, and the rest happens by itself. Its window says when it is listed, or that its port
cannot be reached. `--about "A line about it"` stands under its name.

**What the list does:** it goes back to the address that call came from, asks the server there itself, and shows what it answers. So nobody can list somebody else, or put words in their mouth. What does not answer is not shown, and what is silent for three minutes is gone.
At most 8 servers from one address, and 300 in all.

**Whoever keeps it** types `servers` to see them, `unlist <address>` to take one off for good, and `relist <address>`.

### When a server moves

A name on the web stays the same whatever happens, so with a tunnel there is nothing to do here. An address from PIA does not: every game that is already out there has to find the list again. So `servers.txt` may hold an https address of another such text, and the game reads that first. The simplest one is the copy of `servers.txt` in your own repository:

    https://raw.githubusercontent.com/<you>/lore/main/servers.txt

Put that line in it before the first release. From then on it is enough to change the file on GitHub, and everyone's game knows within some minutes. This keeps it right without you:

    --signpost servers.txt --moved "git commit -m address servers.txt && git push"

`--signpost` writes the address into that file whenever it changes, and `--moved` runs a command then, with the address in `LORE_ADDRESS` as well. Leave out `--moved` to push by hand.

### The format

A server that has a name on the web is on the list by that name, and only those can be joined from a browser: a web page may not open a line to a bare address.

For anyone who wants to write a server, a list or a website of their own. One TCP connection for each question, to the same port the players use. A frame is

    4 bytes    length of what follows, the highest byte first
    1 byte     1 if the rest is squeezed with zlib, else 0
    the rest   one thing, as `world/wire.py` writes it

| Send | Get back |
|---|---|
| `Ask()` | `Listing(rows)`: first the server itself, then its list |
| `Here(port)` | `Heard(state, address, why)`: 0 looking, 1 listed, 2 cannot be reached, 3 refused |

A `Row` has: name, about, address, port, key, version, players, most, survival, pvp, locked (it has a password), lists (it keeps a list). They stand in `world/lists.py`, and keep their places from release to release.
In Python: `from world_base.world.lists import look; look("address", 4477)`.

## What keeps it safe

- **Nobody can listen.** Every connection is locked with X25519 and ChaCha20-Poly1305, from the `cryptography` package, before a name is proven or a word is said.
- **Nobody can take a name.** It belongs to a key that never leaves its player's machine, and is another one on every server. A server of somebody you do not know learns nothing that opens a door elsewhere.
- **Nobody can pretend to be your server** to people who found it on a list. The game knows its key from there.
- **The admin's name** can only be used for the first time from the machine the server runs on.
- **A changed game gains little.** The server works out everything itself. But every game knows the whole planet, so a changed one can see through walls.
- **Limits:** connections, new names and messages from one address, sizes, silence. With IPv6 one line has more addresses than anybody can count, so all of a line's count as one, and a ban holds for all of them. **A home that nobody touched** is free again a day after somebody left who had played for less than ten minutes, so names that nobody plays do not use up the land. Names whose letters only look like others are refused.
- **The six starts belong to everyone.** Nobody but an admin digs, builds or pours within 40 m of one, so newcomers cannot be walled in. Nobody can be hurt within 100 m.
- **Who has been away for two weeks** no longer lies asleep in the world. They are all there again when they come back.

What it cannot do:

- **Whoever hosts sees** the addresses of those who play, and all that is said. That is so with every game server. Tell your players, if you keep logs.
- **A real flood** that fills your line cannot be stopped from inside the game. Behind Cloudflare it meets them first. Behind PIA it hits PIA's address, and connecting again gives you another.
- **Words are not filtered.** `kick Name` and `ban Name` are yours to use. A ban holds for the name and the address, until `unban` and one of them.
- **No program is without holes.** Run an open server as a user of its own, without rights to your files, or on a rented machine if you can.

## Settings

A server that is started without flags, or as a service, takes them from **`server.properties`**, beside the worlds in `world_saves`. The first time it makes that file, with a line on what each setting does. Edit it with any editor:

    players = 64
    admin = Joe, Ann
    survival = yes

- **A wrong line stops the start,** and the server says which one and what would be right. `python -m world_base.host --check` says so without starting anything.
- **While it runs,** type `reload`, or `python -m world_base.service reload`. That takes over `players`, `password`, `per-address` and `about`. The rest counts from the next start.
- **Without an editor:** `python -m world_base.service set players 64`.
- **Started with flags, a server takes those and not the file.** So a quick test never comes up under the name of your main server. With `--settings` it takes both, and a flag counts for more.
- **Keep the file to yourself** if there is a password in it.

Each setting is also a flag of the same name. What is yes or no is only named, and `--no-` before it says no: `--survival`, `--no-site`.

| Flag | Does |
|---|---|
| `--survival` | nothing is given |
| `--peaceful` | players cannot hurt each other. Without it they can, but not within 100 m of a start |
| `--valley` | everybody begins at one place, by a lake in a valley closed in by mountains, and not at one of six. Homes lie round it, for some 500 people. It is a world of its own: the one from before waits until you turn this off |
| `--no-homes` | nobody gets land of their own. Without it everybody has a square kilometre near a start that nobody else can change |
| `--admin NAME` | may type orders in the game. Say it again for more. While it runs: type `admin NAME` |
| `--password` | asked of everyone |
| `--players 32` | how many fit |
| `--bind`, `--port` | where it listens |
| `--public NAME`, `--about` | be on the list of servers |
| `--list` | keep one. With `--inside` also of servers in your own network or VPN |
| `--web NAME` | stand behind a tunnel by this name, for browsers too |
| `--no-site` | show browsers no pages, neither the game nor the one about it |
| `--pia` | find out the port PIA forwards, and follow it |
| `--signpost FILE`, `--moved COMMAND` | write down the address when it changes, and run something then |
| `--per-address 6` | connections from one address, or one IPv6 line, at once. 0 lifts all limits on addresses |
| `--throwaway` | keep nothing |
| `--settings` | take the file too |
| `--check` | only say whether the settings are right. It ends with 0 if they are |
| `--warp` | moves fluids with NVIDIA Warp (`pip install warp-lang`). Worth it only with a lot of water about |

## Several versions, and back again

For a server that gets new releases while people play on it, or one that ships its own. If you host one server and update it now and then, you don't need this.

    python -m world_base.service install --versions --home D:/lore-server --survival --port 4477

That makes a home for it: a launcher with a Python of its own, `versions/`, `world_saves/` with one world for all of them, and `backups/`. On Windows it is in the Start menu as **lore server**. Opened, it shows a menu, and in a terminal it takes commands: `D:\lore-server\lore-server.cmd status`.

| Command | Does |
|---|---|
| `start`, `stop`, `restart`, `status`, `log` | what they say. If the server breaks, it is begun again |
| `order say Back soon` | anything that a server's own window takes |
| `settings`, `settings players 64` | what stands in `server.properties`, and change it |
| `add FOLDER`, `versions`, `forget NAME` | keep another version, see which there are, delete one |
| `try NAME` | run it on a copy of the world, for this computer only |
| `use NAME` | go to that version. Whoever plays is told a minute before. `stay` calls it off |
| `back` | to the one before |
| `backup`, `backups`, `restore NAME` | copies of the world |
| `bring FOLDER` | take over the world, the key and the settings of a server that ran without a launcher, from its `world_saves` |
| `remove` | it does not begin with the computer any more. Its home stays |

**A new release:** `python installer/build.py --folder`, then `add build/lore-0.4.0`, `try 0.4.0`, `use 0.4.0`.

- **If the new one does not come up** within a minute, the world goes back to how it was, and the old one runs again. That holds if the power fails in the middle, too: the next start puts it right.
- **Once it has come up, nothing goes back by itself.** People may have played since. `back` is for you to say.
- **`back` keeps the world as it is,** if the older version can still read it. If not, it says from when the copy is that it can go on with, and wants `--old-world`. What people did since then stays in `backups`.
- **Copies:** the last 20, and for each version you still have the one it can go back to. They are on the same disk, so put one somewhere else now and then. `server.key` is in them: give them to nobody.
- **It begins when you sign in,** from the first `use` on, and not when the computer starts. If something else began under the same name until then, that file is kept in the home as `startup.before.cmd`.
- **For a fork beside lore:** `--called my-fork`, a home and a `--port` of its own.
- **Another launcher:** `leave`, then `python -m launcher --home D:/lore-server setup .` in the folder of a newer version, then `start`. The server goes on meanwhile.
