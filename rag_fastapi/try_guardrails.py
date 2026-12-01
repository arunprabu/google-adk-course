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
