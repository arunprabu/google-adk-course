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
TTS_VOICE = "nova"  # try: alloy, ash, coral, echo, nova, sage, shimmer

openai_client = OpenAI()  # reads OPENAI_API_KEY from the environment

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


def ask_agent(question: str) -> VoiceAnswer:
    """Step 2 (brain): send the text to the ADK agent, same as a text chat."""
    message = types.Content(role="user", parts=[types.Part(text=question)])
    for event in runner.run(
        user_id="user1", session_id="voice_session_1", new_message=message
    ):
        if event.is_final_response() and event.content and event.content.parts:
            return VoiceAnswer.model_validate_json(event.content.parts[0].text)
    raise RuntimeError("The agent finished without a final response.")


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
