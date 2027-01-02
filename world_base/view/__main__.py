"""python -m world_base.view : live in the world.

Without anything after it, a page asks where to go. Every key is on the Settings page (Tab), and can be changed there.
What follows skips that page:

--survival               our own world, with nothing given
--join 100.64.0.7 --name Joe   someone's server. Add --password if it has one
--throwaway              a world that is not saved
--lag 150                put the server 150 ms away, each way
--dev                    be the admin of our own world. / types an order: help, level all 20, go jungle, spawn slime 5,
                         thing "iron sword", guardian dragon, reset
With --dev:
--at cave                start at the nearest cave. Also: home, edge, corner, north, south
--species Avian          or Human, or Shelled
--fresh                  begin a new world, and yourself with it
"""

import argparse
import json
import math
import random
import sys
import time
import traceback
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any, Final

import glfw

from engine_tools.type_sis.cleanup import cleanup

from ..world.actions import (BALM_MANA, BLAST_MOST, DIG, FIRE_FOCUS, FIRE_MANA, balm, blast, counter, dig, flame_blast, hold_back, kindle, loom, lower, meeting,
                             sit, spirit_fire, still_water, strike, summon, swing, to_hand, touch, walk, wield)
from ..world import admin, bluffs, heavens, injuries, mods, needs, orbs, skills, spirits, totems, wagons
from ..world.bluffs import Hewn
from ..world.bars import BARS, FOCUS, HEALTH, MANA, SPIRIT, STAMINA
from ..world.biomes import Biome, nearest
from ..world.seasons import NAMES
from ..world.blade import LOOK, STAB, Arc, dot, length, throw
from ..world.air import warmth
from ..world.body import EYE, TICKS, UNIT, Body
from ..world.beasts import spirit
from ..world.combat import BEADS, BOW, CASTERS, GREATSWORD, IN_HAND, MELEE, MOSS_STAFF, WAND, Event, aim_of, gone, window
from ..world.caves import Caves, Find
from ..world.cells import CHUNK, CHUNK_BITS
from ..world.crafts import ARMS, POUR_MANA, POURS, STAIR_MANA, MOST_PLANS, batter, bring, crowded, gather, mow, drag, ghost_stairs, outline, pour, raise_totem, rob, scoop, shear, strip, unmoved, use, why_not_here
from ..world.figures import BODIES, Colour
from ..world.confirm import Facing, Link, Person, Say, Server, Style, enter
from ..world.net import NoEntry, own_key, visit
from ..world.creatures import BEAT, REACHES, Mood, Wild, glimpsed
from ..world.field import Job
from ..world.grass import BITS
from ..world.ground import Ground
from ..world.guardians import AWAY, AXES, LEGEND
from ..world.kinds import KINDS, RANKS
from ..world.life import ATTRIBUTES, POINT, SPECIES, born
from ..world.pools import PoolSeen
from ..world import lights as lights_
from ..world.actions import shine as shine_
from ..world.metals import glimmer
from ..world.magic import ARROW_KIND, BENDS, GATHER, RANGE, SPEED, Burst, Flame, cost, fly, lit, power_for
from ..world.nests import Cell
from ..world.planet import apart, face_of, latitude_longitude, north_from
from ..world.rides import (ABOARD, IN_BLIMP, IN_BOAT, ON_ENGINE, OVER, alight, board, can_board, carried, join_ride, launch, ride_near,
                           ridden)
from ..world.ring import FACE_STEPS, QUAD_BITS, STEPS_PER_M
from ..world.quests import QUESTS, current, waiting
from ..world.runner import BROWSER, SisterRunner, aside
from ..world.starts import Start
from ..world.valleys import places, told
from ..world.store import SAVES, Store, TooNew, put_aside
from ..world.stream import Streamer
from ..world.surface import U64, Patch
from ..world.wards import PILE, near_heaps
from ..world.works import PIECES
from ..world.winds import wind
from ..world import rivers, terrain, things, waters, weather
from .bedrock import Bedrock
from .blur import Blur
from .bodies import Bodies
from . import gl, poses, smithy
from .cast import Cast, Moves, light_at
from .company import ARRIVES, Company
from .chat import Chat
from .console import Console
from .flood import Flood
from .gather import ready as sorting
from .glass import Glass as Panes
from .grass import Grass
from .hearing import Place, place
from .heaven import Heaven
from .fire import CANOPY, Fire, Light, shine
from .front import Front
from .kit import Kit
from .grip import FOLLOW, WAITS, Angles, Grip, way_of
from .hands import Aim, aimed, hint, middle, planned, sheep_at, slipped
from .plans import Plans
from .homes import Homes, Spot
from .measure import Measure
from .mists import Mists
from .rain import Rain
from .carts import Carts
from ..world.charges import CHARGES, hurl
from .skins import METALS
from .sparks import Sparks
from .rides import Rides
from .hud import FAINT, GOLD, INK, Gauge, Glass, Hud, Line, Need, longest, quest_lines, trance_lines
from .keys import KEYS
from .bluffs import HIGH_M
from .pages import MEASURED, MEASURING, Menu, low_end, still
from .scene import FOV, WATER, Scene, aim, view_rows
from .sound import Sound
from .waiting import wait
from .sprites import Sprites
from .people import People
from .ward import Ward
from .water import Water
from .wings import Wings
from .woods import Woods

SEED: Final = 2026
UPLOADS_PER_FRAME: Final = 512
CAVES_PER_FRAME: Final = 1
PEAK_M: Final = 300.0  # hills this tall show up from beyond the horizon
CAVES_SEEN: Final = 300 * STEPS_PER_M  # higher than this, no cave is worth building
CAVES_AHEAD: Final = 3000 * STEPS_PER_M  # and higher than this, none is worth finding. One can come down from here in a second
SCALE: Final = (0, 2, 4, 7, 9, 12, 14, 16, 19, 21, 24)  # half tones: any order of these sounds like a tune
TURN: Final = 0.0022  # radians per pixel
LANDS: Final = (*Biome, *NAMES, "Lake", "Ravine Pool", *(f"{each} {kind}" for kind in ("Mountains", "Ravine") for each in Biome))
PLACES: Final = ("home", "cave", "mine", "edge", "corner", "north", "south", "volcano")
COMPASS: Final = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
type Wish = tuple[int, int, int, bool, bool, bool, bool]  # what `walk` takes
THROWN: Final = (*CASTERS, BOW)  # held to gather, let go to throw
LOOKS: Final = SAVES / "looks.json"  # how we look, wherever we play
HUES: Final = {6: 1.0, 7: 2.0, 3: 3.0, 41: 5.0, 43: 6.0}  # what flies, by what let it go: see fire.py


def open_window() -> Any:
    if not glfw.init():
        raise RuntimeError("GLFW could not start")
    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
    glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
    glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, True)
    window: Any = glfw.create_window(1600, 900, "lore", None, None)
    if not window:
        glfw.terminate()
        raise RuntimeError("no OpenGL 3.3 window; update the graphics driver")
    glfw.make_context_current(window)
    glfw.swap_interval(1)
    return window


