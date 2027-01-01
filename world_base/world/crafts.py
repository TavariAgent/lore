"""What hands do that is not fighting: gather, craft, wear, build, and get into what others built.

Like every action these run on both sides (see confirm.py). What they change outside the player, a tree that is taken or a
piece that is built, is a deed: it is sealed with the rest, undone if it is refused, and told to everyone near.
"""

from dataclasses import replace
from math import isqrt
from typing import Final

from . import gems, grass, injuries, mods, ruins, runes, skills, things, tonics, totems, wagons, wards
from .blade import LOOK, is_look
from .bluffs import BEYOND
from .body import EYE, TICKS
from .combat import DAGGERS, EMBER_STAFF, GREATSWORD, SWORDS, MOSS_STAFF, TIDE_STAFF, Rite, use_up
from .confirm import Person, confirm
from .flow import FULL, MAGMA, SAP, WATER
from .life import ATTRIBUTES, POINT, SPECIES, Life
from .planet import apart, home
from .plants import CELL_BITS, CLIFFS, KINDS, Plant, girth
from .quests import QUESTS, waiting
from .ring import STEPS_PER_M
from .shapes import Dice
from .things import (AXE, Bag, FIBRE, BLUE, CRUCIBLE, FUEL, GEAR, GIVES, GREEN, HAMMER, HOLDS, LEATHER, MOLTEN, MOST_FIRE, PICK, RECIPES, RED, STUFF, Recipe, best, chosen, count, exchange, family_of, known, make_of,
                     pairs, rank_of, real, receive, tier_of, unworn, with_more, without, worth)
from .works import GHOST, GRID, LOCK, PIECES, Grant, Lot, Mark, Taken, Work, numbered, opened, settled

POURS: Final = {EMBER_STAFF: MAGMA, TIDE_STAFF: WATER, MOSS_STAFF: SAP}
POUR_MANA: Final = 4 * POINT
POUR_FAR: Final = 9 * STEPS_PER_M
POURED: Final = 4 * FULL  # half a cubic metre, from a bronze staff
ARMS: Final = 4 * STEPS_PER_M  # how far one can reach to work on something
BESIDE: Final = 4 * STEPS_PER_M  # how near a station has to be
FAR_PLAN: Final = 14 * STEPS_PER_M  # how far off an outline may be put down
STAIR_MANA: Final = 15 * POINT
STRIDE: Final = 11 * STEPS_PER_M // 20  # from one ghost step to the next, and how much it may rise
STEEP: Final = 7 * STEPS_PER_M // 20
MOST_THROWN: Final = 24  # kinds of things at once. Of each there may be any number
MOST_KEYS: Final = 400
FRIENDS: Final = 16  # that somebody lets onto their land
MOST_PLANS: Final = 240  # outlines waiting round one spot
MOST_GONE: Final = 16  # and as many go at once
_MINE: Final = {"axe": AXE, "pick": PICK}
EDGES: Final = (SWORDS, GREATSWORD, DAGGERS)  # what mows well
ANYWHERE: Final = 1 << 24  # places in one cell of 8 m: see plants.py and veins.py


def _reaches(who: Person, x: int, y: int, z: int, far: int = ARMS) -> bool:
    dx, dy = apart(who.body.x, who.body.y, x, y)
    return max(abs(dx), abs(dy)) <= far and abs(z - who.body.z) <= far + STEPS_PER_M


def _at_hand(who: Person, plant: Plant) -> bool:
    """Of a cliff one reaches the side, and not the middle. Its small blocks run on past their patch."""
    if KINDS[plant.kind].name not in CLIFFS:
        return _reaches(who, plant.x, plant.y, plant.z)
    half, (dx, dy) = girth(plant), apart(who.body.x, who.body.y, plant.x, plant.y)
    half += 0 if plant.stems else BEYOND[1]
    return max(abs(dx), abs(dy)) <= ARMS + half and abs(plant.z - who.body.z) <= ARMS + 3 * half


def _beside(who: Person, across: int, along: int, bits: int) -> bool:
    """Could something of this square be in their reach at all? This asks nothing of the land. Ore hangs up to twelve metres from the place it is named after."""
    try:
        dx, dy = apart(who.body.x, who.body.y, (across << bits) + (1 << bits - 1), (along << bits) + (1 << bits - 1))
    except KeyError:  # that is not on the planet
        return False
    return max(abs(dx), abs(dy)) <= ARMS + (1 << bits) + 12 * STEPS_PER_M


def _idle(who: Person) -> bool:
    return who.tick >= who.ready and not who.life.winded


def skill_for(plant: Plant) -> str:
    return {"axe": "woodcutting", "pick": "mining"}.get(KINDS[plant.kind].tool, "gathering")


def force(life: Life, plant: Plant) -> int:
    """How many blows of a bare hand one of theirs is worth here, in tenths. 0 if it does nothing at all."""
    kind = KINDS[plant.kind]
    tool = chosen(life, _MINE[kind.tool]) if kind.tool else 0
    rank = rank_of(tool) if tool else -1
    if rank + 1 < kind.needs:
        return 0
    return (10 + (0 if rank < 0 else 12 + 12 * rank)) * (20 + life.able(skill_for(plant)) + mods.of_tool(tool, f"{skill_for(plant)} level").flat) * (100 + toil(tool)) // 2000


