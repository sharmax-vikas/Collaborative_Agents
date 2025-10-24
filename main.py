import os
import time
from typing import List, Dict, Optional

import streamlit as st
from dotenv import load_dotenv

# Optional deps; import lazily inside helpers to avoid hard failures when missing


# -----------------------------
# App Setup and Utilities
# -----------------------------

load_dotenv(override=False)

st.set_page_config(page_title="Collaborative Agents", page_icon="🤝", layout="wide")


def get_env_keys():
    return {
        "GEMINI_API_KEY": os.getenv("GEMINI_API_KEY"),
        "GOOGLE_API_KEY": os.getenv("GOOGLE_API_KEY"),
        "GOOGLE_CSE_ID": os.getenv("GOOGLE_CSE_ID"),
    }


def get_gemini_model() -> Optional[object]:
    keys = get_env_keys()
    api_key = keys.get("GEMINI_API_KEY")
    if not api_key:
        return None
    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        # Use a fast and capable default model
        model = genai.GenerativeModel("gemini-2.5-flash")
        return model
    except Exception as e:
        st.warning(f"Gemini model unavailable: {e}")
        return None


def web_search(query: str, num_results: int = 3) -> List[Dict[str, str]]:
    keys = get_env_keys()
    api_key = keys.get("GOOGLE_API_KEY")
    cse_id = keys.get("GOOGLE_CSE_ID")
    if not api_key or not cse_id:
        return []
    try:
        from googleapiclient.discovery import build

        service = build("customsearch", "v1", developerKey=api_key)
        res = (
            service.cse()
            .list(q=query, cx=cse_id, num=min(max(num_results, 1), 10))
            .execute()
        )
        items = res.get("items", [])
        out = []
        for it in items:
            out.append(
                {
                    "title": it.get("title", ""),
                    "link": it.get("link", ""),
                    "snippet": it.get("snippet", ""),
                }
            )
        return out
    except Exception as e:
        st.warning(f"Web search failed: {e}")
        return []


# -----------------------------
# Lightweight Agent Abstractions
# -----------------------------


class Agent:
    def __init__(self, name: str, skills: List[str]):
        self.name = name
        self.skills = skills

    def propose(self, goal: str, context: str, use_llm: bool, enable_search: bool) -> str:
        """Produce a short contribution toward the goal given the shared context."""
        contribution = ""
        search_bits = ""
        if enable_search:
            # Build a tiny query from goal + top skill
            top_skill = self.skills[0] if self.skills else "general"
            query = f"{goal} {top_skill}"
            results = web_search(query, num_results=2)
            if results:
                bullets = [f"- {r['title']}: {r['link']} — {r['snippet']}" for r in results]
                search_bits = "\n" + "\n".join(bullets)

        if use_llm:
            model = get_gemini_model()
            if model:
                prompt = (
                    "You are an expert collaborator. Given the team context, propose a concise, "
                    "actionable next step (2-4 sentences) leveraging your skills."
                    f"\n\nAgent: {self.name}\nSkills: {', '.join(self.skills)}"
                    f"\nGoal: {goal}\nShared context:\n{context}\n{search_bits}\n"
                )
                try:
                    resp = model.generate_content(prompt)
                    text = getattr(resp, "text", "") or "(no response)"
                    contribution = text.strip()
                except Exception as e:
                    contribution = f"[LLM error] Fallback heuristic: outline next concrete step. ({e})"
            else:
                contribution = (
                    "[LLM unavailable] Based on skills, I'll draft a practical next step using heuristics."
                )
        if not contribution:
            # Heuristic fallback
            step = self.skills[0] if self.skills else "analysis"
            contribution = (
                f"Heuristic step: Perform focused {step} related to the goal and document findings."
            )

        return f"{self.name} ({', '.join(self.skills)}):\n{contribution}"