class Game:
    def __init__(self, lag: float = 0.0, at: str | None = None, throwaway: bool = False,
                 species: str | None = None, dev: bool = False, join: str | None = None, name: str = "player",
                 password: str = "", survival: bool = False, window: Any = None, place: int = 0, key: str = "",
                 arrived: "tuple[Ground, Person, Link] | None" = None) -> None:
        """`arrived`: whoever has gone through the door of a server already, and what they stand on."""
        self.window: Any = window or open_window()
        rivers.FOLDER[0] = rivers.FOLDER[0] or (None if BROWSER else SAVES / "rivers")
        self.sought = -9.0  # when we last had the rivers ahead of us found
        self.name, self.place = name, place
        glfw.set_input_mode(self.window, glfw.CURSOR, glfw.CURSOR_DISABLED)
        glfw.set_key_callback(self.window, self._on_key)
        glfw.set_mouse_button_callback(self.window, self._on_click)
        glfw.set_scroll_callback(self.window, self._on_scroll)
        glfw.set_char_callback(self.window, self._on_letter)
        self.console = Console()
        self.again = False  # begin a new world when this one closes
        self.ctx = gl.context()
        self.kit = Kit()
        self.scene = Scene(self.ctx, seed=SEED)

        bluffs.ready(sorting)
        self.ground = arrived[0] if arrived else Ground(SEED, SisterRunner[Job]("cut"), Caves(SEED, SisterRunner[Find]("caves")), SisterRunner[Hewn]("rock"))
        self.streamer = Streamer(SEED, SisterRunner[tuple[Patch, U64]]("generate"), None)
        self.bedrock: bool | None = None  # whether the card lays the base of the land. Not known yet
        self.server: Server | None = None
        self.starts = places(SEED, SAVES)
        if arrived:
            _, self.me, self.link = arrived
        elif join:
            kind = next((i for i, each in enumerate(SPECIES) if each.name == species), 0)
            self.me, self.link = visit(join, name, own_key(SAVES), self.ground, password, kind, place, key)
            self._await((self.me.body.x, self.me.body.y))
        else:
            self._begin(at, throwaway, species, dev, lag, survival)
        self.body = start = self.me.body
        self._ready(start, at)

    def _await(self, *places: tuple[int, int]) -> None:
        """Have the rivers round these, behind a page that says so."""
        wait(self.window, self.ctx, self.kit, waters.near(SEED, *places))

    def _begin(self, at: str | None, throwaway: bool, species: str | None, dev: bool, lag: float, survival: bool) -> None:
        """A world of our own. The server is in here with us, but only packets pass between the two."""
        store = Store(SEED, None if throwaway else own_world(survival))
        begin = self._first()
        self._await((begin.x, begin.y))
        start = self._start(at or "home")
        known = store.find("player")
        if at or species:  # asked to be somewhere, or someone, else
            body, life = known or (start, None)
            life = life or born(0, (start.x, start.y, start.z))
            if species:
                life.species = next(i for i, each in enumerate(SPECIES) if each.name == species)
                life.heal_fully()
            store.leave("player", start if at else body, life)
        self._await(*([(known[0].x, known[0].y)] if known and not at else []), (start.x, start.y))
        land = self.ground.twin(SisterRunner[Hewn]("rock"))
        land.lots.cleared = ((self.starts[-1].x, self.starts[-1].y),)  # the valley, whether we began there or not
        self.server = Server(land, store=store, wild=Wild(land, scouts=SisterRunner[Cell]("scout"), paths=SisterRunner[None]("path")), dev=dev, survival=survival)
        self.me, self.link = enter(self.server, start, self.ground, lag)

    def _ready(self, start: Body, at: str | None) -> None:
        """Everything the screen and the ears need."""
        self.chat = Chat()
        self.faced = -9.0  # when we last said which way we look
        self.cast = Cast(Bodies(self.ctx), self.me, self.link)
        self.people = People(self.cast, self.me, self.link)
        self.company = Company(self.cast.bodies, self.me)
        if not self.kit:
            print("[lore] No world_assets/hoakit.bin, so it plays with our own sounds and plainer effects.")
        self.hud, self.moves = Hud(self.ctx, self.kit), Moves()
        self.sound, self.sprites, self.water = Sound(self.kit), Sprites(self.ctx, self.kit), Water(self.ctx)
        self.flood = Flood(self.ctx, self.ground)
        self.mists = Mists(self.ctx, self.ground)
        self.grass = Grass(self.ctx, self.ground)
        self.rain = Rain(self.ctx, self.ground)
        self.heaven = Heaven(self.ctx, SEED)
        self.measure, self.unhurt = Measure(self.ctx, self.heaven), 0
        self.falling = weather.Sky(0, 0, 0), False  # what is drawn of the weather, and whether as snow
        self.age, self.over, self.open_sky, self.looked_up = 0.0, weather.Sky(0, 0, 0), 1.0, (-9.0, 1.0)
        self.dark = False  # whether they were told how to light a lantern
        self.snows, self.sickly, self.struck, self.thunder = False, False, -1, list[tuple[float, float, float]]()  # the last lightning, and thunder on its way: when, how far off, and where
        self.blur = Blur(self.ctx)
        self.ward = Ward(self.ctx)
        self.woods = Woods(self.ctx, self.ground)
        self.homes = Homes(self.ctx, self.ground, self.woods)
        self.rides = Rides(self.ctx, self.ground, self.cast)
        self.carts = Carts(self.me, self.cast)
        self.sparks = Sparks(self.ctx)
        self._seen_from = 0, 0, 0  # where the eye was when bodies were last drawn
        self.cruising = False  # the way ahead is held for us
        self.people.seats = self.rides.seat
        self.rode = 0  # the beat we last moved up with somebody's ride
        self.seared = -9.0  # when something in the air last hurt
        self.panes = Panes(self.ctx, self.ground)
        self.wings, self.slabbed = Wings(self.ctx), -1000  # the tick of the last slab
        self.people.wings = self.wings
        self.menu = Menu(self)
        self.menu.style = _kept_looks()
        self.menu.tell()
        self.aim = Aim()  # what our hands could work on
        self.digging = False  # whether they set out to dig
        self.piece = -1  # what we are about to put down
        self.turned, self.lift = 0, 0
        self.plans = Plans()
        self.plan_at: tuple[Spot, bool] | None = None
        self.changes: int = 0  # of the world, as far as it is drawn
        self.land: tuple[int, int, int] | None = None  # whose lot we are on: see world/lots.py
        self.free = False  # the cursor, to reach for spirits with
        self.rim = 0.0  # how dark its edges are
        self.haze = 0.0  # how far out of focus the world is
        self.chain = 0  # spirits in a row, when we last looked
        self.round = 0  # and of which round
        self.still = still()  # they would rather not have the view sway
        self.low_end = low_end()  # far land is to cost less, and may look it
        self._ease()
        self.sway = 0.0, 0.0  # how far a dizzy head has turned the view
        self.laughing = -9.0  # when the spirits last found something funny
        self.giggles: list[tuple[float, float]] = []  # when each of its sounds is due, and how high
        self.pranked = 0  # the ring whose trick we have seen
        self.slide: list[Angles] = []  # where the mouse has been while a flame gathers, a tick apart
        self.moods: dict[int, int] = {}  # of creatures, as we last saw them
        self.leapt: set[int] = set()  # the ticks of leaps we have heard
        self.stirring: dict[tuple[int, int], tuple[int, int]] = {}  # pools near, how far along and how near clean they were
        self.burning_at = 0.0  # when the spirit fires were last drawn afresh
        self.pool_light: dict[tuple[int, int], tuple[float, tuple[float, float]]] = {}
        self.walked, self.airborne = 0.0, 0
        self.grip = Grip()
        self.flight: tuple[Angles, Angles, float, float] | None = None  # the last swing: from, to, force, when
        self.dug = 0  # the tick of the last dig by hand
        self.outside = False  # looking at ourselves
        self.ghosts = {bar.name: 0.0 for bar in BARS}  # how full each was a moment ago
        self.fire = Fire(self.ctx)
        self.bomb = 0  # which kind of charge the hand goes for
        self.totem = totems.WARD  # and which totem
        self.starts = told(SEED, SAVES, self.ground.commons)
        self.stuns = 0  # how often that was explained
        self.warned: set[str] = set()  # and what else was, once
        self.flames: list[Flame] = []  # our own, flown here so they leave the hand at once
        self.shown: list[tuple[Burst, float]] = []  # bursts of our own that we have already seen
        self.words: list[tuple[Line, ...]] = []  # said one after another, the first one now
        self.worded = -9.0
        self.passing = False  # nothing lost if the word now showing is cut short
        self.known_levels = {name: self.me.life.level(name) for name in ATTRIBUTES}
        # A skill that has learned nothing yet is news, even to someone who comes back with it.
        self.known_skills = {skill.name: skills.learned(self.me.life, skill) if getattr(self.me.life, skill.name) else 0
                             for skill in skills.SKILLS}
        self.known_quests = {quest.name for quest in QUESTS if quest.done(self.me.life)}
        self.before = (self.body.x, self.body.y, self.body.z)
        self.yaw, self.pitch = 0.0, -0.25  # by the grain we arrived on; see `heading`
        if at == "cave":  # face the hill it goes into
            def rise(turn: float) -> int:
                return self.ground.height(start.x + round(math.sin(turn) * 24 * STEPS_PER_M),
                                          start.y + round(math.cos(turn) * 24 * STEPS_PER_M))
            self.yaw, self.pitch = max((math.tau * i / 32 for i in range(32)), key=rise), 0.0
        elif at == "edge":  # which lies east
            self.yaw = math.pi / 2
        elif self.ground.lots.glade(start.x, start.y):  # face the lake
            def wet(turn: float) -> int:
                spots = [(start.x + round(math.sin(turn) * far * STEPS_PER_M), start.y + round(math.cos(turn) * far * STEPS_PER_M)) for far in range(50, 801, 50)]
                return sum(self.ground.water(*spot) > self.ground.height(*spot) for spot in spots)
            most = [wet(math.tau * i / 32) for i in range(32)]
            best = [i for i, each in enumerate(most) if each == max(most)]
            self.yaw, self.pitch = math.atan2(sum(math.sin(math.tau * i / 32) for i in best), sum(math.cos(math.tau * i / 32) for i in best)), 0.05
        aloft = self.me.admin and not self.me.life.riding and self.body.z - self.ground.top(self.body.x, self.body.y) > 3 * STEPS_PER_M
        self.fly, self.levels = aloft, False
        self.liked = 0  # the light they chose last, by its number in lights.py
        self.pulled = 0  # what hung on us in the last frame, by its number
        self.blast = 1_000_000_000  # joules
        self.took = ""
        self.sure = 0  # strikes the server has agreed to
        self.dip = 0.0  # how far the eye still lags behind a stepped-up body
        self.mouse: tuple[float, float] = glfw.get_cursor_pos(self.window)

    def _first(self) -> Start:
        """Where we begin, or began. A server with one start puts everybody there, whatever they chose."""
        return self.starts[self.place if self.place < len(self.starts) else 0]

    def _start(self, at: str, x: int = -1, y: int = -1) -> Body:
        """Somewhere to begin: on our feet at home or in a cave, in the air over anywhere else."""
        if at not in ("cave", "mine") or x < 0:  # a cave near home, or near wherever we are
            begin = self._first()
            x, y = begin.x, begin.y
        middle, last = FACE_STEPS // 2, FACE_STEPS - 1
        if at == "cave":
            mouth = self.ground.field.caves.nearest_mouth(x, y)
            if mouth is None:
                raise RuntimeError("no cave within 400 km")
            return Body(*mouth)
        if at == "mine":
            adit = self.ground.field.caves.nearest_mine(x, y)
            if adit is None:
                raise RuntimeError("no mine in the nearest great mountains")
            return Body(*adit)
        if at == "edge":  # the first dry land north along the east edge of face 0
            x = last - 60 * STEPS_PER_M
            y = next(y for y in range(middle, last, 1000 * STEPS_PER_M) if self.ground.height(x, y) > 12 * STEPS_PER_M)
        elif at == "corner":
            x, y = last - 60 * STEPS_PER_M, last - 60 * STEPS_PER_M
        elif at in ("north", "south"):
            x, y = 2 * FACE_STEPS * (4 if at == "north" else 5) + middle, middle
        elif at == "volcano":  # half way up it
            burns = terrain.volcano(SEED)
            x, y = (burns.x - terrain.FOOT // 2) << QUAD_BITS, burns.y << QUAD_BITS
        if at == "home":
            return Body(x, y, self.ground.top(x, y), grounded=True)
        return Body(x, y, self.ground.top(x, y) + 120 * STEPS_PER_M)

    @property
    def heading(self) -> float:
        """Where we look, by the grain underfoot. The grain may turn at an edge; we do not."""
        return self.yaw - self.body.turn * math.pi / 2

    def _on_key(self, _window: Any, key: int, _scan: int, action: int, _mods: int) -> None:
        if self.console.open:
            if action != glfw.RELEASE:
                self._type(key)
            return
        if self.chat.open:
            if action != glfw.RELEASE:
                self._talk(key)
            return
        if self.menu.open:
            if action != glfw.RELEASE:
                self._read(key, action == glfw.PRESS)
            return
        if action != glfw.PRESS:
            return
        does = KEYS.does(key)
        if does == "talk" or key == glfw.KEY_Y and not does:
            self.chat.open, self.chat.line = True, ""
            self.unheard = True  # the letter that opened it
            self.grip.drop()
        elif key == glfw.KEY_ESCAPE:
            if self.piece >= 0:
                self.piece = -1
            else:
                self._open("Help")
        elif does in ("order", "fly", "levels", "blast") and not self.me.admin:
            pass
        elif does == "order":
            self.console.open, self.console.answer = True, ()
            self.grip.drop()
        elif does == "fly":
            self.fly = not self.fly
            self.grip.drop()
        elif does == "levels":
            self.levels = not self.levels
            if self.levels:
                print(f"[lore] {cleanup().line()} | left behind on the card: {gl.FOUND or 'nothing'}")
        elif does == "blast":
            self.strike(False)
        elif does == "relief":
            self.scene.deep = self.woods.deep = not self.scene.deep
        elif does == "throw":
            self._hurl()
        elif does == "map":
            self._open("Map")
        elif does == "cruise":
            self.cruising = not self.cruising and self.me.life.riding in (ON_ENGINE, IN_BLIMP, IN_BOAT)
            self.say("Holding course" if self.cruising else "You have the helm" if self.me.life.riding else "Only at a helm", passing=True)
        elif does == "lantern":
            self.light_up(0 if self.me.life.light else self.liked if self.liked and lights_.could(self.me.life, self.liked) else lights_.best(self.me.life))
        elif does == "view":
            self.outside = not self.outside
        elif does in ("menu", "bag", "craft", "condition"):
            self._open({"menu": "Yourself", "bag": "Bag", "craft": "Craft", "condition": "Condition"}[does])
        elif does == "build":
            if self.piece >= 0:
                self.piece = -1
            else:
                self._open("Build")
        elif does == "ride":
            self._ride()
        elif does == "turn" and self.piece < 0:
            self._totem()
        elif does == "turn":
            self.turned = self.plans.turn(self.me, self.plan_at[0] if self.plan_at else None, self.turned)
        elif does == "snap" and self.piece >= 0:
            self.plans.snap = not self.plans.snap
            self.sound.play("wield", 0.4)
        elif does == "unbuild" and self.piece >= 0:
            if words := self.plans.press():
                self.say(words, "What stands comes down when no piece hangs before you.", passing=True)
        elif does == "use":
            self._use()
        elif does == "art":
            self._art()
        elif does == "take" and (self.me.life.dragging or self.aim.work and self.aim.work.moves):
            work, self.pulled = self.aim.work, 0
            if drag(self.me, 0) if self.me.life.dragging else work is not None and drag(self.me, work.number):
                self.sound.play("wield", 0.6)
        elif does == "take" and self.fly:
            self.sound.play("no", 0.5)
            self.say("You are flying", f"{KEYS.spell('fly')} to walk. Then your hands can take hold.", passing=True)
        elif does == "take":
            if self.aim.work and rob(self.me, self.aim.work.number):
                self.sound.play("wield", 0.7)
        elif does == "lock":
            if self.aim.work:
                self.menu.work = self.aim.work.number
                self.menu.code.clear()
                self._open("Chest" if self.aim.work.kind == PILE else "Lock")
        elif does == "meditate":
            yaw = self.heading
            if sit(self.me, not self.me.life.sitting, round(math.sin(yaw) * LOOK), round(math.cos(yaw) * LOOK)):
                self.sound.play("sit", 0.5 if self.me.life.sitting else 0.0)
                self.grip.drop()
        elif glfw.KEY_0 <= key <= glfw.KEY_9 and not does:
            self._wield((key - glfw.KEY_1) % 10)
        elif does == "counter":
            if self.me.life.held == BEADS and self._by_a_pool() and not self._attacked():
                self._rite(still_water, "still")
            elif counter(self.me):
                self.sound.play("offer" if self.me.life.held == BEADS else "gather" if self.me.life.held in CASTERS else "stab", 0.5)
                self.moves.counter, self.moves.lasts = time.perf_counter(), window(self.me) / TICKS
                self.grip.drop()
        elif does == "legend":
            self._call_legend()
        elif does == "sound":
            self.sound.on = not self.sound.on

    def _ride(self) -> None:
        """Off whatever carries us, or onto what is nearest: a friend's before our own."""
        me = self.me
        if me.life.riding:
            if alight(me):
                self.sound.play("wield", 0.7)
            return
        found = ride_near(me)
        if found and join_ride(me, found[0].number, found[1], max(me.crowds)):
            who = self.link.known.get(found[0].number)
            self.sound.play("wield", 0.7)
            self.say(f"Aboard with {who.name}" if who else "Aboard", passing=True)
        elif board(me) or launch(me):
            self.sound.play("wield", 0.7)
        elif me.tick >= me.ready:
            self.say("You have nothing to get into here", passing=True)

    def shut(self) -> None:
        """Close whatever page is open."""
        self._open("")

    def breeze(self) -> str:
        """How the wind blows where we are, in words."""
        x, y, z = self.body.x, self.body.y, self.body.z
        east, north = wind(SEED, x, y, z, z - self.ground.top(x, y))
        bearing = (math.atan2(east, north) - north_from(x, y)) % math.tau
        fast = math.hypot(east, north) / STEPS_PER_M
        return f"{fast:.0f} m/s to the {COMPASS[round(bearing / math.tau * 8) % 8]}" if fast >= 0.5 else "still"

    def _open(self, page: str) -> None:
        """A page of the menu, with the cursor to click on it. Nothing, and it closes."""
        if page:
            self.menu.show(page)
        else:
            self.menu.open = ""
        self.grip.drop()
        self.piece = -1 if page else self.piece
        if self.menu.open:
            glfw.set_input_mode(self.window, glfw.CURSOR, glfw.CURSOR_NORMAL)
        elif not self.free:
            glfw.set_input_mode(self.window, glfw.CURSOR, glfw.CURSOR_DISABLED)
        self.mouse = glfw.get_cursor_pos(self.window)

    def _read(self, key: int, fresh: bool) -> None:
        """A key pressed while a page is open."""
        menu, does = self.menu, KEYS.does(key)
        if menu.writing:
            if key == glfw.KEY_BACKSPACE:
                menu.style = Style(menu.style.title[:-1], menu.style.icon, menu.style.colours)
            elif key in (glfw.KEY_ENTER, glfw.KEY_ESCAPE):
                menu.writing = False
                menu.tell()
        elif menu.wants_key:
            if key == glfw.KEY_ESCAPE:
                menu.wants_key = ""
            else:
                menu.key(key)
        elif fresh and (key == glfw.KEY_ESCAPE or does in ("menu", "bag", "craft", "build", "condition") and menu.open == {
                "menu": menu.open, "bag": "Bag", "craft": "Craft", "build": "Build", "condition": "Condition"}[does]):
            self._open("")
        elif fresh and does in ("bag", "craft", "build", "condition"):
            menu.show({"bag": "Bag", "craft": "Craft", "build": "Build", "condition": "Condition"}[does])

    def leave(self) -> None:
        glfw.set_window_should_close(self.window, True)

    def body_colours(self) -> list[Colour]:
        """What our species is born with."""
        return list(BODIES[self.me.life.species].palette[:8])

    def plan(self, kind: int) -> None:
        """Have a piece ready to put down."""
        self._open("")
        self.piece, self.lift = kind, 0
        self.plans.stop()

    def _wield(self, which: int) -> None:
        mine = to_hand(self.me.life)
        if which == GREATSWORD and things.WAR_HAMMER in mine and (self.me.life.held == GREATSWORD or GREATSWORD not in mine):
            which = things.WAR_HAMMER  # there are only ten keys, and the two are of a kind
        if wield(self.me, which):
            self.sound.play("wield", 0.6)
            self.grip.drop()
        elif which not in to_hand(self.me.life) and which in IN_HAND:
            if self.me.life.survival:
                self.say(f"No {IN_HAND[which]}", "Make one first.", passing=True)
            elif which == WAND:
                self.say("Only a stick", "It does nothing for someone without Wisdom.", passing=True)
            elif which == BEADS:
                self.say("Only beads", "They are for someone who has followed five spirits in a row.", passing=True)
            else:
                self.say("Not yet", "Staves wake after three flames of the wand." if which in CASTERS else "Counter once, and it is yours.", passing=True)

    @property
    def lamp(self) -> float:
        """How bright what we carry is, or 0."""
        return lights_.bright(self.me.life.light)

    def light_up(self, which: int) -> None:
        """Light what has that number, or with 0 put out what burns."""
        if not which and not self.me.life.light:
            self.sound.play("no", 0.4)
            self.say("Nothing to light", NO_LIGHT, passing=True)
        elif shine_(self.me, which):
            self.liked = which or self.liked
            self.sound.play("wield", 0.5)

    def _use(self) -> None:
        """The hands set to work on whatever we look at."""
        work = self.aim.work
        self.digging = self.aim == Aim()
        if work is None or not work.stands:
            return
        if work.kind == PILE:
            return  # that takes a while: see _toil
        if work.piece.station:
            self.menu.at, self.menu.recipe = work.piece.station, -1
            self._open("Craft")
        elif work.piece.holds:
            if work.locked and work.number not in self.me.life.keys:
                self.say("Locked", f"{KEYS.spell('lock')} to say its row.", passing=True)
            else:
                self.menu.work = work.number
                self._open("Chest")
        elif use(self.me, work.number):
            self.sound.play("wield", 0.9, self._ears(middle(work)))
            if work.piece.name == "bed":
                self.say("You will wake here", passing=True)
        elif work.locked and work.piece.opens:
            self.say("Locked", f"{KEYS.spell('lock')} to say its row.", passing=True)

    def undo(self, number: int, thing: int) -> bool:
        """One tug at something on a body."""
        had = self.ground.works.all.get(number)
        why = unmoved(self.me, number, thing)  # asked first, since a tug takes its time even if nothing comes of it
        if had is None or not strip(self.me, number, thing):
            if why:
                self.say(why, passing=True)
            return False
        got = self.ground.works.all.get(number) != had
        self.sound.play("gather" if got else "wield", 0.8 if got else 0.3)
        return True

    def _hurl(self) -> None:
        """Light a charge and throw it."""
        bag = self.me.life.bag
        have = [thing for thing in CHARGES if things.count(bag, thing)]
        if not have:
            self.say("Nothing to throw", "Charges come out of a cauldron.", passing=True)
        elif hurl(self.me, self.bomb if self.bomb in have else have[0], *self.look):
            self.sound.play("throw", 0.7)

    def _totem(self) -> None:
        """Set up the one that was chosen, a step ahead."""
        life, turn = self.me.life, math.radians(self.yaw)
        if not skills.awake(life, skills.WISDOM):
            self.say("Totems ask for Wisdom", "Sit in meditation, and go on sitting once you are rested.", passing=True)
        elif raise_totem(self.me, self.totem, round(math.sin(turn) * LOOK), round(math.cos(turn) * LOOK)):
            self.sound.play("sworn", 0.6)
            self.say(PIECES[self.totem].name.capitalize(), "It stands for ten minutes." if self.totem != totems.WARD else "It stands for ten minutes, or for a day if you leave at rest beside it.", passing=True)
        elif self.me.tick >= self.me.ready:
            self.sound.play("no", 0.5)
            self.say(why_not_here(self.me, self.me.body.x, self.me.body.y) or ("No mana" if life.mana < totems.MANA else "No room for it"), passing=True)

    def _art(self) -> None:
        """What a unique piece can do, if we hold one that has to be asked."""
        if not mods.unique(self.me.life, "ghost stairs"):
            self.say("Nothing you hold has an art of its own", passing=True)
        elif ghost_stairs(self.me, *self.look):
            self.sound.play("sworn", 0.6)
        elif self.me.tick >= self.me.ready:
            self.sound.play("no", 0.5)
            self.say("No mana" if self.me.life.mana < STAIR_MANA else "No room for it", passing=True)

    def _patch(self, patch: tuple[int, int]) -> tuple[int, int, int]:
        """The middle of a patch of grass."""
        x, y = ((at << BITS) + STEPS_PER_M for at in patch)
        return x, y, self.ground.height(x, y) + STEPS_PER_M // 3

    def _toil(self) -> None:
        """What hands go on doing while a key is held."""
        me, aim = self.me, self.aim
        if self.piece >= 0:
            self._unplan()
        elif self._held("unbuild") and aim.work and me.tick >= me.ready:
            if batter(me, aim.work.number):
                self.sound.play("blocked" if aim.work.piece.skin in METALS else "dig", 0.8, self._ears(middle(aim.work)))
                self.sprites.show("smoke_poof", middle(aim.work), 1.2, time.perf_counter(), lit=0.8)
        if self._held("pour") and me.life.held in POURS and me.tick >= me.ready:
            if pour(me, *self.look):
                self.sound.play("wade", 0.5)
            elif me.life.mana < POUR_MANA and not self.words:
                self.sound.play("no", 0.5)
                self.say("No mana", f"Sit with {KEYS.spell('meditate')}, and it gathers.", passing=True)
        if not self._held("use") or me.tick < me.ready:
            return
        if aim.sheep is not None:
            if not aim.sheep.bare and shear(me, aim.sheep.creature):
                self.sound.play("cut", 0.6, self._ears((aim.sheep.x, aim.sheep.y, aim.sheep.z)))
        elif aim.plant is not None:
            if gather(me, *aim.plant.name):
                at = aim.plant.x, aim.plant.y, aim.plant.z + STEPS_PER_M
                self.sound.play("cut" if aim.plant.is_tree else "dig", 0.5, self._ears(at))
                if aim.plant.name in self.ground.taken:
                    self.sound.play("dig", 0.9, self._ears(at))
                    self.sprites.show("smoke_poof", at, 3.0 if aim.plant.is_tree else 1.0, time.perf_counter(), lit=0.9)
                self.digging = False
        elif aim.grass is not None:
            if mow(me, *aim.grass):
                at = self._patch(aim.grass)
                self.sound.play("cut", 0.35, self._ears(at))
        elif aim.magma is not None:
            if scoop(me, *aim.magma):
                self.sound.play("wade", 0.5)
        elif aim.water:
            if needs.sip(me):
                self.sound.play("dig" if aim.water == "ice" else "wade", 0.4)
        elif aim.work is not None and aim.work.kind == PILE:
            self.undo(aim.work.number, me.life.task_z if me.life.task_x == aim.work.number and things.count(aim.work.bag, me.life.task_z) else 0)
        elif aim.work is not None:
            if not aim.work.stands and bring(me, aim.work.number):
                now = self.ground.works.all.get(aim.work.number)
                self.sound.play("land" if now is None or not now.stands else "blocked", 0.7, self._ears(middle(aim.work)))
        elif self.digging and me.tick - self.dug > TICKS // 4 and self.strike(True):
            self.dug = me.tick

    def _unplan(self) -> None:
        """Take outlines away, one or all of ours: see plans.py."""
        gone, (words, about) = self.plans.hold(self.me, self._held("unbuild"))
        for work in gone[:4]:  # more would only be noise
            self.sound.play("dig", 0.6, self._ears(middle(work)))
        for work in gone:
            self.sprites.show("smoke_poof", middle(work), 1.2, time.perf_counter(), lit=0.8)
        if words:
            self.say(words, about, passing=True)

    def _place(self) -> None:
        """Put the piece down that hangs before us."""
        if self.plan_at and self.plan_at[1] and outline(self.me, *self.plan_at[0]):
            self.turned, self.plans.firm = self.plan_at[0][4], False  # the next one goes on in line
            self.sound.play("wield", 0.8)
        elif self.me.tick >= self.me.ready:
            self.sound.play("no", 0.4)
            if self.plan_at and crowded(self.me, *self.plan_at[0][1:3]):
                self.say(f"{MOST_PLANS} outlines wait here", "Bring them what they need, or take some away, and there is room for more.", passing=True)

    def _talk(self, key: int) -> None:
        """A key pressed while something is being said, other than its letters."""
        if key == glfw.KEY_ESCAPE:
            self.chat.take()
        elif key == glfw.KEY_BACKSPACE:
            self.chat.line = self.chat.line[:-1]
        elif key in (glfw.KEY_ENTER, glfw.KEY_KP_ENTER):
            words = self.chat.take()
            if words:
                self.link.tell(Say(words))

    def _on_letter(self, _window: Any, letter: int) -> None:
        if self.menu.open:
            style = self.menu.style
            if self.menu.writing and len(style.title) < 24 and chr(letter).isprintable():
                self.menu.style = Style(style.title + chr(letter), style.icon, style.colours)
            return
        if self.chat.open:
            if not (self.unheard and chr(letter) in "yY"):
                self.chat.type(chr(letter))
            self.unheard = False
            return
        if self.console.open and (self.console.line or chr(letter) not in "/`"):  # not the key that opened it
            self.console.type(chr(letter))

    def _held(self, name: str) -> bool:
        """Is the key for this down, and not as a letter of something typed?"""
        return not (self.console.open or self.chat.open or self.menu.open) and glfw.get_key(self.window, KEYS[name]) == glfw.PRESS

    def _type(self, key: int) -> None:
        """A key pressed while a line is being typed, other than its letters."""
        console = self.console
        if key == glfw.KEY_ESCAPE:
            console.open, console.line = False, ""
        elif key == glfw.KEY_BACKSPACE:
            console.rub()
        elif key == glfw.KEY_TAB:
            console.finish()
        elif key in (glfw.KEY_UP, glfw.KEY_DOWN):
            console.older(1 if key == glfw.KEY_UP else -1)
        elif key in (glfw.KEY_ENTER, glfw.KEY_KP_ENTER):
            name, orders = console.enter(self._find)
            if name == "reset":
                self.again = True
                glfw.set_window_should_close(self.window, True)
            if orders:
                done = all([admin.order(self.me, *each) for each in orders])
                console.answer = () if done else ("The server says no",)
                console.open = not done
                if orders[0][0] == admin.GO:
                    self.before = self.body.x, self.body.y, self.body.z
                    self.fly = orders[0][3] > 0

    def _find(self, name: str) -> tuple[int, int, int] | None:
        """A place by name, for an admin to go to."""
        x, y = self.body.x, self.body.y
        if name == "here":
            return x, y, 0
        if name in PLACES:
            at = self._start(name, x, y)
            return at.x, at.y, at.z - self.ground.top(at.x, at.y)
        if name.startswith("start"):
            every = places(SEED, SAVES)
            number = name.removeprefix("start").strip() or "1"
            begin = every[int(number) - 1] if number.isdigit() and 0 < int(number) <= len(every) else None
            return (begin.x, begin.y, 0) if begin else None
        if name == "valley":
            begin = places(SEED, SAVES)[-1]
            return begin.x, begin.y, 0
        if name == "cavern":
            spot = self.ground.field.caves.nearest_cavern(x, y)
            return (*spot[:2], spot[2] - self.ground.top(*spot[:2])) if spot else None
        if name == "giant":
            by, reach = (x >> QUAD_BITS, y >> QUAD_BITS), 6_000_000
            tops = sorted(terrain.giants(SEED, *by, reach), key=lambda each: math.dist((each.x, each.y), by))
            return (tops[0].x << QUAD_BITS, tops[0].y - tops[0].wide << QUAD_BITS, 0) if tops else None
        if name == "great lake":
            by = x >> QUAD_BITS, y >> QUAD_BITS
            great = next((each for each in terrain.lakes_near(SEED, *by, 30_000) if each.sort == 0), None)
            return (great.x << QUAD_BITS, great.y - great.wide * 2 << QUAD_BITS, 0) if great else None
        land = next((each for each in LANDS if name and each.lower().startswith(name.lower())), None)
        found = nearest(SEED, x, y, land) if land else None
        return (*found, 0) if found else None

    def _on_scroll(self, _window: Any, _x: float, y: float) -> None:
        if self.menu.open:
            self.menu.board.wheel(self._pointed(), y)
        elif self.piece >= 0:
            self.lift += (STEPS_PER_M // 4) * (1 if y > 0 else -1)
        elif self.me.admin and self._held("blast"):
            self.blast = min(max(self.blast * 2 if y > 0 else self.blast // 2, DIG), BLAST_MOST)
        elif not self.free:
            mine = to_hand(self.me.life)
            if self.me.life.held in mine and len(mine) > 1:
                self._wield(mine[(mine.index(self.me.life.held) + (-1 if y > 0 else 1)) % len(mine)])

    def _pointed(self) -> tuple[float, float]:
        return self.menu.board.under(self.window)

    def _on_click(self, _window: Any, button: int, action: int, _mods: int) -> None:
        now = time.perf_counter()
        if self.menu.open:
            if button == glfw.MOUSE_BUTTON_LEFT and action == glfw.PRESS and self.menu.board.click(self._pointed()):
                self.sound.play("wield", 0.25)
            return
        if self.piece >= 0:
            if action == glfw.PRESS:
                if button == glfw.MOUSE_BUTTON_LEFT:
                    self._place()
                else:
                    self.piece = -1
            return
        if button == glfw.MOUSE_BUTTON_RIGHT and action == glfw.PRESS:
            self.grip.drop()
            if self.me.life.held == MOSS_STAFF and not self.fly and not self.me.life.sitting:
                if balm(self.me, *self.look):
                    self.sound.play("still", 0.6)
                elif self.me.life.mana < BALM_MANA:
                    self.sound.play("no", 0.5)
                    self.say("No mana", f"Sit with {KEYS.spell('meditate')}, and it gathers.", passing=True)
        if button == glfw.MOUSE_BUTTON_LEFT and self.me.life.sheet:
            if action == glfw.PRESS and self.me.life.forge and not strike(self.me, *self._hand()) and self.me.life.beat_at <= self.me.tick:
                self.sound.play("swing", 0.3)
            return
        if button != glfw.MOUSE_BUTTON_LEFT or self.fly:
            return
        if self.me.life.sitting:
            if action == glfw.PRESS:
                if not touch(self.me, *self._hand()) and self.free and self.me.life.called <= self.me.tick:
                    self._laugh(now)  # at a miss
            return
        if self.me.life.held == BEADS:
            if action == glfw.PRESS:
                self._rite(spirit_fire, "offer")
            return
        if self.me.life.held in THROWN:
            if action == glfw.RELEASE and self.grip.held:
                self._kindle()
            elif action == glfw.PRESS:
                self.grip.take((self.yaw, self.pitch), now)
                hold_back(self.me, *self.look)
                self.slide = []
                if self.me.life.mana >= cost(0) and self.me.life.held != BOW:
                    self.sound.play("gather", 0.45)
            return
        if action == glfw.RELEASE:
            if self.grip.let_go(now):
                self.grip.thrown = self.me.tick
        elif self.grip.held and self.grip.thrown < 0:
            self.grip.thrown = self.me.tick
        else:
            self.grip.take((self.yaw, self.pitch), now)
            hold_back(self.me, *self.look)

    def _hand(self) -> tuple[int, int, int]:
        """Where the cursor points, or the crosshair while there is no cursor."""
        if not self.free:
            return self.look
        (x, y), (wide, tall) = glfw.get_cursor_pos(self.window), glfw.get_window_size(self.window)
        focal = max(tall, 1) / 2 / math.tan(FOV / 2)
        right, up = (x - wide / 2) / focal, (tall / 2 - y) / focal
        way = view_rows(self.heading, self.pitch).T @ (right, up, 1.0)
        long = math.sqrt(float(way @ way))
        return round(float(way[0]) / long * LOOK), round(float(way[1]) / long * LOOK), round(float(way[2]) / long * LOOK)

    def _call_legend(self) -> None:
        """The next of the legends bound to us walks, and after the last of them none."""
        life = self.me.life
        mine = [kind for kind in range(len(KINDS)) if life.bound >> kind & 1]
        if not mine:
            self.say("No legend is bound to you", passing=True)
            return
        after = [kind for kind in mine if kind >= life.walks]
        if summon(self.me, after[0] if after else -1):
            self.sound.play("offer", 0.6)
            self.say(KINDS[after[0]].beasts[3] if after else "Your legend rests", passing=True)
        elif life.back:
            self.say("Your legend is spent", f"Back in {max(life.back - life.lived, 0) // 60 + 1} minutes.", passing=True)

    def _by_a_pool(self) -> bool:
        return any(math.hypot(*apart(x, y, self.body.x, self.body.y)) < wide + REACHES for x, y, _, wide, *_ in self.link.pools)

    def _attacked(self) -> bool:
        """Is anything about to land on us?"""
        return any(0 <= threat.at - self.me.tick <= threat.windup and not gone(self.me, threat) for threat in self.me.threats.values())

    def _rite(self, rite: Callable[[Person], bool], sound: str) -> None:
        """What a monk does by a pool, or why it did not come to anything."""
        life = self.me.life
        if not self._by_a_pool():
            self.say("Nothing here to cleanse", "It has to be done by a pool.", passing=True)
        elif rite(self.me):
            self.sound.play(sound, 0.7)
            self.moves.asked = time.perf_counter()
        elif self.me.tick >= self.me.ready:
            self.sound.play("no", 0.6)
            self.say("No mana" if life.mana < FIRE_MANA and life.focus >= FIRE_FOCUS else "No focus",
                     "Sit, and follow the spirits.", passing=True)

    def _kindle(self) -> None:
        """Let go of a flame, as soon as the hands are free."""
        self.grip.thrown = self.me.tick
        far, trail = self._aimed(), self._trail()
        cast = kindle(self.me, self.look, far, trail)
        if cast is not None and flame_blast(self.me, *self.look, far, *trail):
            self.sound.play("stab" if cast.kind == ARROW_KIND else "throw", 0.7 + cast.power / 850)
            self.grip.drop()
        elif self.me.tick < self.me.ready:
            return  # in a moment
        else:
            if self.me.life.held == BOW:
                if self.me.life.survival and not things.count(self.me.life.bag, things.ARROW):
                    self.sound.play("no", 0.6)
                    self.say("No arrows", "Sticks, flint and fibre make eight.", passing=True)
                elif self.me.life.winded:
                    self.say("You are out of breath", passing=True)
            elif self.me.life.mana < cost(0):
                self.sound.play("no", 0.6)
                self.say("No mana", "Sit with M, and it gathers.", passing=True)
            self.grip.drop()

    def _aimed(self) -> int:
        """How far it is to what the crosshair is on."""
        (x, y, z), look = self._eye(1.0), self.look
        far = RANGE * SPEED
        for each in self.me.sights.get(self.link.beat, ()):
            to = (*apart(x, y, each.x, each.y), each.z + each.size // 2 - z)
            along = dot(to, look) // LOOK
            if 0 < along < far and dot(to, to) - along * along < (each.size * 3 // 4) ** 2:
                far = along
        for along in range(STEPS_PER_M, far, STEPS_PER_M // 2):
            if self.ground.solid(*(at + part * along // LOOK for at, part in zip((x, y, z), look, strict=True))):
                far = along
                break
        return max(far, STEPS_PER_M)

    def _trail(self) -> tuple[int, ...]:
        """How the mouse slid while the flame gathered, seen from where it ended up."""
        slid = self.slide[-GATHER:]
        if len(slid) < 4:
            return ()
        picks = [slid[i * (len(slid) - 1) // (BENDS - 1)] for i in range(BENDS)]
        level, most = max(math.cos(self.pitch), 0.2), LOOK - 1
        return tuple(min(max(round(part * LOOK), -most), most) for yaw, pitch in picks
                     for part in ((yaw - self.yaw) * level, pitch - self.pitch))

    def _ears(self, at: tuple[int, int, int]) -> Place:
        x, y, z = self._eye(1.0)
        dx, dy = apart(x, y, *at[:2])
        return place(dx / STEPS_PER_M, dy / STEPS_PER_M, (at[2] - z) / STEPS_PER_M, self.heading)

    def _ahead(self, yaw: float, pitch: float, far: float) -> tuple[int, int, int]:
        (x, y, z), way = self._eye(1.0), self._way((yaw, pitch))
        return x + round(way[0] * far) // 64, y + round(way[1] * far) // 64, z + round(way[2] * far) // 64

    def _notice(self, now: float) -> None:
        """Hear and see what the creatures and the pools are up to."""
        me = self.me
        moods: dict[int, int] = {}
        for each in me.sights.get(self.link.beat, ()):
            at, middle = (each.x, each.y, each.z), (each.x, each.y, each.z + each.size // 2)
            was, tall = self.moods.get(each.creature), each.size / STEPS_PER_M
            moods[each.creature] = each.mood
            if was == each.mood:
                continue
            if each.mood == Mood.DOWN:
                self.sound.play("burst", 0.8, self._ears(at))
                self.sprites.show("smoke_poof", middle, max(tall * 1.6, 1.0), now, lit=light_at(self.ground, *middle)[0])
            elif each.mood == Mood.EMERGE:
                self.sound.play("emerge", 0.8, self._ears(at))
                self.sprites.show("water_splash", at, 1.6 + tall, now, stand=True, lit=max(light_at(self.ground, *middle)[0], 0.25))
            elif each.mood == Mood.HUNT and was == Mood.GRAZE:
                self.sound.play("alert", 0.35, self._ears(at))
                self.sprites.show("status_alert", (each.x, each.y, each.z + each.size + STEPS_PER_M // 2), 0.8, now)
        self.moods = moods
        for threat in me.threats.values():
            if threat.soft and threat.at not in self.leapt and threat.at - threat.leap <= me.tick and not gone(me, threat):
                self.leapt.add(threat.at)
                self.sound.play("leap", 0.5, self._ears((threat.x, threat.y, threat.z)))
            if threat.keen and threat.at - threat.windup <= me.tick <= threat.at and not gone(me, threat):  # it means that one
                at = threat.x, threat.y, threat.z + 3 * STEPS_PER_M // 2
                if -threat.at not in self.leapt:
                    self.leapt.add(-threat.at)
                    self.sound.play("alert", 0.9, self._ears(at))
                self.fire.glow(at, 202.0)
                self.fire.throw(at, 2, 0.6, 0.8, 0.07, 0.35, rise=0.8, blue=5.0)
        self.leapt = {at for at in self.leapt if abs(at) > me.tick - TICKS}
        near = {(x, y): (part, fire) for x, y, _, _, part, fire, _ in self.link.pools}
        for (x, y), (part, fire) in self.stirring.items():
            at = x, y, self.ground.seems(x, y, self.body.z)
            if fire < 256 <= near.get((x, y), (0, 0))[1]:
                self.sound.play("cleansed")
                self.sprites.show("holy_beam", at, 7.0, now, stand=True)
                self.say("The water is clean", "Nothing more will come of it.")
            elif (x, y) not in near and part > 250 and fire < 256:  # it did not drop out of sight: its time came
                self.sound.play("overflow", 1.0, self._ears(at))
                self.sprites.show("geyser", at, 5.0, now, stand=True)
                self.say("It overflows", "Everything it held is out.")
            elif part < 225 <= near.get((x, y), (0, 0))[0]:
                self.sound.play("rumble", 0.9, self._ears(at))
                self.say("The water stirs", "A pool near here is close to its time.")
        self.stirring = near

        if now - self.burning_at > 0.6:
            self.burning_at = now
            for x, y, z, wide, _, fire, _ in self.link.pools:
                for i in range(1 + fire // 48 if fire else 0):
                    turn, far = i * 2.4, wide * 0.6 * (i / 6) ** 0.5
                    at = x + round(math.sin(turn) * far), y + round(math.cos(turn) * far), z
                    self.sprites.show("flame_spirit", at, 0.8 + fire / 90, now, stand=True)

    def _trance(self, now: float, passed: float) -> None:
        """The game that comes to someone sitting still: the world blurs, and the cursor comes loose."""
        me, life = self.me, self.me.life
        playing = life.sitting > 0 and life.chain > 0
        if playing != self.free:
            self.free = playing
            self.giggles.clear()
            glfw.set_input_mode(self.window, glfw.CURSOR, glfw.CURSOR_NORMAL if playing else glfw.CURSOR_DISABLED)
            if playing:
                wide, tall = glfw.get_window_size(self.window)
                glfw.set_cursor_pos(self.window, wide / 2, tall / 2)
            self.mouse = glfw.get_cursor_pos(self.window)
        if playing:  # look the way they sat down, so that every spirit is on the screen
            turn = math.remainder(math.atan2(life.sit_x, life.sit_y) - self.heading, math.tau)
            ease = min(1.0, passed * 4)
            self.yaw, self.pitch = self.yaw + turn * ease, self.pitch * (1 - ease)
        dizzy = min(max(life.dizzy - me.tick, 0) / (2 * TICKS), 1.0)
        sway = 0.11 * dizzy * math.sin(now * 2.3), 0.07 * dizzy * math.sin(now * 3.1)
        reels = 0.0 if self.still or not life.concussed else (0.02, 0.045, 0.075)[life.concussed - 1]  # slower and wider than that of the spirits
        sway = sway[0] + reels * math.sin(now * 1.1), sway[1] + 0.6 * reels * math.sin(now * 1.7)
        self.yaw, self.pitch = self.yaw + sway[0] - self.sway[0], min(max(self.pitch + sway[1] - self.sway[1], -1.55), 1.55)
        self.sway = sway
        if playing and life.called and me.tick - life.called > spirits.prank_at(life) and self.pranked != life.called:
            self.pranked = life.called
            if spirits.trick(life):
                self._laugh(now)
        while self.giggles and self.giggles[0][0] <= now:
            self.sound.play("laugh", 0.55, pitch=self.giggles.pop(0)[1])
        gone_by = max(me.tick - life.called, 0) / spirits.window(life) if playing and life.called else 0.0
        wanted = max(0.12 + 0.88 * gone_by if playing else 0.0, 0.3 * dizzy)
        self.rim += ((0.0, 0.4, 0.65, 0.9)[life.concussed] * self.still - self.rim) * min(1.0, passed * 4)
        self.haze += (wanted - self.haze) * min(1.0, passed * (12 if wanted < self.haze else 6))
        if life.chain > self.chain:
            self.sound.play("spirit", 0.8, pitch=SCALE[(life.chain - 1) % len(SCALE)] + 0.01)
            if self.chain == 0:
                self.say(f"Follow {KINDS[life.leaning - 1].name}", f"Leave {KINDS[(life.leaning - 1) ^ 1].name} alone.", passing=True)
        elif life.chain == 0 and self.chain and life.sitting:
            self.sound.play("lost", 0.7)
            self.say(f"{self.chain} in a row", "The world comes back.", passing=True)
        if life.round > max(self.round, 1):
            self.sound.play("wield", 0.4)
            self.say(f"Round {life.round}", f"{spirits.speed(life) / 256:.1f} times as fast.", passing=True)
        self.chain, self.round = life.chain, life.round

    def keep_still(self, on: bool) -> None:
        self.still = on
        still(on)

    def keep_low_end(self, on: bool) -> None:
        self.low_end = on
        low_end(on)
        self._ease()

    def _ease(self) -> None:
        self.scene.ease(self.low_end)
        self.streamer.ease(self.low_end)

    def _laugh(self, now: float) -> None:
        """They all do, at once, unless they still are."""
        if now - self.laughing < 0.9:
            return
        self.laughing, high = now, random.uniform(8, 15)
        self.giggles = [(now + 0.085 * i + random.uniform(0, 0.02), high - i * 1.1) for i in range(random.randint(4, 6))]

    def _spirit(self, eye: tuple[int, int, int], now: float) -> None:
        """Draw those that are there. Nothing else is in focus."""
        life = self.me.life
        ways = spirits.here(life, self.me.tick) if life.sitting else []
        own, fresh = self._eye(1.0), min((self.me.tick - life.called) / 10, 1.0)
        laugh = max(1 - (now - self.laughing) / 0.7, 0.0)
        for i, (way, (shape, colour, size)) in enumerate(zip(ways, spirits.guises(life, self.me.tick) if ways else (), strict=True)):
            long = length(way)
            x, y, z = (at + part * 4 * STEPS_PER_M // long for at, part in zip(own, way, strict=True))
            self.cast.draw_spirit((x, y, z), eye, spirit(shape, colour), size * (0.25 + 0.75 * fresh), now + i * 1.7, laugh)

    def _keep_hold(self) -> None:
        """Say so if what we pulled no longer comes along. Else one walks on, and wonders why the arms swing."""
        was, self.pulled = self.pulled, self.me.life.dragging
        if was and (words := slipped(self.ground.works.all.get(was), self.me.life, self.fly)):
            self.sound.play("wield", 0.4)
            self.say(*words)

    def _step(self, before: tuple[int, int, int]) -> None:
        """The sound of our own feet."""
        body = self.body
        if self.fly:
            return
        if not body.grounded:
            self.airborne += 1
            if self.airborne == 1 and body.rise > 0:
                self.sound.play("jump", 0.35)
            return
        if self.airborne > 12:
            self.sound.play("land", 0.45)
        self.airborne = 0
        if not self.me.life.riding:
            self.walked += math.hypot(*apart(*before[:2], body.x, body.y)) / STEPS_PER_M
        if self.walked > (2.6 if self.me.life.guarding == 0 else 1.6):
            self.walked = 0.0
            wading = any(math.hypot(*apart(x, y, body.x, body.y)) < wide and body.z < z for x, y, z, wide, *_ in self.link.pools)
            rock = self.ground.broken(body.x, body.y) or "Ravine" in self.ground.biome(body.x, body.y)
            self.sound.play("wade" if wading else "stone" if rock else "grass", 0.22)

    def _burn(self, now: float, passed: float, ticks: int) -> None:
        """Everything on fire: our own flames, those of others, and what they set alight."""
        me, fire = self.me, self.fire
        self.flames += [lit(cast, 0, self.link.number) for cast in me.lit]
        me.lit.clear()
        near = [each for each in me.sights.get(self.link.beat, ()) if each.mood != Mood.DOWN]
        for flame in list(self.flames):
            burst = fly(flame, self.ground, near, ticks)
            if burst is not None:
                self.flames.remove(flame)
                self.shown.append((burst, now))
                self._explode(burst, now)
        self.shown = [each for each in self.shown if now - each[1] < 3]
        for burst in self.link.bursts:
            # The server's word on one of ours. Only show it if it went somewhere else.
            seen = burst.by == self.link.number and any(
                math.hypot(*apart(burst.x, burst.y, ours.x, ours.y)) < 4 * STEPS_PER_M for ours, _ in self.shown)
            if not seen:
                self._explode(burst, now)
        self.link.bursts.clear()
        for work in self.link.battered:  # somebody wants to get in
            self.sound.play("blocked" if work.piece.skin in METALS else "dig", 0.9, self._ears(middle(work)))
            self.sprites.show("smoke_poof", middle(work), 1.0, time.perf_counter(), lit=0.8)
        self.link.battered.clear()
        for at, hard in (*self.people.swings, *self.cast.swings):
            self.sound.play("swing", 0.3 + 0.5 * hard, self._ears(at))
        self.people.swings.clear()
        self.cast.swings.clear()
        for keen in self.link.keen:  # sharper than any blow should be
            at = keen.x, keen.y, keen.z
            fire.throw(at, 46, 0.1, 6.0, 0.05, 0.45, blue=6.0)
            fire.throw(at, 18, 0.1, 3.0, 0.09, 0.7)
            fire.glow(at, 303.0)
            self.sprites.show("slash_heavy", at, 2.0, now, spin=random.random() * math.tau, speed=1.6)
            self.sound.play("countered", 0.7, self._ears(at))
            if keen.by == self.link.number:
                self.say(f"Critical   {keen.hurt / POINT:.0f}", passing=True)
        self.link.keen.clear()
        flying = [((f.x, f.y, f.z), f.power, f.kind) for f in self.flames]
        flying += [((x, y, z), power, kind) for by, x, y, z, power, kind in self.link.flames if by != self.link.number]
        for at, power, kind in flying:
            hue = HUES.get(kind, 0.0)
            if kind == ARROW_KIND:
                fire.throw(at, 2 + round(passed * 60), 0.02, 0.1, 0.045, 0.14, blue=hue)
                continue
            fire.glow(at, (1.4 + 1.8 * power / 256) * (-1 if hue else 1))
            if math.hypot(*apart(*at[:2], *self._eye(1.0)[:2])) > 2 * STEPS_PER_M:  # not in our own face
                fire.throw(at, 4 + round(passed * 300), 0.10 + power / 1200, 0.7, 0.09 + power / 2200, 0.30, blue=hue)
        for x, y, z, _, _, spirit, _ in self.link.pools:
            if spirit:
                fire.glow((x, y, z + STEPS_PER_M), -(1.0 + spirit / 90))
        for x, y, z, size in self.cast.burning:
            at = x, y, z + size // 2
            fire.glow(at, 0.7)
            if random.random() < passed * 40:
                fire.throw(at, 3, size / STEPS_PER_M * 0.6, 0.5, 0.12, 0.6, rise=1.2)
        for spark in self.cast.sparks:
            if max(map(abs, spark.at)) > 4000.0:
                continue  # we have just been moved across the planet, and it was not
            ex, ey, ez = self._seen_from
            at = ex + round(spark.at[0] * STEPS_PER_M), ey + round(spark.at[1] * STEPS_PER_M), ez + round(spark.at[2] * STEPS_PER_M)
            fire.glow(at, (0.8 if spark.kin == 5 else -0.8) * (1 + spark.charge))
            if random.random() < passed * (10 + 60 * spark.charge):
                fire.throw(at, 1, spark.size * 0.5, 2.0, 0.03, 0.3, blue=0.0 if spark.kin in (3, 5) else 5.0)
        for famed in self.cast.famed:
            if famed.tame or famed.rated and not famed.glows:
                continue
            if not famed.glows:
                fire.glow(famed.at, 0.8)
                if random.random() < passed * 9:
                    fire.throw(famed.at, 1, famed.size / STEPS_PER_M * 0.5, 0.5, 0.07, 0.8, rise=1.2)
                continue
            fire.glow(famed.at, 100.5 + 0.15 * math.sin(now * 2.2))
            if random.random() < passed * 22:
                fire.throw(famed.at, 1, famed.size / STEPS_PER_M * 0.6, 0.3, 0.07, 1.1, rise=0.5, blue=4.0)
        for number in self.link.poured:
            self.flood.hear(self.link.wet[number])
            if not self.link.wet[number].cells:
                del self.link.wet[number]
        self.link.poured.clear()
        for mist in self.link.mist.values():
            self.mists.hear(mist, now)
        self.link.mist.clear()
        for basin in self.flood.drawn.values():
            for at, bright in basin.hot:
                fire.glow(at, bright)
                if random.random() < passed * 6 * bright:
                    fire.throw(at, 1, 0.5, 0.4, 0.07, 1.0, rise=1.4)
        for x, y, z, tall in self.link.fires:  # what the magma has set alight
            fire.glow((x, y, z + tall // 2), 1.1)
            for _ in range(2):
                if random.random() < passed * 40:
                    fire.throw((x, y, z + random.randint(0, tall)), 2, 0.7, 0.4, 0.13, 0.8, rise=2.2)
        # Astral-steel. White, and so faint that one only sees it where there is next to no other light.
        for at, bright in (((self.body.x, self.body.y, self.body.z + STEPS_PER_M), glimmer(me.life.worn)), *self.people.shining()):
            if bright:
                fire.glow(at, 300 + bright * (1.0 + 0.06 * math.sin(now * 1.3)))
        for at, bright in self.people.carrying():
            fire.glow(at, bright * (1.0 + 0.05 * math.sin(now * 8 + at[0])))
        for at in self.woods.lanterns:
            fire.glow(at, 0.55 + 0.05 * math.sin(now * 7 + at[0]))
        for at, strong in self.homes.fires:
            fire.glow(at, strong * (1.0 + 0.08 * math.sin(now * 9 + at[0])))
            if random.random() < passed * 14 and math.hypot(*apart(*at[:2], self.body.x, self.body.y)) < 60 * STEPS_PER_M:
                fire.throw(at, 1, 0.08, 0.15, 0.07, 0.5, rise=0.8)
        life = me.life
        self._watch_out()
        if life.held in (*CASTERS, BEADS) and self.moves.ward(now)[0] > 0:
            fire.glow((self.body.x, self.body.y, self.body.z + STEPS_PER_M), -1.2 * self.moves.ward(now)[0])
        if life.held in CASTERS and self.grip.held and life.mana >= cost(0):
            part = min(injuries.gathered(life, me.tick - life.cocked) / GATHER, 1.0) if life.cocked >= 0 else 0.0
            tip = self._tip()
            hue = HUES.get(life.held, 0.0)
            fire.glow(tip, (0.25 + 0.75 * part) * (-1 if hue else 1))
            if random.random() < passed * 90:
                fire.throw(tip, 2, 0.03 + 0.07 * part, 0.15, 0.02 + 0.05 * part, 0.25, blue=hue)
        elif life.sitting and me.tick - life.sitting > TICKS and MANA.most(life) > life.mana and random.random() < passed * 14:
            fire.throw((self.body.x, self.body.y, self.body.z + STEPS_PER_M // 2), 1, 1.6, 0.1, 0.05, 1.6, rise=0.3, blue=1.0)
        fire.update(passed, now)

    def _watch_out(self) -> None:
        """The light of a wary wand: white, orange when something hungry or a pool is near, red when it is close."""
        reach = mods.unique(self.me.life, "wary light")
        if not reach:
            return
        body = self.body
        near = [math.hypot(*apart(body.x, body.y, each.x, each.y)) for each in self.me.sights.get(self.link.beat, ()) if each.mood != Mood.DOWN and (
            glimpsed(each).hunts or glimpsed(each).manner not in ("", "roams"))]
        near += [max(math.hypot(*apart(body.x, body.y, x, y)) - wide, 0.0) for x, y, _, wide, *_ in self.link.pools]
        far = min(near, default=math.inf) / STEPS_PER_M
        close, seen = far < reach * 0.4, far < reach
        self.fire.glow(self._tip(), 202.4 if close else 1.8 if seen else 301.6)
        if random.random() < 0.5:
            self.fire.throw(self._tip(), 1, 0.03, 0.1, 0.05, 0.3, blue=5.0 if close else 0.0 if seen else 6.0)

    def _explode(self, burst: Burst, now: float) -> None:
        at = burst.x, burst.y, burst.z
        self.fire.burst(burst, now)
        if burst.kind in (41, 43):  # cold, or lightning
            self.fire.throw(at, 60, burst.wide / STEPS_PER_M * 0.4, 7.0, 0.05, 0.8, blue=HUES[burst.kind])
            self.sound.play("explode", 0.6, self._ears(at))
            return
        if burst.kind == ARROW_KIND:
            self.sound.play("cut", 0.4, self._ears(at))
            return
        self.sprites.show("fireball_impact", at, burst.wide / STEPS_PER_M * 1.5, now)
        self.sound.play("explode", 0.7 + burst.power / 500, self._ears(at))

    def _tip(self) -> tuple[int, int, int]:
        """The end of the wand, near enough."""
        x, y, z = self._eye(1.0)
        (east, north, up), yaw = self.look, self.heading
        ahead, aside = 9 * STEPS_PER_M // 10, STEPS_PER_M // 3
        return (x + east * ahead // LOOK + round(math.cos(yaw) * aside), y + north * ahead // LOOK - round(math.sin(yaw) * aside),
                z + up * ahead // LOOK - STEPS_PER_M // 5)

    @property
    def look(self) -> tuple[int, int, int]:
        """The way the player looks, as the actions take it."""
        return self._way((self.yaw, self.pitch))

    def level_look(self) -> tuple[int, int, int]:
        """The same, straight ahead."""
        return self._way((self.yaw, 0.0))

    def _way(self, at: Angles) -> tuple[int, int, int]:
        return way_of(at[0] - self.body.turn * math.pi / 2, at[1])

    def _throw(self, now: float) -> None:
        """Let the weapon fly, as soon as the hands are free. `now` is the frame's, not a newer one."""
        grip, me = self.grip, self.me
        if grip.held and me.life.held == BOW and me.life.winded:  # nobody holds a string without breath
            grip.drop()
        if not grip.held or grip.thrown < 0:
            return
        if me.life.held in THROWN:
            self._kindle()
            return
        if swing(me, self.link.beat, *self._way(grip.at)):
            force = me.life.force / 256
            travel = grip.at[0] - grip.start[0], grip.at[1] - grip.start[1]
            middle = (grip.at[0] + grip.start[0]) / 2, (grip.at[1] + grip.start[1]) / 2
            if grip.swiped < STAB / LOOK:  # straight out
                self.sound.play("stab", 0.7)
                self.flight = (grip.at[0], grip.at[1] - 0.5), grip.at, force, now
            else:
                self.sound.play("swing", 0.5 + 0.5 * force)
                spin = math.atan2(travel[1], travel[0])  # its picture bulges upward, whichever way it goes
                spin -= math.pi * math.copysign(1, spin) if abs(spin) > math.pi / 2 else 0
                self.sprites.show("slash_heavy" if force > 0.7 else "slash_swipe", self._ahead(*middle, 2.4),
                                  1.3 + grip.swiped * 1.3, now, spin=spin, speed=1.8)
                on = 1 + force / 4
                end = (grip.start[0] + (grip.at[0] - grip.start[0]) * on, grip.start[1] + (grip.at[1] - grip.start[1]) * on)
                self.flight = grip.start, end, force, now
            grip.drop()
            if me.life.flow > 1:
                self.say(f"Flow {me.life.flow}", passing=True)
        elif me.tick - grip.thrown > WAITS or me.life.winded or me.life.cocked < 0:
            grip.drop()

    def strike(self, by_hand: bool) -> bool:
        """Dig or blast where the player looks. False if there was nothing to hit."""
        look = self.look
        hit = dig(self.me, *look) if by_hand else blast(self.me, self.blast, *look)
        if hit:
            self.sound.play("dig" if by_hand else "blast", 0.6 if by_hand else 1.0)
            self.link.when_true(self._agreed)
        elif why := why_not_here(self.me, self.me.body.x, self.me.body.y):
            self.say(why, passing=True)
        return hit

    def _agreed(self) -> None:
        self.sure += 1

    def _look(self) -> None:
        x, y = glfw.get_cursor_pos(self.window)
        if self.free or self.menu.open:
            self.mouse = x, y
            return
        right, up = (x - self.mouse[0]) * TURN, (self.mouse[1] - y) * TURN
        if self.grip.held and self.me.life.held not in THROWN:
            if self.grip.swipe(right, up):  # the time of a swipe counts from when it begins
                hold_back(self.me, *self._way(self.grip.start))
            right, up = right * FOLLOW, up * FOLLOW
        self.yaw += right  # never wrapped, so that a swipe across north is still one swipe
        self.pitch = min(max(self.pitch + up, -1.55), 1.55)
        self.mouse = (x, y)

    def _wish(self) -> Wish:
        def held(name: str) -> int:
            return int(self._held(name))

        if self.cruising and (held("forward") or held("back") or not self.me.life.riding):
            self.cruising = False
        ahead = 1 if self.cruising else held("forward") - held("back")
        right = held("rightward") - held("leftward")
        lift = held("jump") - held("down")
        yaw = self.heading
        # Flying follows the gaze; walking only follows the compass.
        gazes = self.fly or self.ground.under(self.body.x, self.body.y, self.body.z + EYE)  # and so does swimming, once under water
        level = math.cos(self.pitch) if gazes else 1.0
        east = ahead * math.sin(yaw) * level + right * math.cos(yaw)
        north = ahead * math.cos(yaw) * level - right * math.sin(yaw)
        up = (ahead * math.sin(self.pitch) if gazes else 0.0) + lift
        scale = UNIT / max(1.0, math.sqrt(east * east + north * north + (up * up if gazes else 0.0)))
        return (round(east * scale), round(north * scale), round(up * scale),
                lift > 0, bool(held("run")) or self.cruising and self.me.life.riding != IN_BOAT, self.fly,
                not self.menu.open and self.piece < 0 and glfw.get_mouse_button(self.window, glfw.MOUSE_BUTTON_RIGHT) == glfw.PRESS)

    def _eye(self, part: float) -> tuple[int, int, int]:
        """Between the last two ticks, so motion is smooth at any frame rate.

        Named from the body's face, even while the eye still trails over the edge behind it.
        """
        if self.me.life.riding == ABOARD and (seat := self.rides.seat(self.me.life.host, self.me.life.seat)) is not None:
            (x, y, z), _ = seat
            return x, y, z + EYE - round(self.moves.sitting * 7 * STEPS_PER_M // 10)
        bx, by, bz = self.before
        dx, dy = apart(self.body.x, self.body.y, bx, by)
        return (self.body.x + round(dx * (1 - part)), self.body.y + round(dy * (1 - part)),
                bz + round((self.body.z - bz) * part + self.dip - self.moves.sitting * 7 * STEPS_PER_M // 10) + EYE)

    def _speed(self) -> float:
        """How fast the body goes over the ground, in metres a second."""
        dx, dy = apart(self.body.x, self.body.y, *self.before[:2])
        return math.hypot(dx, dy) / STEPS_PER_M * TICKS

    def _once(self, what: str, about: str) -> str:
        """An explanation, but only the first time."""
        first = what not in self.warned
        self.warned.add(what)
        return about if first else ""

    def _weathered(self) -> None:
        """The first time the cold or the heat gets to somebody, say so."""
        life = self.me.life
        if "cold" not in self.warned and injuries.chilled(life):
            self.say("The cold slows you", self._once("cold", "A fire, warm clothes or a roof get it out of your legs again. U says how much it is."))
        if "heat" not in self.warned and life.chill >= needs.DRIES:
            self.say("The heat dries you out", self._once("heat", "All work costs you more water here, the hotter the more. Carry a flask. U says how much it is."))

    def say(self, words: str, about: str = "", passing: bool = False) -> None:
        """Something `passing` is not worth waiting for: the next word takes its place."""
        if self.passing and len(self.words) == 1:
            self.words.clear()
        elif passing and self.words:
            return
        self.passing = passing
        if not self.words:
            self.worded = time.perf_counter()
        self.words.append(((words, 34, GOLD), *(((about, 17, INK),) if about else ())))

    def _word(self, now: float) -> tuple[tuple[Line, ...], float]:
        """What to say now, and how strongly. Quicker when more is waiting."""
        last = 2.2 if len(self.words) == 1 else 1.1
        if self.words and now - self.worded > last:
            self.words.pop(0)
            self.worded = now
        return (self.words[0], min(1.0, (last - now + self.worded) * 3)) if self.words else ((), 0.0)

    def _feel(self, now: float) -> None:
        """Show what just happened to us, and what we made of it."""
        me, life = self.me, self.me.life
        for what, creature in me.felt:
            match what:
                case Event.CUT if self.cast.fended(creature):  # on its shield
                    self.sound.play("blocked", 0.6)
                    self._spark("hex_shield_hit", creature, now)
                case Event.CUT:
                    self.cast.struck(creature, now)
                    self._spark("hit_spark", creature, now)
                case Event.FELLED:
                    self.cast.fell(creature, now)
                case Event.COUNTERED:
                    self.sound.play("countered")
                    self.sprites.show("parry_flash", self._ahead(self.yaw, self.pitch, 1.6), 1.6, now, speed=1.5)
                    self.say("Countered!", passing=True)
                    self.moves.met = now
                case Event.BLOCKED:
                    self.sound.play("blocked", 0.8)
                    self.sprites.show("hex_shield_hit", self._ahead(self.yaw, self.pitch, 1.4), 1.3, now, speed=2.0)
                    self.say("Blocked", passing=True)
                case Event.DODGED:
                    self.sound.play("dodged", 0.6)
                    self.say("Dodged", passing=True)
                case Event.CROSSED:
                    self.sound.play("crossed", 0.8)
                    self._laugh(now)
                    self.say(f"{KINDS[creature].name} and {KINDS[creature ^ 1].name} cannot bear each other", "Your head spins.", passing=True)
                case Event.SHIED:
                    self._laugh(now)
                case Event.SWORN:
                    kind, rank = divmod(creature - 1, 4)
                    self.sound.play("sworn")
                    x, y, z = self._ahead(self.yaw + ARRIVES[AXES if rank == LEGEND else kind // 2], 0.0, 4.0)  # where company.py lets it appear
                    self.sprites.show("holy_beam", (x, y, self.ground.seems(x, y, z)), 6.0, now, stand=True)
                    self.say(KINDS[kind].beasts[rank], f"A {RANKS[rank]} of {KINDS[kind].name} " + (
                        "is bound to you, and cannot die." if rank == LEGEND else "stays with you, for as long as it lives."))
                case Event.MOURNED:
                    kind, rank = divmod(creature - 1, 4)
                    self.sound.play("mourned", 0.8)
                    self.say(*((f"Your {KINDS[kind].beasts[rank]} is spent", f"It will be back in {AWAY // 60} minutes.") if rank == LEGEND
                               else (f"Your {KINDS[kind].beasts[rank]} is gone", "It stood between you and that blow.")))
                case Event.RETURNED:
                    self.sound.play("sworn", 0.6)
                    self.say(f"Your {KINDS[creature - 1].beasts[3]} is back")
                case Event.UNLOCKED:
                    self.sound.play("cleansed", 0.7)
                    self.say("It knows you now", "You have its key, and nobody can take that back.")
                case Event.GOT:
                    self.sound.play("gather", 0.4)
                    self.say(things.called(creature), passing=True)
                case Event.TURNED:
                    self.sound.play("skill", 0.7)
                    told = [KEYS.told(words) for _, words in mods.does(creature)]
                    self.say(things.called(creature), "  ".join(told[:3]) + (f"  and {len(told) - 3} more" if len(told) > 3 else "") if told else "See your bag for what is in it now.")
                    if self.menu.chosen and things.unworn(self.menu.chosen) not in map(things.unworn, life.bag[::2]):
                        self.menu.chosen = creature
                case Event.WORN_OUT:
                    self.sound.play("lost", 0.8)
                    self.say(f"{things.called(creature)}: worn out", "It does nothing until it is mended: see your bag.")
                case Event.SEARED:
                    self.sound.play("hurt", 0.45)
                    if now - self.seared > 6:
                        self.say("It scalds", f"{KEYS.spell('condition')} shows what is in the air.", passing=True)
                    self.seared = self.moves.wound = now
                case Event.STRUCK:
                    self.sound.play("blocked" if creature > 0 else "no", 0.9)
                    self.sprites.show("hit_spark", self._ahead(self.yaw, self.pitch, 2.2), 0.7, now)
                case Event.LOST:
                    self.sound.play("lost", 0.7)
                    self.say("The metal went cold", "There is nothing in it. Strike a rune before it does, and stay by the anvil.")
                case Event.CLUNG:
                    self.sound.play("sworn", 0.8)
                    self.moves.wound = now
                    self.say("Not yet", "Your coat would not let you fall. It has to rest for ten minutes.")
                case Event.DARK:
                    self.sound.play("lost", 0.4)
                    self.say("Your light went out", "" if lights_.best(me.life) else NO_LIGHT, passing=True)
                case Event.NOTHING:
                    self.say("Too little left to scoop", passing=True)
                case Event.WRONG:
                    self.sound.play("no", 0.8)
                    self.say("Not that row", passing=True)
                case Event.HURT:
                    self.sound.play("hurt", 0.9)
                    self.moves.wound = now
                case Event.KNOCKED_OUT:
                    self.moves.wound = now
                    self.grip.drop()
                    self.sound.play("knocked out")
                    self.sprites.show("teleport_in", self._in_view(), 3.0, now, stand=True)
                    lies = bool(near_heaps(me))
                    self.say("Knocked out", "You still have all you carried: this near a start nobody loses anything." if creature else "What you had lies where you fell, for anyone to take." if lies else "You wake where you last slept.")
                case Event.STUNNED:
                    self.sound.play("blast", 0.5)
                    self.grip.drop()
                    self.moves.wound = now
                    for _ in range(3):
                        self.sprites.show("hit_spark", self._ahead(self.yaw + random.uniform(-0.5, 0.5), self.pitch + random.uniform(-0.3, 0.3), 1.4), 0.5, now, spin=random.random() * math.tau)
                    self.fire.throw((self.body.x, self.body.y, self.body.z + STEPS_PER_M), 40, 0.6, 3.0, 0.03, 0.7, blue=6.0)
                    self.say("Stunned", "Meet a bolt with a counter, block it, or be elsewhere when it lands." if self.stuns < 3 else "", passing=True)
                    self.stuns += 1
                case Event.BLED:
                    self.say("Bleeding", self._once("bled", "A bandage stops it, made of 4 fibre. See U."), passing=True)
                case Event.SPRAINED:
                    self.moves.wound = now
                    self.sound.play("hurt", 0.7)
                    self.say("You sprained an ankle", self._once("sprained", "No running for some minutes, or until you put on a splint: 2 sticks and a cord. See U."))
                case Event.BROKE:
                    self.moves.wound = now
                    self.sound.play("hurt", 0.9, pitch=-5)
                    self.say("A broken arm" if creature == 1 else "A broken leg", self._once("broke", "A splint sets it: 2 sticks and a cord. See U."))
                case Event.DAZED:
                    self.moves.wound = now
                    self.sound.play("blocked", 0.9, pitch=-7)
                    self.say(("Dazed", "Concussed", "Badly concussed")[min(max(creature, 1), 3) - 1], self._once(f"dazed {creature > 2}", "This one does not pass by itself: meditate, or drink something red. See U."
                                                                                                                  if creature > 2 else "It passes, and faster if you sit down. Another one makes it worse."))
                case Event.SHOVED:
                    if creature > STEPS_PER_M:
                        self.sound.play("blocked", min(creature / (6 * STEPS_PER_M), 0.8), pitch=-4)
                case Event.HELD:
                    self.moves.wound = now
                    self.grip.drop()
                    self.sound.play("knocked out")
                    self.say("Down, but held", f"A spirit of {KINDS[creature].name} will not let you go. What you had lies beside you.")
                case Event.RAISED:
                    self.sound.play("sworn")
                    self.sprites.show("holy_beam", self._in_view(), 6.0, now, stand=True)
                    self.say("Up again", "It has to rest now, for ten minutes.")
        me.felt.clear()
        for name in ATTRIBUTES:
            level = life.level(name)
            if level > self.known_levels[name]:
                self.known_levels[name] = level
                self.sound.play("level", 0.6)
                self.say(f"{name.capitalize()} {level}")
        for quest in QUESTS:
            if quest.name not in self.known_quests and quest.done(life):
                self.known_quests.add(quest.name)
                self.sound.play("quest", 0.8)
                fresh = any(each.opens(life) and not each.done(life) for each in QUESTS)
                self.say(quest.name, "Done. What it brings waits under Quests [menu], until you want it." if quest in waiting(life)
                         else "Done. There is something new to try." if fresh else "Done.")
        for skill in skills.SKILLS:
            level = skills.learned(life, skill)
            if level > self.known_skills[skill.name]:
                woke = not self.known_skills[skill.name]
                self.known_skills[skill.name] = level
                self.sound.play("skill" if woke else "level", 0.8)
                self.sprites.show("level_up", self._in_view(), 3.0, now, stand=True)
                self.say(skill.name.capitalize() if woke else f"{skill.name.capitalize()} {level}",
                         f"A world skill wakes in you. {skill.about}" if woke else skill.about)

    def _in_view(self) -> tuple[int, int, int]:
        """Where to show what happens to us: on us, or a few steps ahead if we are looking out of our own eyes."""
        if self.outside:
            return self.body.x, self.body.y, self.body.z
        x, y, z = self._ahead(self.yaw, 0.0, 3.0)
        return x, y, self.ground.seems(x, y, z)

    def _spark(self, sheet: str, creature: int, now: float) -> None:
        for person in self.me.crowds.get(self.link.beat, ()):
            if person.number == -creature:
                at = person.x, person.y, person.z + STEPS_PER_M
                self.sprites.show(sheet, at, 1.6, now)
                self.sound.play("cut", 0.7, self._ears(at))
        for each in self.me.sights.get(self.link.beat, ()):
            if each.creature == creature:
                at = each.x, each.y, each.z + each.size // 2
                self.sprites.show(sheet, at, 0.8 + each.size / STEPS_PER_M * 0.6, now)
                self.sound.play("cut", 0.7, self._ears(at))

    def _glass(self, now: float, passed: float, owed: float) -> Glass:
        me, life = self.me, self.me.life
        gauges: list[Gauge] = []
        names: list[str] = []
        room = longest(*glfw.get_framebuffer_size(self.window), sum(i != things.FISTS for i in to_hand(life)))
        for bar in (FOCUS, MANA, STAMINA, HEALTH, SPIRIT):
            most = bar.most(life)
            if not most:
                continue
            full = getattr(life, bar.field) / most
            self.ghosts[bar.name] = max(full, self.ghosts[bar.name] - passed * 0.35)
            # It grows with you, as far as the screen allows.
            long = min((0 if bar.open else 180) + 80 * most / (100 * POINT), 620, room)
            names.append(bar.name)
            gauges.append(Gauge(full, self.ghosts[bar.name], bar is STAMINA and bool(life.winded), long, bar.hue))
        if life.held in CASTERS and self.grip.held and life.cocked >= 0 and gauges:  # show what letting go would cost
            power = power_for(injuries.gathered(life, me.tick - life.cocked), life.mana)
            if power is not None:
                at = names.index(MANA.name)
                gauges[at] = gauges[at]._replace(full=(life.mana - cost(power)) / MANA.most(life), ghost=life.mana / MANA.most(life))
        horn = -1.0
        for threat in sorted(me.threats.values(), key=lambda each: -each.at):  # the soonest has the last word
            left = threat.at - me.tick - owed
            if 0 <= left <= threat.windup and (left > threat.leap or aim_of(life, threat.at)[0]) and not gone(me, threat):
                horn = left / TICKS
        return Glass(tuple(gauges), horn, window(me) / TICKS,
                     self.moves.flash(now), life.held in MELEE and bool(meeting(me, self.link.beat, self._coming(), MELEE[life.held].reach)), *self._stroke(now),
                     tuple(names), tuple(things.gear(i, max(things.best(life, i), 0 if life.survival else 2)) for i in to_hand(life) if i != things.FISTS), life.held,
                     tuple(self.people.tags), self.chat.lines(now, INK, FAINT, GOLD), *self._needs())

    def _needs(self) -> tuple[tuple[Need, ...], tuple[tuple[str, bool], ...]]:
        """The small gauges: food and water always where one can starve, and the rest once there is something to say."""
        life, full = self.me.life, needs.FULL_OF
        burns = lights_.seconds(life, life.light) if life.light else 0
        out: list[Need] = []
        for name, much, hue, seen, bad in (
                ("meat", life.fed, (196, 122, 64), life.survival or life.fed < 60 * POINT, life.fed < 20 * POINT),
                ("drop", life.watered, (66, 132, 220), life.survival or life.watered < 60 * POINT, life.watered < 20 * POINT),
                ("bubbles", life.breath, (130, 196, 226), life.breath < full, life.breath < 40 * POINT),
                ("lantern", min(burns, NIGHT) * full // NIGHT, (246, 190, 84), life.light, burns < 60),
                ("blood", life.bleeding * full // injuries.BLEEDS, (204, 28, 34), life.bleeding, True),
                ("skull", life.toxin, (112, 176, 60), life.toxin > 2 * POINT, life.toxin > needs.SICK),
                ("flake" if life.chill < 0 else "flame", abs(life.chill), (120, 190, 240) if life.chill < 0 else (232, 110, 50), abs(life.chill) > 12 * POINT, abs(life.chill) > needs.SICK)):
            if seen:
                out.append(Need(name, min(round(much * 24 / full), 24), hue, bool(bad)))
        air = tuple((f"{needs.EMISSIONS[kind].name} {needs.dose(strong, thick) * (100 - needs.kept_off(life, kind)) / 100 / POINT:.1f} a second", kind != needs.LIFE)
                    for kind, strong, thick in needs.emitted(life))
        return tuple(out), air

    def _coming(self) -> Arc:
        """The swing that would come of letting go now."""
        look = self._way(self.grip.at if self.grip.held else (self.yaw, self.pitch))
        heft, held = MELEE[self.me.life.held].heft if self.me.life.held in MELEE else 0, self.me.tick - self.me.life.cocked
        arc = throw(self._way(self.grip.start), look, injuries.gathered(self.me.life, held) if heft else held, heft) if self.grip.held else None
        return arc or Arc(look, look, 0)

    def _stroke(self, now: float) -> tuple[tuple[float, float, float, float], float, float]:
        """The line a swipe draws on the glass. An arc through the air is straight, seen from its middle."""
        if self.grip.held and self.me.life.held not in THROWN:
            start, end, force, shown = self.grip.start, self.grip.at, self._coming().force / 256, 0.9
        elif self.flight and now - self.flight[3] < 0.3:
            start, end, force = self.flight[:3]
            shown = 1 - (now - self.flight[3]) / 0.3
        else:
            return (0.0, 0.0, 0.0, 0.0), 0.0, 0.0
        wide, tall = glfw.get_framebuffer_size(self.window)
        focal = tall / 2 / math.tan(FOV / 2)
        spots: list[float] = []
        for yaw, pitch in (start, end):
            right, up, ahead = (float(part) / LOOK for part in view_rows(self.yaw, self.pitch) @ way_of(yaw, pitch))
            ahead = max(ahead, 0.15)
            spots += [wide / 2 + right / ahead * focal, tall / 2 + up / ahead * focal]
        return (spots[0], spots[1], spots[2], spots[3]), force, shown

    def _hold(self, now: float) -> poses.Blade | None:
        """Where the blade points, seen from behind it: where it was held, then along its arc, then home."""
        def seen(at: Angles) -> tuple[float, float]:
            return math.degrees(at[0] - self.yaw), math.degrees(at[1] - self.pitch)

        firm = 1.0
        if self.me.life.held in THROWN:
            return (0.0, 4.0, min(1.0, (now - self.grip.pressed) / 0.15)) if self.grip.held else None
        if self.grip.held:
            grip = self.grip
            yaw, pitch = seen(grip.start)
            if grip.swiped > 1e-3:  # drawn back, away from where it is about to go
                part = min(1.0, grip.swiped / 0.5) * 25 / grip.swiped
                yaw -= (grip.at[0] - grip.start[0]) * part
                pitch -= (grip.at[1] - grip.start[1]) * part
            firm = min(1.0, (now - grip.pressed) / 0.1)
        elif self.flight:
            flown = poses.flown(self.flight[0], self.flight[1], now - self.flight[3])
            if flown is None:
                return None
            yaw, pitch, firm = flown[0] - math.degrees(self.yaw), flown[1] - math.degrees(self.pitch), flown[2]
        else:
            return None
        return poses.reached((yaw, pitch, firm))

    def _camera(self, x: int, y: int, z: int) -> tuple[int, int, int]:
        """The eye, or a place behind it and over the shoulder if we are looking at ourselves."""
        if not self.outside:
            return x, y, z
        (east, north, up), best = self.look, (x, y, z)
        for part in range(1, 80 if self._carrier() == IN_BLIMP else 40 if self._carrier() == ON_ENGINE else 19):
            back = part * STEPS_PER_M // 5
            side = back // 5
            at = (x - (east * back - round(math.cos(self.heading) * LOOK) * side) // LOOK,
                  y - (north * back + round(math.sin(self.heading) * LOOK) * side) // LOOK, z - up * back // LOOK + back // 9)
            low = at[2] - STEPS_PER_M // 5
            if low < self.ground.height(*at[:2]) and not self.ground.known(*at[:2]) or self.ground.solid(*at[:2], low):
                break
            best = at
        return best

    def _carrier(self) -> int:
        """What carries us, whoever steers it."""
        life = self.me.life
        if life.riding != ABOARD:
            return life.riding
        crowd = self.me.crowds.get(max(self.me.crowds, default=0), ())
        return next((ridden(each) for each in crowd if each.number == life.host), 0)

    def _ferry(self, own: tuple[int, int, int], now: float, passed: float) -> None:
        """Move what people ride, our own too, before anything is drawn."""
        life = self.me.life
        if life.riding not in (0, ABOARD):
            way = math.atan2(life.way_x, life.way_y) if life.way_x or life.way_y else None
            self.rides.move(0, life.riding, (own[0], own[1], own[2] - EYE + round(self.moves.sitting * 7 * STEPS_PER_M // 10)), self.heading, now, passed, way)
        self.rides.forget(now)

    def _draw_bodies(self, target: gl.Framebuffer, own: tuple[int, int, int], eye: tuple[int, int, int],
                     now: float, passed: float, owed: float, lights: list[Light]) -> None:
        self._seen_from = eye
        feet = ((own[0] - eye[0]) / STEPS_PER_M, (own[1] - eye[1]) / STEPS_PER_M, (own[2] - EYE - eye[2]) / STEPS_PER_M + self.moves.sitting * 0.7)
        if self.ctx.shows("bodies"):
            self._draw_figures(target, own, eye, feet, now, passed, owed, lights)
        self.scene.draw_sea(target, now % 3600.0)
        if self.link.pools and self.ctx.shows("water"):
            water = self.water.program
            aim(water, target, *eye, self.heading, self.pitch)
            shine((water,), lights, [])
            water["lantern"] = self.lamp
            self.ctx.enable(gl.BLEND)
            self.water.draw(eye, [(pool, self._light_on(pool, now)) for pool in self.link.pools], now % 3600.0)
            self.ctx.disable(gl.BLEND)
        if self.flood.drawn and self.ctx.shows("water"):
            flood = self.flood.program
            aim(flood, target, *eye, self.heading, self.pitch)
            shine((flood,), lights, [])
            flood["lantern"] = self.lamp
            self.ctx.enable(gl.BLEND)
            self.flood.draw(eye, now % 3600.0, self.cast.light_on(self.body.x, self.body.y, self.body.z))
            self.ctx.disable(gl.BLEND)
        if self.ctx.shows("built"):
            self.panes.draw(target, eye, self.heading, self.pitch, self.lamp, lights, now % 3600.0)
        self._spread(own, eye, feet, now)
        if self.ctx.shows("bodies"):
            aim(self.wings.program, target, *eye, self.heading, self.pitch)
            self.wings.draw(now)
        if self.ctx.shows("rain"):
            east, north = wind(SEED, self.body.x, self.body.y, self.body.z, 40 * STEPS_PER_M)
            self.rain.draw(target, eye, self.heading, self.pitch, self.age * BEAT / TICKS, *self.falling,
                           (east / STEPS_PER_M, north / STEPS_PER_M), (0.33 * self.lamp, 0.24 * self.lamp, 0.13 * self.lamp))
        if self.ctx.shows("mist"):
            self.mists.draw(target, eye, self.heading, self.pitch, now, self.link.age, self.lamp, lights,
                            self.measure.weather.falls / 256 if self.measure.weather else 0.0)
        if self.ctx.shows("bodies"):
            self._draw_lights(target, eye, now)
        self.blur.draw(target, self.haze, self.rim)
        self.ctx.enable(gl.DEPTH_TEST)
        self._spirit(eye, now)

    def _draw_figures(self, target: gl.Framebuffer, own: tuple[int, int, int], eye: tuple[int, int, int], feet: tuple[float, float, float],
                      now: float, passed: float, owed: float, lights: list[Light]) -> None:
        """Whoever is here, what they ride and pull, and fire."""
        bodies = self.cast.bodies
        aim(bodies.program, target, *eye, self.heading, self.pitch)
        bodies.program["lantern"] = self.lamp
        self.ctx.enable(gl.DEPTH_TEST | gl.BLEND)
        self.ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        shine((bodies.program,), lights, [])
        self.cast.draw(eye, now, passed, owed)
        self.cast.draw_bodies(eye, passed)
        self.people.signs = smithy.draw(self.cast.bodies, self.me, now, owed) if self.me.life.forge else []
        self.people.draw(eye, now, passed, self.heading, self.pitch, (target.width, target.height))
        self.rides.draw(eye, now)
        self.carts.draw(eye, own, now, passed)
        self.company.update(now, passed, self.heading)
        self.company.draw(self.ctx, eye, now)
        if self.outside or not self.fly:
            self.cast.draw_me(own, feet, self.heading, self.pitch, now, passed, self.moves, not self.outside)
        aim(self.fire.program, target, *eye, self.heading, self.pitch)
        self.fire.draw(eye)
        up, thrown = self.moves.ward(now)
        if self.me.life.held in (*CASTERS, BEADS) and (up > 0 or thrown < 1):
            aim(self.ward.program, target, *eye, self.heading, self.pitch)
            self.ward.draw(self.me.life.held, (feet[0], feet[1], feet[2] + 1.0), up, 1 - thrown, now % 3600.0)

    def _draw_lights(self, target: gl.Framebuffer, eye: tuple[int, int, int], now: float) -> None:
        """Rails and ropes, sparks and bolts, and what flares up and is gone."""
        self.rides.lines(target, eye, self.heading, self.pitch, now)
        if self.cast.sparks or self.cast.bolts:
            aim(self.sparks.program, target, *eye, self.heading, self.pitch)

            def seen(at: tuple[int, int, int]) -> tuple[float, float, float]:
                dx, dy = apart(*eye[:2], *at[:2])
                return dx / STEPS_PER_M, dy / STEPS_PER_M, (at[2] - eye[2]) / STEPS_PER_M
            self.sparks.draw(self.cast.sparks, [(bolt, seen(bolt.start), seen(bolt.end)) for bolt in self.cast.bolts], now)
        aim(self.sprites.program, target, *eye, self.heading, self.pitch)
        self.sprites.draw(eye, now)

    def _spread(self, own: tuple[int, int, int], eye: tuple[int, int, int], feet: tuple[float, float, float], now: float) -> None:
        """Our own wings, and the slab we have just jumped off."""
        life, within = self.me.life, not self.outside
        if self.wings.see(0, bool(life.wings), (feet[0], feet[1], feet[2] + 1.35), own[2] / STEPS_PER_M, self.heading, now, mods.unique(life, "glide") / 100, within):
            self.sound.play("jump", 0.7)
        if life.slab != self.slabbed:
            if self.me.tick - life.slab < TICKS // 2:
                self.sound.play("offer", 0.5)
                self.fire.throw((self.body.x, self.body.y, self.body.z), 40, 0.8, 1.6, 0.05, 0.6, blue=1.0)
            self.slabbed = life.slab

    def _draw_grass(self, target: gl.Framebuffer, own: tuple[int, int, int], eye: tuple[int, int, int], now: float, lights: list[Light]) -> None:
        east, north = wind(SEED, self.body.x, self.body.y, self.body.z, 6 * STEPS_PER_M)
        dx, dy = apart(*eye[:2], *own[:2])
        feet = dx / STEPS_PER_M, dy / STEPS_PER_M, (own[2] - EYE - eye[2]) / STEPS_PER_M
        self.grass.draw(target, eye, feet, self.heading, self.pitch, now % 3600.0, (east / STEPS_PER_M, north / STEPS_PER_M), self.lamp, lights, not self.scene.deep)

    def _magma_at(self, x: int, y: int, z: int) -> bool:
        return self.flood.magma_at(x, y, z) or z < self.ground.water(x, y) and self.ground.molten(x, y)

    def _under_the_sky(self, eye: tuple[int, int, int], passed: float) -> None:
        """What time it is and what the weather does, for everything that is drawn after this."""
        self.age += passed * TICKS / BEAT  # in between what the server says of it
        if abs(self.age - self.link.age) > 6:
            self.age = float(self.link.age)
        x, y, z = eye
        self.over = weather.over(self.ground.seed, self.ground.clime(x, y), x, y, self.link.age, self.link.clock.omen)
        self.snows = warmth(self.ground.seed, self.ground.clime(x, y), x, y, z, self.link.age) + self.ground.stoked(x, y) < weather.SNOWS
        when, seen = self.looked_up
        if abs(self.age - when) > 5:
            seen = self.cast.light_on(self.body.x, self.body.y, self.body.z)[0]
            self.looked_up = self.age, seen
        self.open_sky += (min(seen * 2, 1.0) - self.open_sky) * min(passed * 2, 1.0)
        lit = weather.lightning(self.ground.seed, self.link.age) if self.over.storm else None
        if lit is not None and lit[0] != self.struck:
            self.struck = lit[0]
            self.thunder = [*self.thunder, (self.age + lit[1] * 16 // 3, lit[1] * 300.0, lit[0] * 2.4)]  # three seconds to a kilometre
        flash = max(1 - (self.age - self.struck) / 5, 0.0) if lit is not None else 0.0
        self.falling = self.over, self.snows
        if self.measure.weather is not None:
            self.falling, flash = (self.measure.weather, False), 0.0
            self.heaven.wet, self.heaven.snow = min(self.measure.weather.falls / 256, 1.0), 0.0
        self.heaven.update(eye, self.age, self.falling[0], self.open_sky, passed, self.falling[1], flash)
        self.sound.hum("rain", 0.0 if self.snows else self.over.falls / 256 * (0.12 + 0.88 * self.open_sky) * 0.55)
        for due in [each for each in self.thunder if each[0] <= self.age]:
            self.thunder.remove(due)
            self.sound.play("thunder", (0.3 + 0.7 * self.open_sky) * 1.4, Place(due[1], due[2] - self.heading, 0.7), due=True)
        if self.over.toxic > 40 and not self.sickly:
            self.say("The sky turns green", "Toxic rain is on its way. Find a roof, or a cave. Even a tree helps.")
        self.sickly = self.over.toxic > 20
        self._weathered()
        if not self.dark and not self.lamp and heavens.sun(self.link.age, x, y)[2] < -0.05 and not self.words:
            self.dark = True
            mine = lights_.best(self.me.life)
            self.say("Night falls", f"{KEYS.spell('lantern')} lights your {things.called(lights_.LIGHTS[mine - 1].thing).lower()}." if mine else NO_LIGHT, passing=True)

    def _light_on(self, pool: PoolSeen, now: float) -> tuple[float, float]:
        when, light = self.pool_light.get(pool[:2], (-9.0, (1.0, 1.0)))
        if now - when > 1:
            light = light_at(self.ground, pool[0], pool[1], pool[2] + STEPS_PER_M // 4)
            self.pool_light[pool[:2]] = now, light
        return light

    def gauge(self) -> None:
        """Begin to measure this computer. The page for it hides everything behind it but the world, and nothing one presses reaches the body."""
        self._open(MEASURING)
        self.measure.begin(time.perf_counter())
        self.unhurt = self.me.life.health

    def _compiled(self) -> bool:
        """In a browser the page compiles that shader on the side: here it would stand still for a second or two."""
        return aside()

    def _ask_the_card(self) -> bool:
        """Have it lay the base of the land from now on, if it counts as we do. If not, all of it is worked out here, as it was before."""
        try:
            bedrock = Bedrock(self.ctx, SEED)
            good = bedrock.trusted()
        except Exception as why:  # whatever a driver may say to it
            print(f"[lore] This graphics card does not lay the land: {why}")
            return False
        if not good:
            print("[lore] This graphics card counts differently, so it does not lay the land.")
            bedrock.release()
            return False
        self.scene.lay_with(bedrock)
        self.streamer.lay()
        return True

    def _tidy(self, now: float) -> None:
        """Let go of what nobody holds, and choose when Python looks for rings of things that only hold each other. It stops everything for that, so it is done
        while nothing moves. Until the land round us stands it does so by itself."""
        tidy = cleanup()
        if BROWSER:
            tidy.turn(tidy.collector_pool)  # elsewhere the pool's workers do. Before the other: only the first to come in a frame gets to look round
        self.ctx.tidy()
        if tidy.managed:
            tidy.quiet(not self.measure.going and (bool(self.menu.open) or self._speed() < 0.5 and not self.me.life.guarding))
        elif self.streamer.settled and self.woods.settled and self.scene.bluffs.settled and self.mists.settled:
            tidy.settle()

    def _gauge(self, began: float) -> None:
        """Go on with it, or break it off."""
        if not self.measure.going:
            return
        if self.menu.open != MEASURING or min(glfw.get_framebuffer_size(self.window)) <= 0:
            self.measure.stop()
        elif self.me.life.health < self.unhurt:
            self.measure.stop()
            self.say("Something hurts you", "So the measuring was broken off.")
        elif self.measure.frame(began, self.streamer.settled and self.woods.settled and self.scene.bluffs.settled and self.mists.settled):
            self._open(MEASURED)
            return
        if not self.measure.going and self.menu.open == MEASURING:
            self._open("")

    def copy(self, words: str) -> bool:
        """Put something on the clipboard. In a browser that may fail, and then the page shows it to be copied by hand."""
        try:
            glfw.set_clipboard_string(self.window, words)
        except OSError:
            return False
        return True

    def close(self) -> None:
        cleanup().unsettle()
        self.measure.stop()
        self.sound.close()
        if self.server:
            self.server.close()
        self.ctx.release()

    def _whose_land(self) -> None:
        """Say so when we come onto somebody's land."""
        lot = self.ground.lots.at(self.body.x, self.body.y, self.body.z)
        now = lot.key if lot else None
        if now == self.land:
            return
        self.land = now
        if lot:
            self.say("Your land" if lot.owner == self.me.mark else f"{lot.name}'s land", "" if lot.owner == self.me.mark else "Here you may do as at home" if lot.lets(self.me.mark)
                     else "You may walk here, and change nothing", passing=True)

    def _see_hands(self, eye: tuple[int, int, int]) -> None:
        """What we look at that could be worked on, and what of the world has to be drawn anew."""
        self._whose_land()
        if self.ground.changes != self.changes:
            places = self.ground.log.since(self.changes)
            self.changes = self.ground.changes
            self.woods.changed(places and {(x + a >> CHUNK_BITS, y + b >> CHUNK_BITS) for x, y in places for a in (-CHUNK, 0, CHUNK) for b in (-CHUNK, 0, CHUNK)})
        self.aim, self.plan_at = Aim(), None
        if self.piece >= 0:
            self.plan_at = planned(self.me, eye, self.look, self.piece, self.turned, self.lift, self.plans.snap, self.plans.firm)
            self.plans.see(self.me, eye, self.look)
        elif not self.fly and not self.free and self.ground.known(self.body.x, self.body.y, 2 * ARMS):
            sheep = sheep_at(self.me.sights.get(self.link.beat, ()), eye, self.look)
            self.aim = Aim(sheep=sheep) if sheep else aimed(self.me, eye, self.look, self._magma_at)
        self.panes.update(self.body.x, self.body.y)
        plan, good = self.plan_at or (None, True)
        if plan is None:
            self.plans.stop()
        self.homes.update(self.body.x, self.body.y, None if self.plans.going else plan, good, self.plans.marked.number if self.plans.marked else 0, self.plans.going)

    def _hint(self) -> tuple[Line, ...]:
        if self.measure.going:
            words, about = self.measure.says
            return (words, 18, GOLD), (about, 14, INK)
        if self.menu.open:
            return ()
        if self.plan_at:
            return self.plans.lines(self.me, *self.plan_at, self.lift)
        low = "You are flying, close to the ground   [fly] walk" if self.fly and self.body.grounded else ""
        words = low or hint(self.me, self.aim) or self._aboard() or self._behind()
        return ((words, 15, INK),) if words else ()

    def _behind(self) -> str:
        """What one pulls along, or has too much of."""
        life = self.me.life
        work = self.ground.works.all.get(life.dragging) if life.dragging else None
        if work is not None:
            return f"{work.piece.name.capitalize() if work.piece.rolls else 'A body'} behind you   [take] let go"
        if life.bleeding:
            return "You are bleeding   [condition] see to it"
        if life.arm or life.leg:
            return f"A broken {'leg' if life.leg else 'arm'}   [condition] see to it"
        if life.concussed >= injuries.HEAVILY:
            return "Badly concussed   [condition] see to it"
        if life.sprain:
            return f"A sprained ankle, {life.sprain // 60 + 1} minutes more   [condition] see to it"
        if (left := wagons.burden(life)) < 100:
            return f"You carry {wagons.weight(life.bag) // 10} kg, and {wagons.carries(life) // 10} is what you carry with ease: {100 - left} % slower"
        return ""

    def _aboard(self) -> str:
        """What one rides, or could."""
        life, me = self.me.life, self.me
        if life.riding == ABOARD:
            who = self.link.known.get(life.host)
            return f"With {who.name if who else 'somebody'}   [ride] get off"
        if life.riding == IN_BLIMP:
            high, left = (me.body.z - self.ground.top(me.body.x, me.body.y)) // STEPS_PER_M, life.steam / STEPS_PER_M / 1000
            burns = f"{left:.1f} km of drive, {things.count(life.bag, things.SPIRIT_LAMP)} in lamps" if left > 0 else "nothing drives it but the wind"
            down = "[ride] get off" if high <= OVER // STEPS_PER_M + 3 else "[down] sink to land"
            if life.course and orbs.set_in(life):
                far, holds = orbs.far_to(me.body.x, me.body.y, life.goal_x, life.goal_y) / STEPS_PER_M / 1000, life.charge / STEPS_PER_M / 1000
                goes = "the orb waits: it is empty   [map] let a spirit in" if not life.charge else f"{far:,.0f} km to go, the orb holds {holds:,.0f}" if life.course == orbs.GOING else "there: the orb waits"
                return f"{self._speed() * 3.6:,.0f} km/h   {high} m up   {goes}   [map] map   {down}"
            return f"{self._speed() * 3.6:,.0f} km/h   {high} m up   wind {self.breeze()}   {burns}   [jump] rise   [cruise] {'let go' if self.cruising else 'hold course'}   {down}"
        if life.riding == ON_ENGINE:
            lamps, left = things.count(life.bag, things.SPIRIT_LAMP), life.steam / STEPS_PER_M / 1000
            burns = f"{left:.1f} km to go" if left > 0 else "Nothing to burn: you push"
            helm = "Your sitting feeds it" if life.sitting else "[meditate] feed it yourself"
            return f"{self._speed() * 3.6:,.0f} km/h   {burns}, {lamps} in lamps   {helm}   [cruise] {'let go' if self.cruising else 'hold course'}   [ride] get off"
        if life.riding:
            return "" if life.drift_x or life.drift_y else "[ride] get out of the boat"
        found = ride_near(me)
        if found:
            who = self.link.known.get(found[0].number)
            return f"[ride] get in with {who.name if who else 'them'}"
        return "[ride] get into your boat" if can_board(me) == IN_BOAT else ""

    def _typed(self) -> tuple[Line, ...]:
        """The line an admin is typing, and what the last one came to."""
        if not self.console.open:
            return ()
        return ((f"/{self.console.line}_", 17, GOLD), *((line, 14, FAINT) for line in self.console.answer))

    def run(self) -> None:
        for _ in self.frames():
            pass

    def frames(self) -> Generator[None]:
        """One after another, until the window is closed. Whoever asks for the next may do something in between, and a browser has to."""
        last = shown = time.perf_counter()
        owed, frames = 0.0, 0
        while not glfw.window_should_close(self.window):
            began = time.perf_counter()
            glfw.poll_events()
            self._gauge(began)
            self._look()
            now = time.perf_counter()
            passed = min(now - last, 0.25)
            owed += min(now - last, 0.25) * TICKS  # after a hitch, drop time, don't spiral
            last = now
            ticks = 0
            while owed >= 1.0:
                ticks += 1
                wish = self._wish()
                self.before = (self.body.x, self.body.y, self.body.z)
                if self.me.life.riding == ABOARD and (beat := max(self.me.crowds, default=0)) > self.rode and carried(self.me, beat):
                    self.rode = beat
                walk(self.me, *wish)
                if self.me.life.chain and self.me.tick % 4 == 0:
                    loom(self.me, *self._hand())
                self._step(self.before)
                if self.grip.held and self.me.life.held in THROWN and self.grip.thrown < 0:
                    self.slide.append((self.yaw, self.pitch))
                self._throw(now)
                if self.me.life.cocked >= 0 and not self.grip.held:
                    lower(self.me)  # a menu opened, or the hand found something else to do
                self._toil()
                self.menu.tick()
                climbed = self.body.z - self.before[2]
                if self.body.grounded and abs(climbed) > STEPS_PER_M // 5:
                    self.before = (*self.before[:2], self.body.z)
                    self.dip -= max(min(climbed, STEPS_PER_M), -STEPS_PER_M)
                self.dip *= 0.82
                owed -= 1.0

            if not self.link.listen():  # put back to the last thing that was true
                self.before = (self.body.x, self.body.y, self.body.z)

            self._feel(now)
            self._keep_hold()
            for said in self.link.said:
                self.chat.hear(said, now)
            self.link.said.clear()
            if now - self.faced > 0.12:
                self.faced = now
                self.link.tell(Facing(round(self.heading / math.tau * 65536) % 65536,
                                      round(max(-1.57, min(self.pitch, 1.57)) / math.tau * 65536)))
            self.people.advance(passed)
            for number, kind, spot, facing, way in self.people.riders:
                self.rides.move(number, kind, spot, facing, now, passed, way)
            self._ferry(self._eye(owed), now, passed)
            self._see_hands(self._eye(owed))
            guarding = 1.0 if self.me.life.guarding else 0.0
            self.moves.guard = poses.toward(self.moves.guard, guarding, passed * 14)
            self._burn(now, passed, ticks)
            self._notice(now)
            self._trance(now, passed)
            sits = self.me.life.sitting > 0 or self.me.life.riding == IN_BOAT or self.me.life.riding == ABOARD and self._carrier() == ON_ENGINE
            self.moves.sitting = poses.toward(self.moves.sitting, float(sits), passed * 5)
            self.moves.blade = self._hold(now)
            own = self._eye(owed)
            x, y, z = self._camera(*own)
            over = self.ground.aloft(self.body.x, self.body.y, self.body.z)
            floor = self.body.z - over if over is not None else self.ground.top(self.body.x, self.body.y)
            clearance = max(z - floor, EYE)
            WATER[0] = 0 if over is not None else self.ground.water(x, y) if self.ground.height(x, y) < self.ground.water(x, y) else 0
            self.streamer.update(x, y, z / STEPS_PER_M, clearance / STEPS_PER_M, PEAK_M, self._speed())
            if self.bedrock is None and self._compiled():
                self.bedrock = self._ask_the_card()
            change = self.streamer.pump(UPLOADS_PER_FRAME)
            if change.refused:
                raise RuntimeError("client and server disagree on the land")
            self.scene.apply(change)
            if change.props or change.retired:
                self.woods.resettled()
            if not BROWSER and now - self.sought > 1:
                self.sought = now
                waters.ahead(SEED, x, y)
            if clearance < CAVES_AHEAD and (speed := self._speed()) < 1000:  # so that they are known before anybody is down there, or stands before them
                self.ground.known(x, y, round(min(max(speed, 320.0), 480.0)) * STEPS_PER_M)
            if clearance < CAVES_SEEN:
                self.ground.field.explore(x, y)
            for hit in self.ground.field.pump(CAVES_PER_FRAME):
                self.scene.carve(hit.cutouts)
                self.woods.changed(cut.column for cut in hit.cutouts)
                if hit.dug:
                    self.took = f" | took {hit.soil:,.1f} m\u00b3 soil, {hit.rock:,.1f} m\u00b3 rock"

            size = glfw.get_framebuffer_size(self.window)
            if min(size) > 0:  # zero while minimised
                target = self.ctx.begin(size)
                lights = self.fire.lights((x, y, z), now)
                self._under_the_sky((x, y, z), passed)
                self.woods.update(x, y, (self.body.z - floor) / STEPS_PER_M,
                                  self.streamer.whole, self._speed())
                self.scene.bluffs.update(x, y, self.woods, (self.body.z - floor) / STEPS_PER_M > HIGH_M)
                CANOPY[0] = self.woods.shade_corner(x, y)
                self.woods.shade.use(6)
                self.scene.draw(target, x, y, z, self.heading, self.pitch, self.levels, now % 3600.0,
                                self.lamp, lights, self.fire.scorches((x, y, z), now), sea=False)  # it comes after all that may stand in it
                if self.ctx.shows("trees"):
                    self.woods.draw(target, (x, y, z), self.heading, self.pitch, now % 3600.0, self.lamp, lights)
                if self.ctx.shows("grass"):
                    self._draw_grass(target, own, (x, y, z), now, lights)
                if self.ctx.shows("built"):
                    self.homes.draw(target, (x, y, z), self.heading, self.pitch, now % 3600.0, self.lamp, lights)
                self._draw_bodies(target, own, (x, y, z), now, passed, owed, lights)
                paged = self.menu.open and not self.measure.going
                if self.ctx.shows("writing"):
                    self.hud.draw(target, self._glass(now, passed, owed), () if paged else trance_lines(self.me.life) or quest_lines(current(self.me.life), self.me.life),
                                  *self._word(now), typed=self._typed(), hint=self._hint())
                if paged:
                    self.menu.paint(self._pointed(), max(size[1] / 900, 0.3))
                    self.hud.board(target, self.menu.board)
                self.ctx.end()
            if self.measure.drawn(began):
                glfw.swap_buffers(self.window)
            self._tidy(now)
            yield

            frames += 1
            if now - shown >= 0.25:
                north, east = latitude_longitude(self.body.x, self.body.y)
                bearing = (self.heading - north_from(self.body.x, self.body.y)) % math.tau
                glfw.set_window_title(self.window, (
                    f"lore | {frames / (now - shown):.0f} fps | {'fly' if self.fly else 'walk'} | "
                    f"{self.ground.biome(self.body.x, self.body.y) if over is None else 'The high air'} | "
                    f"{z / STEPS_PER_M:,.0f} m above the sea | {COMPASS[round(bearing / math.tau * 8) % 8]} | "
                    f"{abs(north):.3f}\u00b0{'N' if north >= 0 else 'S'} {abs(east):.3f}\u00b0{'E' if east >= 0 else 'W'}, "
                    f"face {face_of(self.body.x)} | {self.me.life.kind.name} | blast {self.blast / 1e6:,.0f} MJ{self.took}"
                    f" | confirmed {self.link.confirmed:,}, strikes {self.sure}, refused {self.link.refused}, "
                    f"flags {len(self.server.guests[self.link.number].flags) if self.server else 0}"))
                shown, frames = now, 0
        self.link.send()
        self.link.listen()


NO_LIGHT: Final = "A hand torch is made of cotton, jelly and a stick. Slimes leave jelly, and live outside of caves too."
NIGHT: Final = 1800  # seconds of light that fill its gauge: a whole day


def own_world(survival: bool) -> Path:
    """Where our own world is kept: the tutorial's and survival's are two."""
    return SAVES / "survival" if survival else SAVES


def _kept_looks() -> Style:
    try:
        kept = json.loads(LOOKS.read_text(encoding="utf-8"))
        return Style(str(kept["title"]), str(kept["icon"]), tuple(int(each) for each in kept["colours"]))
    except (OSError, ValueError, KeyError, TypeError):
        return Style("", "", ())


def main() -> None:
    if sys._is_gil_enabled():  # pyright: ignore[reportPrivateUsage]
        print("[lore] The GIL is on, so new land shares one core with the picture and arrives a little later. The README says how to go without.")
    print(__doc__)
    asked = argparse.ArgumentParser(prog="python -m world_base.view")
    asked.add_argument("--at", choices=PLACES)
    asked.add_argument("--species", choices=[each.name for each in SPECIES])
    asked.add_argument("--lag", type=float, default=0.0, metavar="MS")
    asked.add_argument("--throwaway", action="store_true")
    asked.add_argument("--dev", action="store_true")
    asked.add_argument("--join", metavar="ADDRESS")
    asked.add_argument("--name", default="player")
    asked.add_argument("--key", default="", help="what that server is known by. The list of servers says so")
    asked.add_argument("--password", default="")
    asked.add_argument("--fresh", action="store_true")
    asked.add_argument("--survival", action="store_true")
    asked.add_argument("--start", type=int, choices=range(1, 8), default=1, help="where someone new begins, as numbered on the map. 7 is the valley, in a world of our own")
    options = asked.parse_args()
    if not options.dev and not options.join and (options.at or options.species or options.fresh):
        asked.error("--at, --species and --fresh are for an admin: add --dev")
    window = open_window()
    bluffs.ready(sorting)  # while they read the first page
    straight = len(sys.argv) > 1  # whoever gives flags knows where they are going
    sorry = ""
    try:
        while not glfw.window_should_close(window):
            if not straight:
                choice = Front(window, sorry).ask()
                if choice is None:
                    break
                options.join, options.survival, options.fresh = choice.join, choice.survival, choice.fresh
                options.name, options.password, sorry = choice.name, choice.password, ""
                options.start, options.key = choice.place + 1, choice.key
            if options.fresh and not options.throwaway:
                put_aside(SEED, own_world(options.survival))
            options.fresh = False
            again = False
            try:
                game = Game(options.lag / 1000, options.at, options.throwaway, options.species, options.dev, options.join, options.name,
                            options.password, options.survival, window, options.start - 1, options.key)
                try:
                    game.run()
                finally:  # whatever goes wrong, what the server agreed to is kept
                    again = game.again and not options.join
                    game.close()
            except (NoEntry, TooNew) as why:
                sorry = str(why)
                print(f"[lore] {why}")
                if not straight:  # back to the first page, which says so
                    glfw.set_window_should_close(window, False)
                    continue
            except Exception:
                if not options.join:
                    raise
                traceback.print_exc()  # somebody else's server may say anything at all
                sorry = "That server said something the game could make no sense of. The other window has the details, or world_saves/last.log."
                if not straight:
                    glfw.set_window_should_close(window, False)
                    continue
            if not again:
                break
            options.fresh, straight = True, True
            options.at = options.species = None
            glfw.set_window_should_close(window, False)
    finally:
        glfw.terminate()


if __name__ == "__main__":
    main()
