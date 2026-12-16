"""Streamlit UI for the AI Fitness & Nutrition Planner."""

import os

import streamlit as st
from dotenv import load_dotenv
from streamlit.errors import StreamlitSecretNotFoundError

from planner import (
    ACTIVITY_LEVELS,
    DIET_OPTIONS,
    DISCLAIMER,
    GOALS,
    SYSTEM_MESSAGES,
    TASK_INSTRUCTIONS,
    UserProfile,
    friendly_error,
    generate_plan,
    make_client,
    random_quote,
)

load_dotenv()  # reads OPENAI_API_KEY (and optional OPENAI_MODEL) from a local .env file

st.set_page_config(page_title="AI Fitness & Nutrition Planner", page_icon="🥗", layout="wide")


def get_api_key() -> str | None:
    """Local dev: .env / environment. Streamlit Cloud: app secrets."""
    key = os.getenv("OPENAI_API_KEY")
    if key:
        return key
    try:
        return st.secrets.get("OPENAI_API_KEY")
    except StreamlitSecretNotFoundError:  # no secrets file present
        return None


def load_model_override() -> None:
    """Let Streamlit Cloud secrets set OPENAI_MODEL too."""
    if os.getenv("OPENAI_MODEL"):
        return
    try:
        model = st.secrets.get("OPENAI_MODEL")
    except StreamlitSecretNotFoundError:
        return
    if model:
        os.environ["OPENAI_MODEL"] = str(model)


load_model_override()

st.title("🥗 AI Fitness & Nutrition Planner")
st.caption("Tell us about yourself in the sidebar and get a meal plan, a workout and a weekly schedule.")

# ---------------- Sidebar inputs (in a form so it only runs on submit) ----------------
with st.sidebar:
    st.header("Your stats & goals")
    with st.form("profile_form"):
        age = st.number_input("Age", min_value=16, max_value=90, value=30, step=1)
        weight_kg = st.number_input("Weight (kg)", min_value=30.0, max_value=300.0, value=70.0, step=0.5)
        height_cm = st.number_input("Height (cm)", min_value=120.0, max_value=230.0, value=170.0, step=0.5)
        activity_level = st.selectbox("Activity level", ACTIVITY_LEVELS, index=1)
        diet = st.selectbox("Dietary preference", DIET_OPTIONS)
        goal = st.selectbox("Fitness goal", GOALS)
        submitted = st.form_submit_button("Generate my plan", type="primary", use_container_width=True)
    st.caption(DISCLAIMER)

api_key = get_api_key()
if not api_key:
    st.error(
        "No API key found. Create a `.env` file containing `OPENAI_API_KEY=your-key` "
        "(or add it to your Streamlit Cloud secrets) and restart the app."
    )
    st.stop()

# ---------------- Generate ----------------
if submitted:
    profile = UserProfile(
        age=int(age),
        weight_kg=float(weight_kg),
        height_cm=float(height_cm),
        activity_level=activity_level,
        diet=diet,
        goal=goal,
    )
    client = make_client(api_key)
    try:
        with st.status("Creating your plan...", expanded=True) as status:
            st.write("Building your meal plan...")
            meal = generate_plan(client, SYSTEM_MESSAGES["meal"], profile, TASK_INSTRUCTIONS["meal"])
            st.write("Building your fitness plan...")
            fitness = generate_plan(client, SYSTEM_MESSAGES["fitness"], profile, TASK_INSTRUCTIONS["fitness"])
            st.write("Combining them into a weekly plan...")
            weekly = generate_plan(
                client,
                SYSTEM_MESSAGES["weekly"],
                profile,
                TASK_INSTRUCTIONS["weekly"],
                context=f"MEAL PLAN:\n{meal}\n\nFITNESS PLAN:\n{fitness}",
            )
            status.update(label="Your plan is ready!", state="complete", expanded=False)
        st.session_state["result"] = {
            "profile": profile,
            "meal": meal,
            "fitness": fitness,
            "weekly": weekly,
            "quote": random_quote(),
        }
    except Exception as exc:  # noqa: BLE001 - last-resort handler; friendly_error() explains it to the user
        st.session_state.pop("result", None)
        st.error(friendly_error(exc))

# ---------------- Display ----------------
result = st.session_state.get("result")
if result:
    p = result["profile"]
    st.info(
        f"**{p.goal}** plan for a {p.age}-year-old · {p.weight_kg} kg · {p.height_cm} cm "
        f"(BMI {p.bmi}) · {p.activity_level} · Diet: {p.diet}"
    )

    st.header("🍽️ Meal Plan")
    st.markdown(result["meal"])
    st.divider()

    st.header("🏋️ Fitness Plan")
    st.markdown(result["fitness"])
    st.divider()

    st.header("📅 Weekly Plan")
    st.markdown(result["weekly"])
    st.divider()

    st.markdown(f"> 💬 *{result['quote']}*")
else:
    st.write("👈 Fill in your details and click **Generate my plan** to get started.")
