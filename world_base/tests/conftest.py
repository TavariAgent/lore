"""What holds for every test."""

import tempfile
from pathlib import Path

import pytest

from world_base.world import rivers
from world_base.world.confirm import Server

rivers.FOLDER[0] = Path(tempfile.gettempdir()) / "lore-rivers"  # a second each, and many tests need the same ones. Their names change with the rules


def pytest_configure(config):
    config.addinivalue_line("markers", "lucky: critical hits may happen in this one")


@pytest.fixture(autouse=True)
def no_luck(request, monkeypatch):
    """A blow does what it does. Only where it is about luck is there any."""
    if "lucky" not in request.keywords:
        monkeypatch.setattr(Server, "_ruin", lambda *_: 100)


@pytest.fixture(scope="session")
def ctx():
    """One for all the tests, since a thread has no more than one."""
    moderngl = pytest.importorskip("moderngl")
    from world_base.view import gl
    try:
        moderngl.init(moderngl.loader(headless=True))
        return gl.context()
    except Exception as why:
        pytest.skip(f"nothing to draw with here: {why}")
