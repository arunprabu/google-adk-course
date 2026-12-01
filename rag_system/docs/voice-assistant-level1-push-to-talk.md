# Build a Voice HR Assistant (Level 1: Push-to-Talk) — Step by Step

In this guide you will turn the **text** HR assistant (`src/retrieval/retrieval_st_ui_stream.py`)
into one you can **talk to**. You click **Record**, ask a question, click **Stop**,
and the assistant **speaks** the answer. The sources still show on screen.

The agent, the tool and the vector database are the same ones you already built.
We only add **ears** (speech-to-text) and a **mouth** (text-to-speech) around them.

---

## What you will build

```
🎤 You speak: "When do I get paid?"
   │
   │  (1) EARS   speech-to-text           OpenAI  gpt-transcribe
   ▼
"When do I get paid?"   (text)
   │
   │  (2) BRAIN  ADK agent + search_knowledge_base   (same as the text version)
   ▼
answer:  "Paychecks go out on the fifteenth and the thirtieth of every month."
sources: ["HR_Support_Desk_KnowledgeBase.pdf, page 1"]
   │
   │  (3) MOUTH  text-to-speech           OpenAI  gpt-4o-mini-tts
   ▼
🔊 The assistant speaks the answer.  📄 The sources appear in the chat only.
```

### Why is this "Level 1"?

