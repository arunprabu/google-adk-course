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
    print("Here's the  question with masked PII")
    print(safe_question)

    # Step 2: the agent searches ChromaDB and answers
    output = run_agent(safe_question)
    print("LLM's output")
    print(output.answer)

    # Step 3: the user never sees a toxic answer
    answer, blocked = check_answer(output.answer)

    return {
        "answer": answer,
        "sources": [] if blocked else output.sources,
        "question_sent_to_agent": safe_question,
        "answer_blocked": blocked,
    }
