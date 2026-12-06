"""Shared fixtures. Integration tests need FreeCAD and are skipped without it."""

import pytest

from freecad_toolkit_mcp.config import Config
from freecad_toolkit_mcp.session import Session


class Toolbox:
    """Calls tools like the MCP server does and unwraps the envelope."""

    def __init__(self, session: Session):
        self.session = session

    def raw(self, tool: str, /, **kwargs) -> dict:
        return self.session.call(tool, kwargs)

    def __call__(self, tool: str, /, **kwargs):
        envelope = self.raw(tool, **kwargs)
        assert envelope["ok"], f"{tool} failed: {envelope.get('error')}"
        return envelope["result"]


@pytest.fixture(scope="session")
def freecad_session():
    config = Config(mode="headless")
    if not config.freecad_cmd:
        pytest.skip("freecadcmd not installed")
    session = Session(config)
    yield session
    session.close()


@pytest.fixture
def fc(freecad_session):
    """A Toolbox with a fresh empty document."""
    box = Toolbox(freecad_session)
    box("doc_new", name="Test")
    yield box
    box("doc_close")