def able_at(life: Life, skill: str) -> int:
    """How good they are at an anvil or a bench, with the hammer they would take."""
    return life.able(skill) + mods.of_tool(chosen(life, HAMMER), f"{skill} level").flat


def toil(tool: int) -> int:
    """How much faster the gems in a tool make it, in percent."""
    if not tool:
        return 0
    sums = mods.of_tool(tool, "toil")
    return (100 + sums.increased + sum(amount for name, amount in gems.does(tool) if name == "toil")) * sums.more // 100 - 100


@confirm
def gather(who: Person, across: int, along: int, place: int) -> bool:
    """Work on something that grew here, with the best tool there is for it, until it gives."""
    life = who.life
    if not _idle(who) or not 0 <= place < ANYWHERE or max(abs(across), abs(along)) > 1 << 40:
        return False
    if not _beside(who, across, along, CELL_BITS):  # or anybody could have us work out the far side of the planet, over and over
        return False
    plant = who.ground.plant(across, along, place)
    if plant is None or not who.ground.stands(plant) or not _at_hand(who, plant) or not may_change(who, plant.x, plant.y, plant.z):
        return False
    much = force(life, plant)
    if not much:
        return False
    name = across, along, place
    if (life.task_x, life.task_y, life.task_z) != name:
        life.task_x, life.task_y, life.task_z, life.worked = *name, 0
    life.worked += much
    life.sitting, life.cocked = 0, -1
    kind = KINDS[plant.kind]
    if kind.tool:
        life.spend(POINT // 2)
        use_up(who, chosen(life, _MINE[kind.tool]))
    who.ready = who.tick + TICKS * 3 // 8
    if life.worked >= kind.work * 10:
        life.task_x = life.task_y = life.task_z = life.worked = 0
        dice = Dice(across * 7919 + along * 31 + place + who.tick)
        lucky = 1 + (dice.roll(1, 100) <= mods.of_tool(chosen(life, _MINE[kind.tool]), "find").increased if kind.tool else 0)
        for thing, least, most in GIVES[kind.name]:
            receive(life, thing, dice.roll(least, most) * lucky)
        life.learn(skill_for(plant), (kind.work + 4) * POINT // 4)
        who.do(Taken(across, along, place))
    return True


def has_edge(life: Life) -> bool:
    """Something to shear with. In the tutorial there always is."""
    return not life.survival or any(best(life, family) >= 0 for family in (SWORDS, DAGGERS, AXE))


@confirm
def shear(who: Person, creature: int) -> bool:
    """Take the wool off a sheep. Whether it is near, and has any, only the server knows, and it hands it over."""
    if not _idle(who) or not 0 < creature < 1 << 40 or not has_edge(who.life):
        return False
    who.life.sitting, who.life.cocked = 0, -1
    who.ready = who.tick + TICKS
    who.rites.append(Rite("shear", 0, 0, 0, (creature, 0, 0)))
    return True


@confirm
def mow(who: Person, across: int, along: int) -> bool:
    """Cut the grass of one patch: by hand a few blades of it, with an edge most."""
    x, y = (across << grass.BITS) + STEPS_PER_M, (along << grass.BITS) + STEPS_PER_M
    if not _idle(who) or max(abs(across), abs(along)) > 1 << 40 or not _beside(who, across, along, grass.BITS) or not _reaches(who, x, y, who.ground.height(x, y)):
        return False
    if who.ground.grass(across, along) < grass.WAIST or not may_change(who, x, y, who.ground.height(x, y)):
        return False
    who.ready = who.tick + TICKS * 3 // 8
    who.life.sitting, who.life.cocked = 0, -1
    cut_grass(who, across, along)
    return True


def cut_grass(who: Person, across: int, along: int) -> None:
    edged = who.life.held in EDGES
    much = Dice(across * 7919 + along * 31 + who.tick).roll(1, 2) if edged else 1
    receive(who.life, FIBRE, much)
    who.life.learn("gathering", POINT // 2)
    who.do(Taken(across, along, grass.PLACE))


def station_near(who: Person, name: str) -> bool:
    return not name or any(work.stands and work.piece.station == name and _reaches(who, work.x, work.y, work.z, BESIDE)
                           for work in who.ground.works.near(who.body.x, who.body.y, BESIDE))


def hearth(who: Person, heat: int = 0) -> Work | None:
    """The furnace beside them that burns longest, if it still holds so much. On somebody else's land the fire is theirs, like all there is."""
    found = [work for work in who.ground.works.near(who.body.x, who.body.y, BESIDE)
             if work.stands and work.piece.stoked and _reaches(who, work.x, work.y, work.z, BESIDE) and (who.admin or barring(who, work) is None)]
    best_ = max(found, key=lambda work: (work.fire, -work.number), default=None)
    return best_ if best_ is not None and best_.fire >= heat else None


def burns_for(fire: int) -> str:
    """How long that is, in words."""
    return "cold" if not fire else f"burns for {fire} s" if fire < 120 else f"burns for {fire // 60} min"


@confirm
def stoke(who: Person, number: int, thing: int, many: int) -> bool:
    """Lay fuel in a furnace. It burns from then on, whether anybody uses it or not."""
    work = _find(who, number, BESIDE)
    if work is None or not work.stands or not work.piece.stoked or thing not in FUEL or many < 1 or work.fire + FUEL[thing] * many > MOST_FIRE or not _idle(who):
        return False
    left = with_more(who.life.bag, thing, -many)
    if left is None:
        return False
    who.life.bag = left
    who.do(Mark(number, replace(work, fire=work.fire + FUEL[thing] * many), work))
    who.ready = who.tick + TICKS // 4
    return True


def can_make(who: Person, recipe: Recipe) -> str:
    """Nothing if they can, else what is in the way."""
    life = who.life
    if life.level(recipe.skill) < recipe.level:
        return f"{recipe.skill} {recipe.level}"
    if not station_near(who, recipe.at):
        return f"{things.an(recipe.at)} beside you"
    if recipe.heat and hearth(who, recipe.heat) is None:
        return "more fire in the furnace"
    short = [things.called(thing) for thing, many in recipe.of if count(life.bag, thing) < many]
    return f"more {', '.join(short).lower()}" if short else ""


def takes_a_lining(thing: int) -> bool:
    return thing >= GEAR and family_of(thing) != things.ORB


@confirm
def craft(who: Person, which: int, lining: int = 0) -> bool:
    """Make one of something. A piece of gear may be lined with a hide from the poles."""
    if not 0 <= which < len(RECIPES) or not _idle(who) or lining and (lining not in things.LININGS or not takes_a_lining(RECIPES[which].makes)):
        return False
    recipe, life = RECIPES[which], who.life
    if not known(life, recipe) or can_make(who, recipe):
        return False
    paid = without(life.bag, (*recipe.of, (lining, 1)) if lining else recipe.of)
    fuller = with_more(paid, recipe.makes, recipe.many) if paid is not None else None
    if fuller is None:
        return False
    life.bag = fuller
    if recipe.heat and (oven := hearth(who, recipe.heat)) is not None:
        who.do(Mark(oven.number, replace(oven, fire=oven.fire - recipe.heat), oven))
    if recipe.makes < GEAR:
        life.found |= 1 << recipe.makes
    else:  # whether it comes out magical is not ours to say
        who.rites.append(Rite("forge", able_at(life, recipe.skill), lining, 0, (recipe.makes, 0, 0)))
    life.learn(recipe.skill, (4 + 3 * recipe.level + 2 * sum(many for _, many in recipe.of) + recipe.heat // 30) * POINT)
    life.sitting = 0
    who.ready = who.tick + TICKS // 4
    return True


@confirm
def wear(who: Person, thing: int, on: bool) -> bool:
    """Put a piece of armour on, or take it off."""
    life = who.life
    if not real(thing) or family_of(thing) not in things.ARMOUR:
        return False
    if bool(on) == (thing in life.worn) or (on and not count(life.bag, thing)):
        return False
    rest = [each for each in life.worn if family_of(each) != family_of(thing)]
    life.worn = tuple(sorted([*rest, thing] if on else rest))
    who.ready = max(who.ready, who.tick + TICKS // 2)
    return True


def mends_at(thing: int) -> tuple[str, int]:
    """Where a piece is mended, and what with."""
    if things.is_cloth(thing):
        return "loom", things.CLOTH
    leather = tier_of(thing) == 1 and family_of(thing) in things.ARMOUR
    return "bench" if tier_of(thing) < 2 else "anvil", LEATHER if leather else STUFF[tier_of(thing)]


@confirm
def mend(who: Person, thing: int) -> bool:
    """Make a worn piece as good as new, with one more of what it is made of."""
    life = who.life
    if not real(thing) or thing < GEAR or not make_of(thing).wear or not count(life.bag, thing) or not _idle(who):
        return False
    station, stuff = mends_at(thing)
    paid = with_more(life.bag, stuff, -1) if station_near(who, station) else None
    if paid is None:
        return False
    life.bag = paid
    exchange(life, thing, make_of(thing)._replace(wear=0).number)
    life.learn("smithing" if tier_of(thing) > 1 else "crafting", 6 * POINT)
    who.ready = who.tick + TICKS // 2
    return True


@confirm
def inlay(who: Person, thing: int, gem: int) -> bool:
    """Set a gem into a free slot, beside a bench. What it turns out to do there shows a moment later."""
    life, which = who.life, gems.BY_THING.get(gem, -1)
    if which < 0 or not real(thing) or thing < GEAR or not count(life.bag, thing) or not _idle(who) or not station_near(who, "bench"):
        return False
    if not gems.free(thing) or not gems.could(which, thing):
        return False
    paid = with_more(life.bag, gem, -1)
    if paid is None:
        return False
    life.bag = paid
    life.learn("crafting", 20 * POINT)
    who.rites.append(Rite("inlay", which, 0, 0, (unworn(thing), 0, 0)))
    who.ready = who.tick + TICKS * 3 // 2  # by then it has settled, so no second one gets in its way
    return True


def why_not_infuse(who: Person, thing: int, row: tuple[int, ...]) -> str:
    """What is in the way of throwing all that at a piece, or nothing."""
    life = who.life
    if not real(thing) or thing < GEAR or family_of(thing) in (things.RUNE, things.ORB) or not count(life.bag, thing):
        return "nothing to work on"
    station = mends_at(thing)[0]
    if not station_near(who, station):
        return f"no {station} beside you"
    if len(row) % 2 or not 0 < len(row) <= 2 * MOST_THROWN or len(set(row[::2])) * 2 != len(row) or any(many < 1 for many in row[1::2]):
        return "nothing thrown in"
    for each, many in zip(row[::2], row[1::2], strict=True):
        if each not in mods.REAGENTS and not (family_of(each) == things.RUNE and mods.rune_fits(each, thing)):
            return f"{things.called(each).lower()} does nothing here"
        if count(life.bag, each) < many:
            return f"not enough {things.called(each).lower()}"
    unique = [each for each in row[::2] if family_of(each) == things.RUNE and mods.MODS[make_of(each).mods[0].which - 1].place == mods.SINGULAR]
    if len(unique) > 1 or any(row[2 * i + 1] > 1 for i, each in enumerate(row[::2]) if each in unique):
        return "one unique rune at a time"
    if unique and mods.crowded(unique[0], thing):
        return "something unique is in it already, and would not make way"
    tags = mods.drawn(row)[0]
    if tags and not any(family_of(thing) in kind.fits and any(tag in tags for tag in kind.tags) for kind in mods.MODS):
        return "nothing in it that such a piece could take"
    return ""


@confirm
def infuse(who: Person, thing: int, *row: int) -> bool:
    """Throw crystals, runes and whatever else has something in it at a piece of gear, as many as one likes. What comes of it shows a moment later."""
    life = who.life
    if not _idle(who) or why_not_infuse(who, thing, row):
        return False
    paid = without(life.bag, tuple(zip(row[::2], row[1::2], strict=True)))
    if paid is None:
        return False
    life.bag = paid
    life.learn("smithing", min(20 + mods.drawn(row)[1], 2000) * POINT // 2)
    who.rites.append(Rite("infuse", able_at(life, "smithing"), 0, 0, (unworn(thing), 0, 0), row))
    who.ready = who.tick + TICKS * 3 // 2
    return True


def why_not_forge(who: Person, bar: int, row: tuple[int, ...]) -> str:
    """And of beating a rune."""
    life = who.life
    if life.sheet:
        return "there is a sheet on the anvil already"
    if not station_near(who, "anvil"):
        return "no anvil beside you"
    if not runes.hammer_of(life):
        return "no infused hammer. Throw crystals at a blacksmith's hammer first"
    if bar not in STUFF[2:] or count(life.bag, bar) < runes.BARS:
        return f"it takes {runes.BARS} bars of a metal"
    if len(row) % 2 or len(row) > 2 * MOST_THROWN or len(set(row[::2])) * 2 != len(row) or any(
            each not in mods.REAGENTS or many < 1 or count(life.bag, each) < many for each, many in zip(row[::2], row[1::2], strict=True)):
        return "only what draws a modifier belongs on it"
    if mods.drawn(row)[1] < runes.LEAST:
        return "too little on it: one crystal at least"
    return ""


@confirm
def lay(who: Person, bar: int, east: int, north: int, *row: int) -> bool:
    """Lay a sheet of metal on the anvil with crystals on it, and look at it that way."""
    life = who.life
    if not _idle(who) or not is_look((east, north, 0)) or why_not_forge(who, bar, row):
        return False
    paid = without(life.bag, ((bar, runes.BARS), *zip(row[::2], row[1::2], strict=True)))
    if paid is None:
        return False
    life.bag, life.brew, life.sheet = paid, row, STUFF.index(bar) + 1
    life.anvil_x, life.anvil_y, life.face_x, life.face_y = who.body.x, who.body.y, east, north
    life.sitting, life.cocked = 0, -1
    who.rites.append(Rite("sheet", 0))
    who.ready = who.tick + TICKS // 2
    return True


@confirm
def prefer(who: Person, thing: int) -> bool:
    """Use this piece before any other of its kind, or no longer."""
    life = who.life
    if not real(thing) or family_of(thing) < 0 or not count(life.bag, thing):
        return False
    rest = tuple(each for each in life.picked if family_of(each) != family_of(thing))
    life.picked = rest if unworn(thing) in life.picked else tuple(sorted((*rest, unworn(thing))))
    return True


@confirm
def drink(who: Person, thing: int) -> bool:
    """All of a bar at once, or nothing: a draught does not do halves. Or some skills for a while: see tonics.py."""
    life = who.life
    left = with_more(life.bag, thing, -1) if thing in (RED, GREEN, BLUE, *tonics.RAISES) and _idle(who) else None
    if left is None:
        return False
    if thing == RED:
        life.vigour = life.most_vigour
        injuries.mend(life, life.reels)  # and one level of a concussion
    elif thing == GREEN:
        life.stamina = life.most_stamina
    elif thing in tonics.RAISES:
        life.tonic, life.tonic_to = thing, life.lived + tonics.LASTS
    else:
        from .bars import MANA  # bars.py reads skills, which read lives
        life.mana = MANA.most(life)
    life.bag = left
    who.ready = who.tick + 2 * TICKS
    return True


@confirm
def discard(who: Person, thing: int, many: int) -> bool:
    life = who.life
    left = with_more(life.bag, thing, -many) if 0 < many else None
    if left is None:
        return False
    life.bag = left
    life.worn = tuple(each for each in life.worn if count(left, each))
    return True


def allowed(who: Person, work: Work) -> bool:
    return not work.locked or work.number in who.life.keys


def _find(who: Person, number: int, far: int = ARMS) -> Work | None:
    work = who.ground.works.all.get(number)
    return work if work and not work.aboard and _reaches(who, work.x, work.y, work.z, far) and (who.admin or barring(who, work) is None) else None


def barring(who: Person, work: Work) -> Lot | None:
    """Whose land keeps this player's hands off a piece, if anybody's does. What somebody lost there, and what a beast left, is nobody's who lives there."""
    lot = who.ground.lots.bars(who.mark, work.x, work.y, work.z) if who.ground.lots.all else None
    return None if lot is None or work.kind == wards.PILE and not lot.lets(work.owner) else lot


@confirm
def outline(who: Person, kind: int, x: int, y: int, z: int, turn: int) -> bool:
    """Put down the outline of a piece. It costs nothing, and does nothing yet."""
    if not (0 <= kind < len(PIECES) and not PIECES[kind].wild and 0 <= turn < 4) or max(abs(x), abs(y), abs(z)) > 1 << 48 or not _idle(who):
        return False
    if (x, y, z) != settled(x, y, z) or home(x, y)[:2] != (x, y) or not _reaches(who, x, y, z, FAR_PLAN):
        return False
    number = numbered(kind, x, y, z, turn)
    if number in who.ground.works.all or not held_up(who, x, y, z) or not may_build(who, x, y):
        return False
    if crowded(who, x, y):
        return False  # plans are free, so there has to be an end to them
    who.do(Mark(number, Work(number, kind, x, y, z, turn, who.mark), None))
    who.ready = who.tick + TICKS // 8
    return True


def crowded(who: Person, x: int, y: int) -> bool:
    """Are there as many outlines round here as there may be?"""
    return sum(not each.stands for each in who.ground.works.near(x, y, 24 * STEPS_PER_M)) >= MOST_PLANS


def may_build(who: Person, x: int, y: int) -> bool:
    """Not on everyone's ground, nor on what is kept for homes unless it is one's own, nor where a ruin will stand."""
    return who.admin or not (who.ground.shared(x, y) or _not_mine(who, x, y)) and ruins.site(who.ground.seed, x, y) is None


def may_change(who: Person, x: int, y: int, z: int) -> bool:
    """May they take what is here? Not on somebody else's land."""
    return who.admin or not who.ground.lots.all or who.ground.lots.bars(who.mark, x, y, z) is None


def _not_mine(who: Person, x: int, y: int) -> bool:
    """Is this kept for homes, and neither ours nor of anybody who lets us in?"""
    lots = who.ground.lots
    return lots.kept(x, y) and ((lot := lots.at(x, y)) is None or not lot.lets(who.mark))


def why_not_here(who: Person, x: int, y: int) -> str:
    """What keeps this player from building or digging here, or nothing."""
    if who.admin:
        return ""
    if who.ground.shared(x, y):
        return "This ground is everyone's. Go a little further out"
    if (lot := who.ground.lots.bars(who.mark, x, y)) is not None:
        return f"This is {lot.name}'s land"
    return ""


def why_not_built(who: Person, x: int, y: int) -> str:
    """The same for building alone."""
    if why := why_not_here(who, x, y):
        return why
    if not who.admin and _not_mine(who, x, y):
        return "This land is kept for homes. Build on your own, or out in the wilds"
    return "" if may_build(who, x, y) else "This ground is kept for a ruin. Build a little further out"


@confirm
def welcome_in(who: Person, friend: int) -> bool:
    """Let somebody do on one's land what one may do there oneself, or no longer."""
    lot = who.ground.lots.of(who.mark)
    if lot is None or not 0 < friend < 1 << 48 or friend == who.mark or friend not in lot.friends and len(lot.friends) >= FRIENDS:
        return False
    friends = tuple(each for each in lot.friends if each != friend) if friend in lot.friends else (*lot.friends, friend)
    who.do(Grant(replace(lot, friends=friends), lot))
    return True


def held_up(who: Person, x: int, y: int, z: int) -> bool:
    """Does it touch the ground, or another piece? Nothing is built on air."""
    ground = who.ground
    if z <= ground.footing(x, y, z + 2 * STEPS_PER_M) + 2 * STEPS_PER_M:
        return True
    return any(abs(z - each.z) <= 4 * STEPS_PER_M for each in ground.works.near(x, y, 2 * STEPS_PER_M))


def as_near_as_plans(who: Person, work: Work) -> bool:
    """Is it no farther off than an outline may be put down?"""
    return _reaches(who, work.x, work.y, work.z, FAR_PLAN)


def why_not_unplan(who: Person, work: Work) -> str:
    """What is in the way of taking an outline away again, or nothing."""
    if work.stands or work.piece.wild:
        return "It stands already"
    if work.owner != who.mark and not who.admin:
        return "Somebody else put it down"
    if not allowed(who, work) and not who.admin:
        return "It is locked"
    if work.bag and not _reaches(who, work.x, work.y, work.z):
        return "Something lies in it. Step up to it"
    return "" if _with_all(who.life.bag, work.bag) is not None else "Your bag has no room for what lies in it"


def _with_all(bag: Bag, more: Bag) -> Bag | None:
    """A bag with all of another in it, or nothing if any of that does not fit."""
    for thing, many in pairs(more):
        fuller = with_more(bag, thing, many)
        if fuller is None:
            return None
        bag = fuller
    return bag


@confirm
def unplan(who: Person, *numbers: int) -> bool:
    """Take outlines away again, from as far off as one puts them down: all of these, or none. One's own, and anybody's for an admin.
    What was brought to one comes back to whoever takes it away. Nobody knows any more who brought it, so for that they have to stand
    beside it, as for everything else one takes. Else an owner could empty it from outside the house it is in."""
    life, gone = who.life, list[Work]()
    if not 0 < len(numbers) <= MOST_GONE or len(set(numbers)) != len(numbers) or not _idle(who):
        return False
    bag: Bag | None = life.bag
    for number in numbers:
        work = _find(who, number, FAR_PLAN)
        if work is None or bag is None or why_not_unplan(who, work):
            return False
        bag = _with_all(bag, work.bag)
        gone.append(work)
    if bag is None:
        return False  # it would not all fit, and nothing may be lost
    life.bag = bag
    for work in gone:
        for thing, _ in pairs(work.bag):
            life.found |= 1 << thing if thing < GEAR else 0
        who.do(Mark(work.number, None, work))
    who.ready = who.tick + TICKS // 8
    return True


@confirm
def bring(who: Person, number: int) -> bool:
    """Give an outline what it lacks, as far as one's bag goes. Anyone may. It teaches whoever brings the last of it, once, and by what the piece costs."""
    work, life = _find(who, number), who.life
    if work is None or work.stands or not _idle(who):
        return False
    bag, given = life.bag, work.bag
    for thing, lacks in work.lacks():
        many = min(lacks, count(bag, thing))
        if many:
            less, more = with_more(bag, thing, -many), with_more(given, thing, many)
            assert less is not None and more is not None  # there are that many, and a piece holds few
            bag, given = less, more
    if given == work.bag:
        return False
    life.bag = bag
    now = replace(work, bag=given)
    if not now.lacks():
        now = replace(now, bag=without(given, work.piece.of) or (), stands=True, open=bool(work.piece.rolls))  # what lay there besides stays in it. A wagon is in nobody's way
    if now.stands:  # not before: what lies in an outline can be taken out and brought again
        life.learn("building", sum(many for _, many in work.piece.of) * POINT)
    who.do(Mark(number, now, work))
    who.ready = who.tick + TICKS // 4
    return True


@confirm
def rob(who: Person, number: int) -> bool:
    """Take what lies in an outline, whoever brought it, unless it is locked."""
    work = _find(who, number)
    if work is None or work.stands or not work.bag or not allowed(who, work) or not _idle(who):
        return False
    for thing, many in pairs(work.bag):
        receive(who.life, thing, many)
    who.do(Mark(number, replace(work, bag=()), work))
    who.ready = who.tick + TICKS
    return True


@confirm
def use(who: Person, number: int) -> bool:
    """Open or shut a door, or make a bed one's own."""
    work = _find(who, number)
    if work is None or not work.stands or not allowed(who, work):
        return False
    if work.piece.opens:
        who.do(Mark(number, opened(work), work))
    elif work.piece.name == "bed":
        life = who.life
        life.bed_x, life.bed_y, life.bed_z = work.x, work.y, work.z + STEPS_PER_M // 2
    else:
        return False
    who.ready = max(who.ready, who.tick + TICKS // 4)
    return True


@confirm
def keep(who: Person, number: int, thing: int, many: int) -> bool:
    """Put things in a chest, or take them out if `many` is below nothing."""
    work, life = _find(who, number), who.life
    if work is None or not work.stands or not work.piece.holds or work.piece.wild or not allowed(who, work) or not many or not real(thing) or not wagons.room(work, thing, many):
        return False
    mine, theirs = with_more(life.bag, thing, -many), with_more(work.bag, thing, many)
    if mine is None or theirs is None:
        return False
    life.bag = mine
    life.worn = tuple(each for each in life.worn if count(mine, each))
    who.do(Mark(number, replace(work, bag=theirs), work))
    return True


@confirm
def strip(who: Person, number: int, thing: int) -> bool:
    """Undo one thing on a body, or whatever comes first with 0. It takes a while, and longer for what sits tight. Nothing is ever anyone's alone."""
    work, life = _find(who, number), who.life
    if work is None or not (work.piece.wild and work.piece.holds) or not work.bag or not _idle(who):
        return False
    thing = thing or work.bag[0]
    many = count(work.bag, thing)
    if not many:
        return False
    if (life.task_x, life.task_y, life.task_z) != (number, -1, thing):
        life.task_x, life.task_y, life.task_z, life.worked = number, -1, thing, 0
    life.sitting, life.cocked = 0, -1
    who.ready = who.tick + TICKS * 3 // 8
    if life.worked + 1 < wards.steps(thing, work.look):
        life.worked += 1
        return True
    got = receive(life, thing, many)
    if not got:
        return False
    life.task_x = life.task_y = life.task_z = life.worked = 0
    left = with_more(work.bag, thing, -got) or ()
    who.do(Mark(number, replace(work, bag=left) if left or work.look else None, work))
    return True


def unmoved(who: Person, number: int, thing: int) -> str:
    """If `strip` did nothing now, why, in words. Nothing if there is no need to say it."""
    work = who.ground.works.all.get(number)
    if work is None or not work.bag or who.tick < who.ready:
        return ""
    if who.life.winded:
        return "You are out of breath"
    if _find(who, number) is None:
        return "That is too far away"
    return "Your bag is full" if count(work.bag, thing or work.bag[0]) else ""


@confirm
def drag(who: Person, number: int) -> bool:
    """Take hold of a body or a wagon, or let go of it with 0."""
    life = who.life
    if not number:
        held, life.dragging = life.dragging, 0
        return bool(held)
    work = _find(who, number, 3 * STEPS_PER_M)
    if work is None or not (work.kind == wards.PILE and work.look or wagons.can_pull(who, work)) or life.dragging or life.riding or not _idle(who):
        return False
    life.dragging, life.sitting, life.cocked = number, 0, -1
    return True


@confirm
def raise_totem(who: Person, which: int, east: int, north: int) -> bool:
    """Set one up, a step and a half ahead. The one they had is gone."""
    life, body = who.life, who.body
    if which not in totems.TOTEMS or not _idle(who) or life.riding or not is_look((east, north, 0)) or life.mana < totems.MANA or not skills.awake(life, skills.WISDOM):
        return False
    far = max(isqrt(east * east + north * north), LOOK // 8)
    x, y, _ = home(body.x + east * 3 * STEPS_PER_M // (2 * far), body.y + north * 3 * STEPS_PER_M // (2 * far))
    z = who.ground.footing(x, y, body.z + STEPS_PER_M // 2)
    if abs(z - body.z) > 2 * STEPS_PER_M or who.ground.solid(x, y, z + STEPS_PER_M) or why_not_here(who, x, y):
        return False
    number, had = numbered(which, x, y, z, who.tick), who.ground.works.all.get(life.totem)
    if number in who.ground.works.all:
        return False
    if had is not None and had.owner == who.mark:
        who.do(Mark(had.number, None, had))
    who.do(Mark(number, Work(number, which, x, y, z, int(abs(east) > abs(north)), who.mark, stands=True, poured=True), None))
    life.totem = number
    life.spend_magic(mods.saved(life, totems.MANA))
    life.learn("magics", totems.MANA // 2)
    life.sitting, life.cocked = 0, -1
    who.ready = who.tick + TICKS // 2
    return True


@confirm
def ghost_stairs(who: Person, east: int, north: int, up: int) -> bool:
    """What some staves can do: steps out of nothing, the way one looks, up, down or straight across."""
    life, body = who.life, who.body
    many = mods.unique(life, "ghost stairs")
    if not many or not _idle(who) or not is_look((east, north, up)) or life.mana < STAIR_MANA:
        return False
    flat = max(isqrt(east * east + north * north), LOOK // 8)
    rise = max(min(up * STRIDE // flat, STEEP), -STEEP)
    turn, made = int(abs(east) > abs(north)), 0
    for i in range(1, min(many, 40) + 1):
        x, y, _ = home(body.x + east * (i * STRIDE + STEPS_PER_M // 4) // flat, body.y + north * (i * STRIDE + STEPS_PER_M // 4) // flat)
        z = body.z + rise * i - STEPS_PER_M // 8
        if who.ground.solid(x, y, z + STEPS_PER_M // 4):  # it ends at a wall, and begins above a slope
            if made:
                break
            continue
        number = numbered(GHOST, x, y, z, turn)
        if number not in who.ground.works.all:
            who.do(Mark(number, Work(number, GHOST, x, y, z, turn, who.mark, stands=True, poured=True), None))
            made += 1
    if not made:
        return False
    life.spend_magic(mods.saved(life, STAIR_MANA))
    life.learn("magics", STAIR_MANA // 2)
    use_up(who, chosen(life, life.held))
    life.sitting = 0
    who.ready = who.tick + TICKS
    return True


def _code(spirits: tuple[int, ...]) -> int:
    """A row of spirits as one number, or -1."""
    if len(spirits) != LOCK or not all(0 <= each < 6 for each in spirits):
        return -1
    number = 0
    for each in spirits:
        number = number * 6 + each
    return number


@confirm
def lock(who: Person, number: int, *spirits: int) -> bool:
    """Lock a piece with a row of spirits. Only whoever built it can, or whoever has its key."""
    work, code, life = _find(who, number), _code(spirits), who.life
    if work is None or code < 0 or not (work.owner == who.mark or number in life.keys) or not allowed(who, work):
        return False
    life.keys = (*(each for each in life.keys if each != number), number)[-MOST_KEYS:]
    who.rites.append(Rite("lock", number, code))
    if not work.locked:
        who.do(Mark(number, replace(work, locked=True), work))
    return True


@confirm
def unlock(who: Person, number: int, *spirits: int) -> bool:
    """Say a row of spirits to a lock. Whether it was right only the server knows, and it takes its time."""
    work, code = _find(who, number), _code(spirits)
    if work is None or code < 0 or not work.locked or number in who.life.keys or not _idle(who):
        return False
    who.rites.append(Rite("unlock", number, code))
    who.ready = who.tick + 2 * TICKS
    return True


@confirm
def batter(who: Person, number: int) -> bool:
    """Strike a piece. An outline goes at once if one may take from it; what stands has to be broken, by whoever wants it gone.
    A piece's builder takes it apart without breaking it, and gets back all that went into it, which for a poured block is nothing."""
    work, life = _find(who, number), who.life
    if work is None or not _idle(who) or (work.piece.wild and work.piece.holds):
        return False
    own = work.owner == who.mark and allowed(who, work)
    if not work.stands and not (own or allowed(who, work)):
        return False
    tool = max(chosen(life, AXE), chosen(life, PICK), key=lambda each: rank_of(each) if each else -1)
    hurt = work.hurt + who.ground.withstood(work, 10 + 6 * (rank_of(tool) + 1 if tool else 0))
    if work.stands and not own and hurt < work.piece.hale * 10:
        life.spend(POINT // 2)
        use_up(who, tool)
        who.do(Mark(number, replace(work, hurt=hurt), work))
        who.ready = who.tick + TICKS * 3 // 8
        return True
    left = [*pairs(work.bag), *((thing, many if own else many // 2) for thing, many in (work.piece.of if work.stands and not work.poured else ()))]
    for thing, many in left:
        if many:
            receive(life, thing, many)
    who.do(Mark(number, None, work))
    who.ready = who.tick + TICKS // 4
    return True


@confirm
def pour(who: Person, east: int, north: int, up: int) -> bool:
    """Let a staff give what it is made of: magma, water, or sap that sets into wood. What becomes of it only the server knows."""
    life, kind = who.life, POURS.get(who.life.held, 0)
    if not kind or not _idle(who) or not is_look((east, north, up)) or life.mana < POUR_MANA:
        return False
    x, y, z = who.body.x, who.body.y, who.body.z + EYE
    for far in range(STEPS_PER_M, POUR_FAR, STEPS_PER_M // 4):
        nx, ny, nz = who.body.x + east * far // LOOK, who.body.y + north * far // LOOK, who.body.z + EYE + up * far // LOOK
        if who.ground.solid(nx, ny, nz):
            break
        x, y, z = nx, ny, nz
    if not who.admin and (who.ground.shared(x, y) or _not_mine(who, x, y)):
        return False
    life.spend_magic(POUR_MANA)
    life.learn("magics", POUR_MANA // 2)
    life.sitting, life.cocked = 0, -1
    who.rites.append(Rite("pour", POURED * worth(life, life.held) // 100, kind, 0, (x, y, z)))
    who.ready = who.tick + TICKS // 4
    return True


@confirm
def scoop(who: Person, x: int, y: int, z: int) -> bool:
    """Take a cell's fill of magma into a crucible. Whether there is that much, only the server knows."""
    bag = who.life.bag
    if not _idle(who) or max(abs(x), abs(y), abs(z)) > 1 << 48 or not _reaches(who, x, y, z) or not may_change(who, x, y, z):
        return False
    if count(bag, MOLTEN) >= HOLDS * count(bag, CRUCIBLE):
        return False
    who.rites.append(Rite("scoop", 0, MOLTEN, 0, (x, y, z)))
    who.life.sitting = 0
    who.ready = who.tick + TICKS // 2
    return True


@confirm
def become(who: Person, species: int) -> bool:
    """Be of another kind, while there is hardly anything to one yet."""
    if not 0 <= species < len(SPECIES) or not (fresh(who.life) or who.admin):
        return False
    who.life.species = species
    who.life.heal_fully()
    return True


def fresh(life: Life) -> bool:
    return max(life.level(name) for name in ATTRIBUTES) <= 1


@confirm
def claim(who: Person, which: int) -> bool:
    """Take what a finished quest brings, all of it or nothing. It waits for as long as it has to."""
    life = who.life
    if not 0 <= which < len(QUESTS) or QUESTS[which] not in waiting(life):
        return False
    bag: Bag | None = life.bag
    for thing, many in QUESTS[which].brings:
        bag = with_more(bag, thing, many) if bag is not None else None
    if bag is None:
        return False
    life.claimed |= 1 << which
    for thing, many in QUESTS[which].brings:
        receive(life, thing, many)
    return True


__all__ = ["GRID", "become", "claim", "batter", "bring", "craft", "discard", "drink", "gather", "inlay", "welcome_in", "keep", "lock", "mend", "outline", "pour", "prefer", "rob", "scoop", "shear", "unlock", "unplan", "use", "wear"]
