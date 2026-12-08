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
    assert any("Held back" in m.value or "The factory refused" in m.value for m in at.markdown)


def test_byok_detects_the_provider_from_the_key() -> None:
    at = AppTest.from_file(str(APP), default_timeout=180)
    at.run()
    key_box = next(t for t in at.text_input if t.label == "API key")
    key_box.input("gsk_not_a_real_key").run()
    assert not at.exception, at.exception
    assert any("Detected from the key: Groq" in c.value for c in at.caption)
    user_keys = [k for k in at.session_state if not str(k).startswith("$$")]  # skip the widget's own slot
    assert all("gsk_not_a_real_key" not in str(at.session_state[k]) for k in user_keys)  # never copied into state