def create_subtasks(goal: str, agents: List[Agent], use_llm: bool) -> List[Dict[str, str]]:
    if not goal.strip():
        return []
    if use_llm:
        model = get_gemini_model()
        if model:
            try:
                names = ", ".join([f"{a.name} [{'/'.join(a.skills)}]" for a in agents])
                prompt = (
                    "Break the project goal into 3-6 concrete tasks. Assign each task to the best-suited "
                    "agent from this team. Return as lines in the form: Task: <one-liner> | Owner: <agent name>.\n"
                    f"Goal: {goal}\nTeam: {names}"
                )
                resp = model.generate_content(prompt)
                text = getattr(resp, "text", "")
                tasks = []
                for line in text.splitlines():
                    if "Task:" in line and "Owner:" in line:
                        try:
                            t = line.split("Task:", 1)[1].split("|", 1)[0].strip()
                            o = line.split("Owner:", 1)[1].strip()
                            tasks.append({"task": t, "owner": o})
                        except Exception:
                            continue
                if tasks:
                    return tasks
            except Exception:
                pass
    # Heuristic fallback: map tasks to agents round-robin
    default_steps = [
        "Clarify requirements and success criteria",
        "Draft initial plan and milestones",
        "Research references and prior art",
        "Implement first prototype",
        "Test and validate",
        "Summarize results and next steps",
    ]
    tasks = []
    for i, step in enumerate(default_steps):
        owner = agents[i % max(1, len(agents))].name if agents else "Unassigned"
        tasks.append({"task": step, "owner": owner})
    return tasks


def build_consensus(goal: str, shared_log: List[str], use_llm: bool) -> str:
    if use_llm:
        model = get_gemini_model()
        if model:
            try:
                prompt = (
                    "Given the collaborative discussion below, synthesize a concise consensus plan "
                    "(bulleted) and a final recommendation (3-5 sentences). Be specific and actionable.\n\n"
                    f"Goal: {goal}\n\nDiscussion:\n" + "\n\n".join(shared_log)
                )
                resp = model.generate_content(prompt)
                text = getattr(resp, "text", "")
                if text:
                    return text.strip()
            except Exception as e:
                return f"[LLM error] Could not build consensus: {e}"
    # Heuristic fallback
    bullets = "\n".join([f"- {line[:200]}" for line in shared_log[-6:]])
    return (
        f"Consensus (heuristic) for goal: {goal}\n\nKey points:\n{bullets}\n\n"
        "Recommendation: Proceed with the most common actionable step identified above, and set a 48-hour "
        "checkpoint to review outcomes and adjust the plan."
    )


# -----------------------------
# Streamlit UI
# -----------------------------


def ensure_state():
    st.session_state.setdefault("project_goal", "")
    st.session_state.setdefault("team", [])  # List[Agent]
    st.session_state.setdefault("tasks", [])
    st.session_state.setdefault("shared_log", [])
    st.session_state.setdefault("consensus", "")


def team_panel():
    st.subheader("1) Team Formation")
    goal = st.text_area(
        "Project goal / brief",
        value=st.session_state.get("project_goal", ""),
        placeholder="Describe what you want the agents to achieve...",
        height=100,
    )
    st.session_state["project_goal"] = goal

    predefined_roles = {
        "Planner": ["planning", "requirements", "risk"],
        "Researcher": ["research", "web-search", "synthesis"],
        "Engineer": ["implementation", "coding", "testing"],
        "Reviewer": ["evaluation", "validation", "quality"],
    }

    st.write("Select team composition (edit names/skills as needed):")
    selected = st.multiselect(
        "Choose roles",
        options=list(predefined_roles.keys()),
        default=["Planner", "Researcher", "Engineer"],
        help="Start with suggested roles; you can customize below.",
    )

    # Editable agent table
    default_rows = [
        {"name": role, "skills": ", ".join(predefined_roles[role])} for role in selected
    ] or [{"name": "Agent-1", "skills": "general, analysis"}]

    edited = st.data_editor(
        default_rows,
        num_rows="dynamic",
        column_config={
            "name": st.column_config.TextColumn("Name"),
            "skills": st.column_config.TextColumn("Skills (comma-separated)"),
        },
        key="agent_editor",
    )

    if st.button("Build team", type="primary"):
        team = []
        for row in edited:
            name = (row.get("name") or "").strip() or "Agent"
            skills = [s.strip() for s in (row.get("skills") or "").split(",") if s.strip()]
            team.append(Agent(name=name, skills=skills))
        st.session_state["team"] = team
        st.success(f"Team created with {len(team)} agent(s).")

    with st.expander("Environment status"):
        keys = get_env_keys()
        st.write({k: ("SET" if bool(v) else "NOT SET") for k, v in keys.items()})


