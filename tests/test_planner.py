from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from planner import (
    SYSTEM_MESSAGES,
    PlanGenerationError,
    UserProfile,
    friendly_error,
    generate_plan,
)

PROFILE = UserProfile(
    age=28,
    weight_kg=82.0,
    height_cm=180.0,
    activity_level="Moderately active (3-5 days/week)",
    diet="Vegetarian",
    goal="Muscle gain",
)


class FakeClient:
    """Mimics client.chat.completions.create() and records every call."""

    def __init__(self, content="PLAN"):
        self.calls = []
        self._content = content
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        message = SimpleNamespace(content=self._content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_bmi_is_calculated():
    assert PROFILE.bmi == 25.3


def test_generate_plan_uses_given_system_message_and_profile():
    client = FakeClient("## Meal plan")
    out = generate_plan(client, SYSTEM_MESSAGES["meal"], PROFILE, "Make a meal plan.", model="test-model")

    assert out == "## Meal plan"
    call = client.calls[0]
    assert call["model"] == "test-model"
    assert call["messages"][0] == {"role": "system", "content": SYSTEM_MESSAGES["meal"]}
    user_prompt = call["messages"][1]["content"]
    for expected in ["28 years", "82.0 kg", "180.0 cm", "Vegetarian", "Muscle gain"]:
        assert expected in user_prompt


def test_each_plan_type_uses_a_different_system_message():
    assert len(set(SYSTEM_MESSAGES.values())) == 3
    assert set(SYSTEM_MESSAGES) == {"meal", "fitness", "weekly"}


def test_context_is_included_only_when_given():
    client = FakeClient()
    generate_plan(client, SYSTEM_MESSAGES["meal"], PROFILE, "Task")
    generate_plan(client, SYSTEM_MESSAGES["weekly"], PROFILE, "Task", context="MEAL PLAN: oats")
    assert "Plans to combine" not in client.calls[0]["messages"][1]["content"]
    assert "MEAL PLAN: oats" in client.calls[1]["messages"][1]["content"]


def test_empty_response_raises_friendly_error():
    with pytest.raises(PlanGenerationError):
        generate_plan(FakeClient(content="   "), SYSTEM_MESSAGES["meal"], PROFILE, "Task")


def test_friendly_error_for_unknown_exception():
    assert "Unexpected error" in friendly_error(ValueError("boom"))


def test_full_ui_flow_with_fake_client(monkeypatch):
    """Click 'Generate my plan' with a fake client: three sections + a quote are shown."""
    import planner

    client = FakeClient("### Sample content")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setattr(planner, "make_client", lambda api_key: client)

    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    at = AppTest.from_file(app_path, default_timeout=30).run()
    at.button[0].click().run()

    assert not at.exception
    assert [h.value for h in at.header if h.value != "Your stats & goals"] == [
        "🍽️ Meal Plan",
        "🏋️ Fitness Plan",
        "📅 Weekly Plan",
    ]
    assert len(client.calls) == 3  # meal, fitness, weekly all went through generate_plan
    system_messages = [c["messages"][0]["content"] for c in client.calls]
    assert system_messages == [SYSTEM_MESSAGES["meal"], SYSTEM_MESSAGES["fitness"], SYSTEM_MESSAGES["weekly"]]
    assert "MEAL PLAN:" in client.calls[2]["messages"][1]["content"]


def test_app_renders_without_api_key(monkeypatch):
    """Smoke test: with no key the app shows a clear error instead of crashing."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_MODEL", "x")  # keeps the app from touching secrets for the model
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")
    at = AppTest.from_file(app_path, default_timeout=30).run()
    assert not at.exception
    assert any("No API key found" in e.value for e in at.error)
