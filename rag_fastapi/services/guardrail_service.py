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
BLOCKED_ANSWER = "Sorry, I can't share that answer. Please rephrase your question or contact the HR team."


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