Remember the three ways two sides can talk (see this project's `README.md`):

| Level | Style | Like a… | How it feels |
| ----- | ----- | ------- | ------------ |
| **1. Push-to-talk (this guide)** | Half-duplex | Walkie-talkie | You talk, then it talks. You press a button each time. |
| 2. Hands-free | Half-duplex + voice detection | Walkie-talkie that knows when you stopped | No button. It replies when you pause. |
| 3. Live voice | Full-duplex | Phone call | Both talk at the same time. You can interrupt it. |

Level 1 is the simplest. It is three normal API calls in a row: ears → brain → mouth.
That simplicity has a cost: you will **feel the waiting time**. We will measure it in Step 9.

---

## The project structure

You add **one** file. Nothing else changes.

```
rag_system/
├── chroma_db_st/                        # The vector database (from ingestion)
├── data/pdf/                            # The HR PDF
├── docs/
│   └── voice-assistant-level1-push-to-talk.md   # This guide
├── src/
│   ├── ingestion/
│   │   └── ingestion_sentence_transformers.py
│   └── retrieval/
│       ├── retrieval_st_ui_stream.py    # The text chat version
│       └── retrieval_voice_ui.py        # NEW: the voice version
├── .env                                 # Your OPENAI_API_KEY
└── pyproject.toml
```

---

## Prerequisites

1. **You ran the ingestion.** The folder `chroma_db_st/` must exist. If it does not, run:

   ```bash
   uv run src/ingestion/ingestion_sentence_transformers.py
   ```

2. **Your OpenAI key is in `.env`.** It is the same key the text version uses.
   No new key is needed. If you have no `.env` yet, copy `.env.example` to `.env`
   and paste your key in it.

3. **A microphone** and a modern browser (Chrome, Edge, Firefox or Safari).
   Headphones help in a room full of people.

4. **No new packages.** `gradio` and `openai` are already in `pyproject.toml`.

> **⚠️ Note about the text-to-speech model (December 2026).**
> OpenAI will shut down `gpt-4o-mini-tts` (and `tts-1`, `tts-1-hd`) on **January 6, 2027**.
> Its replacement, `gpt-realtime-2.1-mini`, works only through the **Realtime API**,
> not through the `audio.speech` call we use here. After that date you must change
> Step 6: either move to the Realtime API (that is Level 3 territory), or use another
> text-to-speech provider. We keep the model name in one constant (`TTS_MODEL`),
> so the rest of the code does not change.
> Check the current list at <https://developers.openai.com/api/docs/deprecations>.

---

We now build `src/retrieval/retrieval_voice_ui.py` **from top to bottom**.
Paste each code block **below the previous one**. At the end, the blocks together
form the complete file.

## Step 1: Imports and settings

Create `src/retrieval/retrieval_voice_ui.py`:

```python
"""Level 1 voice demo: push-to-talk HR assistant (half-duplex).

Voice in  -> speech-to-text -> ADK RAG agent -> text-to-speech -> voice out

Run it from the rag_system folder:
    uv run src/retrieval/retrieval_voice_ui.py
"""

import time
from pathlib import Path

import chromadb
import gradio as gr
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from dotenv import load_dotenv
from google.adk import Agent, Runner
from google.adk.models.lite_llm import LiteLlm
from google.adk.sessions import InMemorySessionService
from google.genai import types
from openai import OpenAI
from pydantic import BaseModel

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]  # project root (rag_system/)

AGENT_MODEL = "openai/gpt-6-luna"  # the "brain" (LiteLLM format)
STT_MODEL = "gpt-transcribe"  # speech-to-text: audio file -> text
TTS_MODEL = "gpt-4o-mini-tts"  # text-to-speech: text -> audio
TTS_VOICE = "coral"  # try: alloy, ash, coral, echo, nova, sage, shimmer

openai_client = OpenAI()  # reads OPENAI_API_KEY from the environment
```

We use **three models**, one for each part of the pipeline:

| Constant      | Model               | Job                                         |
| ------------- | ------------------- | ------------------------------------------- |
| `STT_MODEL`   | `gpt-transcribe`    | **Ears.** Turns the recorded audio into text. |
| `AGENT_MODEL` | `openai/gpt-6-luna` | **Brain.** Decides, searches the PDFs, answers. |
| `TTS_MODEL`   | `gpt-4o-mini-tts`   | **Mouth.** Turns the answer text into audio. |

**Why a separate `openai_client`?** The agent talks to OpenAI through **LiteLLM**
(inside ADK). LiteLLM handles chat models. For the audio calls we use the
official `openai` package directly. Both read the same `OPENAI_API_KEY`.

## Step 2: Connect to the knowledge base (same as before)

This part is copied from the text version. The voice assistant searches the
**same** ChromaDB collection with the **same** embedding model.

```python
# ---------------------------------------------------------------------------
# Part A: the RAG agent (same knowledge base and tool as the text version)
# ---------------------------------------------------------------------------

collection = chromadb.PersistentClient(path=str(ROOT / "chroma_db_st")).get_collection(
    name="knowledge_base",
    embedding_function=SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2"
    ),
)


def search_knowledge_base(query: str):
    "search the documents for the query from the user"
    print("Agent calling search tool", query)
    results = collection.query(query_texts=[query], n_results=3)

    return [
        {"text": doc, "source": meta["source"], "page": meta["page"]}
        for doc, meta in zip(results["documents"][0], results["metadatas"][0])
    ]
```

> **Why not just import it from `retrieval_st_ui_stream.py`?** That file calls
> `.launch()` at the bottom. Importing it would start the **text** app.
> Copying ~20 lines keeps each demo file independent.

## Step 3: Create a voice-friendly agent

The agent is almost the same as the text version. Two things change.

### Change 1: the agent writes for the **ear**, not the eye

A good **text** answer has bullet points, bold words and citations like
`(HR_Support_Desk_KnowledgeBase.pdf, page 1)`. Read that aloud and it sounds terrible:
*"asterisk asterisk H R underscore Support underscore Desk…"*.

So the instruction gets a new section, **Voice rules**: short sentences, no markdown,
no file names, numbers written the way people say them.

### Change 2: the reply has two parts, **say** and **show**

We still want the sources, but only on screen. So we ask for **structured output**
(the same idea as `AgentOutput` in the `rag_fastapi` project):

| Field     | Where it goes                      |
| --------- | ---------------------------------- |
| `answer`  | Spoken out loud **and** shown in the chat |
| `sources` | Shown in the chat **only**         |

```python
# The agent replies in two parts: what to SAY, and what to SHOW.
class VoiceAnswer(BaseModel):
    answer: str  # spoken out loud, so: short, plain sentences
    sources: list[str]  # shown on screen only, never spoken


voice_agent = Agent(
    name="voice_rag_agent",
    model=LiteLlm(model=AGENT_MODEL),
    instruction="""## Role
        You are a polite, professional HR voice assistant. Your scope is strictly
        limited to Human Resources (HR). The user is TALKING to you, and your
        answer will be READ ALOUD by a text-to-speech engine.

        ## Classify every message first
        A. HR_QUERY: leave, holidays, salary, payroll, benefits, onboarding,
           policies, performance reviews, training, HR contacts, grievances.
        B. CASUAL_CHAT: greetings and small talk (hi, how are you, thank you).
        C. OUT_OF_SCOPE: anything unrelated to HR.

        ### If HR_QUERY
        - Call `search_knowledge_base` before answering.
        - Answer only with the retrieved information. Never use outside knowledge.
        - Put the document name and page number of every chunk you used in `sources`.
        - If the documents do not have the answer, say: "I couldn't find that in
          the HR documents. Please contact your HR team."

        ### If CASUAL_CHAT
        - Reply naturally and briefly. Do not call any tool. `sources` is empty.

        ### If OUT_OF_SCOPE
        - Do not call any tool. Say: "I can help only with HR questions."
          `sources` is empty.

        ## Voice rules for `answer`
        - Write for the ear, not the eye: 1 to 3 short, conversational sentences.
        - No markdown, no bullet points, no tables, no emojis, no URLs.
        - Never read out file names or page numbers. They go in `sources`.
        - Write numbers the way a person says them ("twelve days", not "12d").
        """,
    tools=[search_knowledge_base],
    output_schema=VoiceAnswer,
)

runner = Runner(
    agent=voice_agent,
    app_name="rag_voice",
    session_service=InMemorySessionService(),
    auto_create_session=True,
)
```

> **Short answers matter twice in voice.** A long answer takes longer to **generate**
> *and* longer to **listen to**. Nobody wants to hear a 200-word answer read aloud.

## Step 4: The ears — speech-to-text

Gradio saves the recording as a temporary audio file and gives us its **path**.
We send that file to OpenAI and get the text back.

```python
# ---------------------------------------------------------------------------
# Part B: the three steps of the voice pipeline
# ---------------------------------------------------------------------------


def speech_to_text(audio_path: str) -> str:
    """Step 1 (ears): turn the recorded audio file into text."""
    with open(audio_path, "rb") as audio_file:
        transcript = openai_client.audio.transcriptions.create(
            model=STT_MODEL, file=audio_file
        )
    return transcript.text.strip()
```

`"rb"` means **r**ead **b**inary: audio is bytes, not text.

## Step 5: The brain — ask the agent

This is the same `runner.run(...)` loop you know from the text version.
We wait for the **final** response and turn its JSON into a `VoiceAnswer` object.

```python
def ask_agent(question: str) -> VoiceAnswer:
    """Step 2 (brain): send the text to the ADK agent, same as a text chat."""
    message = types.Content(role="user", parts=[types.Part(text=question)])
    for event in runner.run(
        user_id="user1", session_id="voice_session_1", new_message=message
    ):
        if event.is_final_response() and event.content and event.content.parts:
            return VoiceAnswer.model_validate_json(event.content.parts[0].text)
    raise RuntimeError("The agent finished without a final response.")
```

**Why no streaming (`StreamingMode.SSE`) this time?** Two reasons:

1. The reply is JSON. Half a JSON object is not useful to show.
2. The mouth (Step 6) needs the **whole** answer before it can speak it.

The `session_id` stays the same for every question, so the agent **remembers**
the conversation. You can ask follow-up questions like *"And how do I check my balance?"*.

## Step 6: The mouth — text-to-speech

We send the answer text to OpenAI and get back an **MP3 file as bytes**.

```python
def text_to_speech(text: str) -> bytes:
    """Step 3 (mouth): turn the answer text into MP3 audio."""
    speech = openai_client.audio.speech.create(
        model=TTS_MODEL,
        voice=TTS_VOICE,
        input=text,
        instructions="Speak in a warm, calm and professional tone.",
        response_format="mp3",
    )
    return speech.content  # the MP3 file as raw bytes
```

| Parameter         | What it does                                                  |
| ----------------- | ------------------------------------------------------------- |
| `voice`           | Which voice speaks. Change `TTS_VOICE` in Step 1 to try others. |
| `instructions`    | **How** to speak: tone, speed, mood. Try *"Speak like an excited sports commentator."* |
| `response_format` | The audio format. MP3 is small and every browser plays it.    |

## Step 7: Glue the three steps together

This function runs every time you click **Stop**. It calls ears → brain → mouth.

It is a **generator**: it uses `yield` instead of `return`. Each `yield` **updates the page**.
So the user sees progress instead of a frozen screen:

| `yield` | What the user sees                                    |
| ------- | ----------------------------------------------------- |
| 1st     | Their question appears as text ("it heard me!")       |
| 2nd     | The answer text and sources appear                    |
| 3rd     | The answer is spoken                                  |

Each `yield` sends **three** values, one for each output on the page, in this order:
the chat history, the microphone (we send `None` to clear it), and the speaker.

```python
# ---------------------------------------------------------------------------
# Part C: glue the steps together for the UI
# ---------------------------------------------------------------------------


def voice_chat(audio_path, history):
    """Runs when the user clicks Stop. Each `yield` updates the page."""
    if audio_path is None:  # Stop was clicked before anything was recorded
        return

    # 1. Ears
    start = time.perf_counter()
    question = speech_to_text(audio_path)
    heard = time.perf_counter()
    if not question:
        gr.Warning("I didn't catch that. Please try again.")
        return
    history = history + [{"role": "user", "content": question}]
    yield history, None, None  # show what we heard, and clear the mic

    # 2. Brain
    reply = ask_agent(question)
    thought = time.perf_counter()
    shown = reply.answer
    if reply.sources:
        shown += "\n\n📄 Sources: " + "; ".join(reply.sources)
    history = history + [{"role": "assistant", "content": shown}]
    yield history, None, None  # show the answer while the audio is generated

    # 3. Mouth: speak only the answer, never the sources
    audio = text_to_speech(reply.answer)
    spoke = time.perf_counter()
    print(
        f"[timing] ears {heard - start:.1f}s | brain {thought - heard:.1f}s"
        f" | mouth {spoke - thought:.1f}s | total {spoke - start:.1f}s"
    )
    yield history, None, audio
```

Look at the last step: `text_to_speech(reply.answer)`. We speak **only** the answer.
The sources were added to `shown`, which goes to the chat, never to the mouth.

The `time.perf_counter()` lines measure how long each step takes. The result is
printed in the terminal. You will use it in Step 9.

## Step 8: Build the page with Gradio

The text version used `gr.ChatInterface`, a ready-made chat page.
For voice we need our own layout, so we use **`gr.Blocks`**: we pick the
components and connect them ourselves.

```python
# ---------------------------------------------------------------------------
# Part D: the Gradio page
# ---------------------------------------------------------------------------

with gr.Blocks(title="HR Voice Assistant") as demo:
    gr.Markdown(
        "# 🎙️ HR Voice Assistant\n"
        "Click **Record**, ask an HR question, then click **Stop**."
    )
    chatbot = gr.Chatbot(label="Conversation", height=400)
    mic = gr.Audio(sources=["microphone"], type="filepath", label="Your question")
    speaker = gr.Audio(label="Assistant's voice", autoplay=True, format="mp3")

    mic.stop_recording(
        fn=voice_chat,
        inputs=[mic, chatbot],
        outputs=[chatbot, mic, speaker],
    )

demo.launch()
```

| Component     | Settings                                  | Why                                        |
| ------------- | ----------------------------------------- | ------------------------------------------ |
| `gr.Chatbot`  | —                                         | Shows the conversation as text, with sources. |
| `gr.Audio` (mic) | `sources=["microphone"]`               | Record only. No file upload.               |
|               | `type="filepath"`                         | Give our function the **path** of the recording (Step 4 needs a file). |
| `gr.Audio` (speaker) | `autoplay=True`                    | Play the answer as soon as it arrives.     |
|               | `format="mp3"`                            | Our function returns MP3 bytes.            |

**The event:** `mic.stop_recording(...)` means *"when the user clicks Stop, call `voice_chat`"*.

- `inputs=[mic, chatbot]` → become the function's arguments `audio_path` and `history`.
- `outputs=[chatbot, mic, speaker]` → receive the three values of each `yield`, in that order.

The file is complete.

## Step 9: Run it

From the `rag_system` folder:

```bash
uv run src/retrieval/retrieval_voice_ui.py
```

Open **<http://127.0.0.1:7860>** in your browser. The first time you click **Record**,
the browser asks for microphone permission. Click **Allow**.

### Demo script

Try these in order. Each one shows something different.

| # | Say this                                         | What to point out                                              |
| - | ------------------------------------------------ | -------------------------------------------------------------- |
| 1 | *"Hi, how are you?"*                             | Casual chat. No tool call (check the terminal: no `Agent calling search tool`). No sources. |
| 2 | *"When do I get paid?"*                          | The agent searches the PDF. The answer is spoken, the source is only on screen. |
| 3 | *"What are the HR desk hours?"*                  | Listen to the numbers: "nine AM to six PM", not "9:00 AM–6:00 PM". |
| 4 | *"How do I apply for leave?"*                    | A normal HR answer…                                            |
| 5 | *"And how do I check my balance?"*               | …a **follow-up**. The agent remembers we were talking about leave. |
| 6 | *"Give me a recipe for biryani."*                | Out of scope. Politely refused. No tool call.                  |

### Measure the waiting time

After each question, look at the terminal:

```
[timing] ears 0.9s | brain 2.4s | mouth 1.3s | total 4.6s
```

*(Your numbers will be different.)*

This is the cost of **half-duplex**: three calls **in a row**, and the user hears
nothing until all three finish. In a text chat, 4 seconds feels fine. In a
conversation, 4 seconds of silence feels **long**. That is the reason Levels 2 and 3 exist.

---

## Troubleshooting

| Problem | Fix |
| ------- | --- |
| The browser never asks for the microphone, or recording does not start | Browsers allow the mic only on `localhost` or `https`. Open `http://127.0.0.1:7860`, **not** your computer's IP address. To share with others, use `demo.launch(share=True)`, which gives you an `https` link. |
| `Collection [knowledge_base] does not exist` | Run the ingestion first (see Prerequisites). |
| `AuthenticationError` or `api_key must be set` | Check that `.env` exists in the `rag_system` folder and has `OPENAI_API_KEY`. |
| The answer appears but no sound plays | Check your speaker/volume. Some browsers block autoplay. Click ▶ on the "Assistant's voice" player once. |
| "I didn't catch that" | The recording was empty or too short. Speak closer to the mic and record for at least a second. |
| `model_not_found` for `gpt-4o-mini-tts` | The model was shut down (see the note in Prerequisites). Change Step 6. |
| The transcript is wrong | Speak clearly and avoid background noise. Short HR words like "W-2" are hard. Spell them out. |

---

## What you learned

- A voice assistant is a **text agent with ears and a mouth**: speech-to-text → agent → text-to-speech.
- You **reused** the agent, the tool and the vector database. Voice is a layer on top.
- **Write for the ear:** short sentences, no markdown, numbers in words.
- **Say vs show:** structured output lets you speak the answer and show the sources.
- **Generators (`yield`)** in Gradio update the page step by step.
- **Half-duplex is slow:** the steps run one after another, and you can measure it.

## Going further

- **Lower the waiting time.** Speak the first sentence while the rest is still being generated
  (stream the text, and send it to text-to-speech one sentence at a time).
- **One session per user.** Everyone shares `voice_session_1` right now. Store a session ID
  per browser tab with `gr.State`.
- **Level 2: hands-free.** Wrap the same three steps with [FastRTC](https://fastrtc.org)'s
  `ReplyOnPause`. It detects when you stop talking, so there is no button.
- **Level 3: live voice.** Use ADK's live streaming (`runner.run_live` with a `LiveRequestQueue`)
  and a Gemini Live model. One model listens and speaks at the same time, and you can interrupt it.
  The `search_knowledge_base` tool works there too.
