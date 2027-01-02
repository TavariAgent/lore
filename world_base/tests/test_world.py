import dataclasses
import time

import numpy as np
import pytest

from world_base.world import planet, ring, segments, stream, surface, terrain
from world_base.world.ground import Ground
from world_base.world.runner import InlineRunner, SisterRunner

SEED = 2026
PINNED = [11405596755720681371, 14509732552348765981]


def heights_at(seed, x, y):
    return terrain.grow(seed, x, y, wet=False).height


def test_brick_round_trip_and_bounds():
    top = (1 << 19) - 1
    keys = set()
    for b in [(0, 0, 0, 0), (5, ring.N - 1, ring.N - 1, top), (3, 7, 9, -(1 << 19)), (3, 9, 7, 0)]:
        key = ring.pack_brick(*b)
        assert 0 <= key < 2**63 and ring.unpack_brick(key) == b
        keys.add(key)
    assert len(keys) == 4
    with pytest.raises(ValueError):
        ring.pack_brick(0, ring.N, 0, 0)


def test_spiral_visits_neighbours_in_turn():
    g = np.arange(-6, 7)
    dx, dy = (a.ravel() for a in np.meshgrid(g, g))
    index = segments.spiral_index(dx, dy)
    assert np.array_equal(np.sort(index), np.arange(169))
    o = np.argsort(index)
    assert np.all(np.abs(np.diff(dx[o])) + np.abs(np.diff(dy[o])) == 1)


MID, END = ring.FACE_STEPS // 2, ring.FACE_STEPS - 1


