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
