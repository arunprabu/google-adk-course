# RAG FastAPI

A simple FastAPI project with two endpoints:

- `POST /api/v1/ingestion` reads the PDFs in `data/pdf`, chunks them and saves them in ChromaDB
- `POST /api/v1/agent` answers HR questions with a Google ADK RAG agent, protected by two
  Guardrails AI Hub validators:
  - **input guardrail** `DetectPII`: masks personal data before the question reaches the LLM
  - **output guardrail** `ToxicLanguage`: blocks a toxic answer before it reaches the user

## Run

```bash
cp .env.example .env          # then put your OpenAI API key in .env
uv sync
uv run python -m guardrails_ai.detect_pii.post_install       # one time: download models
uv run python -m guardrails_ai.toxic_language.post_install   # one time: download models
uv run fastapi dev main.py
```

Then open http://127.0.0.1:8000/docs (startup takes ~30-60 seconds while the models load).

Try the guardrails on their own, without the LLM or an API key:

```bash
uv run python try_guardrails.py
```

## Guides

1. [docs/fastapi-project-setup.md](docs/fastapi-project-setup.md): the FastAPI project and the ingestion API
2. [docs/agent-guardrails-setup.md](docs/agent-guardrails-setup.md): the RAG agent with input and output guardrails
