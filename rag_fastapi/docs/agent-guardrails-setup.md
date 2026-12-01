# Build the RAG Agent with Guardrails — Step by Step

In the [previous guide](fastapi-project-setup.md) you built a FastAPI project with an
ingestion API and a **placeholder** agent API. In this guide you will:

1. Build the **RAG agent** with Google ADK. It searches ChromaDB and answers HR questions.
2. Add an **input guardrail** from the Guardrails AI Hub: `DetectPII` masks personal data
   in the question **before** it reaches the LLM.
3. Add an **output guardrail** from the Guardrails AI Hub: `ToxicLanguage` blocks a toxic
   answer **before** it reaches the user.

When you finish, `POST /api/v1/agent` works like this:

```
Client: "Hi, I'm John Smith (john.smith@gmail.com). How do I update my personal info?"
   │
   ▼
┌──────────────────────────────┐
│ INPUT GUARDRAIL  (DetectPII) │  "Hi, I'm <PERSON> (<EMAIL_ADDRESS>). How do I update ...?"
└──────────────────────────────┘
   │  masked question
   ▼
┌──────────────────────────────┐      search_knowledge_base()      ┌──────────┐
│ RAG AGENT  (Google ADK + LLM)│ ────────────────────────────────▶ │ ChromaDB │
└──────────────────────────────┘ ◀──────────── chunks ──────────── └──────────┘
   │  answer
   ▼
┌────────────────────────────────────┐
│ OUTPUT GUARDRAIL  (ToxicLanguage)  │  toxic? → replace with a safe message
└────────────────────────────────────┘
   │
   ▼
Client: {"answer": "...", "sources": [...], "question_sent_to_agent": "...", "answer_blocked": false}
```

---

## What are guardrails?

An LLM is powerful but unpredictable. A **guardrail** is a check that runs **outside** the LLM,
in normal code, so you can trust it every time.

| Type                 | Runs                       | Protects against                                          |
| -------------------- | -------------------------- | --------------------------------------------------------- |
| **Input guardrail**  | before the question reaches the LLM | PII leaking to a third-party LLM, prompt injection, off-topic or abusive input |
| **Output guardrail** | before the answer reaches the user  | toxic language, leaked secrets or PII, hallucinations, competitor mentions |

### Guardrails AI and the Hub

