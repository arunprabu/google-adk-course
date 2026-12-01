# Build a Simple FastAPI Project — Step by Step

In this guide you will build a small web API with **FastAPI**. It has two endpoints:

| Method | URL                 | What it does                                                         |
| ------ | ------------------- | -------------------------------------------------------------------- |
| POST   | `/api/v1/ingestion` | Reads the PDFs in `data/pdf`, splits them into chunks and saves them in a vector database (ChromaDB) |
| POST   | `/api/v1/agent`     | Placeholder for now. It returns a fixed message. We will build the agent later. |

You do **not** need any API keys. The embedding model runs on your own machine.

---

## The final project structure

```
rag_fastapi/
├── main.py                     # Starts the app and connects the routes
├── routes/                     # URLs (endpoints) live here
│   ├── __init__.py
│   ├── ingestion_routes.py
│   └── agent_routes.py
├── services/                   # Business logic lives here
│   ├── __init__.py
│   ├── ingestion_service.py
│   └── agent_service.py
├── agent/                      # The agent will live here (empty for now)
│   └── __init__.py
├── data/
│   └── pdf/                    # Put your PDF files here
├── chroma_db_st/               # The vector database (created automatically)
├── docs/
│   └── fastapi-project-setup.md   # This guide
└── pyproject.toml              # Project settings and dependencies
```

### Why three folders?

Each folder has **one job**:

- **routes/** receives the HTTP request and returns the response. It does not contain logic.
- **services/** does the actual work (reading PDFs, saving to the database, calling the agent).
- **agent/** will contain the agent itself.

A request flows like this:

```
Client (browser / curl)
   │
   ▼
routes/       →   services/       →   agent/ (later)
(the URL)         (the logic)         (the "brain")
```

Keeping these separate makes the code easier to read, test and change later.

---

## Prerequisites

- **Python 3.12 or newer**. Check with `python3 --version` (Windows: `python --version`).
- **uv**, a fast tool that manages Python projects and packages.

Install uv:

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Close and reopen your terminal, then check it works:

```bash
uv --version
```

---

## Step 1: Create the project

```bash
mkdir rag_fastapi
cd rag_fastapi
uv init
```

`uv init` creates `pyproject.toml`, `main.py`, `README.md` and `.python-version`.

## Step 2: Install the packages

```bash
uv add "fastapi[standard]" chromadb pypdf sentence-transformers
```

| Package                 | What it is for                                                  |
| ----------------------- | --------------------------------------------------------------- |
| `fastapi[standard]`     | FastAPI plus the web server (`uvicorn`) and the `fastapi` command |
| `chromadb`              | The vector database                                             |
| `pypdf`                 | Reads text from PDF files                                       |
| `sentence-transformers` | The embedding model (runs locally, no API key)                  |

This can take a few minutes, because `sentence-transformers` is a large package.
uv also creates a virtual environment in a `.venv` folder for you.

## Step 3: Create the folders

```bash
mkdir routes services agent docs
mkdir -p data/pdf
touch routes/__init__.py services/__init__.py agent/__init__.py
```

> **Windows users:** create the folders and the empty `__init__.py` files in VS Code instead
> (right-click in the Explorer → New Folder / New File).

**What is `__init__.py`?** An empty file that tells Python "this folder is a package".
It lets us write imports like `from services.ingestion_service import ingest_pdfs`.

Now **copy one or more PDF files into `data/pdf/`**. You can use any PDF that contains text.
This repo includes `data/pdf/HR_Support_Desk_KnowledgeBase.pdf` as a sample.

> **Tip:** if your project has a `.gitignore` file, add `chroma_db_st/` to it.
> The database is generated, so it should not go into Git.

---

We will now write the code **from the bottom up**: services → routes → main.
This way, every file we import already exists.

## Step 4: Create the ingestion service

### What does ingestion do?

Before an agent can answer questions about our PDFs, we must prepare them:

1. **Load** the PDF files and read the text, page by page.
2. **Chunk** the text: split it into small pieces of 1000 characters. Each piece overlaps the previous one by 200 characters, so a sentence cut at the edge is not lost.
3. **Set up an embedding model.** We use `all-MiniLM-L6-v2` from sentence-transformers. It runs on your machine.
4. **Embed**: the model turns each chunk into a list of numbers (a *vector*). Chunks with similar meaning get similar vectors.
5. **Connect** to ChromaDB, a database made for storing and searching vectors.
6. **Save** the chunks and their vectors in a ChromaDB *collection* (like a table).

Create `services/ingestion_service.py`:

```python
"""Business logic for ingesting PDFs into the vector database (naive RAG).

Step 1: Load the PDF files and read the content
Step 2: Break the content into chunks (by following the chunking strategy)
Step 3: Set up the embedding model (sentence transformers - needs NO api key)
Step 4: The embedding model turns each chunk into a vector embedding
Step 5: Set up ChromaDB and connect to it
Step 6: Create a collection in ChromaDB and save the chunks + embeddings
"""

from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]  # project root (rag_fastapi/)
PDF_FOLDER = ROOT / "data" / "pdf"

# Chunking Strategy
CHUNK_SIZE = 1000  # characters
CHUNK_OVERLAP = 200  # characters


# Step 1: Load the PDF files
def load_pdfs(folder: Path) -> list[dict]:
    pages = []
    for pdf in folder.glob("*.pdf"):
        for page_num, page in enumerate(PdfReader(pdf).pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                pages.append({"text": text, "source": pdf.name, "page": page_num})
    return pages


# Step 2: Break the content into chunks (by following the chunking strategy)
def chunk_pages(pages: list[dict]) -> list[dict]:
    chunks = []
    for p in pages:
        chunk_num = 1
        for i in range(0, len(p["text"]), CHUNK_SIZE - CHUNK_OVERLAP):
            chunk = p["text"][i : i + CHUNK_SIZE].strip()
            if chunk:
                chunks.append(
                    {
                        "id": f"{p['source']}_page{p['page']}_chunk{chunk_num}",  # file1.pdf_page1_chunk1
                        "text": chunk,
                        "metadata": {"source": p["source"], "page": p["page"]},
                    }
                )
                chunk_num += 1
    return chunks


# Step 3 & 4: Set up the embedding model (sentence transformers is our pick)
embedding_fn = SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")

# Step 5: Set up ChromaDB and connect to it (saved on disk)
vector_db_client = chromadb.PersistentClient(path=str(ROOT / "chroma_db_st"))

# Step 6: Create the collection in ChromaDB
collection = vector_db_client.get_or_create_collection(
    name="knowledge_base", embedding_function=embedding_fn
)


def ingest_pdfs() -> dict:
    """Run the full ingestion and return a summary."""
    pages = load_pdfs(PDF_FOLDER)
    chunks = chunk_pages(pages)

    # ChromaDB does not accept an empty list, so only save if we have chunks
    if chunks:
        collection.upsert(
            ids=[c["id"] for c in chunks],
            documents=[c["text"] for c in chunks],  # original text
            metadatas=[c["metadata"] for c in chunks],
        )

    return {
        "pages_loaded": len(pages),
        "chunks_created": len(chunks),
        "total_chunks_in_db": collection.count(),
    }
```

**Things to notice:**

- `embedding_fn`, `vector_db_client` and `collection` are created **outside** any function.
  This code runs **once**, when the server starts, not on every request.
  Loading the embedding model is slow, so we only want to do it once.
- We never call the embedding model ourselves. We give `embedding_fn` to the collection,
  and ChromaDB creates the vectors for us when we save the text.
- `upsert` means "insert, or update if the ID already exists". Every chunk has a fixed ID
  like `HR_Support_Desk_KnowledgeBase.pdf_page1_chunk1`, so running ingestion twice
  does **not** create duplicates.

## Step 5: Create the agent service (placeholder)

The agent is not built yet. For now, the service just returns a fixed message,
so that the `/api/v1/agent` endpoint already works.

Create `services/agent_service.py`:

```python
"""Business logic for asking the agent a question.

TODO: The agent is not built yet. We will create it in the agent/ folder
and call it from here.
"""


def ask_agent(question: str) -> str:
    return "The agent is not implemented yet."
```

## Step 6: Create the routes

Create `routes/ingestion_routes.py`:

```python
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.ingestion_service import ingest_pdfs

router = APIRouter()


# What we send back to the client
class IngestionResponse(BaseModel):
    pages_loaded: int
    chunks_created: int
    total_chunks_in_db: int


@router.post("/ingestion", response_model=IngestionResponse)
def ingest():
    result = ingest_pdfs()

    if result["pages_loaded"] == 0:
        raise HTTPException(status_code=404, detail="No PDF files found in the data/pdf folder")

    return IngestionResponse(**result)
```

Create `routes/agent_routes.py`:

```python
from fastapi import APIRouter
from pydantic import BaseModel

from services.agent_service import ask_agent

router = APIRouter()


# What the client sends to us
class AgentRequest(BaseModel):
    question: str


# What we send back to the client
class AgentResponse(BaseModel):
    answer: str


@router.post("/agent", response_model=AgentResponse)
def agent(request: AgentRequest):
    answer = ask_agent(request.question)
    return AgentResponse(answer=answer)
```

**New ideas in this step:**

- **`APIRouter`** is a mini app that holds a group of related endpoints. We plug it into the main app in the next step.
- **`@router.post("/ingestion")`** means "run this function when someone sends a POST request to `/ingestion`".
- **`BaseModel`** (from Pydantic) describes the shape of the JSON.
  - `AgentRequest` describes what the client must send. FastAPI **checks the input automatically**: if the client forgets the `question` field, FastAPI returns a `422` error for you.
  - `IngestionResponse` and `AgentResponse` describe what we send back.
- The ingestion endpoint has **no request body**. It always reads the PDFs from `data/pdf`.
- **`HTTPException`** stops the request and sends an error to the client.
  Here we return `404 Not Found` when there are no PDFs to ingest.

## Step 7: Wire everything together in `main.py`

Replace everything in `main.py` with:

```python
from fastapi import FastAPI

from routes import agent_routes, ingestion_routes

app = FastAPI(title="RAG FastAPI")

# Every route in these files gets the "/api/v1" prefix
app.include_router(ingestion_routes.router, prefix="/api/v1", tags=["Ingestion"])
app.include_router(agent_routes.router, prefix="/api/v1", tags=["Agent"])


@app.get("/")
def home():
    return {"message": "RAG FastAPI is running"}
```

The `prefix="/api/v1"` is added in front of every route, so `/ingestion` becomes `/api/v1/ingestion`.

**Why `v1`?** It is the API version. If we later need to make breaking changes, we can add `/api/v2` without breaking apps that still use `v1`.

---

## Step 8: Run the server

Make sure you are inside the `rag_fastapi` folder, then run:

```bash
uv run fastapi dev main.py
```

**Be patient.** Starting the server takes about 15 to 30 seconds, because it loads the embedding model.
The **first** time is slower, because the model (about 90 MB) is downloaded from the internet.

When it is ready, you will see:

```
Server started at http://127.0.0.1:8000
Documentation at http://127.0.0.1:8000/docs
Application startup complete.
```

`dev` mode **restarts automatically** when you save a `.py` file (and loads the model again, so wait a few seconds).
Stop the server with `Ctrl + C`.

## Step 9: Test the APIs

### Option A: Swagger UI in the browser (easiest)

1. Open **http://127.0.0.1:8000/docs**.
2. Click **POST /api/v1/ingestion** → **Try it out** → **Execute**. There is no body to fill in.
3. You should get a response like this (your numbers depend on your PDFs):
   ```json
   {
     "pages_loaded": 3,
     "chunks_created": 6,
     "total_chunks_in_db": 6
   }
   ```
4. Open **POST /api/v1/agent** → **Try it out**, enter the body below and click **Execute**:
   ```json
   { "question": "How many leave days do I get?" }
   ```
   You will get `{"answer": "The agent is not implemented yet."}`. That is expected for now.

FastAPI builds this documentation page for you from your code.

### Option B: curl in the terminal (macOS / Linux / Git Bash)

Open a **second** terminal (keep the server running in the first one).

```bash
# 1. Ingest the PDFs
curl -X POST http://127.0.0.1:8000/api/v1/ingestion
```

Response:

```json
{"pages_loaded":3,"chunks_created":6,"total_chunks_in_db":6}
```

```bash
# 2. Call the agent
curl -X POST http://127.0.0.1:8000/api/v1/agent \
  -H "Content-Type: application/json" \
  -d '{"question": "How many leave days do I get?"}'
```

Response:

```json
{"answer":"The agent is not implemented yet."}
```

### Try these too

- **Run ingestion again.** `total_chunks_in_db` stays the same, because `upsert` replaces chunks that have the same ID.
- **Add another PDF** to `data/pdf` and run ingestion again. `total_chunks_in_db` goes up.
- **Restart the server** and look at the `chroma_db_st/` folder. Your data is still there, because ChromaDB saves it on disk.
- **Move all PDFs out of `data/pdf`** and run ingestion. You get a **404** error with the message `No PDF files found in the data/pdf folder`.
- **Send an empty body `{}`** to `/api/v1/agent`. FastAPI returns a **422** error saying `question` is required.

---

## Common problems

| Problem | Fix |
| ------- | --- |
| `ModuleNotFoundError: No module named 'routes'` | Run the command from **inside** the `rag_fastapi` folder. |
| The server takes a long time to start | Normal. It is loading the embedding model. The first start also downloads it. |
| `Warning: You are sending unauthenticated requests to the HF Hub` | Safe to ignore. It only means the model was downloaded without a Hugging Face account. |
| `404 No PDF files found in the data/pdf folder` | Copy at least one PDF into `data/pdf`. |
| `pages_loaded` is `0` but the PDF is there | The PDF is probably a scanned image with no text. Try a different PDF. |
| `Address already in use` | Another app is using port 8000. Run `uv run fastapi dev main.py --port 8001`. |
| `422 Unprocessable Content` | The JSON body is missing a field or has a typo. Compare it with the examples above. |
| `uv: command not found` | Close and reopen the terminal after installing uv. |

---

## Recap

- **routes/** = the URLs. They check the input and return the response.
- **services/** = the logic. Routes call services.
- **agent/** = the agent. It is empty for now. Later, services will call it.
- **Ingestion** = load PDFs → chunk → embed → save in ChromaDB.
- **Pydantic models** describe the request and response and validate input for free.
- **`/docs`** gives you interactive API documentation for free.

**Next:** we will build the agent in the `agent/` folder. It will search the `knowledge_base`
collection in ChromaDB for chunks related to the question and use them to answer.