def delegation_panel():
    st.subheader("2) Task Delegation")
    team: List[Agent] = st.session_state.get("team", [])
    if not team:
        st.info("Create a team first in the Team Formation step.")
        return

    use_llm = st.toggle("Use Gemini to generate tasks", value=True)
    if st.button("Generate tasks", type="primary"):
        tasks = create_subtasks(st.session_state.get("project_goal", ""), team, use_llm)
        st.session_state["tasks"] = tasks
        st.success(f"Generated {len(tasks)} task(s). You can edit them below.")

    # Editable tasks table
    tasks_rows = (
        [{"task": t["task"], "owner": t["owner"]} for t in st.session_state.get("tasks", [])]
        or [{"task": "", "owner": (team[0].name if team else "")}]
    )
    edited = st.data_editor(
        tasks_rows,
        num_rows="dynamic",
        column_config={
            "task": st.column_config.TextColumn("Task"),
            "owner": st.column_config.TextColumn("Owner"),
        },
        key="tasks_editor",
    )

    if st.button("Save tasks"):
        st.session_state["tasks"] = [{"task": r.get("task", ""), "owner": r.get("owner", "")} for r in edited]
        st.success("Tasks updated.")


def knowledge_panel():
    st.subheader("3) Knowledge Sharing")
    team: List[Agent] = st.session_state.get("team", [])
    if not team:
        st.info("Create a team first in the Team Formation step.")
        return

    enable_search = st.toggle("Enable Web Search (Google CSE)", value=False)
    use_llm = st.toggle("Use Gemini for agent messages", value=True)

    st.markdown("Shared context (auto):")
    tasks = st.session_state.get("tasks", [])
    if tasks:
        st.code("\n".join([f"- {t['task']} (Owner: {t['owner']})" for t in tasks]), language="text")
    else:
        st.code("(No tasks yet)")

    if st.button("Run 1 collaboration round", type="primary"):
        round_messages = []
        shared_text = "\n\n".join(st.session_state.get("shared_log", []))
        for agent in team:
            msg = agent.propose(
                goal=st.session_state.get("project_goal", ""),
                context=shared_text,
                use_llm=use_llm,
                enable_search=enable_search,
            )
            round_messages.append(msg)
            time.sleep(0.1)  # tiny yield for UI
        st.session_state["shared_log"] = st.session_state.get("shared_log", []) + round_messages
        st.success(f"Round complete. {len(round_messages)} message(s) added.")

    st.markdown("Conversation log:")
    if st.session_state.get("shared_log"):
        for i, m in enumerate(st.session_state["shared_log"], 1):
            with st.expander(f"Message {i}", expanded=False):
                st.write(m)
    else:
        st.info("No messages yet. Run a collaboration round.")


def consensus_panel():
    st.subheader("4) Consensus Building")
    use_llm = st.toggle("Use Gemini to synthesize consensus", value=True)
    if st.button("Build consensus", type="primary"):
        goal = st.session_state.get("project_goal", "")
        shared_log = st.session_state.get("shared_log", [])
        consensus = build_consensus(goal, shared_log, use_llm)
        st.session_state["consensus"] = consensus
        st.success("Consensus generated.")

    if st.session_state.get("consensus"):
        st.markdown("### Final Consensus")
        st.write(st.session_state["consensus"])

    if st.button("Reset session"):
        for key in ["team", "tasks", "shared_log", "consensus"]:
            st.session_state[key] = [] if key != "consensus" else ""
        st.toast("Session reset.")


def app():
    ensure_state()
    st.title("Collaborative Agents UI")
    st.caption("Form a team, delegate tasks, share knowledge, and build consensus.")

    tabs = st.tabs(["Team Formation", "Task Delegation", "Knowledge Sharing", "Consensus"])
    with tabs[0]:
        team_panel()
    with tabs[1]:
        delegation_panel()
    with tabs[2]:
        knowledge_panel()
    with tabs[3]:
        consensus_panel()


if __name__ == "__main__":
    # Allow running as a plain script (useful in some environments),
    # but Streamlit will also execute this block.
    app()