@pytest.mark.parametrize("altitude", [2, 200, 10_000, 100_000])
@pytest.mark.parametrize("at", [(MID, 5), (END, MID), (2 * ring.FACE_STEPS * 4 + 9, 999), (END, END)])
def test_every_visible_point_is_covered_exactly_once(altitude, at):
    """Over edges too, and past a corner, where the sea keeps the name we see it by."""
    reach = segments.horizon_m(altitude)
    address = segments.plan(*at, reach).address
    assert len(np.unique(address, axis=0)) == len(address)
    have = {tuple(a) for a in address.tolist()}
    rng = np.random.default_rng(1)
    for r, t in zip(reach * np.sqrt(rng.random(1500)), rng.random(1500) * 2 * np.pi):
        x, y = at[0] + int(r * np.cos(t) * 1024), at[1] + int(r * np.sin(t) * 1024)
        if not planet.past_a_corner(x, y, ring.FACE_STEPS):
            x, y, _ = planet.home(x, y)
        x, y = x >> 12, y >> 12
        hits = [lv for lv, s in enumerate(segments.STRIDES) if (lv, x // (31 * s), y // (31 * s)) in have]
        assert len(hits) == 1


def test_far_land_is_coarser_in_low_end_mode_and_nobody_can_walk_to_and_fro_over_its_edge():
    from_, step = segments.COARSE_FROM, int(segments.LAG_M * ring.STEPS_PER_M) * 9 // 10
    here = ring.FACE_STEPS // 4, MID
    there = here[0] + step, MID

    def split(at, **more):
        """The large segments that smaller ones stand for."""
        return {up for key in segments.plan(*at, 90_000.0, **{"coarse": True, **more}).address.tolist() if key[0] < from_ for up in stream._over(tuple(key)) if up[0] == from_}

    assert split(here) == split(there, far_from=here) != split(there)
    assert len(split(here)) * 2 < len(split(here, coarse=False))  # and they had most of all triangles
    assert segments.finest_level(segments.WIDTH_M[from_], coarse=True) == from_ > segments.finest_level(segments.WIDTH_M[from_])
    s = stream.Streamer(SEED, InlineRunner(), None)
    s.update(*here, 3000.0)  # from the ground there is little far land to see
    many = len(s._rank)
    s.ease(True)
    assert s.update(*here, 3000.0) and len(s._rank) < many * 0.8  # low-end mode, at once
    for at in (here, there) * 3:
        s.update(*at, 2.0)
        assert s._far_from == here
    s.update(there[0] + step, MID, 2.0)
    assert s._far_from == (there[0] + step, MID)


def test_neighbours_share_corners_and_slopes():
    last, far = segments.COUNT[0] - 1, 2 * segments.COUNT[0]
    mid = far // 4
    p = surface.generate(SEED, np.array([[0, 4, 4], [0, 5, 4], [0, last, mid], [0, far, mid]]))
    for left, right in ((0, 1), (2, 3)):  # the second pair meets over the edge of face 0
        assert np.array_equal(p.heights[left][:, -3:], p.heights[right][:, :3])


def test_collision_ground_is_the_finest_mesh():
    p = surface.generate(SEED, np.array([[0, 9, 9]])).heights[0]
    ground = Ground(SEED)
    for row in range(32):
        for col in range(32):
            assert ground.height((279 + col) << 12, (279 + row) << 12) == p[row + 1, col + 1]


def test_land_stays_under_the_open_air():
    rng = np.random.default_rng(5)
    x, y = rng.integers(0, ring.FACE_QUADS, (2, 300_000))
    h = heights_at(SEED, x, y) / 1024
    assert -terrain.DEEPEST_M < h.min() and h.max() < terrain.HIGHEST_M


def test_signature_notices_height_seed_and_version(monkeypatch):
    a = np.array([[0, 1, 2], [0, 2, 1], [1, 1, 2]])
    base = surface.generate(SEED, a).signature
    real = terrain.grow
    assert len(set(base.tolist())) == 3
    assert not np.any(base == surface.generate(SEED + 1, a).signature)
    with monkeypatch.context() as m:
        m.setattr(surface, "GENERATOR_VERSION", surface.GENERATOR_VERSION + 1)
        assert not np.any(base == surface.generate(SEED, a).signature)

    def one_step(seed, x, y, stride=1):
        land = real(seed, x, y, stride)
        return dataclasses.replace(land, height=land.height + ((x == 40) & (y == 70)))

    def wetter(seed, x, y, stride=1):
        land = real(seed, x, y, stride)
        return dataclasses.replace(land, humidity=np.minimum(land.humidity + 600, 65536))

    monkeypatch.setattr(terrain, "grow", one_step)
    assert (surface.generate(SEED, a).signature != base).tolist() == [True, False, False]
    monkeypatch.setattr(terrain, "grow", wetter)
    assert np.all(surface.generate(SEED, a).signature != base)


def test_signature_is_pinned():
    """If this fails, clients and servers of different builds will disagree."""
    got = surface.generate(SEED, np.array([[0, 270600, 270600], [6, 4 * 82 + 20, 20]])).signature.tolist()
    assert got == PINNED


def test_streamer_props_far_first_and_retires_last():
    s = stream.Streamer(SEED, InlineRunner(), stream.local_server(SEED))
    assert s.update(0, 0, 10_000)
    assert not s.update(5, 5, 10_000)
    first = s.pump(limit=10)
    rest = s.pump()
    levels = [p.key[0] for p in first.props + rest.props]
    assert levels == sorted(levels, reverse=True) and levels[0] > levels[-1]
    old = set(s.live)
    s.update(0, 0, 2)
    gone = set(s.pump(limit=1).retired)
    due = s._rank.keys() - s.live
    assert not gone & {up for key in due for up in stream._over(key)}  # nothing leaves while its replacement is due
    assert gone | set(s.pump().retired) == old - s.live and s.settled


def test_disagreement_is_refused():
    s = stream.Streamer(SEED, InlineRunner(), stream.local_server(SEED + 1))
    s.update(0, 0, 2)
    change = s.pump()
    assert not change.props and change.refused and not s.live


def test_sister_surfaces_worker_errors():
    r = SisterRunner("test")
    r.submit(lambda: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        while True:
            r.drain()


def test_camera_offsets_over_an_edge():
    last, far = segments.COUNT[0] - 1, 2 * segments.COUNT[0]
    out, turn = stream.camera_offsets(np.array([[0, far * 3 + last, 0], [0, 0, 0], [0, far * 2, 9]]), 1024, 0)
    assert out[:2].tolist() == [[-125.0, 0.0, 4.0], [-1.0, 0.0, 4.0]]
    assert turn.tolist() == [0, 0, -1]  # the far side of the planet is out of sight


def test_sister_grows_the_same_land_as_inline():
    inline = stream.Streamer(SEED, InlineRunner(), stream.local_server(SEED))
    sister = stream.Streamer(SEED, SisterRunner("test"), stream.local_server(SEED))
    for s in (inline, sister):
        s.update(0, 0, 10_000)
    inline.pump()
    deadline = time.monotonic() + 60
    while not sister.settled and time.monotonic() < deadline:
        assert not sister.pump().refused
        time.sleep(0.001)
    assert sister.live == inline.live


class Slow(InlineRunner):
    """Has room for few jobs, and finishes none until it is asked again."""

    def __init__(self, room):
        super().__init__()
        self.room, self.under_way, self.begun = room, [], 0

    def submit(self, job, wanted=None):
        self.under_way.append(job)
        self.begun += 1

    def drain(self):
        done, self.under_way = [job() for job in self.under_way], []
        return done


def _covered(live, plan):
    """Every piece of the plan stands, or something larger does, or all that is smaller."""
    above = {up for key in live for up in stream._over(key)}
    return all(key in live or key in above or any(up in live for up in stream._over(key)) for key in plan)


def test_work_for_land_left_behind_is_never_begun():
    r = Slow(2)
    s = stream.Streamer(SEED, r, None)
    here = 30_000_000 * ring.STEPS_PER_M
    for step in range(40):  # 2 km between two looks: far more land than two jobs can make
        s.update(here + step * 2000 * ring.STEPS_PER_M, here, 300, speed_m=100)
        s.pump()
        assert len(s._pending) <= 2 * stream.BATCH
    assert r.begun <= 82
    for _ in range(2000):
        s.pump()
        if s.settled:
            break
    assert s.settled and not s._pending


def test_land_never_opens_up_on_the_move():
    r = Slow(6)
    s = stream.Streamer(SEED, r, None)
    x = y = 30_000_000 * ring.STEPS_PER_M
    s.update(x, y, 200)
    while not s.settled:
        s.pump()
    near = 0
    for step in range(60):
        x += 40 * ring.STEPS_PER_M
        s.update(x, y, 200 + 10 * step)
        s.pump(limit=24)
        mine = [key for key in s._rank if key[0] < 3 and stream.WIDTH_M[key[0]] and s._rank[key] < 60]
        near += len(mine)
        assert _covered(s.live, mine)
    assert near


def laying(room=1 << 30, runner=None):
    s = stream.Streamer(SEED, runner or Slow(room), None)
    s.lay()
    return s


HERE = 30_000_000 * ring.STEPS_PER_M


def test_a_base_lies_everywhere_at_once_and_the_nearest_is_finished_first():
    s = laying(3)
    s.update(HERE, HERE, 200)
    change = s.pump()
    assert set(change.laid) == set(s._rank) == s.live and not change.retired
    done = [key for key in s._rank if stream.complete(key)]
    assert done and all(key[0] >= stream.WHOLE_AT for key in done) and len(change.props) == 3 * stream.BATCH
    turns, finished = [s._rank[key] for key in s._rank if not stream.complete(key)], sorted(s._rank[prop.key] for prop in change.props)
    while not s.settled:
        change = s.pump()
        assert not change.laid and not change.retired and all(prop.glides for prop in change.props)
        finished += sorted(s._rank[prop.key] for prop in change.props)
    assert finished == turns  # and those that are complete were never worked out


def test_a_complete_base_is_the_land_itself():
    from world_base.view.bedrock import expected
    rng, wrong = np.random.default_rng(4), 0
    for level in (5, 6):
        many = segments.COUNT[level]
        keys = [(level, int(x), int(y)) for x, y in zip(rng.integers(0, 8 * many, 150), rng.integers(0, many, 150), strict=True)]
        patch = surface.generate(SEED, np.array(keys))
        for n, key in enumerate(keys):
            sheet = expected(SEED, key)[0]
            same = (sheet[..., 0] == patch.heights[n]).all() and (sheet[..., 1] == patch.climate[n]).all() and not patch.water[n].any()
            assert same or not stream.complete(key), key
            wrong += not same
    assert wrong  # poles and shared edges are not in it, so it does matter


def test_finished_land_is_never_given_up_for_a_base():
    s, x = laying(6), HERE
    s.update(x, HERE, 200)
    while not s.settled:
        s.pump()
    for step in range(60):
        x += 40 * ring.STEPS_PER_M
        s.update(x, HERE, 200 + 10 * step)
        stood = set(s.whole)
        change = s.pump(limit=24)
        for key in change.laid:
            if not stream.complete(key):
                assert not any(up in stood for up in stream._over(key))
        assert _covered(s.live, s._rank)
    while not s.settled:
        s.pump()


def test_at_full_speed_only_what_is_right_below_is_finished():
    s, x, r = laying(8), HERE, None
    s.update(x, HERE, 300)
    while not s.settled:
        s.pump()
    r = s._runner
    begun = r.begun
    for _ in range(40):
        x += 400 * ring.STEPS_PER_M
        s.update(x, HERE, 1000, 400, speed_m=24_000)
        assert s.pace == stream.NONE
        s.pump()
        assert s.live == set(s._rank)  # everything is there, and nothing that is behind us
    assert r.begun - begun <= 40 + 8
    foot = next(iter(s._rank))
    s.pump(), s.pump()
    assert foot in s.whole
    s.update(x, HERE, 1000, 400)  # they stop, and it goes on right there
    assert s.pace == stream.ALL and s._pending
    s.pump()
    assert _covered(s.live, s._rank)
    while not s.settled:
        s.pump()


def test_speed_is_taken_back_only_when_one_is_clearly_slower():
    ALL, LESS, NONE = stream.ALL, stream.LESS, stream.NONE
    assert [stream.pace(v, 100) for v in (0, 199, 200, 899, 900)] == [ALL, ALL, LESS, LESS, NONE]
    assert stream.pace(160, 100, LESS) == LESS and stream.pace(149, 100, LESS) == ALL
    assert stream.pace(700, 100, NONE) == NONE and stream.pace(600, 100, NONE) == LESS
    assert stream.pace(20_000, 20_000) == LESS  # high up it is slow, however many metres that are


def test_jobs_nobody_wants_any_more_make_room():
    class Late(InlineRunner):
        def __init__(self):
            super().__init__()
            self.room, self.waiting = 4, []

        def submit(self, job, wanted=None):
            self.waiting.append((job, wanted))

        def drain(self):
            waiting, self.waiting = self.waiting, []
            return [job() for job, wanted in waiting if wanted()]
    s = laying(runner=Late())
    s.update(HERE, HERE, 200)
    assert s._batches == 4
    s.update(HERE + 9_000_000 * ring.STEPS_PER_M, HERE, 200)
    s.pump()  # the four of before turn out not to be wanted
    for _ in range(2000):
        s.pump()
        if s.settled:
            break
    assert s.settled and not s._pending and s._batches == 0


def test_one_by_one_is_the_same_as_all_at_once():
    address = segments.plan(HERE, HERE, 9000.0).address[::9][:24]
    made, whole = stream._made(SEED, address, None)[0], surface.generate(SEED, address)
    for part in dataclasses.fields(surface.Patch):
        assert np.array_equal(getattr(made, part.name), getattr(whole, part.name)) and getattr(made, part.name).dtype == getattr(whole, part.name).dtype


def test_bobbing_at_any_height_changes_nothing():
    for middle in range(20, 4000, 37):
        s = stream.Streamer(SEED, Slow(0), None)
        s.update(0, 0, middle)
        assert not any(s.update(0, 0, middle * part) for part in (0.9, 1.1, 0.95, 1.05, 1.0))


def test_someone_fast_is_not_given_the_finest_land():
    r = Slow(0)
    s = stream.Streamer(SEED, r, None)
    s.update(0, 0, 60, speed_m=5000)
    assert min(key[0] for key in s._rank) >= 1
    s.update(0, 0, 60, speed_m=0)
    assert min(key[0] for key in s._rank) == 0
