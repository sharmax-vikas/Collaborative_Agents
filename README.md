# Collaborative Agents UI

This project provides a Streamlit-based UI to experiment with a team of simple collaborative agents:

- Team Formation: assemble agents with complementary skills
- Task Delegation: generate and assign tasks
- Knowledge Sharing: agents contribute messages, optionally with web search
- Consensus Building: synthesize a final plan via Gemini or heuristics

## Prerequisites

- Python 3.12+
- A `.env` file in the project root with the following keys (values optional but recommended):
  - `GEMINI_API_KEY` — for Google Gemini generation
  - `GOOGLE_API_KEY` — for Google Custom Search API
  - `GOOGLE_CSE_ID` — your Custom Search Engine ID

Example `.env` (do not commit secrets):

```env
GEMINI_API_KEY=your_gemini_key_here
GOOGLE_API_KEY=your_google_key_here
GOOGLE_CSE_ID=your_cse_id_here
```

## Install

Using PowerShell on Windows:

```powershell
# Optional: create and activate a virtual environment
python -m venv .venv ; .\.venv\Scripts\Activate.ps1

# Install runtime dependencies
python -m pip install --upgrade pip
python -m pip install streamlit python-dotenv google-generativeai google-api-python-client
```

## Run

```powershell
streamlit run main.py
```

The app opens in your browser. Use the tabs to form a team, generate tasks, run collaboration rounds, and build consensus.

## Notes

- If API keys are missing, the app falls back to simple heuristics, so you can still test the flow.
- Web search requires both `GOOGLE_API_KEY` and `GOOGLE_CSE_ID`.
- Gemini calls use the `gemini-2.5-flash` model by default.

