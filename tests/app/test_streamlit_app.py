"""Headless smoke test of the hosted UI: every tab renders without exceptions."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[2] / "app" / "streamlit_app.py"


def test_app_renders_a_certified_pair_without_errors() -> None:
    at = AppTest.from_file(str(APP), default_timeout=180)
    at.run()
    assert not at.exception, at.exception
    assert len(at.tabs) >= 7
    assert any("Certified pair" in m.value for m in at.markdown)


def test_app_shows_rejection_reason_for_untested_type() -> None:
    at = AppTest.from_file(str(APP), default_timeout=180)
    at.run()
    at.selectbox(key="live_q").set_value("Q5_COUNT_INLETS")
    at.number_input(key="live_seed").set_value(7)
    at.button(key="live_go").click()
    at.run()
    assert not at.exception, at.exception
    assert any("Rejected by the certifier" in m.value for m in at.markdown)
