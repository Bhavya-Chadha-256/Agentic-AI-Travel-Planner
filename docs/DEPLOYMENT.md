# Deployment

## Streamlit Community Cloud (current)

| Setting | Value |
|---|---|
| Repository | `Bhavya-Chadha-256/Agentic-AI-Travel-Planner` |
| Branch | `main` |
| Main file | `app.py` |
| Python | 3.11 |
| URL | https://agentic-ai-development-travel-planner.streamlit.app/ |

Every push to `main` redeploys automatically. Dependencies come from `requirements.txt`; theme settings from `.streamlit/config.toml`.

### Secrets

Open the app's **Settings → Secrets** and paste TOML. Only what you set is used; everything has a safe default.

```toml
# Written summary of the itinerary + CrewAI engine (?engine=crew)
LLM_MODEL = "anthropic/claude-sonnet-4-5"
ANTHROPIC_API_KEY = "sk-ant-..."

# Live data (optional)
USE_WEATHER = "true"          # Open-Meteo, no key — on by default
USE_LIVE_APIS = "false"       # Google Routes + OpenStreetMap restaurants
GOOGLE_MAPS_API_KEY = ""
```

`app.py` mirrors string secrets into environment variables at start-up, so the same names work locally in a `.env` file or shell.

### Sleep and wake

Free-tier apps sleep after inactivity and show a wake-up page on the next visit. The first wake after a dependency change takes a couple of minutes while packages install; later wakes take a few seconds. Open the URL a few minutes before a demo.

### Branch policy

`main` is the live app. Work happens on `develop` and is merged only after `pytest` and the headless app check in CI pass, so a visitor never sees a half-finished change.

## Run locally

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                       # optional: add keys
streamlit run app.py
```

Command line, without the UI:

```bash
python cli.py "Plan a 4-day trip to Dubai with AED 5,000, I love culture and beaches"
python cli.py "..." --engine both --format json      # compare engines (crew needs an LLM key)
python scripts/evaluate.py                           # reproduce the evaluation table
pytest                                               # 30 tests, offline
```

## Docker (optional)

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```

```bash
docker build -t dubai-planner . && docker run -p 8501:8501 --env-file .env dubai-planner
```
