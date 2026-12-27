"""The meditation game: a skill, and one that is better shared."""

import random

import pytest

from world_base.tests import test_combat
from world_base.tests.test_combat import HUMAN, STAND, Meadow, Tame
from world_base.tests.test_magic import mage, throw
from world_base.tests.test_pools import alive, beside, on_the_plain
from world_base.world import confirm, spirits
from world_base.world.actions import loom, sit, spirit_fire, still_water, to_hand, touch, wield
from world_base.world.bars import BARS, FOCUS, SPIRIT
from world_base.world.blade import LOOK, length
from world_base.world.combat import BEADS, SWORDS, WAND, Event
from world_base.world.guardians import pull
from world_base.world.kinds import PULLS, opposite
from world_base.world.life import KEPT, POINT, Life, born
from world_base.world.pools import FED, LONGEST
from world_base.world.ring import STEPS_PER_M as M
from world_base.world.store import Store


@pytest.fixture(autouse=True)
def tame(monkeypatch):
    monkeypatch.setattr(test_combat, "Wild", Tame)


def aim(way):
    long = length(way)
    return tuple(part * LOOK // long for part in way)


def rested(table, east=0, wise=True, **learned):
    """Someone with nothing to get back, sitting."""
    me, link = table.sit(east=east)
    for who in (me, table.guest(link).person):
        life = who.life
        if wise:
            life.stillness = 30 * 64
        for name, amount in learned.items():
            setattr(life, name, amount)
        for bar in BARS:
            if not bar.open and bar is not FOCUS:
                setattr(life, bar.field, bar.most(life))
    table.pass_time(me, ticks=16)
    assert sit(me, True, LOOK, 0)
    return me, link


class Lucky(random.Random):
    def random(self):
        return super().random() / 5000


class Luckless(random.Random):
    def random(self):
        return 0.999


def follow(table, me, count, *others, slow=10, which=0):
    """Touch that many of the kind being followed, each a little after it comes."""
    for _ in range(count):
        for _ in range(2000):
            ways = spirits.here(me.life, me.tick)
            if me.life.chain and me.tick % 4 == 0:
                loom(me, 0, 0, LOOK)  # the hand is up in the air, near none of them, and seen to be
            if ways and me.tick >= me.life.called + slow:
                break
            table.pass_time(me, *others, ticks=1)
        else:
            raise AssertionError("none came")
        assert touch(me, *aim(ways[which]))


def wait(table, me, ticks):
    """Let time pass with the hand up in the air, as the game does while a ring is there."""
    for _ in range(ticks):
        table.pass_time(me, ticks=1)
        if me.life.chain and me.tick % 4 == 0:
            loom(me, 0, 0, LOOK)


def honest(table, *links):
    assert all(link.refused == table.guest(link).refused == 0 and not table.guest(link).flags for link in links)


@pytest.mark.parametrize("lag", [0.0, 0.1])
def test_a_chain_gives_focus_spirit_and_practice(lag):
    table = Meadow(lag)
    me, link = rested(table)
    before = me.life.meditation
    follow(table, me, 6)
    life = me.life
    assert life.chain == life.best == life.touches == 6
    assert life.focus > 10 * POINT and life.spirit > 10 * POINT and life.meditation > before
    table.pass_time(me, ticks=64)
    theirs = table.guest(link).person.life
    assert (theirs.focus, theirs.best) == (life.focus, 6)
    honest(table, link)


def test_a_miss_is_nothing_and_waiting_too_long_ends_it():
    table = Meadow()
    me, link = rested(table)
    follow(table, me, 2)
    table.pass_time(me, ticks=spirits.BREATH + 2)
    way = aim(spirits.here(me.life, me.tick)[0])
    assert not touch(me, -way[0], -way[1], way[2])
    assert me.life.chain == 2
    table.pass_time(me, ticks=spirits.window(me.life) + 16)
    assert me.life.chain == 0 and me.life.best == 2
    honest(table, link)


def test_it_only_gets_harder():
    windows = [spirits.window(Life(chain=1, streak=streak)) for streak in range(500)]
    assert windows == sorted(windows, reverse=True) and windows[0] == spirits.LONG and windows[100] == spirits.LONG // 2
    assert windows[-1] < windows[400] < windows[300]  # and there is no end to it


def round_of(took, rate=256, streak=0):
    """Someone who has just spent that many ticks on each ring of a round."""
    life = Life(chain=20, rate=rate, streak=streak, rings=10, spent=10 * took)
    life.allowed = 10 * spirits.window(life)
    return life


def test_the_next_round_is_faster_by_a_flat_step_while_there_is_room():
    assert spirits.next_rate(Life()) == 256
    steps = [spirits.next_rate(round_of(took)) - 256 for took in (40, 100, 120, 190)]
    assert steps == [64, 32, 12, 0] or steps[:2] == [64, 32]
    # The same step whatever the speed is already.
    assert spirits.next_rate(round_of(8, rate=1000)) == 1064


@pytest.mark.parametrize("took", [12, 30, 45, 80])
def test_the_rate_goes_as_far_as_the_player_does_and_no_further(took):
    """It settles where a ring lasts half as long again as they take for one, however quick that is."""
    rate = 256
    for _ in range(300):
        rate = spirits.next_rate(round_of(took, rate))
    assert spirits.window(Life(chain=1, rate=rate)) == pytest.approx(1.5 * took, rel=0.08)
    # Only the streak goes on from there, and catches everyone.
    assert spirits.window(Life(chain=1, rate=rate, streak=100)) < took


def test_a_round_is_the_servers_and_nobody_knows_it_before():
    table = Meadow(0.05)
    me, link = rested(table)
    follow(table, me, spirits.ROUND)
    first = me.life.deal
    assert me.life.wants and not me.life.called and me.life.round == 1
    assert not touch(me, LOOK, 0, 0)
    wait(table, me, 100)
    assert me.life.round == 2 and me.life.deal != first and me.life.rate > 256 and me.life.chain == spirits.ROUND
    follow(table, me, 3)
    honest(table, link)
    # Dealing one to yourself is found out.
    me.life.deal += 1
    follow(table, me, 2)
    table.pass_time(me, ticks=40)
    assert link.refused and table.guest(link).flags


def test_a_hand_that_was_not_seen_on_its_way_touches_nothing():
    table = Meadow()
    me, link = rested(table)
    follow(table, me, 2)
    table.pass_time(me, ticks=70)  # and says nothing of where the hand is
    assert not touch(me, *aim(spirits.here(me.life, me.tick)[0]))
    assert not loom(me, 0, 0, LOOK) or not touch(me, *aim(spirits.here(me.life, me.tick)[0]))  # once is not enough
    honest(table, link)


def test_letting_your_own_time_run_slow_gains_nothing():
    fast, slow = Meadow(), Meadow()
    speeds = []
    for table, drag in ((fast, 0), (slow, 1)):
        me, link = rested(table)
        for _ in range(spirits.ROUND):
            for _ in range(2000):
                table.now += drag / 64  # as much time again goes by for everyone else
                table.pass_time(me, ticks=1)
                if me.life.chain and me.tick % 4 == 0:
                    loom(me, 0, 0, LOOK)
                if spirits.here(me.life, me.tick) and me.tick >= me.life.called + 40:
                    break
            assert touch(me, *aim(spirits.here(me.life, me.tick)[0]))
        for _ in range(100):
            table.now += drag / 64
            table.pass_time(me, ticks=1)
        speeds.append(spirits.speed(me.life))
        honest(table, link)
    assert speeds[1] == pytest.approx(2 * speeds[0], rel=0.15)


def anyone(dice, **more):
    """A life somewhere in the game."""
    life = Life(sit_x=LOOK, sitting=1, chain=dice.randrange(150), called=100, spot=dice.getrandbits(64), leaning=dice.randrange(1, 7),
                rate=dice.randrange(256, 900),                 hops=sum(dice.randrange(4) << 2 * i for i in range(5)), hopper=dice.randrange(5), hopped=dice.randrange(100, 200))
    for name, value in more.items():
        setattr(life, name, value)
    return life


def test_every_spirit_can_be_reached_from_where_one_sits():
    """In front, and well inside the screen, whatever they get up to."""
    dice = random.Random(4)
    for _ in range(3000):
        life = anyone(dice, dizzy=dice.choice((0, 10**6)))
        for ahead, aside, above in spirits.here(life, 100 + dice.randrange(spirits.window(life) + 8)):
            assert abs(aside) < 0.7 * ahead and -0.4 * ahead < above < 0.45 * ahead


def test_the_one_being_followed_is_always_there_and_soon_what_it_cannot_bear():
    dice = random.Random(5)
    for _ in range(500):
        life = anyone(dice)
        kinds = spirits.ring(life)
        assert len(set(kinds)) == len(kinds) <= spirits.MOST
        if life.chain:
            assert kinds[0] == life.leaning - 1 and (opposite(kinds[0]) in kinds) == (life.chain >= 3)
        else:  # one of each pair, to choose from
            assert sorted(kind // 2 for kind in kinds) == [0, 1, 2]


def test_they_never_stand_still_and_never_jump_without_a_reason():
    dice = random.Random(6)
    for _ in range(300):
        life = anyone(dice, hops=0)
        for tick in range(101, 100 + spirits.window(life) % 600 - 1):
            was, now = spirits.here(life, tick), spirits.here(life, tick + 1)
            moved = [max(abs(a - b) for a, b in zip(x, y, strict=True)) for x, y in zip(was, now, strict=True)]
            assert max(moved) < LOOK // 7
        assert spirits.here(life, 101) != spirits.here(life, 105)


def test_all_tricks_are_played_and_a_mask_is_never_the_right_shape():
    dice, seen = random.Random(7), set()
    for _ in range(2000):
        life = anyone(dice)
        what = spirits.trick(life)
        seen.add(what)
        looks = spirits.guises(life, 100 + spirits.PRANK + 10)
        assert [shape for shape, _, _ in looks] == list(spirits.ring(life))
        assert (looks[1][1] == life.leaning - 1) == (what == spirits.Trick.MASK) if life.chain >= 3 else True
        slips = {spirits.guises(life, tick)[1][1] for tick in range(100, 144)} if life.chain >= 3 else set()
        assert len(slips) == (2 if what == spirits.Trick.MASK else 1) or life.chain < 3
    assert seen == set(spirits.Trick)
    assert all(spirits.trick(Life(chain=chain, spot=dice.getrandbits(64))) == 0 for chain in range(5))


def creep(table, me, which=0, ticks=60, every=4):
    """Hold a hand on one of them, and follow it. True if it jumped aside."""
    for _ in range(ticks):
        table.pass_time(me, ticks=1)
        ways = spirits.here(me.life, me.tick)
        if ways and me.tick % every == 0:
            loom(me, *aim(ways[which]))
        if any(felt.what == Event.SHIED for felt in me.felt):
            me.felt.clear()
            return True
    return False


@pytest.mark.parametrize("lag", [0.0, 0.1])
def test_a_slow_hand_is_seen_and_a_quick_one_is_not(lag):
    table = Meadow(lag)
    me, link = rested(table)
    follow(table, me, 2)
    me.felt.clear()
    assert creep(table, me)
    before = me.life.chain
    assert me.life.hops and me.life.hopper == 0
    table.pass_time(me, ticks=spirits.LEAP)
    assert touch(me, *aim(spirits.here(me.life, me.tick)[0])) and me.life.chain == before + 1
    follow(table, me, 6, slow=20)  # straight to it and touch: nobody stirs
    assert not any(felt.what == Event.SHIED for felt in me.felt)
    table.pass_time(me, ticks=64)
    honest(table, link)


def test_one_stands_its_ground_in_the_end():
    table = Meadow()
    me, _ = rested(table)
    follow(table, me, 1)
    jumps = 0
    while me.life.chain and creep(table, me, ticks=80):
        jumps += 1
    assert 1 <= jumps <= spirits.HOPS


def test_what_cannot_be_borne_hurts():
    table = Meadow(0.05)
    table.server.dice = Luckless()
    me, link = rested(table)
    follow(table, me, 60)
    own = me.life.leaning - 1
    focus, drawn = me.life.focus, pull(me.life, own)
    assert me.life.streak == 60 and drawn == sum(min(1 + streak // 10, 4) for streak in range(1, 61))
    follow(table, me, 1, which=1)
    life = me.life
    assert life.crossed == 1 and life.streak == 0 and life.leaning == own + 1
    assert life.focus == focus - 8 * POINT and pull(life, own) < 0.92 * drawn and not pull(life, opposite(own))
    assert life.dizzy > me.tick
    follow(table, me, 1, which=2)  # any other is only a change of heart
    assert life is not me.life or (me.life.streak == 1 and me.life.leaning != own + 1)
    table.pass_time(me, ticks=64)
    honest(table, link)


def test_no_one_is_called_who_is_not_rested_or_not_wise():
    table = Meadow()
    for wise in (True, False):
        me, _ = rested(table, east=500 * M * (1 + wise), wise=wise)
        if wise:
            me.life.vigour = POINT
        table.pass_time(me, ticks=128)
        assert not me.life.called


def test_sitting_together_draws_the_tired_in_and_heals_them_faster():
    table = Meadow(0.05)
    me, mine = rested(table)
    friend, theirs = table.sit(east=5 * M)
    far, others = table.sit(east=60 * M)
    for who, link in ((friend, theirs), (far, others)):
        for each in (who, table.guest(link).person):
            each.life.vigour = 5 * POINT
            each.life.health = 200 * POINT
    table.pass_time(me, friend, far, ticks=16)
    assert sit(friend, True, LOOK, 0) and sit(far, True, LOOK, 0)
    follow(table, me, 8, friend, far)
    table.pass_time(me, friend, far, ticks=80)
    assert friend.life.vigour > 1.4 * far.life.vigour
    assert friend.life.called and not far.life.called  # though neither rested nor wise
    assert friend.life.spirit > far.life.spirit == 0
    follow(table, friend, 1, me, far)
    honest(table, mine, theirs, others)


def test_spirit_has_no_end_but_comes_ever_slower_and_always_leaves():
    life, steps = Life(), []
    for _ in range(4000):
        had = life.spirit
        spirits.stir(life, 5 * POINT)
        steps.append(life.spirit - had)
    assert steps == sorted(steps, reverse=True) and steps[-1] >= 2
    life.spirit = 10**12
    spirits.stir(life, POINT)
    assert life.spirit > 10**12
    table = Meadow()
    me, link = table.sit()
    for who in (me, table.guest(link).person):
        who.life.spirit = 100 * POINT
    table.pass_time(me, ticks=64 * 180)
    assert 35 * POINT < me.life.spirit < 60 * POINT
    for who in (me, table.guest(link).person):
        who.life.spirit = 3
    table.pass_time(me, ticks=128)
    assert me.life.spirit == 0


def test_spirit_strengthens_what_is_done_and_softens_what_is_suffered():
    calm, stirred = Life(), Life(spirit=80 * POINT)
    assert spirits.lend(calm, 1000) == spirits.shelter(calm, 1000) == 1000
    assert spirits.lend(stirred, 1000) == 1400 and stirred.spirit == 70 * POINT
    assert spirits.shelter(stirred, 1000) < 800 and stirred.spirit < 70 * POINT
    table = Meadow()
    hurts = []
    for spirit in (0, 80 * POINT):
        me, link = table.sit()
        for who in (me, table.guest(link).person):
            who.life.spirit = spirit
        threat = table.attack(link, 20 * POINT, x=M)
        had = me.life.vigour
        table.until(me, threat.at + 2)
        hurts.append(had - me.life.vigour)
        honest(table, link)
    assert 0 < hurts[1] < hurts[0]


def test_flames_carry_spirit():
    table = Meadow(0.05)
    me, link = mage(table, spirit=100 * POINT)
    assert throw(table, me)
    table.pass_time(me, ticks=32)
    assert me.life.spirit < 90 * POINT
    honest(table, link)


def test_what_stays_and_what_does_not():
    assert {"focus", "touches", "best", "cleansed"} <= set(KEPT)
    assert {*PULLS, "ally_0", "hale_2", "sworn", "met_0", "low_5", "bound", "back", "lived", "over_mana"} <= set(KEPT)
    assert not {"spirit", "chain", "called", "harmony", "streak", "leaning", "dizzy", "rate", "deal", "round"} & set(KEPT)
    assert SPIRIT.most(Life(spirit=5)) == 5


def test_beads_are_for_those_who_followed_five():
    life = born(HUMAN, (0, 0, 0))
    assert to_hand(life) == (SWORDS,)
    life.stillness = 30 * 64
    assert to_hand(life) == (SWORDS, WAND)
    life.best = 5
    assert to_hand(life) == (SWORDS, WAND, BEADS)


# Pools.


def monk(table, me, link, mana=60, focus=60):
    for who in (me, table.guest(link).person):
        who.life.stillness, who.life.best = 30 * 64, 5
        who.life.mana, who.life.focus = mana * POINT, focus * POINT
        who.life.wisdom = who.life.meditation = 10**6 * POINT
    table.pass_time(me, ticks=8)
    assert wield(me, BEADS)
    table.pass_time(me, ticks=40)


def small(north=9 * M):
    """Three metres wide, with a day to go."""
    pool, holes = on_the_plain(north=north)
    pool.wide, pool.born, pool.ends = 3 * M, 0.0, 86400.0
    return pool, holes


def test_enough_fire_cleanses_a_pool_for_good():
    pool, holes = small()
    table, me, link = beside(pool, holes)
    monk(table, me, link, mana=pool.price // POINT + 40)
    lit = 0
    while not pool.over:
        assert spirit_fire(me)
        lit += 1
        table.pass_time(me, ticks=40)
        assert lit < 10
    assert lit * 20 * POINT >= pool.price
    assert link.pools and link.pools[0][5] == 256
    table.pass_time(me, ticks=64 * 6)
    assert me.life.cleansed == 1 and not link.pools and not alive(table)
    assert not spirit_fire(me) or pool.fire  # nothing left to burn
    honest(table, link)


def test_a_fire_dies_and_a_wide_pool_costs_far_more():
    pool, _ = small()
    assert not pool.feed(20 * POINT, 1, 100.0)
    assert pool.burning(100.0 + FED) == 10 * POINT
    price = pool.price
    pool.wide = 7 * M
    assert pool.price == 16 * price


def test_stilling_costs_no_mana_and_takes_waves_from_the_horde():
    pool, holes = small()
    table, me, link = beside(pool, holes)
    monk(table, me, link, mana=0, focus=300)
    horde, left = pool.horde, pool.ends - table.now
    for _ in range(12):
        assert still_water(me)
        table.pass_time(me, ticks=40)
    assert not spirit_fire(me)
    assert pool.ends - table.now < 0.3 * left and pool.stilled > 2 and pool.horde == horde - 2 * pool.stilled
    assert not alive(table)
    honest(table, link)


def test_stilling_never_goes_past_the_end():
    pool, _ = small()
    pool.ends = LONGEST
    for _ in range(400):
        pool.hasten(10.0)
    assert 10.0 < pool.ends <= 16.0 and pool.done <= pool.waves and pool.horde >= 3


def test_nothing_happens_away_from_a_pool():
    pool, holes = small()
    table, me, link = beside(pool, holes, away=60 * M)
    monk(table, me, link)
    assert spirit_fire(me)
    table.pass_time(me, ticks=16)
    assert not pool.fire
    honest(table, link)


def test_a_stilled_pool_is_saved_and_old_worlds_get_room_for_it(tmp_path):
    pool, _ = small()
    pool.stilled = 3
    Store(1, tmp_path).keep([pool])
    store = Store(1, tmp_path)
    assert store.pools()[0].stilled == 3
    store._db.execute("ALTER TABLE pools DROP COLUMN stilled")
    store._db.commit()
    store._db.close()
    assert Store(1, tmp_path).pools()[0].stilled == 0


def test_standing_up_ends_the_game():
    table = Meadow()
    me, link = rested(table)
    follow(table, me, 3)
    table.pass_time(me, ticks=8, wish=(500, 0, 0, False, False, False, False))
    table.pass_time(me, ticks=8, wish=STAND)
    assert not me.life.sitting and not me.life.chain and not me.life.called
    honest(table, link)


@pytest.mark.parametrize("seed", range(4))
def test_monks_doing_anything_at_all_under_lag_are_always_believed(seed, monkeypatch):
    """Two of them by a pool: sitting, touching, missing, getting up, feeding the fire, being hit."""
    dice = random.Random(seed)
    monkeypatch.setattr(confirm, "randbits", random.Random(seed).getrandbits)  # so that every run is the same one
    pool, holes = small(13 * M)
    pool.wide = 6 * M  # more than the two of them can manage
    table, me, mine = beside(pool, holes, lag=0.02 + 0.04 * seed)
    you, yours = table.sit(east=3 * M)
    table.server.dice = Lucky(seed)
    for who, link in ((me, mine), (you, yours)):
        table.guest(link).fates = [dice.randrange(1_000_000) for _ in range(6)]
        for each in (who, table.guest(link).person):
            each.life.stillness, each.life.best = 30 * 64, 5
            each.life.mana = each.life.focus = 90 * POINT
            each.life.spirit = 50 * POINT
            for name in PULLS:
                setattr(each.life, name, 20_000)  # so that guardians come and go as well
    done = {"touch": 0, "loom": 0, "miss": 0, "fire": 0, "still": 0, "hit": 0}
    for _ in range(3000):
        for who, link in ((me, mine), (you, yours)):
            life, luck = who.life, dice.random()
            if life.sitting:
                ways = spirits.here(life, who.tick)
                way = dice.choice(ways) if ways else None
                if way and luck < 0.2:
                    done["touch"] += touch(who, *aim(way))
                elif way and luck < 0.6:
                    done["loom"] += loom(who, *aim(ways[0]))
                elif way and luck < 0.62:
                    done["miss"] += not touch(who, 0, 0, LOOK)
                elif luck > 0.998:
                    sit(who, False, LOOK, 0)
            elif luck < 0.12:
                sit(who, True, *((LOOK, 0) if luck < 0.06 else (0, -LOOK)))
            elif luck < 0.2:
                wield(who, dice.choice((SWORDS, WAND, BEADS, BEADS, BEADS)))
            elif luck < 0.35:
                done["fire"] += spirit_fire(who)
            elif luck < 0.4:
                done["still"] += still_water(who)
            if dice.random() < 0.0015 and not who.threats:
                table.attack(link, dice.choice((6, 900)) * POINT, x=M)
                done["hit"] += 1
        walkers = (dice.randint(-300, 300) if dice.random() < 0.003 else 0, 0, 0, False, False, False, dice.random() < 0.004)
        table.pass_time(me, you, ticks=dice.randint(1, 9), wish=walkers)
    table.pass_time(me, you, ticks=96)
    assert min(done.values()) > 0 and done["touch"] > 20 and me.life.sworn + you.life.sworn and me.life.crossed + you.life.crossed
    for who, link in ((me, mine), (you, yours)):
        theirs = table.guest(link).person.life  # a few ticks behind, so only what has settled can be compared
        assert (theirs.touches, theirs.best, theirs.sworn, theirs.mourned) == (
            who.life.touches, who.life.best, who.life.sworn, who.life.mourned)
    honest(table, mine, yours)
