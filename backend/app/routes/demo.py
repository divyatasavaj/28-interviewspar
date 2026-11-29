"""Public, stateless practice feedback for the guided first-session walkthrough."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.answer_guidance import answer_guidance
from app.delivery import DeliveryObservation, delivery_feedback
from app.interview_flow import evaluate_answer

router = APIRouter(prefix="/interview", tags=["guided demo"])

DEMO_QUESTION = {
    "id": "demo-teamwork",
    "round": "hr",
    "type": "text",
    "evaluation_kind": "behavioral",
    "prompt": "Tell me about a project or responsibility you owned. What did you contribute?",
}


class DemoAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=12000)
    delivery: DeliveryObservation | None = None

    @field_validator("answer")
    @classmethod
    def nonblank_answer(cls, value):
        if not value.strip():
            raise ValueError("Speak an answer or choose the example answer")
        return value.strip()


@router.post("/demo-feedback")
def demo_feedback(body: DemoAnswer):
    if body.delivery and body.delivery.transcript.strip() != body.answer:
        raise HTTPException(422, "The spoken transcript must match the answer being reviewed.")
    guidance = {
        **answer_guidance(DEMO_QUESTION),
        "example_label": "Example of an answer about your contribution",
        "example": (
            "In a class booking project, I owned the confirmation screen. "
            "I noticed users could not tell whether a request had saved, so I added distinct "
            "loading, success, and failure states. I tested failed requests and retries with "
            "the backend developer, then asked classmates to complete a booking. "
            "Their feedback helped me simplify the messages. We delivered the screen for our demo, "
            "and I learned to test what users see when a request fails as carefully as the happy path."
        ),
    }
    return {
        "evaluation": evaluate_answer(DEMO_QUESTION, body.answer, allow_ai=False),
        "guidance": guidance,
        "delivery": delivery_feedback(body.delivery, body.answer),
    }
