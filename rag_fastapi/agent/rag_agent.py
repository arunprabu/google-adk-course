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
collection = chromadb.PersistentClient(
    path=str(ROOT / "chroma_db_st")
).get_or_create_collection(
    name="knowledge_base",
    embedding_function=SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2"
    ),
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
    for event in runner.run(
        user_id="api_user", session_id=str(uuid4()), new_message=message
    ):
        if event.is_final_response() and event.content and event.content.parts:
            return AgentOutput.model_validate_json(event.content.parts[0].text)

    raise RuntimeError("The agent finished without a final response.")