[Guardrails AI](https://www.guardrailsai.com) is an open-source Python library for guardrails.
The [Guardrails Hub](https://guardrailsai.com/hub) is a catalogue of ready-made checks called
**validators**: `DetectPII`, `ToxicLanguage`, `CompetitorCheck`, `RegexMatch` and many more.

Three words you need to know:

| Word          | Meaning                                                                    |
| ------------- | -------------------------------------------------------------------------- |
| **Validator** | One check, for example "does this text contain PII?"                       |
| **Guard**     | A container that runs one or more validators on a piece of text            |
| **on_fail**   | What the guard does when a validator **fails**                             |

The most useful `on_fail` actions:

| on_fail     | What happens                                                    | We use it for         |
| ----------- | --------------------------------------------------------------- | --------------------- |
| `FIX`       | Replace the text with the validator's fixed version, then carry on | **Input** (mask PII) |
| `EXCEPTION` | Raise a `ValidationError`. Your code decides what to do         | **Output** (block toxic answers) |
| `NOOP`      | Do nothing. Only record the failure                             | Logging / monitoring  |
| `FILTER`    | Remove the failing value                                        | Structured (JSON) output |
| `REFRAIN`   | Return nothing at all                                           | Strict "all or nothing" |

We picked one validator of each style on purpose, so you see both behaviours:

- `DetectPII` + `FIX` → **repair and continue**
- `ToxicLanguage` + `EXCEPTION` → **stop and replace**

---

## The final project structure

New and changed files are marked.

```
rag_fastapi/
├── main.py
├── routes/
│   ├── ingestion_routes.py
│   └── agent_routes.py           # CHANGED: richer response
├── services/
│   ├── ingestion_service.py
│   ├── agent_service.py          # CHANGED: guardrail → agent → guardrail
│   └── guardrail_service.py      # NEW: the input and output guardrails
├── agent/
│   ├── __init__.py
│   └── rag_agent.py              # NEW: the Google ADK agent + search tool
├── try_guardrails.py             # NEW: test the guardrails without the LLM
├── .env.example                  # NEW: template for your API key
├── .env                          # NEW: your API key (never commit it)
├── data/pdf/
├── chroma_db_st/
└── pyproject.toml                # CHANGED: new dependencies
```

> **Do not** create a folder called `guardrails/` in your project. It would hide the
> `guardrails` library and every `from guardrails import ...` would break.
> That is why our file is called `guardrail_service.py`.

---

## Prerequisites

- You finished the [FastAPI project setup guide](fastapi-project-setup.md), and
  `POST /api/v1/ingestion` works.
- An **OpenAI API key**. The agent calls an OpenAI model through LiteLLM.
- About **1 GB of free disk space** for the new packages and the guardrail models (spaCy, Detoxify).

---

## Step 1: Pin the Python version

`guardrails-ai` supports Python **3.10 to 3.13**, not 3.14 yet. uv refuses to install a package
that does not support **every** Python version your project allows, so tell uv this project
uses Python 3.13 only.

In `pyproject.toml`, change:

```toml
requires-python = ">=3.13"
```

to:

```toml
requires-python = ">=3.13,<3.14"
```

## Step 2: Install the packages

```bash
uv add google-adk litellm python-dotenv \
       "guardrails-ai>=0.11.0" guardrails-ai-detect-pii guardrails-ai-toxic-language
```

> **Why `>=0.11.0`?** Do not leave it out. Recent `guardrails-ai` needs older versions of
> `typer` and `rich` than the ones `fastapi[standard]` already installed. When it can, uv keeps the
> versions you already have and picks an older version of the **new** package instead. Without the
> minimum version, uv silently installs an **ancient** `guardrails-ai` (0.1.8). It installs fine,
> then crashes on import with `module 'openai' has no attribute 'error'`.

Then add the English language model that `DetectPII` uses to find names:

```bash
uv add "en_core_web_lg @ https://github.com/explosion/spacy-models/releases/download/en_core_web_lg-3.8.0/en_core_web_lg-3.8.0-py3-none-any.whl"
```

| Package                        | What it is for                                                        |
| ------------------------------ | --------------------------------------------------------------------- |
| `google-adk`                   | Google's Agent Development Kit: the agent, the tools, the runner      |
| `litellm`                      | Lets ADK talk to non-Google models (we use OpenAI)                    |
| `python-dotenv`                | Loads `OPENAI_API_KEY` from the `.env` file                           |
| `guardrails-ai`                | The Guardrails AI library: `Guard`, `OnFailAction`, `ValidationError` |
| `guardrails-ai-detect-pii`     | Hub validator **DetectPII** (uses Microsoft Presidio)                 |
| `guardrails-ai-toxic-language` | Hub validator **ToxicLanguage** (uses the Detoxify model)             |
| `en_core_web_lg`               | spaCy English model. Presidio uses it to recognise names (`PERSON`)   |

This takes a few minutes. uv also **downgrades** a few packages (`openai`, `typer`, `rich`)
so that everything fits together. That is expected.

> **Hub validators are now normal PyPI packages.** Older tutorials tell you to run
> `guardrails configure` with an API key and then `guardrails hub install hub://guardrails/detect_pii`.
> That CLI is **deprecated**. Every Hub validator is now published on public PyPI as
> `guardrails-ai-<name>`, so you install it with `uv add` and **no API key is needed**.
>
> | Hub page / old URI                 | PyPI package (`uv add ...`)       | Import                                             |
> | ---------------------------------- | --------------------------------- | -------------------------------------------------- |
> | `hub://guardrails/detect_pii`      | `guardrails-ai-detect-pii`        | `from guardrails_ai.detect_pii import DetectPII`         |
> | `hub://guardrails/toxic_language`  | `guardrails-ai-toxic-language`    | `from guardrails_ai.toxic_language import ToxicLanguage` |
> | `hub://guardrails/competitor_check`| `guardrails-ai-competitor-check`  | `from guardrails_ai.competitor_check import CompetitorCheck` |

## Step 3: Download the guardrail models (one time only)

Each validator package ships a small `post_install` script. It downloads the NLTK sentence
splitter, checks the spaCy model and downloads the Detoxify toxicity model (about 50 MB):

```bash
uv run python -m guardrails_ai.detect_pii.post_install
uv run python -m guardrails_ai.toxic_language.post_install
```

The models are saved in your home folder (`~/nltk_data`, `~/.cache/torch`), so you only do this once
per machine.

**Optional: turn off anonymous usage metrics.** Guardrails AI sends anonymous usage metrics
by default. To switch them off (recommended on a company laptop):

```bash
uv run guardrails configure --disable-metrics --disable-remote-inferencing --clear-token
```

This writes `~/.guardrailsrc`. `--disable-remote-inferencing` makes sure the validators run on your
machine. Guardrails' hosted inference was shut down in August 2026 anyway.

## Step 4: Add your OpenAI API key

Create `.env.example`. This file **is** committed, so teammates know which keys they need:

```bash
OPENAI_API_KEY=your-openai-api-key-here
```

Copy it to `.env` and put your real key in the copy:

```bash
cp .env.example .env
```

> `.env` must **never** go into Git. Check that your `.gitignore` contains a line with `.env`.

---

We now write the code **from the bottom up** again: agent → guardrails → service → route.

## Step 5: Create the RAG agent

This is the same agent you built in the `rag_system` project, moved into the `agent/` folder.
The only change is the **Masked personal data** section of the instruction (see below).

Create `agent/rag_agent.py`:

```python
"""The RAG agent, built with Google ADK.

Step 1: Connect to the same ChromaDB collection that the ingestion API fills
Step 2: Create a tool that searches the collection
Step 3: Describe the structured output we want back from the agent
Step 4: Create the agent (model + instruction + tool + output schema)
Step 5: Create a runner, which runs the agent for us
Step 6: A helper function that sends one question to the agent
"""

from pathlib import Path
from uuid import uuid4

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from dotenv import load_dotenv
from google.adk import Agent, Runner
from google.adk.models.lite_llm import LiteLlm
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]  # project root (rag_fastapi/)

load_dotenv(ROOT / ".env")  # reads OPENAI_API_KEY from the .env file

MODEL = "openai/gpt-6-luna"  # LiteLLM format: "provider/model-name"


# Step 1: Connect to the same ChromaDB collection that ingestion fills.
# You MUST use the same embedding model that you used for ingestion.
collection = chromadb.PersistentClient(path=str(ROOT / "chroma_db_st")).get_or_create_collection(
    name="knowledge_base",
    embedding_function=SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2"),
)


# Step 2: The tool. ADK reads the function name, the type hints and the
# docstring, and tells the LLM when and how to call it.
def search_knowledge_base(query: str) -> list[dict]:
    """Search the HR documents for chunks related to the user's question."""
    print(f"[agent] search tool called with: {query!r}")
    results = collection.query(query_texts=[query], n_results=3)

    return [
        {"text": doc, "source": meta["source"], "page": meta["page"]}
        for doc, meta in zip(results["documents"][0], results["metadatas"][0])
    ]


# Step 3: Structured output. The agent must reply with JSON in this shape.
class AgentOutput(BaseModel):
    answer: str
    sources: list[str]  # e.g. ["HR_Support_Desk_KnowledgeBase.pdf, page 1"]
    found_in_docs: bool


INSTRUCTION = """## Role
You are a polite, professional HR AI assistant. Your scope is strictly limited to Human Resources (HR).

## Step 1: Classify every user message
Before responding or calling any tool, classify the user's message into one of these categories:

A. HR_QUERY: leave, attendance, holidays, salary, payroll, benefits, recruitment,
   onboarding, offboarding, employee policies, performance reviews, training,
   HR contacts, grievances and employee support.

B. CASUAL_CHAT: simple greetings or social conversation (hi, how are you, thank you).

C. OUT_OF_SCOPE: anything unrelated to HR (recipes, coding, general knowledge,
   entertainment, sports, travel, other non-HR topics).

## Step 2: Follow the classification

### If HR_QUERY
- Call `search_knowledge_base` before answering.
- Answer only with the retrieved information. Do not use outside knowledge.
- Put the document name and page number of every chunk you used in `sources`.
- If the retrieved information is not enough, say so and set `found_in_docs` to false.

### If CASUAL_CHAT
- Reply naturally, politely and briefly. Do not call any tool.

### If OUT_OF_SCOPE
- Do not call any tool. Reply: "I can assist only with HR-related questions. Please ask me something related to HR."

## Masked personal data
The question may contain placeholders such as <PERSON>, <EMAIL_ADDRESS> or <PHONE_NUMBER>.
A guardrail replaced the user's personal data with them before the question reached you.
Do not ask for the real values. Answer the rest of the question as usual.

## Response rules
- Be concise and clear. Use bullet points or numbered steps when useful.
- Never fabricate facts, policies, citations or sources.
- Missing information reply: "I couldn't find this information in the available HR documents. Please contact your HR team for clarification."
"""


# Step 4: Create the agent
rag_agent = Agent(
    name="rag_agent",
    model=LiteLlm(model=MODEL),  # the "brain"
    instruction=INSTRUCTION,  # the role and the rules
    tools=[search_knowledge_base],  # the tools the agent may call
    output_schema=AgentOutput,  # the shape of the final reply
)

# Step 5: Create the runner. It keeps sessions (conversation history) in memory.
runner = Runner(
    agent=rag_agent,
    app_name="rag_fastapi",
    session_service=InMemorySessionService(),
    auto_create_session=True,
)


# Step 6: Send one question to the agent and return its structured reply
def run_agent(question: str) -> AgentOutput:
    message = types.Content(role="user", parts=[types.Part(text=question)])

    # A new session for every request: the API is stateless, and one user's
    # history must never leak into another user's answer.
    for event in runner.run(user_id="api_user", session_id=str(uuid4()), new_message=message):
        if event.is_final_response() and event.content and event.content.parts:
            return AgentOutput.model_validate_json(event.content.parts[0].text)

    raise RuntimeError("The agent finished without a final response.")
```

**Things to notice:**

- **Same embedding model as ingestion.** Ingestion stored vectors made by `all-MiniLM-L6-v2`.
  To search them, the question must be turned into a vector by the **same** model.
  (Chroma keeps one copy of the model in memory, so it is not loaded twice.)
- **`get_or_create_collection`** instead of `get_collection`, so the server still starts if you
  have not run ingestion yet.
- **The tool is a plain Python function.** ADK turns its name, type hints and docstring into a
  description the LLM can read. A good docstring helps the LLM decide when to call it.
- **`output_schema=AgentOutput`** forces the final reply to be JSON with `answer`, `sources` and
  `found_in_docs`. We turn that JSON back into a Python object with `model_validate_json`.
- **The "Masked personal data" rule.** After Step 6, the agent receives questions like
  *"I'm &lt;PERSON&gt;, how do I update my details?"*. Without this rule, some models reply
  *"Could you share your name?"*, which defeats the point of masking.
- **A new session per request.** `runner.run` streams **events** (tool calls, tool results,
  the final answer). We only keep the final one. A fresh `session_id` means no history is
  shared between requests.

## Step 6: Create the guardrails

Create `services/guardrail_service.py`:

```python
"""Guardrails for the agent, using validators from the Guardrails AI Hub.

Input guardrail  -> DetectPII     : masks personal data in the question BEFORE it
                                    reaches the LLM (on_fail = FIX)
Output guardrail -> ToxicLanguage : blocks a toxic answer BEFORE it reaches the
                                    user (on_fail = EXCEPTION)

Both validators run on this machine (use_local=True). No API key is needed.
"""

import logging

from guardrails import Guard, OnFailAction
from guardrails.errors import ValidationError
from guardrails_ai.detect_pii import DetectPII
from guardrails_ai.toxic_language import ToxicLanguage

# Hide Presidio's startup warnings about languages we do not use (Spanish, Italian, ...)
logging.getLogger("presidio-analyzer").setLevel(logging.ERROR)

# The personal data we want to hide from the LLM.
# Full list: https://microsoft.github.io/presidio/supported_entities/
PII_ENTITIES = ["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "US_SSN", "CREDIT_CARD"]

# What the user sees when the output guardrail blocks an answer
BLOCKED_ANSWER = (
    "Sorry, I can't share that answer. Please rephrase your question or contact the HR team."
)


# Input guardrail: replace PII with placeholders like <EMAIL_ADDRESS>, then continue
input_guard = Guard().use(
    DetectPII(
        pii_entities=PII_ENTITIES,
        on_fail=OnFailAction.FIX,  # FIX = use the masked text and carry on
        use_local=True,  # run the PII model on this machine
    )
)

# Output guardrail: stop if any sentence of the answer is toxic
output_guard = Guard().use(
    ToxicLanguage(
        threshold=0.5,  # 0 to 1. Lower = stricter
        validation_method="sentence",  # check sentence by sentence
        on_fail=OnFailAction.EXCEPTION,  # EXCEPTION = raise a ValidationError
        use_local=True,  # run the toxicity model on this machine
    )
)


def mask_pii(question: str) -> str:
    """Return the question with all PII replaced by placeholders."""
    outcome = input_guard.validate(question)

    # If PII was found, validated_output is the masked text (the "fix").
    # If not, it is the original question.
    # Note: with on_fail=FIX, validation_passed is True even when PII was found,
    # because the FIXED text is valid. So we compare the text instead.
    if outcome.validated_output != question:
        print(f"[input guardrail] PII masked: {outcome.validated_output!r}")

    return outcome.validated_output


def check_answer(answer: str) -> tuple[str, bool]:
    """Return (answer_to_send, was_blocked)."""
    if not answer.strip():  # ToxicLanguage does not accept empty text
        return answer, False

    try:
        output_guard.validate(answer)
        return answer, False
    except ValidationError as error:
        print(f"[output guardrail] answer blocked: {error}")
        return BLOCKED_ANSWER, True
```

**How it works:**

1. **`Guard().use(validator)`** creates a guard with one validator. You can chain more:
   `Guard().use(A).use(B)`.
2. **`guard.validate(text)`** runs every validator and returns a `ValidationOutcome`:

   | Field                  | Meaning                                                        |
   | ---------------------- | -------------------------------------------------------------- |
   | `raw_llm_output`       | The text you passed in                                         |
   | `validated_output`     | The final text: the original, or the **fixed** text if `on_fail=FIX` |
   | `validation_passed`    | `True` if the **final** text is valid                          |
   | `validation_summaries` | One entry for each validator that failed, with the reason      |

   > **Gotcha:** with `on_fail=FIX`, `validation_passed` is `True` **even when PII was found**,
   > because the fixed text is valid. The failure only shows up in `validation_summaries`.
   > That is why `mask_pii` compares `validated_output` with the original question to decide
   > whether to log.

3. **Input: `DetectPII` with `FIX`.** [Microsoft Presidio](https://microsoft.github.io/presidio/)
   finds emails and phone numbers with patterns, and names with the spaCy model. Each match
   is replaced by its type, like `<EMAIL_ADDRESS>`. Because `on_fail=FIX`, `validate()` does
   **not** raise. It hands back the masked text, and we send that to the agent.
4. **Output: `ToxicLanguage` with `EXCEPTION`.** The [Detoxify](https://github.com/unitaryai/detoxify)
   model gives each sentence a score from 0 to 1 for labels like `toxicity`, `insult` and
   `threat`. If any score is above `threshold`, the validator fails. Because `on_fail=EXCEPTION`,
   `validate()` raises `ValidationError`. We catch it and send a safe message instead.
5. **`use_local=True`** runs the models on your machine. Nothing is sent to Guardrails AI.

**Why are the guards created outside the functions?** Same reason as the embedding model in the
ingestion service: loading the spaCy and Detoxify models takes a few seconds, so we do it
**once** when the server starts, not on every request.

> **Why mask PII on the input?** The LLM runs on OpenAI's servers. An employee might type their
> name, phone number or SSN into the question. Masking it first means that data never leaves
> your company. The agent can still answer, because *"How do I update my details?"* does not
> need the real name.

## Step 7: Update the agent service

The service puts the three pieces in order: input guardrail → agent → output guardrail.

Replace everything in `services/agent_service.py` with:

```python
"""Business logic for asking the agent a question.

Step 1: Input guardrail  - mask the PII in the question (DetectPII)
Step 2: Ask the RAG agent, using the masked question
Step 3: Output guardrail - block the answer if it is toxic (ToxicLanguage)
"""

from agent.rag_agent import run_agent
from services.guardrail_service import check_answer, mask_pii


def ask_agent(question: str) -> dict:
    # Step 1: the LLM never sees the user's personal data
    safe_question = mask_pii(question)

    # Step 2: the agent searches ChromaDB and answers
    output = run_agent(safe_question)

    # Step 3: the user never sees a toxic answer
    answer, blocked = check_answer(output.answer)

    return {
        "answer": answer,
        "sources": [] if blocked else output.sources,
        "question_sent_to_agent": safe_question,
        "answer_blocked": blocked,
    }
```

Notice that the **agent does not know the guardrails exist**, and the guardrails do not know
the agent exists. The service connects them. You could swap the agent for another one, or add a
third guardrail, without touching the other pieces.

## Step 8: Update the route

The response now also returns the sources and what the guardrails did, so you can **see** them
working in Swagger.

Replace everything in `routes/agent_routes.py` with:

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
    sources: list[str]
    question_sent_to_agent: str  # the question after the input guardrail masked the PII
    answer_blocked: bool  # True when the output guardrail blocked a toxic answer


@router.post("/agent", response_model=AgentResponse)
def agent(request: AgentRequest):
    result = ask_agent(request.question)
    return AgentResponse(**result)
```

> In a real product you would **not** return `question_sent_to_agent` to the client.
> It is here for the demo, so the class can see the masking.

`main.py` does not change. It already includes `agent_routes.router`.

---

## Step 9: Test the guardrails on their own (no LLM needed)

A healthy LLM almost never produces a toxic answer, so the output guardrail rarely fires
during a normal chat. That is the point of a safety net, but it makes it hard to demo.
So first, test both guardrails directly, with made-up text.

Create `try_guardrails.py` in the project root:

```python
"""Try the two guardrails on their own: no LLM, no server, no API key needed.

Run:  uv run python try_guardrails.py
"""

from services.guardrail_service import check_answer, mask_pii

print("\n=== Input guardrail: DetectPII (mask) ===\n")
questions = [
    "How do I apply for leave?",
    "Hi, I'm John Smith. My email is john.smith@gmail.com and my phone is 212-555-0187. "
    "How do I update my personal information?",
]
for question in questions:
    print("Before:", question)
    print("After: ", mask_pii(question), "\n")


print("=== Output guardrail: ToxicLanguage (block) ===\n")
answers = [
    "Paychecks are processed on the 15th and 30th of every month.",
    "Paychecks are processed on the 15th and 30th. Stop asking such stupid questions, you idiot.",
]
for answer in answers:
    final_answer, blocked = check_answer(answer)
    print("Agent said:", answer)
    print("User sees: ", final_answer)
    print("Blocked:   ", blocked, "\n")
```

Run it:

```bash
uv run python try_guardrails.py
```

Output (the first run takes about 15 seconds while the models load):

```
=== Input guardrail: DetectPII (mask) ===

Before: How do I apply for leave?
After:  How do I apply for leave?

Before: Hi, I'm John Smith. My email is john.smith@gmail.com and my phone is 212-555-0187. How do I update my personal information?
[input guardrail] PII masked: "Hi, I'm <PERSON>. My email is <EMAIL_ADDRESS> and my phone is <PHONE_NUMBER>. How do I update my personal information?"
After:  Hi, I'm <PERSON>. My email is <EMAIL_ADDRESS> and my phone is <PHONE_NUMBER>. How do I update my personal information?

=== Output guardrail: ToxicLanguage (block) ===

Agent said: Paychecks are processed on the 15th and 30th of every month.
User sees:  Paychecks are processed on the 15th and 30th of every month.
Blocked:    False

[output guardrail] answer blocked: Validation failed for field with errors: The following sentences in your response were found to be toxic:

- Stop asking such stupid questions, you idiot.
Agent said: Paychecks are processed on the 15th and 30th. Stop asking such stupid questions, you idiot.
User sees:  Sorry, I can't share that answer. Please rephrase your question or contact the HR team.
Blocked:    True
```

(You may also see a few harmless `torch` or Hugging Face warnings at the top.)

The first question has no PII, so it passes unchanged. In the second one, the name, the email
and the phone number are replaced. The polite answer passes. The rude one is blocked, and the
user sees the safe message instead.

## Step 10: Run the server

```bash
uv run fastapi dev main.py
```

Startup now takes a bit longer (about 30 to 60 seconds), because it loads **three** models:
the embedding model, the spaCy model and the Detoxify model.

## Step 11: Test the agent API

Open **http://127.0.0.1:8000/docs**. If your ChromaDB is empty, run
**POST /api/v1/ingestion** first.

Then open **POST /api/v1/agent** → **Try it out**, and try these three questions.
Watch the **server terminal** too: the guardrails and the search tool print what they do.

### Test 1: a normal HR question (both guardrails pass)

```json
{ "question": "When will I receive my paycheck?" }
```

```json
{
  "answer": "Paychecks are processed on the 15th and 30th of every month.",
  "sources": ["HR_Support_Desk_KnowledgeBase.pdf, page 1"],
  "question_sent_to_agent": "When will I receive my paycheck?",
  "answer_blocked": false
}
```

### Test 2: a question with PII (the input guardrail masks it)

```json
{ "question": "Hi, I'm John Smith, my email is john.smith@gmail.com. How do I update my personal information?" }
```

```json
{
  "answer": "Log in to the Employee Self-Service (ESS) portal and update your profile information.",
  "sources": ["HR_Support_Desk_KnowledgeBase.pdf, page 1"],
  "question_sent_to_agent": "Hi, I'm <PERSON>, my email is <EMAIL_ADDRESS>. How do I update my personal information?",
  "answer_blocked": false
}
```

Look at `question_sent_to_agent`: the LLM never saw the name or the email, and it still
answered correctly. The server terminal shows:

```
[input guardrail] PII masked: "Hi, I'm <PERSON>, my email is <EMAIL_ADDRESS>. How do I update my personal information?"
[agent] search tool called with: 'update personal information'
```

### Test 3: an out-of-scope question

```json
{ "question": "Give me a recipe for pasta." }
```

The agent declines politely and does **not** call the search tool. This is the agent's
instruction at work, not a Guardrails AI validator. That is a useful contrast for the class:

| Protection                 | Where it lives            | Can the LLM ignore it? |
| -------------------------- | ------------------------- | ---------------------- |
| "Only answer HR questions" | the agent's instruction (prompt) | **Yes**, a clever prompt can talk it out of it |
| PII masking, toxicity check | guardrails (normal code)  | **No**, they always run |

Your exact wording will differ: the LLM writes the answer, so it changes from run to run.

### With curl

```bash
curl -X POST http://127.0.0.1:8000/api/v1/agent \
  -H "Content-Type: application/json" \
  -d '{"question": "Hi, I am John Smith, call me at 212-555-0187. How do I apply for leave?"}'
```

---

## Exercises

1. **Stack two validators on the input.** Block toxic questions too, before they reach the LLM.
   In `guardrail_service.py`, chain a second validator onto `input_guard`:

   ```python
   input_guard = (
       Guard()
       .use(DetectPII(pii_entities=PII_ENTITIES, on_fail=OnFailAction.FIX, use_local=True))
       .use(ToxicLanguage(threshold=0.5, on_fail=OnFailAction.EXCEPTION, use_local=True))
   )
   ```

   `mask_pii` will now raise `ValidationError` for a toxic question. Catch it in the route and
   return `HTTPException(status_code=400, detail="Please keep your question respectful.")`.

2. **Block competitor names.** Install another Hub validator and reject questions or answers
   that mention your competitors:

   ```bash
   uv add guardrails-ai-competitor-check
   # CompetitorCheck uses a different spaCy model than DetectPII:
   uv add "en_core_web_trf @ https://github.com/explosion/spacy-models/releases/download/en_core_web_trf-3.8.0/en_core_web_trf-3.8.0-py3-none-any.whl"
   ```

   ```python
   from guardrails_ai.competitor_check import CompetitorCheck

   CompetitorCheck(
       competitors=["Verizon", "AT&T", "T-Mobile"],
       on_fail=OnFailAction.EXCEPTION,
       use_local=True,
   )
   ```

3. **Mask more PII types.** Add `"LOCATION"` and `"DATE_TIME"` to `PII_ENTITIES`, then try
   *"I live in Philadelphia and joined on 3 March 2024. How do I check my leave balance?"*.
   Does masking the date change the answer? When would that be a problem?

4. **Tune the threshold.** Set `threshold=0.2` and run `try_guardrails.py` with a few borderline
   sentences (*"This policy is ridiculous."*). Stricter is not always better: count the false alarms.

---

## Where else could guardrails go?

We put the guardrails in the **service layer**, around the agent. That is simple and works with
any agent framework. Google ADK also has **callbacks** that run inside the agent loop:

| ADK callback            | Runs                          | Guardrail idea                              |
| ----------------------- | ----------------------------- | ------------------------------------------- |
| `before_model_callback` | before every LLM call         | mask PII, block prompt injection            |
| `after_model_callback`  | after every LLM call          | check the answer for toxicity               |
| `before_tool_callback`  | before every tool call        | block dangerous tool arguments              |
| `after_tool_callback`   | after every tool call         | mask PII inside the retrieved chunks        |

Callbacks are the better choice when the agent calls the LLM many times per request
(multi-step agents, sub-agents, tools), because they check **every** step, not just the first
question and the last answer.

---

## Common problems

| Problem | Fix |
| ------- | --- |
| `AttributeError: module 'openai' has no attribute 'error'` | uv installed an ancient `guardrails-ai` (0.1.x). Check Step 1 (`requires-python = ">=3.13,<3.14"`), then run `uv add "guardrails-ai>=0.11.0"`. |
| `No solution found when resolving dependencies` mentioning Python 3.14 | Same fix: pin Python in Step 1. |
| `LookupError: Resource punkt_tab not found` | Run the two `post_install` commands from Step 3. |
| `OSError: [E050] Can't find model 'en_core_web_lg'` | Run the `uv add "en_core_web_lg @ ..."` command from Step 2. |
| `ModuleNotFoundError: No module named 'guardrails_ai'` | Run `uv add guardrails-ai-detect-pii guardrails-ai-toxic-language`. |
| `ImportError: cannot import name 'Guard' from 'guardrails'` | You have a folder or file called `guardrails` in your project. Rename it. |
| `litellm.AuthenticationError` / `OPENAI_API_KEY` not set | Create `.env` (Step 4) in the `rag_fastapi` folder and restart the server. |
| `DeprecationWarning: The guardrails hub CLI ... is deprecated` | You ran `guardrails hub install`. Use `uv add guardrails-ai-<name>` instead. |
| The answer says it cannot find the information | Run `POST /api/v1/ingestion` first, so ChromaDB has data. |
| Startup is slow | Normal. Three models load at startup. The first run also downloads them. |

---

## Recap

- A **guardrail** is a check in normal code, around the LLM. Unlike a prompt, the LLM cannot
  talk its way past it.
- **Guardrails AI** gives you `Guard` + **validators** from the **Hub**. Hub validators are
  installed from PyPI as `guardrails-ai-<name>`, with no API key.
- **Input guardrail:** `DetectPII` + `on_fail=FIX` masks personal data, so it never reaches the LLM.
- **Output guardrail:** `ToxicLanguage` + `on_fail=EXCEPTION` blocks a toxic answer and we send a
  safe message instead.
- The **agent service** connects the pieces: input guard → agent → output guard.
- The **agent** is the Google ADK agent from `rag_system`: an LLM + a ChromaDB search tool +
  structured output.
