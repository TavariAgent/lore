import numpy as np
import pytest

from world_base.world import terrain
from world_base.world.body import CEILING, TICKS, UNIT, Body, Intent, advance
from world_base.world.ground import Ground
from world_base.world.ring import FACE_QUADS, FACE_STEPS, STEPS_PER_M

M = STEPS_PER_M
QUAD = 4 * M


def flat(seed, x, y, stride=1):
    return np.zeros(x.shape, dtype=np.int64)


def hills(seed, x, y, stride=1):
    """Up to 2 m between corners: walkable, and nothing like flat."""
    return (x * 7919 + y * 104729) % 20 * M // 10


def cliff(seed, x, y, stride=1):
    """20 m wall: rises across quad 10 going east."""
    return np.where((x > 10) & (x < FACE_QUADS // 2), 20 * M, 0)


def deep(seed, x, y, stride=1):
    return np.full(x.shape, -500 * M)


def as_land(shape):
    def grow(seed, x, y, stride=1, wet=True):
        height, none = shape(seed, x, y), np.zeros(x.shape, dtype=np.int64)
        return terrain.Land(height, none, none, none, none, none)

    return grow


@pytest.fixture
def on(monkeypatch):
    def use(shape):
        monkeypatch.setattr(terrain, "grow", as_land(shape))
        return Ground(1)

    return use


def test_ground_has_no_steps_between_tiles_or_triangles(on):
    ground = on(hills)
    rng = np.random.default_rng(0)
    for x, y in rng.integers(20 * QUAD, 40 * QUAD, (3000, 2)).tolist():
        assert abs(ground.height(x + 1, y) - ground.height(x, y)) <= 1


def test_fall_lands_and_rests(on):
    ground, body = on(flat), Body(0, 0, 50 * M)
    ticks = 0
    while not body.grounded:
        advance(body, Intent(), ground)
        ticks += 1
    assert body.z == 0 and body.rise == 0
    assert ticks / TICKS == pytest.approx((2 * 50 / 9.81) ** 0.5, rel=0.03)


def test_walk_speed_and_onto_the_next_face(on):
    ground, body = on(flat), Body(0, 700 * M, 0, grounded=True)
    for _ in range(TICKS):
        advance(body, Intent(east=-UNIT), ground)
    assert (body.x, body.y) == (3 * 2 * FACE_STEPS + FACE_STEPS - 5 * M, 700 * M)


def test_walking_hugs_hills_and_never_sinks(on):
    ground = on(hills)
    body = Body(5 * QUAD, 5 * QUAD, ground.height(5 * QUAD, 5 * QUAD), grounded=True)
    for _ in range(60 * TICKS):
        advance(body, Intent(east=900, north=480, fast=True), ground)
        assert body.grounded and body.z == ground.height(body.x, body.y)
    assert body.x > 10 * QUAD


def test_cliff_blocks_and_slides(on):
    ground, body = on(cliff), Body(9 * QUAD, 0, 0, grounded=True)
    ground._cliffy = lambda patch: False  # the bare slope: what stands on one is in test_cliffs.py
    for _ in range(60 * TICKS):
        advance(body, Intent(east=724, north=724, fast=True), ground)
    assert body.x < 10 * QUAD + QUAD // 4
    assert body.y > 300 * M


def test_jump_returns(on):
    ground, body = on(flat), Body(0, 0, 0, grounded=True)
    advance(body, Intent(jump=True), ground)
    top = 0
    while not body.grounded:
        advance(body, Intent(), ground)
        top = max(top, body.z)
    assert body.z == 0 and M < top < 2 * M


def test_flight_cannot_enter_ground_or_leave_the_air(on):
    ground, body = on(hills), Body(0, 0, 100 * M)
    for _ in range(10 * TICKS):
        advance(body, Intent(east=700, up=-740, fast=True, fly=True), ground)
        assert body.z >= ground.height(body.x, body.y)
    for _ in range(30 * TICKS):
        advance(body, Intent(up=UNIT, fast=True, fly=True), ground)
    assert body.z == CEILING


def test_swimmer_floats_with_eyes_dry(on):
    ground, body = on(deep), Body(0, 0, 10 * M)
    for _ in range(4 * TICKS):
        advance(body, Intent(east=UNIT), ground)
    assert body.grounded and -17 * M // 10 < body.z < 0


def test_diver_reaches_the_seabed(on):
    ground, body = on(deep), Body(0, 0, 10 * M)
    for _ in range(60 * TICKS):
        advance(body, Intent(up=-UNIT, fast=True, fly=True), ground)
    assert body.z == -500 * M and body.grounded
