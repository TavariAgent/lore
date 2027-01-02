"""The pages of the menu: yourself, your bag, crafting and forging, building, quests, keys, how you look, and help.

A page is a function from the game to columns. What it shows it reads straight from the rules' own tables, so a new
recipe, piece, weapon, skill or quest turns up here by itself.
"""

import json
from collections import deque
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Final

from ..world import blows, charges, creatures, energy, gems, heavens, injuries, lights, metals, mods, needs, runes, skills, sleepers, things, tonics, totems, wagons, wards
from ..world.actions import to_hand, wield
from ..world.air import DEGREE
from ..world.bars import BARS
from ..world.combat import COUNTERS, IN_HAND, INFINITE, MELEE
from ..world.confirm import ICONS, Style
from ..world.crafts import (able_at, takes_a_lining, burns_for, can_make, claim, craft, discard, drink, fresh, become, hearth, infuse, inlay, keep, lay, lock, mend, mends_at, prefer, station_near, stoke, unlock, wear, welcome_in,
                            why_not_forge, why_not_infuse)
from ..world.kinds import KINDS as SPIRITS
from ..world.life import ATTRIBUTES, POINT, SPECIES, asks
from ..world.quests import QUESTS, current, waiting
from ..world import orbs, rides as rides_
from ..world.planet import apart, home
from ..world.ring import STEPS_PER_M
from ..world.rides import bind, board, charge, launch, set_orb, unbind
from .chart import around
from ..world.store import SAVES
from ..world.things import ARMOUR, FUEL, GEAR, GUARD, MOST_FIRE, RECIPES, STUFF, Recipe, WORTH, an, broken, called, count, family_of, known, lasts, make_of, pairs, tier_of, unworn
from ..world.ground import BASE
from ..world.works import LOCK, PIECES, Work, mark
from .board import BAD, FAINT, GOLD, GOOD, INK, Board, Column, Entry, Ink, Tab
from .hud import sheet_lines
from .keys import DOES, KEYS
from .measure import EXPLAINS, HEADS

if TYPE_CHECKING:
    from .__main__ import Game

COLOURS: Final = (  # to dress in
    0xF2D6BE, 0xD9A77F, 0xA8714B, 0x6B4630, 0x3E2A20, 0x8FB3A2, 0x7C93C4, 0xB48FC0, 0xE8E4D8, 0xB9B4A8, 0x7C7872, 0x34323A,
    0xC0392B, 0xE0793A, 0xE8B83F, 0x7FA84A, 0x2F7D4F, 0x2E8C94, 0x2F6CB3, 0x3D3F9B, 0x7B3FA0, 0xB8437F, 0x5B3A29, 0x1B1B20)
SLOTS: Final = ("Skin", "Underside", "Hair", "Eyes", "Cloth", "Leather", "Metal", "Trim")
PLACED: Final[tuple[Ink, ...]] = ((150, 190, 255, 255), (150, 225, 210, 255), (255, 150, 110, 255), (255, 205, 90, 255))  # prefix, suffix, mythical, unique
DRAWS: Final = {"force": "force", "fire": "fire", "cold": "cold", "guard": "guard", "blood": "health and thirst", "speed": "speed", "mind": "mana, rest and learning", "craft": "good work", "keen": "critical hits", "void": "what hides you and swallows magic", "power": "Power", "shock": "lightning"}
MEASURING, MEASURED = "Measuring", "Measured"  # while this computer is measured nothing of the menu is drawn, and then the table is: see measure.py
_HIDDEN: Final = ("Chest", "Lock", MEASURING, MEASURED)  # pages that are not in the row, unless one is on them
_STATIONS: Final = ("", "campfire", "bench", "tanning rack", "loom", "furnace", "anvil", "cauldron")
WOODEN, STONY = -3, -2  # where a bar would stand: gear of wood, and gear of stone or leather


def of_metal(recipe: Recipe) -> int:
    """The bar that something is made of, which is what long pages are sorted by. `WOODEN` and `STONY` stand for what came before metal, and 0 for all that is no gear and has no metal in it."""
    if recipe.makes in lights.BY_THING:
        return 0  # the steel in a lantern is not what one looks for it by
    if recipe.makes >= GEAR and family_of(recipe.makes) != things.ORB:
        return STUFF[tier_of(recipe.makes)] if tier_of(recipe.makes) > 1 else WOODEN + tier_of(recipe.makes)
    return next((thing for thing, _ in recipe.of if thing in STUFF[2:]), 0)


def tier_of_bar(bar: int) -> int:
    return STUFF.index(bar) if bar in STUFF else 2


class Menu:
    """What is open, what is chosen on it, and what is still being made."""

    def __init__(self, game: "Game") -> None:
        self.game = game
        self.board = Board(game.kit)
        self.open = ""
        self.at = ""  # the station whose recipes are shown
        self.chosen = 0  # a thing in the bag
        self.recipe = -1
        self.metal = -1  # the one whose gear is shown: see `of_metal`. -1 before anybody chose
        self.work = 0  # the chest or lock one is at
        self.code: list[int] = []
        self.wants_key = ""  # an action waiting for its key
        self.slot = 4
        self.writing = False  # the title is being typed
        self.style = Style("", "", ())
        self.making: deque[int] = deque()
        self.lining = 0  # the hide that is worked into what is made
        self.near = 1  # how close the map is
        self.middle: list[int] = [0, 0]  # and what is in the middle of it
        self.undoing = 0, 0  # a body, and what is being undone on it
        self.piece = 0  # what lies on the anvil: a piece of gear, or a bar to beat a rune from
        self.thrown: dict[int, int] = {}  # and what is to be thrown at it
        self.by = 1  # so many at a click
        self.columns: dict[str, Callable[[], tuple[Column, ...]]] = {
            "Yourself": self._self, "Condition": self._condition, "Bag": self._bag, "Craft": self._craft, "Smithy": self._smithy, "Build": self._build, "Map": self._map, "Quests": self._quests,
            "Looks": self._looks, "Settings": self._settings, "Help": self._help, "Chest": self._chest, "Lock": self._lock,
            MEASURING: tuple, MEASURED: self._measured}
        self.copied = ""  # what came of copying the table

    def show(self, page: str) -> None:
        self.open = "" if page == self.open else page
        self.wants_key, self.writing, self.copied = "", False, ""
        self.board.fresh()

    def paint(self, mouse: tuple[float, float], scale: float) -> None:
        tabs = tuple(Tab(name, partial(self._go, name), name == self.open) for name in self.columns if name not in _HIDDEN or name == self.open)
        self.board.paint(tabs, self.columns[self.open](), "Esc closes this. The world does not wait while you read.", mouse, scale)

    def _go(self, page: str) -> None:
        if page != self.open:
            self.show(page)

    def tick(self) -> None:
        """Go on with what is being made, as fast as hands allow."""
        me = self.game.me
        if self.making and me.tick >= me.ready:
            lined = self.lining if self.lining and takes_a_lining(RECIPES[self.making[0]].makes) and count(me.life.bag, self.lining) else 0
            if craft(me, self.making[0], lined):
                self.game.sound.play("wield", 0.5)
                self.making.popleft()
            else:
                self.making.clear()
        number, thing = self.undoing
        if number and me.tick >= me.ready:
            work = self.game.ground.works.all.get(number)
            if work is None or not count(work.bag, thing) or self.open != "Chest" or not self.game.undo(number, thing):
                self.undoing = 0, 0

    # ---- yourself

    def _self(self) -> tuple[Column, ...]:
        life = self.game.me.life
        who = [Entry(self.game.name, ink=GOLD, size=20), Entry(self.style.title or "No title. Give yourself one under Looks", ink=FAINT, size=14),
               Entry(life.kind.name, size=16), Entry(life.kind.about, ink=FAINT, size=13)]
        who += [Entry(bar.name, f"{getattr(life, bar.field) // POINT} / {bar.most(life) // POINT}", part=getattr(life, bar.field) / bar.most(life))
                for bar in BARS if bar.most(life)]
        who += [Entry(""), Entry("A blow of 100 becomes", f"{mods.capped(life, INFINITE[energy.FORCE], energy.lands(life, energy.FORCE, 100 * POINT)) / POINT:.0f}"), *(Entry(each, ink=GOLD, size=14) for each in metals.whole(life.worn, mods.diffusion(life))), Entry("Survival" if life.survival else "Tutorial", ink=FAINT)]
        hands = [Entry(name.capitalize(), KEYS_OF.get(i, ""), do=partial(self._hold, i), on=i == life.held, thing=things.gear(i, max(things.best(life, i), 2 if not life.survival else 0))
                       if i != things.FISTS else 0) for i, name in IN_HAND.items() if i in to_hand(life)]
        mine = COUNTERS[life.held]
        hands += [Entry(""), Entry(f"{KEYS.spell('counter')}: its counter", ink=GOLD), Entry(mine.about, ink=FAINT, size=14),
                  Entry("Stays up", f"{mine.window * 1000 // 64} ms"), Entry("Gives back", f"{mine.gives * 100 // 256} %"), Entry("Stamina", f"{mine.effort // POINT}")]
        sharp = mods.critical(life)
        hands += [Entry(""), Entry("Critical hits", f"{sharp.chance / 1000:.2f} %", part=min(sharp.chance / 15_000, 1.0)), Entry("They do", f"{sharp.harm} %")]
        if sharp.base:  # how that comes about, since it is a sum one has to know to play with
            hands.append(Entry(f"{sharp.base / 1000:.2f} % from the weapon, {sharp.increased} % increased, {sharp.more - 100} % more", ink=FAINT, size=13))
        if power := mods.power(life):
            hands.append(Entry("Power", f"+{power} %", ink=GOLD))
        if skills.awake(life, skills.WISDOM):
            hands += [Entry(""), Entry(f"{KEYS.spell('turn')}: a totem", ink=GOLD), *(Entry(PIECES[each].name.capitalize(), do=partial(self._choose_totem, each), on=each == self.game.totem) for each in totems.TOTEMS),
                      Entry(PIECES[self.game.totem].about, ink=FAINT, size=13)]
        learned: list[Entry] = []
        for name in ATTRIBUTES:
            level, had = life.level(name), getattr(life, name) // POINT
            low, high = asks(name, level), asks(name, level + 1)
            more = life.able(name) - level
            learned.append(Entry(name.capitalize(), f"{level} +{more}" if more else str(level), part=min(max((had - low) / (high - low), 0.0), 1.0)))
        hours, strong = life.physique / 3600, 2 * wagons.weight(life.bag) > wagons.carries(life)
        learned.insert(0, Entry("Physique", f"+{life.brawn} %", ink=GOLD, part=hours % 1.0))
        learned.insert(1, Entry("Hunger is eating it up." if min(life.fed, life.watered) < needs.ENOUGH else "It grows while you carry this much." if strong and not life.riding
                                else f"It grows while you are fed and carry more than {wagons.carries(life) // 20} kg.", ink=FAINT, size=12))
        learned.insert(0, Entry("All together", f"level {sum(life.level(name) for name in ATTRIBUTES)}", ink=GOLD))
        awake = [Entry(skill.name.capitalize(), f"{level} +{more}" if (more := skills.level(life, skill) - level) else str(level))
                 for skill in skills.SKILLS if (level := skills.learned(life, skill))]
        if tonics.left(life):
            learned.insert(1, Entry(called(life.tonic), f"{tonics.left(life) // 60 + 1} min more", ink=GOLD))
        lines = sheet_lines(life)
        after = next((i for i, line in enumerate(lines) if line[0] in ("Guardians", "Drawn to you", "World skills")), len(lines))
        return (Column("You", 1.0, tuple(who)), Column("In hand", 1.1, tuple(hands)), Column("Skills", 1.0, tuple([*learned, *awake])),
                Column("Spirits", 1.3, tuple(Entry(words, ink=ink, size=min(size, 16)) for words, size, ink in lines[after:]) or
                       (Entry("None have taken to you yet. Sit still long enough and they come.", ink=FAINT, size=14),)))

    def _choose_totem(self, which: int) -> None:
        self.game.totem = which
        self.game.sound.play("wield", 0.6)

    def _hold(self, which: int) -> None:
        if wield(self.game.me, which):
            self.game.sound.play("wield", 0.6)

    def _hold_this(self, thing: int) -> None:
        """Take up this very piece, and not only the best of its kind."""
        me, family = self.game.me, family_of(thing)
        if broken(thing):
            self.game.sound.play("no", 0.4)
            self.game.say("Worn out", "Mend it, and you can hold it again.", passing=True)
            return
        if things.chosen(me.life, family) != thing and things.unworn(thing) not in me.life.picked:
            prefer(me, thing)
        if me.life.held == family or wield(me, family):
            self.game.sound.play("wield", 0.6)
        else:
            self.game.sound.play("no", 0.4)

    def _at_rest(self) -> bool:
        return bool(sleepers.rests(self.game.me))

    def _farewell(self) -> tuple[str, ...]:
        """What would become of them if they left now."""
        me = self.game.me
        if self._at_rest():
            return (f"You are at rest. A shield of {sleepers.shield(me) // POINT} lies round your body while you are away, and what hunts seldom finds it.",
                    f"What you built within {BASE // STEPS_PER_M} m is {sleepers.toughness(me.life)} % harder to break until you are back.")
        return ("Your body stays where it is, asleep. So lie down behind a door that locks.",
                "Leave while you meditate, after ten seconds, or beside a bed, and you are safer: a shield, seldom found, and tougher walls.")

    # ---- how the body does

    def _condition(self) -> tuple[Column, ...]:
        life = self.game.me.life
        full = needs.FULL_OF
        food, drink = needs.lasts(life)
        body = self._ails()  # first, or what helps would be below the edge
        for name, much, bad, about in (
                ("Food", life.fed, life.fed < 25 * POINT, f"{food:.1f} more days of rest, a fifth of that at hard work."),
                ("Water", life.watered, life.watered < 25 * POINT, f"{drink:.1f} days, and less in the heat. Drink from a lake, and carry a flask. The sea is salt."),
                ("Breath", life.breath, life.breath < 50 * POINT, "Runs out under water, and where less than half the air is good."),
                ("Poison", life.toxin, life.toxin > needs.SICK, "Leaves by itself, slowly. Over half, it hurts."),
                ("Cold" if life.chill < 0 else "Heat", abs(life.chill), abs(life.chill) > needs.SICK, "How far you are from as warm as a body should be. Over half, it hurts.")):
            body += [Entry(name, f"{much // POINT} %", ink=BAD if bad else INK, size=16, part=much / full), Entry(about, ink=FAINT, size=13), Entry("", size=5)]
        body.append(Entry("Rest gives back", f"{life.nourished} %", ink=GOOD if life.nourished > 100 else BAD if life.nourished < 100 else INK))
        body.append(Entry("Well fed and watered you mend faster, and hungry you mend slower." + ("" if life.survival else " Nobody starves in the tutorial."), ink=FAINT, size=13))

        low, high = needs.comfort(life)
        warm = life.air_warm / DEGREE
        blows = self.game.breeze()
        age, sky = self.game.link.age, self.game.over
        up = [moon.name for moon in heavens.MOONS if heavens.full(moon, age) > 0.9]
        falls = "Toxic rain" if sky.toxic > 20 and sky.falls > 20 else "It turns green" if sky.toxic > 20 else (
            ("Snow" if self.game.snows else "Storm" if sky.storm else "Rain") if sky.falls > 3 else "Cloudy" if sky.cover > 120 else "Clear")
        air = [Entry(heavens.clock(heavens.hour(age, self.game.body.x, self.game.body.y)), falls, ink=BAD if sky.toxic > 20 else INK, size=16),
               *((Entry(f"T{' and '.join(up)[1:]} {'are' if len(up) > 1 else 'is'} full.", ink=FAINT, size=13),) if up else ()),
               Entry("Warmth", f"{warm:.0f} °C", ink=INK if low <= warm <= high else BAD, size=16), Entry(f"You are at ease from {low} to {high} °C, as you are dressed.", ink=FAINT, size=13),
               Entry("Good to breathe", f"{life.air_good} %", ink=GOOD if life.air_good >= 80 else BAD if life.air_good < needs.CHOKES else INK, size=16, part=life.air_good / 100),
               Entry("Wind", blows, size=16), Entry("", size=5)]
        found = needs.emitted(life)
        for kind, strength, density in found:
            each = needs.EMISSIONS[kind]
            comes, kept = needs.dose(strength, density), needs.kept_off(life, kind)
            air += [Entry(each.name, f"{comes / POINT:.1f} a second", ink=GOOD if kind == needs.LIFE else BAD, size=17), Entry(each.about + ".", ink=FAINT, size=13),
                    Entry("Strength", str(strength), part=min(strength / 256, 1.0)), Entry("Density", f"{density * 100 // 256} %", part=density / 256),
                    Entry("Your gear keeps off", f"{kept} %", part=kept / 100), Entry("So it does", f"{comes * (100 - kept) / 100 / POINT:.1f}", ink=GOLD), Entry("", size=5)]
        if not found:
            air += [Entry("Nothing in the air", size=16), Entry("What comes at you from outside has a strength and a density. It does as much as both together: a wisp of boiling steam and a bank of cool fog are harmless.",
                                                             ink=FAINT, size=13)]
        kept_by = [Entry(f"{each.name} kept off", f"{needs.kept_off(life, kind)} %") for kind, each in enumerate(needs.EMISSIONS) if each.kept_by]
        drinks = gems.sum_of(life, "drink in")
        if drinks:
            kept_by.append(Entry("Of that, becomes mana", f"{drinks} %"))
        larder = [Entry(called(thing), str(count(life.bag, thing)), do=partial(self._eat, thing), thing=thing) for thing in needs.FOODS if count(life.bag, thing)]
        def counted(name: str, points: int, was: int, unit: float, word: str) -> Entry:
            return Entry(name, f"{points / POINT * unit:,.1f} {word}  ({was / POINT * unit:,.1f})" if word == "l" else f"{points / POINT * unit:,.0f}  ({was / POINT * unit:,.0f})")
        litre = needs.ML / 1000
        steady, diet = life.steady * 100 >> 16, life.diet >> 8
        days = [Entry("Today, and in brackets the day before", ink=FAINT, size=13), Entry("Water", ink=GOLD),
                counted("Taken in", life.drunk, life.drunk_was, litre, "l"), counted("Lost", life.lost, life.lost_was, litre, "l"),
                Entry("Food, in kcal", ink=GOLD), counted("Taken in", life.eaten, life.eaten_was, needs.KCAL, ""), counted("Burnt", life.burnt, life.burnt_was, needs.KCAL, ""),
                Entry("", size=5), Entry("Had enough of both", f"{steady} %", ink=GOOD if steady >= 90 else BAD if steady < 50 else INK, part=steady / 100),
                Entry("How much of your last few days.", ink=FAINT, size=13),
                Entry("Worth of what you ate", f"{diet} %", ink=GOOD if diet >= 80 else BAD if diet < 45 else INK, part=diet / 100),
                Entry("A stew is best, and the same thing twice is worth less.", ink=FAINT, size=13)]
        return (Column("You", 1.1, tuple(body)), Column("The air here", 1.1, tuple(air)), Column(f"Day {life.day + 1} of your life", 1.0, tuple(days)),
                Column("Click to eat or drink", 1.0, (*(larder or [Entry("Nothing to eat. Berries and mushrooms grow in the woods, and a rabbit makes a roast over a campfire.", ink=FAINT, size=14)]),
                                                      Entry(""), Entry("What you wear", ink=GOLD), *kept_by)))

    def _ails(self) -> list[Entry]:
        """What slows them or bleeds, why, and what helps. Nothing at all on a good day."""
        life = self.game.me.life
        out: list[Entry] = []
        if life.bleeding:
            out += [Entry("Bleeding", f"{life.bleeding} s more", ink=BAD, size=16), Entry("From a heavy blow, or a deep one. A bandage stops it at once, made of 4 fibre.", ink=FAINT, size=13), *self._cure(things.BANDAGE)]
        if life.arm:
            out += [Entry("Broken arm", f"{life.arm // 60 + 1} minutes", ink=BAD, size=16), Entry("From a crushing blow. Swings and draws take half as long again, and swings are weaker. A splint sets it.", ink=FAINT, size=13)]
        if life.leg:
            out += [Entry("Broken leg", f"{100 - injuries.HOBBLES} % slower", ink=BAD, size=16), Entry(f"You cannot run. A splint sets it, and else it takes {life.leg // 60 + 1} minutes.", ink=FAINT, size=13)]
        if life.arm or life.leg:
            out += self._cure(things.SPLINT)
        if life.concussed:
            out += [Entry(("Dazed", "Concussed", "Badly concussed")[life.concussed - 1], f"{life.reels} s" if life.concussed < injuries.HEAVILY else "Rest", ink=BAD, size=16),
                    Entry(("Your head swims. It passes.", "Your hands are slower, and your head swims. It passes, and faster if you sit down.",
                           "Hands and feet are slower. This passes only while you meditate, in healing air, or with a red draught.")[life.concussed - 1], ink=FAINT, size=13)]
        if life.sprain:
            out += [Entry("Sprain", f"{100 - injuries.LIMPS} % slower", ink=BAD, size=16),
                    Entry(f"From a long fall. You cannot run on it. A splint sets it, made of 2 sticks and a cord, and else it takes {life.sprain // 60 + 1} minutes.", ink=FAINT, size=13), *self._cure(things.SPLINT)]
        if slow := injuries.chilled(life):
            out += [Entry("Cold", f"{slow} % slower", ink=BAD, size=16), Entry("It is in your legs. A fire, warm clothes or a roof get it out again, within a minute or two.", ink=FAINT, size=13)]
        elif life.numb >= injuries.SLOWS_AFTER // 2:
            out += [Entry("Cold", "Creeping in", ink=INK, size=16), Entry("Stay out in it dressed like this, and it will slow you.", ink=FAINT, size=13)]
        if (much := needs.dries(life, True)) >= 125:
            out += [Entry("Heat", f"{much / 100:.1f} x the water", ink=BAD, size=16), Entry("That is what hard work costs you in it. Lying still costs twice the usual at most.", ink=FAINT, size=13)]
        all_of_it = injuries.pace(life, wagons.hauling(self.game.me), wagons.burden(life)) // 100
        if out and all_of_it < 100:
            out.append(Entry("Your pace, with all you carry", f"{all_of_it} %", ink=GOLD))
        return [*out, Entry("", size=5)] if out else []

    def _cure(self, thing: int) -> list[Entry]:
        many = count(self.game.me.life.bag, thing)
        return [Entry(f"Use a {called(thing).lower()}", str(many), do=partial(self._tend, thing), thing=thing)] if many else []

    def _tend(self, thing: int) -> None:
        self.game.sound.play("wield" if needs.tend(self.game.me, thing) else "no", 0.5)

    def _eat(self, thing: int) -> None:
        self.game.sound.play("still" if needs.eat(self.game.me, thing) else "no", 0.5)

    # ---- the bag

    def _bag(self) -> tuple[Column, ...]:
        life = self.game.me.life
        held = pairs(life.bag)
        if not any(thing == self.chosen for thing, _ in held):
            self.chosen = held[0][0] if held else 0
        rows = tuple(Entry(called(thing), str(many) if thing < GEAR or many > 1 else "", do=partial(self._choose, thing), thing=thing,
                           on=thing == self.chosen or thing in life.worn, ink=BAD if thing >= GEAR and broken(thing) else QUALITY[make_of(thing).quality],
                           part=1 - make_of(thing).wear / lasts(thing) if thing >= GEAR and make_of(thing).wear else -1.0)
                     for thing, many in held)
        about = self._about(self.chosen) if self.chosen else [Entry("Hold " + KEYS.spell("use") + " on what grows, and it ends up here.", ink=FAINT)]
        worn = [Entry(called(thing), do=partial(self._wear, thing, False), thing=thing) for thing in life.worn] or [Entry("Nothing", ink=FAINT)]
        worn += [Entry(""), Entry("What comes through", ink=GOLD)]
        for kind, (what, blow) in enumerate((("A blade", 15), ("A fireball", 48), ("Ice water", 48), ("A blast", 60))):
            left = mods.capped(life, INFINITE[kind], energy.lands(life, kind, blow * POINT)) / POINT
            worn += [Entry(what, f"{energy.said(energy.joules(kind, blow * POINT))}", size=15, part=left / blow),
                     Entry(f"{blow} becomes {left:.0f}" + (f", {energy.said(turned)} turned aside" if (turned := energy.guards(life, kind)[0]) else ""), ink=FAINT, size=13)]
        heavy, most = wagons.weight(life.bag), wagons.carries(life)
        return (Column(f"Bag  {len(held)} / {things.KINDS_MOST}, {heavy / 10:,.0f} of {most // 10} kg" + (f", {100 - wagons.burden(life)} % slower" if wagons.burden(life) < 100 else ""), 2.2, rows or (Entry("Empty", ink=FAINT),), 2), Column("Chosen", 1.1, tuple(about)),
                Column("Worn", 1.0, tuple(worn)))

    def _choose(self, thing: int) -> None:
        self.chosen = thing

    def _about(self, thing: int) -> list[Entry]:
        life, many = self.game.me.life, count(self.game.me.life.bag, thing)
        out = [Entry(called(thing), str(many), ink=GOLD, size=18, thing=thing)]
        family = family_of(thing)
        if thing >= GEAR and family != things.ORB:
            out += self._made(thing)
        if thing in needs.FOODS:
            food = needs.FOODS[thing]
            does = [f"{word} {much:+d}" for word, much in (("food", food.fed), ("water", food.watered), ("poison", food.toxin), ("warmth", food.chill)) if much]
            out += [Entry(", ".join(does).capitalize(), ink=FAINT, size=14), Entry("Drink" if not food.fed else "Eat", do=partial(self._eat, thing))]
        if thing in injuries.CURES:
            out.append(Entry("Stops a wound from bleeding." if thing == things.BANDAGE else "Sets a broken bone, or a sprained ankle. The worst first, one for each.", ink=FAINT, size=14))
            if any(getattr(life, each) for each in injuries.CURES[thing]):
                out.append(Entry("Use it", do=partial(self._tend, thing)))
        if thing in mods.REAGENTS:
            out.append(Entry("Draws " + ", ".join(DRAWS[tag] for tag in mods.REAGENTS[thing][0]) + ".", ink=GOLD, size=14))
            out.append(Entry("Throw it at gear, as many as you like, or beat runes with it: see Smithy.", ink=FAINT, size=13))
        if family == things.RUNE:
            out.append(Entry("Throw it at a piece, and it is in there, just like this.", ink=FAINT, size=13))
        if family == things.HAMMER:
            out.append(Entry("Infused, it beats runes at an anvil: see Smithy." if make_of(thing).mods else "Throw crystals at it, and it can beat runes: see Smithy.", ink=FAINT, size=14))
        if thing >= GEAR and family not in (things.RUNE, things.ORB):
            out.append(Entry("To the smithy", do=partial(self._to_smithy, thing), size=14))
        if thing in gems.BY_THING:
            out.append(Entry(gems.GEMS[gems.BY_THING[thing]].promise, ink=GOLD, size=14))
            out.append(Entry("Goes into magical gear with a free slot, beside a bench. What it does there shows once it is in, and is never quite the same.", ink=FAINT, size=13))
        if thing in charges.CHARGES:
            out.append(Entry(BOMBS[thing], ink=GOLD, size=14))
            out.append(Entry(f"Throw this one with {KEYS.spell('throw')}", do=partial(setattr, self.game, "bomb", thing), on=self.game.bomb == thing))
        if thing in things.LININGS:
            out.append(Entry("Work it into a piece of gear as you make it, or throw it at one in the smithy.", ink=GOLD, size=14))
        if which := lights.BY_THING.get(thing, 0):
            each, lasts_ = lights.LIGHTS[which - 1], lights.seconds(life, which)
            out.append(Entry(f"Burns {each.lasts // 60} minutes" + ("." if each.fuel == thing else f" for each {called(each.fuel).lower()} in your bag."), ink=GOLD, size=14))
            out.append(Entry("Lasts", f"{lasts_ // 3600} h {lasts_ % 3600 // 60} min" if lasts_ >= 3600 else f"{(lasts_ + 59) // 60} min" if lasts_ else "nothing to burn", ink=INK if lasts_ else FAINT))
            if lasts_:
                lit = life.light == which
                out.append(Entry("Put it out" if lit else "Light it", KEYS.spell("lantern"), do=partial(self.game.light_up, 0 if lit else which), on=lit))
        if thing in creatures.FLUIDS:
            out.append(Entry("What is left of a sprite. A cauldron makes something of it.", ink=GOLD, size=14))
        if family == things.ORB:
            out.append(Entry(f"Flies a blimp by itself, {orbs.RANGE.get(make_of(thing).quality, 0):,} km at most on one filling. See Map.", ink=GOLD, size=14))
        if thing in (things.BLIMP, things.ENGINE):
            out.append(Entry("Take off" if thing == things.BLIMP else "Get on", do=partial(self._ride, thing)))
        out += [Entry(each, ink=GOLD, size=14) for each in metals.says(thing)]
        if family in ARMOUR:
            out.append(Entry("Protects", f"{GUARD[family] * WORTH[tier_of(thing)] // 100}"))
            out.append(Entry("Take off" if thing in life.worn else "Wear", do=partial(self._wear, thing, thing not in life.worn)))
        elif family in things.WEAPONS:
            out.append(Entry("Does", f"{WORTH[tier_of(thing)]} % of bronze"))
            if family in mods.CRITICAL:
                out.append(Entry("Critical hits, by itself", f"{mods.by_itself(family, tier_of(thing)) / 1000:.2f} %"))
            if (cut := MELEE.get(family)):
                out.append(Entry("In a clean blow", energy.said(energy.joules(energy.FORCE, cut.damage * WORTH[tier_of(thing)] // 100))))
            out.append(Entry("Hold", do=partial(self._hold_this, thing), on=life.held == family and things.chosen(life, family) == thing))
        elif family in things.TOOLS:
            about = {things.AXE: "Fells trees.", things.PICK: "Breaks rock, ore and what shines in cave walls.", things.SHOVEL: "Digs soil. Under two metres it is rock, and wants a pick."}
            out.append(Entry(about[family] + " Used by itself, whenever it is the best you have.", ink=FAINT, size=14))
        elif family == things.SHIELD:
            out.append(Entry("On your arm whenever a hand is free. Hold right click.", ink=FAINT, size=14))
        elif thing in (things.RED, things.GREEN, things.BLUE):
            out.append(Entry("Fills all of your " + {things.RED: "health", things.GREEN: "stamina", things.BLUE: "mana"}[thing] + ".", ink=FAINT, size=14))
            out.append(Entry("Drink", do=partial(self._drink, thing)))
        elif thing in tonics.RAISES:
            out.append(Entry(f"+{tonics.MORE} to {' and '.join(tonics.RAISES[thing])} for {tonics.LASTS // 60} minutes. Only the last one you drank works.", ink=FAINT, size=14))
            out.append(Entry("Drink", do=partial(self._drink, thing)))
        into = [recipe for recipe in RECIPES if known(life, recipe) and any(each == thing for each, _ in recipe.of) and recipe.makes < GEAR]
        if into:
            out.append(Entry("Becomes " + ", ".join(called(recipe.makes).lower() for recipe in into), ink=FAINT, size=14))
        if thing in STUFF:
            out.append(Entry("Gear is made of it.", ink=FAINT, size=14))
        out += [Entry(""), Entry("Throw one away", do=partial(discard, self.game.me, thing, 1), ink=FAINT)]
        if many > 1:
            out.append(Entry("Throw all away", do=partial(discard, self.game.me, thing, many), ink=FAINT))
        return out

    def _made(self, thing: int) -> list[Entry]:
        """How worn a piece is, what is in it, and what could be."""
        life, made = self.game.me.life, make_of(thing)
        most, mine = lasts(thing), unworn(thing) in life.picked
        out = [Entry("Broken" if broken(thing) else "Lasts", f"{max(most - made.wear, 0)} / {most}", ink=BAD if broken(thing) else INK, part=max(1 - made.wear / most, 0.0))]
        if made.wear:
            station, stuff = mends_at(thing)
            out.append(Entry(f"Mend it with 1 {called(stuff).lower()}, at {'an' if station == 'anvil' else 'a'} {station}", do=partial(self._mend, thing), size=14,
                             ink=INK if station_near(self.game.me, station) and count(life.bag, stuff) else FAINT))
        if family_of(thing) in MELEE or family_of(thing) == things.BOW:
            out.append(Entry(blows.told(family_of(thing)), ink=FAINT, size=13))
        if says := wards.says(thing):
            out.append(Entry(says, ink=GOLD, size=14))
        for place, words in mods.does(thing):
            out.append(Entry(KEYS.told(words), ink=PLACED[place], size=14))
        for name, much in gems.does(thing):
            out.append(Entry(gems.EFFECTS[name].says.format(much), ink=MAGIC, size=14))
        for each in made.gems:
            if gems.GEMS[each.gem - 1].thing == things.DIAMOND:
                out.append(Entry("Lasts twice as long", ink=MAGIC, size=14))
        if gems.free(thing):
            out.append(Entry(f"{gems.free(thing)} of {made.slots} slots free", ink=GOLD, size=14))
            near = station_near(self.game.me, "bench")
            for which, gem in enumerate(gems.GEMS):
                if count(life.bag, gem.thing) and gems.could(which, thing):
                    out.append(Entry(f"Set {an(called(gem.thing).lower())}" + ("" if near else ", at a bench"), do=partial(self._inlay, thing, gem.thing), thing=gem.thing, ink=INK if near else FAINT))
        if sum(1 for each, _ in pairs(life.bag) if family_of(each) == family_of(thing)) > 1 and family_of(thing) not in ARMOUR:
            out.append(Entry("Use this one first", do=partial(prefer, self.game.me, thing), on=mine, size=14))
        return out

    def _mend(self, thing: int) -> None:
        if mend(self.game.me, thing):
            self.chosen = make_of(thing)._replace(wear=0).number
            self.game.sound.play("blocked", 0.6)
        else:
            self.game.sound.play("no", 0.4)

    def _inlay(self, thing: int, gem: int) -> None:
        self.game.sound.play("offer" if inlay(self.game.me, thing, gem) else "no", 0.6)

    def _ride(self, thing: int) -> None:
        if (launch if thing == things.BLIMP else board)(self.game.me):
            self.game.sound.play("wield", 0.7)
            self.game.shut()

    def _wear(self, thing: int, on: bool) -> None:
        if wear(self.game.me, thing, on):
            self.game.sound.play("wield", 0.7)

    def _drink(self, thing: int) -> None:
        if drink(self.game.me, thing):
            self.game.sound.play("still", 0.6)

    # ---- the smithy

    def _to_smithy(self, thing: int) -> None:
        self.piece = thing
        self.show("Smithy")

    def _smithy(self) -> tuple[Column, ...]:
        """One page for both: throwing things at a piece, and beating runes."""
        me, life = self.game.me, self.game.me.life
        held = pairs(life.bag)
        gear = [thing for thing, _ in held if thing >= GEAR and family_of(thing) != things.RUNE]
        bars = [thing for thing in STUFF[2:] if count(life.bag, thing) >= runes.BARS]
        if self.piece not in (*gear, *bars):
            self.piece = next((thing for thing in gear if unworn(thing) == unworn(self.piece)), gear[0] if gear else 0)
        rune = 0 < self.piece < GEAR
        self.thrown = {thing: min(many, count(life.bag, thing)) for thing, many in self.thrown.items() if count(life.bag, thing) and (thing < GEAR or not rune and mods.rune_fits(thing, self.piece))}
        left = [Entry("Make a piece better", ink=GOLD)]
        left += [Entry(called(thing), do=partial(self._work_on, thing), on=thing == self.piece, thing=thing, ink=QUALITY[make_of(thing).quality]) for thing in gear]
        left += [Entry(""), Entry("Beat a rune", ink=GOLD)]
        left += [Entry(f"From {runes.BARS} {called(thing).lower()}s", do=partial(self._work_on, thing), on=thing == self.piece, thing=thing) for thing in bars] or [
            Entry("Bars of bronze or better", ink=FAINT, size=14)]

        what = [thing for thing, _ in held if thing in mods.REAGENTS or not rune and family_of(thing) == things.RUNE and mods.rune_fits(thing, self.piece)]
        what.sort(key=lambda thing: (thing < GEAR, thing not in (*mods.CRYSTALS, things.VOID_CRYSTAL), thing))
        middle = [Entry("At a click:  " + "  ".join(f"<{n}>" if n == self.by else str(n) for n in (1, 10, 100)), do=self._more, ink=FAINT)]
        middle += [Entry(called(thing), f"{self.thrown.get(thing, 0)} / {count(life.bag, thing)}", thing=thing, on=thing in self.thrown, do=partial(self._throw, thing)) for thing in what] or [
            Entry("Crystals. What falls at night leaves them now and then, and rabbits and slimes too.", ink=FAINT, size=14)]

        row = self._row()
        tags, much = mods.drawn(row)
        right: list[Entry] = []
        if rune:
            why = why_not_forge(me, self.piece, row)
            right = [Entry("A rune", ink=GOLD, size=18, thing=things.gear(things.RUNE, tier_of_bar(self.piece)))]
            right.append(Entry("The runes come round over the anvil. Click the one you want, and then only that one, ten times, faster and faster. The metal takes that very modifier, "
                               "from next to nothing up to nearly twice what the world makes. Every true strike is another chance at the better end.", ink=FAINT, size=13))
            singular = [kind for kind in mods.MODS if kind.struck and any(tag in tags for tag in kind.tags)]
            if singular:
                right += [Entry(f"In {runes.rarely(much) / 10:g} of 100 sheets one of these, which nothing else can make:", size=14)]
                right += [Entry(KEYS.told(mods.shown(kind, mods.worth(kind, mods.USUAL, things.UNIQUE))), ink=PLACED[kind.place], size=13) for kind in singular]
            can = [kind for kind in mods.MODS if kind.place in (mods.PREFIX, mods.SUFFIX) and any(tag in tags for tag in kind.tags)]
            right += [Entry(f"And up to {runes.OFFERED} of these will come:", size=14)] * bool(can) + [Entry(mods.shown(kind, mods.worth(kind, mods.USUAL, 0)), ink=PLACED[kind.place], size=13) for kind in can]
        elif self.piece:
            why = why_not_infuse(me, self.piece, row)
            right = [Entry(called(self.piece), ink=GOLD, size=18, thing=self.piece)]
            right += [Entry(KEYS.told(words), ink=PLACED[place], size=13) for place, words in mods.does(self.piece)]
            if much:
                rare, legend, _, mythic = mods.odds(much, able_at(life, "smithing"))
                right += [Entry(""), Entry("Chance of rare", f"{rare / 10:.0f}%", part=rare / 1000), Entry("Of legendary", f"{legend / 10:.0f}%", part=legend / 1000),
                          Entry("Of mythic", f"{mythic / 10:.1f}%", part=mythic / 1000), Entry("It never gets worse in quality. Where there is no room, the weakest modifier makes way for a better one.", ink=FAINT, size=13)]
        else:
            why = "nothing to work on"
        right += [Entry(""), Entry(f"Not yet: {why}.", ink=BAD, size=14) if why else Entry("Lay it on the anvil" if rune else "Throw it in", do=self._strike_it, ink=GOLD, size=18)]
        if self.thrown:
            right.append(Entry("Take it all back", do=self.thrown.clear, ink=FAINT, size=14))
        return (Column("On the anvil", 1.1, tuple(left)), Column("What to throw in", 1.2, tuple(middle)), Column("What comes of it", 1.3, tuple(right)))

    def _row(self) -> tuple[int, ...]:
        return tuple(part for each in sorted(self.thrown.items()) if each[1] for part in each)

    def _work_on(self, thing: int) -> None:
        self.piece = thing

    def _more(self) -> None:
        self.by = {1: 10, 10: 100}.get(self.by, 1)

    def _throw(self, thing: int) -> None:
        had, most = self.thrown.get(thing, 0), count(self.game.me.life.bag, thing)
        self.thrown[thing] = min(had + (1 if thing >= GEAR else self.by), most) if had < most else 0
        if not self.thrown[thing]:
            del self.thrown[thing]

    def _strike_it(self) -> None:
        me, row = self.game.me, self._row()
        if self.piece < GEAR:
            east, north, _ = self.game.level_look()
            if lay(me, self.piece, east, north, *row):
                self.game.sound.play("blocked", 0.8)
                self.thrown.clear()
                self.game.shut()
                self.game.say("The metal is hot", "Click the rune you want.")
                return
        elif infuse(me, self.piece, *row):
            self.game.sound.play("offer", 0.7)
            self.thrown.clear()
            return
        self.game.sound.play("no", 0.4)

    # ---- crafting

    def _craft(self) -> tuple[Column, ...]:
        me, life = self.game.me, self.game.me.life
        names = {"": "By hand", "campfire": "Campfire", "bench": "Bench", "tanning rack": "Tanning rack", "loom": "Loom", "furnace": "Furnace", "anvil": "Anvil", "cauldron": "Cauldron"}
        where = [Entry(names[each], "" if not each else "beside you" if station_near(me, each) else "", do=partial(self._stand, each), on=each == self.at)
                 for each in _STATIONS]
        where += [Entry(""), Entry("Recipes show themselves once you have held what they begin with.", ink=FAINT, size=13)]
        if self.at == "furnace":
            where += self._fire()
        if self.making:
            where += [Entry(f"Making {called(RECIPES[self.making[0]].makes).lower()}", str(len(self.making)), ink=GOOD), Entry("Stop", do=self.making.clear)]
        here = [(i, recipe, of_metal(recipe)) for i, recipe in enumerate(RECIPES) if recipe.at == self.at and known(life, recipe)]
        rows, metal = self._metals([each for *_, each in here]) if self.at in ("anvil", "bench") else ([], -1)
        for i, recipe, each_ in here:
            if metal in (-1, each_):
                can = not can_make(me, recipe)
                more = sum(each.makes == recipe.makes and each.at == recipe.at for each in RECIPES) > 1  # then say which
                rows.append(Entry(called(recipe.makes) + (f" from {called(recipe.of[0][0]).lower()}" if more else ""), f"x{recipe.many}" if recipe.many > 1 else "", ink=INK if can else FAINT, thing=recipe.makes,
                                  do=partial(self._pick, i), on=i == self.recipe))
        detail: list[Entry] = []
        if 0 <= self.recipe < len(RECIPES):
            recipe = RECIPES[self.recipe]
            detail = [Entry(called(recipe.makes), f"x{recipe.many}" if recipe.many > 1 else "", ink=GOLD, size=18, thing=recipe.makes)]
            detail += [Entry(called(thing), f"{count(life.bag, thing)} / {many}", ink=GOOD if count(life.bag, thing) >= many else BAD, thing=thing)
                       for thing, many in recipe.of]
            burning = oven.fire if recipe.heat and (oven := hearth(me)) is not None else 0
            if recipe.heat:
                detail.append(Entry("Fire", f"{burning} / {recipe.heat} s", ink=GOOD if burning >= recipe.heat else BAD))
            if recipe.level:
                detail.append(Entry(recipe.skill.capitalize(), f"{life.level(recipe.skill)} / {recipe.level}",
                                    ink=GOOD if life.level(recipe.skill) >= recipe.level else BAD))
            if recipe.makes >= GEAR:
                detail.append(Entry("Now and then a piece comes out magical, with one to three slots for gems. The better you know the craft, the more often.", ink=FAINT, size=13))
            if takes_a_lining(recipe.makes) and (hides := [each for each in things.LININGS if count(life.bag, each)]):
                detail.append(Entry("With a hide in it", ink=GOLD, size=15))
                detail += [Entry(called(each), str(count(life.bag, each)), thing=each, do=partial(setattr, self, "lining", 0 if each == self.lining else each), on=each == self.lining) for each in hides]
                if self.lining:
                    detail.append(Entry(f"{gems.LINED} more of a hundred turn out magical, and draw {DRAWS[mods.REAGENTS[self.lining][0][0]]}.", ink=FAINT, size=13))
            why = can_make(me, recipe)
            most = min(count(life.bag, thing) // many for thing, many in recipe.of)
            most = min(most, burning // recipe.heat) if recipe.heat else most
            detail.append(Entry(""))
            if why:
                detail.append(Entry(f"It takes {why}.", ink=BAD))
            else:
                detail += [Entry(f"Make {n}", do=partial(self._make, self.recipe, n)) for n in sorted({1, min(5, most), most})]
        return (Column("Where", 0.8, tuple(where)), Column(names[self.at], 2.0, tuple(rows) or (Entry("Nothing you know of yet.", ink=FAINT),), 2),
                Column("", 1.1, tuple(detail)))

    def _metals(self, every: list[int]) -> tuple[list[Entry], int]:
        """What is made here in many metals is shown one metal at a time: the choice of them, two beside each other, and which it is now."""
        metals = sorted(set(every), key=lambda each: (each != 0, each > 0, things.RANK[STUFF.index(each)] if each in STUFF else 0, each))
        if sum(each in STUFF for each in metals) < 2:
            return [], -1
        if self.metal not in metals:  # the best they have bars of, unless there is something without any metal to look at first
            held = [each for each in metals if each > 0 and count(self.game.me.life.bag, each)]
            self.metal = 0 if 0 in metals else held[-1] if held else metals[0]
        names = {0: "Everything else", WOODEN: "Wood", STONY: "Stone and leather"}
        out = [Entry(names.get(each) or called(each).removesuffix(" bar"), do=partial(self._sort, each), on=each == self.metal, thing=each if each > 0 else {WOODEN: things.PLANK, STONY: things.STONE}.get(each, things.BRICK)) for each in metals]
        gap = [Entry("")] * (len(out) % 2)
        return [*out, *gap, Entry(names.get(self.metal) or f"Of {called(self.metal).removesuffix(' bar').lower()}", ink=GOLD), Entry("")], self.metal

    def _sort(self, metal: int) -> None:
        self.metal, self.recipe = metal, -1
        self.board.fresh()

    def _fire(self) -> list[Entry]:
        """How long the furnace beside one still burns, and what there is to lay in it."""
        me = self.game.me
        oven = hearth(me)
        if oven is None:
            return []
        out = [Entry(""), Entry("The fire", burns_for(oven.fire), ink=GOLD, part=oven.fire / MOST_FIRE)]
        for thing, lasts_ in FUEL.items():
            held, fits = count(me.life.bag, thing), (MOST_FIRE - oven.fire) // lasts_
            if held:
                out.append(Entry(f"Lay in 1 {called(thing).lower()}", f"{lasts_} s, of {held}", thing=thing, do=partial(self._stoke, oven.number, thing, 1), ink=INK if fits else FAINT))
                if (many := min(held, fits)) > 1:
                    out.append(Entry(f"Lay in {many}", burns_for(many * lasts_), do=partial(self._stoke, oven.number, thing, many), size=14))
        if len(out) == 2:
            out.append(Entry("Wood burns in it, and charcoal and coal burn longer.", ink=FAINT, size=13))
        return out

    def _stoke(self, number: int, thing: int, many: int) -> None:
        self.game.sound.play("offer" if stoke(self.game.me, number, thing, many) else "no", 0.5)

    def _stand(self, at: str) -> None:
        self.at, self.recipe, self.metal = at, -1, -1
        self.board.fresh()

    def _pick(self, which: int) -> None:
        self.recipe = which

    def _make(self, which: int, many: int) -> None:
        self.making.extend([which] * min(many, 200))

    # ---- building

    def _build(self) -> tuple[Column, ...]:
        life = self.game.me.life
        groups: dict[str, list[Entry]] = {name: [] for name in ("To live with", "To carry with", "To keep others out", "To build with")}
        for i, piece in enumerate(PIECES):
            if piece.wild:
                continue
            group = ("To carry with" if piece.rolls else "To live with" if piece.station or piece.holds or piece.glow or piece.name == "bed"
                     else "To keep others out" if piece.opens or piece.skin.endswith("plate") else "To build with")
            groups[group].append(Entry(piece.name.capitalize(), ", ".join(f"{many} {called(thing).lower()}" for thing, many in piece.of), do=partial(self.game.plan, i),
                                       thing=piece.of[0][0], ink=INK if all(count(life.bag, thing) >= many for thing, many in piece.of) else FAINT))
        rows: list[Entry] = []
        for name, group_ in groups.items():  # two beside each other, and a heading over them
            rows += [Entry(name, ink=GOLD), Entry(""), *group_, *([Entry("")] if len(group_) % 2 else [])]
        spell = KEYS.spell
        how = [("Choose a piece", "It hangs before you as an outline. Click to put it down. The wheel lifts and lowers it, "
                f"{spell('turn')} turns it, right click or {spell('build')} stops."),
               ("It joins what is there", "Look at the edge of a floor and a wall stands on it, turned to fit. Look at the end of a wall and it goes on, at the top of one and a roof or a floor lies on it. "
                f"Outlines count too. {spell('snap')} lets go of that, and brings it back."),
               ("Think again", f"With a piece before you, {spell('unbuild')} takes away the golden outline you look at, however far off. Held, all of yours near by, once they have been red for two seconds. "
                "If something lies in one, step up to it, and you get that back."),
               ("Bring what it needs", f"Hold {spell('use')} on an outline. Anyone may help, a few planks at a time, and once it has everything it stands."),
               ("Mind what you leave", f"What lies in an outline can be taken by anyone, with {spell('take')}. So can what is in a chest."),
               ("Lock it", f"{spell('lock')} locks a piece with a row of five spirits. Whoever learns the row, or guesses it, has a key for good. "
                "Five wrong rows, and it stops listening to them for five minutes."),
               ("Take it down", f"{spell('unbuild')} takes your own work apart, and gives everything back. Someone else's has to be broken, and gives half.")]
        return (Column("Pieces", 2.0, tuple(rows), 2),
                Column("How it goes", 1.0, tuple(each for title, words in how for each in (Entry(title, ink=GOLD), Entry(words, ink=FAINT, size=14), Entry("", size=6)))))

    # ---- the map, and an orb to fly by it

    def _map(self) -> tuple[Column, ...]:
        me, life = self.game.me, self.game.me.life
        reach = REACHES[self.near]
        orb = orbs.set_in(life)
        marks = [(each.x, each.y, each.name, (214, 176, 96)) for each in self.game.starts]
        marks += [(work.x, work.y, "Your things", (230, 90, 70)) for work in wards.near_heaps(me, 1 << 50)]
        if life.bed_x or life.bed_y:
            marks.append((life.bed_x, life.bed_y, "Your bed", (120, 200, 130)))
        marks += [(lot.x, lot.y, "Your home" if lot.owner == me.mark else f"{lot.name}'s home", (120, 200, 130) if lot.lets(me.mark) else (150, 150, 160))
                  for lot in sorted(me.ground.lots.all.values(), key=lambda each: (each.owner == me.mark, each.lets(me.mark)))]
        if life.course:
            marks.append((life.goal_x, life.goal_y, "", (190, 120, 255)))
        marks.append((me.body.x, me.body.y, "You", (255, 255, 255)))
        view, *self.middle = around(self.game.ground.seed, me.body.x, me.body.y, reach, tuple(marks))
        shown = Column(f"{2 * reach // 1000:,} km across, north is up", 1.25, (Entry("", view=view, do=self._point, seen=hash((tuple(marks), reach))),))
        zoom = [Entry(f"{2 * each // 1000:,} km", do=partial(self._zoom, i), on=i == self.near, size=14) for i, each in enumerate(REACHES)]
        side: list[Entry] = [Entry("Navigation orb", ink=GOLD, size=17)]
        mine = [thing for thing, _ in pairs(life.bag) if orbs.fine(thing)]
        if not mine:
            side += [Entry("With an orb in it a blimp flies by itself, also while you are away. One is made at a bench, out of glass, copper, a sapphire and a spirit in its lamp.", ink=FAINT, size=14)]
        for thing in mine:
            side.append(Entry(called(thing), f"{orbs.RANGE[make_of(thing).quality]:,} km", thing=thing, do=partial(set_orb, me, 0 if thing == orb else thing), on=thing == orb, ink=QUALITY[make_of(thing).quality]))
        if orb:
            most, lamps = orbs.reach(orb), count(life.bag, things.SPIRIT_LAMP)
            hours = life.charge / (1000 * 1000 * STEPS_PER_M)
            side += [Entry(""), Entry("What it holds", f"{life.charge / STEPS_PER_M / 1000:,.0f} of {most // STEPS_PER_M // 1000:,} km", part=life.charge / most),
                     Entry("At full speed", f"{hours:.1f} h" if hours >= 1 else f"{hours * 60:.0f} min", ink=FAINT, size=14),
                     Entry("Let a spirit in", f"{lamps} in lamps", do=partial(charge, me), ink=INK if lamps and life.charge < most else FAINT)]
            if life.course:
                far = orbs.far_to(me.body.x, me.body.y, life.goal_x, life.goal_y)
                enough = life.charge >= far
                side += [Entry(""), Entry("On its way" if life.course == orbs.GOING else "There", f"{far / STEPS_PER_M / 1000:,.1f} km to go" if life.course == orbs.GOING else ""),
                         Entry("" if enough or life.course != orbs.GOING else "It does not hold enough to get there. It will wait where it runs dry.", ink=BAD, size=14), Entry("Go nowhere", do=partial(unbind, me))]
            else:
                side += [Entry(""), Entry("Click on the map to tell it where to go.", ink=GOLD, size=14)]
            if life.riding != rides_.IN_BLIMP:
                side.append(Entry("It does nothing until you are in your blimp.", ink=FAINT, size=14))
        return shown, Column("Closer or farther", 0.45, tuple(zoom)), Column("", 1.0, (*self._land(), *side))

    def _land(self) -> list[Entry]:
        """What there is to know of one's own land, and who else may do there as they like."""
        me = self.game.me
        lot = me.ground.lots.of(me.mark)
        if lot is None:
            return []
        east, north = apart(me.body.x, me.body.y, lot.x, lot.y)
        far = max(abs(east), abs(north)) / STEPS_PER_M
        way = " ".join(f"{abs(each) / STEPS_PER_M / 1000:.1f} km {name}" for each, name in ((north, "north" if north > 0 else "south"), (east, "east" if east > 0 else "west")) if abs(each) > 100 * STEPS_PER_M)
        out = [Entry("Your land", way or "You are at home", ink=GOLD, size=17),
               Entry("A square kilometre, and half a kilometre up and down. Nobody else can dig, build or take anything there, and no player can hurt another. What comes at night still comes."
                     if far < 2000 else "Nobody else can change anything there.", ink=FAINT, size=14)]
        known = {mark(who.name): who.name for who in self.game.link.known.values()}
        some = [*((each, known.get(each, "Somebody who is not here")) for each in lot.friends), *((each, name) for each, name in known.items() if each not in lot.friends and each != me.mark)]
        if some:
            out.append(Entry("Who may do there as you do", ink=GOLD, size=14))
            out += [Entry(name, "let in" if each in lot.friends else "", do=partial(welcome_in, me, each), on=each in lot.friends, size=14) for each, name in some[:20]]
        return [*out, Entry("")]

    def _zoom(self, near: int) -> None:
        self.near = near

    def _point(self) -> None:
        """A click on the map: there."""
        me, reach = self.game.me, REACHES[self.near] * STEPS_PER_M
        across, down = self.board.at
        x, y, _ = home(self.middle[0] + round((across - 0.5) * 2 * reach), self.middle[1] + round((0.5 - down) * 2 * reach))
        if bind(me, x, y):
            self.game.sound.play("sworn", 0.5)
        elif orbs.set_in(me.life):
            self.game.say("Too far for this orb", f"It goes {orbs.RANGE[make_of(me.life.orb).quality]:,} km at most, and that is {orbs.far_to(me.body.x, me.body.y, x, y) / STEPS_PER_M / 1000:,.0f}.")

    # ---- quests

    def _quests(self) -> tuple[Column, ...]:
        life = self.game.me.life
        now: list[Entry] = []
        for quest in waiting(life):
            weighs = wagons.weight(tuple(part for each in quest.brings for part in each)) / 10
            now += [Entry(quest.name, "done", ink=GOLD, size=17), *(Entry(called(thing), str(many), thing=thing, size=14) for thing, many in quest.brings),
                    Entry("Take it", f"{weighs:,.0f} kg", do=partial(self._claim, QUESTS.index(quest))), Entry("", size=6)]
        for quest in current(life, 99):
            now.append(Entry(quest.name, ink=GOLD, size=17))
            now += [Entry(self.game.hud.plain(step.text), f"{min(step.have(life), step.need)} / {step.need}", ink=GOOD if step.done(life) else INK, size=14,
                          part=min(step.have(life) / step.need, 1.0)) for step in quest.steps]
            if quest.brings and not life.survival:
                now.append(Entry("Brings " + ", ".join(f"{many} {called(thing).lower()}" for thing, many in quest.brings), ink=FAINT, size=13))
            now.append(Entry("", size=6))
        done = [Entry(quest.name, "done", ink=GOOD) for quest in QUESTS if quest.done(life)]
        return (Column("Now", 1.6, tuple(now) or (Entry("Nobody will tell you what to do here." if life.survival else "All done.", ink=FAINT),)),
                Column("Behind you", 1.0, tuple(done) or (Entry("Nothing yet", ink=FAINT),)))

    def _claim(self, which: int) -> None:
        if claim(self.game.me, which):
            self.game.sound.play("offer", 0.6)
        else:
            self.game.say("No room in your bag", "It waits here until there is.")

    # ---- looks

    def _looks(self) -> tuple[Column, ...]:
        life, style = self.game.me.life, self.style
        own = [round(a * 255) << 16 | round(b * 255) << 8 | round(c * 255) for a, b, c in self.game.body_colours()]
        now = [*style.colours, *own[len(style.colours):]]
        may = fresh(life) or self.game.me.admin
        who = [Entry("Title", ink=GOLD), Entry(style.title + ("_" if self.writing else "") or "Click, and type one", do=self._write, on=self.writing, size=17),
               Entry("Call yourself whatever fits you. No rule reads it, and you can change it whenever you like.", ink=FAINT, size=13),
               Entry(""), Entry("Species", ink=GOLD)]
        who += [Entry(each.name, do=partial(self._become, i) if may else None, on=i == life.species) for i, each in enumerate(SPECIES)]
        who.append(Entry(SPECIES[life.species].about, ink=FAINT, size=13))
        if not may:
            who.append(Entry("You have learned too much as you are to become another.", ink=FAINT, size=13))
        return (Column("You", 1.2, tuple(who)),
                Column("Sign", 0.8, tuple(Entry("", icon=name, do=partial(self._sign, name), on=name == style.icon) for name in ICONS), 3),
                Column("What to colour", 0.8, tuple(Entry(name, chip=now[i], do=partial(self._slot, i), on=i == self.slot) for i, name in enumerate(SLOTS))),
                Column("Colour", 1.0, (*(Entry("", chip=colour, do=partial(self._colour, colour)) for colour in COLOURS),), 4),
                Column("", 0.7, (Entry("As you were born", do=self._plain), Entry(f"{KEYS.spell('view')} shows you from outside.", ink=FAINT, size=13))))

    def _write(self) -> None:
        self.writing = not self.writing
        if not self.writing:
            self.tell()

    def _become(self, which: int) -> None:
        if become(self.game.me, which):
            self.game.sound.play("offer", 0.6)

    def _sign(self, name: str) -> None:
        self.style = replace(self.style, icon="" if name == self.style.icon else name)
        self.tell()

    def _slot(self, which: int) -> None:
        self.slot = which

    def _colour(self, colour: int) -> None:
        own = [round(a * 255) << 16 | round(b * 255) << 8 | round(c * 255) for a, b, c in self.game.body_colours()]
        colours = [*self.style.colours, *own[len(self.style.colours):]][:8]
        colours[self.slot] = colour
        self.style = replace(self.style, colours=tuple(colours))
        self.tell()

    def _plain(self) -> None:
        self.style = replace(self.style, colours=())
        self.tell()

    def tell(self) -> None:
        self.game.link.tell(self.style)
        keep_looks(self.style)
        self.game.cast.colours = self.style.colours

    # ---- settings and help

    def _settings(self) -> tuple[Column, ...]:
        rows = [Entry(about, "press a key" if name == self.wants_key else KEYS.spell(name), do=partial(self._ask, name), on=name == self.wants_key)
                for name, (about, _) in DOES.items() if self.game.me.admin or not about.startswith("Admin")]
        sound = self.game.sound
        sounds = [Entry("On" if sound.on else "Off", KEYS.spell("sound"), do=self._hush, on=sound.on)]
        if sound.both:
            sounds += [Entry("The HoaKit sounds", do=partial(sound.choose, False), on=not sound.own), Entry("Our own, simple ones", do=partial(sound.choose, True), on=sound.own)]
        if sound.most > 2:
            sounds += [Entry("All round, 7.1" if sound.most == 8 else "All round, 5.1", do=partial(sound.spread, False), on=not sound.two), Entry("Two speakers, or plain headphones", do=partial(sound.spread, True), on=sound.two)]
        still = self.game.still
        sounds += [Entry(""), Entry("A blow to the head", ink=GOLD, size=17), Entry("Sways the view", do=partial(self.game.keep_still, False), on=not still),
                   Entry("Darkens the edges instead", do=partial(self.game.keep_still, True), on=still)]
        riding = self.game.me.life.riding
        low = self.game.low_end
        measures = [Entry("Low-end mode", "on" if low else "off", do=partial(self.game.keep_low_end, not low), on=low),
                    Entry("Land beyond 12 km is coarser, and from 600 m on it is painted softer. There is less to work out and to draw.", ink=FAINT, size=13),
                    Entry("Get off first, then measure this computer" if riding else "Measure this computer", do=None if riding else self.game.gauge),
                    Entry("What slows the picture down here? It leaves out one thing after another, for about a minute, while you stand still. Find a safe spot. Nothing is sent anywhere.", ink=FAINT, size=13)]
        if self.game.measure.rows:
            measures.append(Entry("Show the last table", do=partial(self._go, MEASURED)))
        return (Column("Click one, then press its new key", 2.4, tuple(rows), 2),
                Column("The mouse", 1.0, (
                    Entry("Left click: hold back, swipe, let go. With a wand, a staff or a bow: hold to gather, let go to throw.", size=14),
                    Entry("Right click: the shield, while a hand is free for it.", size=14),
                    Entry("Wheel, or 1 to 0: what you hold.", size=14), Entry(""), Entry("Put all keys back", do=KEYS.reset),
                    Entry(""), Entry("Sound", ink=GOLD, size=17), *sounds, Entry(""), Entry("If it is slow", ink=GOLD, size=17), *measures)))

    def _measured(self) -> tuple[Column, ...]:
        """What each thing in the picture takes on this computer."""
        measure = self.game.measure
        cells = measure.cells()
        table = [Column(HEADS[n], share, tuple(Entry(line[n]) if n == 0 else Entry("", right=line[n]) for line in cells))
                 for n, share in ((0, 1.6), (1, 0.8), (2, 0.9), (3, 0.9), (4, 0.8), (6, 0.8))]  # how often it is drawn is only in what one copies: there is no room for it
        says = [Entry(measure.about[0], ink=GOLD), *(Entry(words, ink=FAINT, size=13) for words in (*measure.about[1:], "Rain and fog were drawn as hard as they get, for you alone."))]
        says += [Entry(""), Entry(self.copied or "Copy the table", do=self._copy, on=bool(self.copied)), Entry("Measure again", do=self.game.gauge)]  # above what may be long
        says += [Entry(""), *(Entry(words, size=14) for words in measure.told), Entry(""), *(Entry(words, ink=FAINT, size=13) for words in EXPLAINS)]
        return (*table, Column("", 2.2, tuple(says)))

    def _copy(self) -> None:
        self.copied = "Copied" if self.game.copy(self.game.measure.text()) else "Copy it from the box"

    def _hush(self) -> None:
        self.game.sound.on = not self.game.sound.on

    def _ask(self, name: str) -> None:
        self.wants_key = name

    def key(self, key: int) -> None:
        """A key pressed for an action that waits for one."""
        KEYS.change(self.wants_key, key)
        self.wants_key = ""

    def _help(self) -> tuple[Column, ...]:
        spell = KEYS.spell
        parts = [("Fight", f"Every weapon counters with {spell('counter')}: be up the moment the blow lands. Watch for the horn on the ring round the crosshair. "
                  "Everything else is stamina: a full swipe hits hardest and costs most."),
                 ("Recover", f"Nothing comes back by itself. Sit with {spell('meditate')} until it has. Stay longer, and the spirits come."),
                 ("Gather and make", f"Hold {spell('use')} on what grows. Trees want an axe, ore and boulders a pick, soil a shovel. {spell('craft')} shows what can be made. A bench, a furnace and an anvil are built like walls."),
                 ("Have a light", f"Cotton, jelly and a stick make a hand torch, and {spell('lantern')} lights it. Later there are lanterns, which burn jelly or ember crystals."),
                 ("Stay alive", f"{spell('condition')} shows food, water, breath, poison and warmth, and what is in the air. Drink from lakes, cook over a campfire, and do not stand in the steam."),
                 ("Get around", f"{spell('ride')} gets into a boat, onto an engine, into a blimp, or into a friend's. In a blimp jump rises and {spell('down')} sinks: another height has another wind, and high up it is fast. {spell('cruise')} holds course."),
                 ("Carry", f"Stone and wood are heavy. Build a wagon, fill it, and pull it with {spell('take')}. It comes aboard with you, too. Who carries more than half of what they can, and eats and drinks, grows stronger by the hour."),
                 ("Blow up", f"What a sprite leaves becomes a charge in a cauldron, and {spell('throw')} throws it. It goes off after two and a half seconds, and walls are no match for it. Be elsewhere."),
                 ("Fly far", f"With a navigation orb a blimp finds its own way, while you sleep too. Click where to on the {spell('map')} page."),
                 ("Build", f"{spell('build')} puts down outlines, which join what is there, and {spell('unbuild')} takes them away again. {spell('use')} brings them what they need."),
                 ("Pour", f"With a staff in hand, hold {spell('pour')}. Tide gives water, ember gives magma, which burns wood until its heat is spent and then is volcanic rock. Moss gives sap, which sets into wood."),
                 ("With others", f"{spell('talk')} to say something. Other players can hurt you, but not near home.")]
        leave = (Entry("Leave the game", do=self.game.leave, ink=GOLD), *(Entry(line, ink=GOOD if self._at_rest() else FAINT, size=13) for line in self._farewell()))
        return (Column("How to live here", 2.0, tuple(each for title, words in parts for each in (Entry(title, ink=GOLD, size=17), Entry(words), Entry("", size=6)))),
                Column("", 1.0, leave))

    # ---- a chest, and a lock

    def _here(self) -> Work | None:
        return self.game.ground.works.all.get(self.work)

    def _chest(self) -> tuple[Column, ...]:
        work, me = self._here(), self.game.me
        if work is None:
            return (Column("It is gone", 1.0, ()),)
        if work.kind == wards.PILE:
            life, tight = me.life, {thing: wards.steps(thing, work.look) for thing, _ in pairs(work.bag)}
            left = tuple(Entry(called(thing), str(many) if many > 1 else f"{tight[thing] * 0.375:.1f} s", thing=thing, do=partial(self._undo, thing), on=self.undoing[1] == thing,
                               ink=QUALITY[make_of(thing).quality], part=life.worked / tight[thing] if (life.task_x, life.task_z) == (work.number, thing) and life.worked else -1.0)
                         for thing, many in pairs(work.bag))
            about = (Entry("Click what to undo, and stay beside it. A coat takes longest, what is loose in the pockets is quick.", ink=FAINT, size=14),
                     Entry("All of it rots with the body, wood and leather within hours and metal within a day or two. What was made to last does not, and nothing mythic ever.", ink=FAINT, size=14))
            return (Column("On the body" if work.look else "In the heap", 1.6, left or (Entry("Nothing any more", ink=FAINT),), 2), Column("", 1.0, about))

        def rows(bag: things.Bag, way: int) -> tuple[Entry, ...]:
            return tuple(Entry(called(thing), str(many), thing=thing, do=partial(self._move, thing, many * way)) for thing, many in pairs(bag))
        return (Column("Yours. Click to put away", 1.0, rows(me.life.bag, 1), 2), Column(f"{len(work.bag) // 2} of {work.piece.slots} slots, {wagons.weight(work.bag) // 10:,} of {work.piece.bears:,} kg. Click to take" if work.piece.rolls else "In the chest. Click to take", 1.0, rows(work.bag, -1), 2))

    def _undo(self, thing: int) -> None:
        self.undoing = self.work, thing

    def _move(self, thing: int, many: int) -> None:
        work = self._here()
        if many > 0 and work is not None and work.piece.rolls:
            many = wagons.fits(work, thing, many)  # as much of it as goes in
        if many and keep(self.game.me, self.work, thing, many):
            self.game.sound.play("wield", 0.4)
        elif not many:
            self.game.say("It takes no more", passing=True)

    def _lock(self) -> tuple[Column, ...]:
        work, me = self._here(), self.game.me
        if work is None:
            return (Column("It is gone", 1.0, ()),)
        may = work.number in me.life.keys or (work.owner == me.mark and not work.locked)
        said = [Entry(SPIRITS[each].name, chip=_dye(each)) for each in self.code]
        said += [Entry("...", ink=FAINT)] * (LOCK - len(self.code))
        what = "Set a new row" if may and work.locked else "Lock it with a row" if may else "Say its row"
        todo = [Entry(what, do=self._say_it, ink=GOLD)] if len(self.code) == LOCK else [Entry(f"{LOCK - len(self.code)} more", ink=FAINT)]
        words = ("Tell the row only to people you trust: whoever knows it once has a key for good. A new row does not take keys back."
                 if may else "Five spirits, in the right order. After five wrong rows it stops listening to you for five minutes.")
        return (Column("Spirits", 1.0, tuple(Entry(kind.name, chip=_dye(i), do=partial(self._add, i)) for i, kind in enumerate(SPIRITS[:6]))),
                Column(f"{work.piece.name.capitalize()}, {'locked' if work.locked else 'open to all'}", 1.0, tuple([*said, Entry(""), *todo, Entry("Begin again", do=self.code.clear)])),
                Column("", 1.0, (Entry(words, ink=FAINT),)))

    def _add(self, which: int) -> None:
        if len(self.code) < LOCK:
            self.code.append(which)
            self.game.sound.play("spirit", 0.5, pitch=which * 2.0)

    def _say_it(self) -> None:
        me, work = self.game.me, self._here()
        if work is None:
            return
        if work.number in me.life.keys or not work.locked:
            if lock(me, work.number, *self.code):
                self.game.sound.play("sworn", 0.6)
                self.game.say("Locked", "Remember the row.", passing=True)
                self.show("")
        elif unlock(me, work.number, *self.code):
            self.game.sound.play("gather", 0.5)
            self.show("")
        self.code.clear()


def keep_looks(style: Style) -> None:
    """On our own machine, so that they come along to every server."""
    SAVES.mkdir(parents=True, exist_ok=True)
    (SAVES / "looks.json").write_text(json.dumps({"title": style.title, "icon": style.icon, "colours": style.colours}), encoding="utf-8")


def still(on: bool | None = None) -> bool:
    """Would they rather not have the view sway? Said once, it is kept."""
    return _said("still", on)


def low_end(on: bool | None = None) -> bool:
    """Is this a weak computer, by what they say? That is kept too."""
    return _said("low_end", on)


def _said(what: str, on: bool | None) -> bool:
    kept = SAVES / f"{what}.json"
    if on is not None:
        SAVES.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps(on), encoding="utf-8")
        return on
    try:
        return json.loads(kept.read_text(encoding="utf-8")) is True
    except (OSError, ValueError):
        return False


BOMBS: Final = {things.BLASTING: "Force, and a great deal of it. It digs, and breaks what people build.", things.FROST_BOMB: "Cold, all at once. Water is ice, and magma is rock.",
                things.THERMITE: "It burns where it lies, through metal above all.", things.STORM_JAR: "Lightning. It hurts less, and stuns."}
REACHES: Final = (8_000, 60_000, 600_000, 6_000_000)  # metres from the middle of the map to its edge
MAGIC: Final = (190, 160, 255, 255)
QUALITY: Final[tuple[Ink, ...]] = (INK, (160, 182, 255, 255), (250, 232, 120, 255), (250, 164, 84, 255), (120, 232, 156, 255), (255, 112, 104, 255))  # how names are written
KEYS_OF: Final = {**{which: str((which + 1) % 10) for which in range(10)}, things.WAR_HAMMER: "9 9"}


def _dye(kind: int) -> int:
    red, green, blue = (round(255 * min(max(part, 0.0), 1.0)) for part in SPIRITS[kind].skin)
    return red << 16 | green << 8 | blue


