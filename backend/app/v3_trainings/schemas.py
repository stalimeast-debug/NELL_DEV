"""Pydantic v2 schemas and strict TrainingContent validator (zero FastAPI/Starlette imports)."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.v3_trainings.errors import InvalidTrainingSchemaError

MAX_TRAINING_CARDS = 30
MAX_TRAINING_QUIZ_ITEMS = 20


def _require_non_empty_str(value: Any, path: str) -> str:
    if not isinstance(value, str):
        raise InvalidTrainingSchemaError(
            f"Field '{path}' must be a non-empty string.",
            {"path": path},
        )
    stripped = value.strip()
    if not stripped:
        raise InvalidTrainingSchemaError(
            f"Field '{path}' must be a non-empty string.",
            {"path": path},
        )
    return stripped


def _optional_nullable_str(value: Any, path: str) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidTrainingSchemaError(
            f"Field '{path}' must be a string or null.",
            {"path": path},
        )
    stripped = value.strip()
    return stripped or None


def validate_training_content(raw: Any) -> dict[str, Any]:
    """Validate canonical AI-authorable TrainingContent (schema_version == 1)."""
    if not isinstance(raw, dict):
        raise InvalidTrainingSchemaError(
            "Training content must be a JSON object.",
            {"path": "content"},
        )

    schema_version = raw.get("schema_version")
    if isinstance(schema_version, bool) or schema_version != 1 or not isinstance(schema_version, int):
        raise InvalidTrainingSchemaError(
            "Training content schema_version must be integer 1.",
            {"path": "content.schema_version"},
        )

    summary = _require_non_empty_str(raw.get("summary"), "content.summary")

    raw_cards = raw.get("cards")
    if not isinstance(raw_cards, list):
        raise InvalidTrainingSchemaError(
            "Training content 'cards' must be an array.",
            {"path": "content.cards"},
        )
    if len(raw_cards) < 1 or len(raw_cards) > MAX_TRAINING_CARDS:
        raise InvalidTrainingSchemaError(
            f"Training content 'cards' must contain between 1 and {MAX_TRAINING_CARDS} items.",
            {"path": "content.cards", "count": len(raw_cards)},
        )

    cards: list[dict[str, Any]] = []
    seen_card_ids: set[str] = set()
    for idx, card in enumerate(raw_cards):
        card_path = f"content.cards[{idx}]"
        if not isinstance(card, dict):
            raise InvalidTrainingSchemaError(
                f"Card at '{card_path}' must be an object.",
                {"path": card_path},
            )
        card_id = _require_non_empty_str(card.get("id"), f"{card_path}.id")
        if card_id in seen_card_ids:
            raise InvalidTrainingSchemaError(
                f"Duplicate card id '{card_id}' at '{card_path}.id'.",
                {"path": f"{card_path}.id"},
            )
        seen_card_ids.add(card_id)
        title = _require_non_empty_str(card.get("title"), f"{card_path}.title")
        body_md = _require_non_empty_str(card.get("body_md"), f"{card_path}.body_md")
        tip = _optional_nullable_str(card.get("tip"), f"{card_path}.tip")
        normalized_card: dict[str, Any] = {
            "id": card_id,
            "title": title,
            "body_md": body_md,
        }
        if tip is not None:
            normalized_card["tip"] = tip
        cards.append(normalized_card)

    raw_quiz = raw.get("quiz")
    if raw_quiz is None:
        raw_quiz = []
    if not isinstance(raw_quiz, list):
        raise InvalidTrainingSchemaError(
            "Training content 'quiz' must be an array.",
            {"path": "content.quiz"},
        )
    if len(raw_quiz) > MAX_TRAINING_QUIZ_ITEMS:
        raise InvalidTrainingSchemaError(
            f"Training content 'quiz' may contain at most {MAX_TRAINING_QUIZ_ITEMS} items.",
            {"path": "content.quiz", "count": len(raw_quiz)},
        )

    quiz: list[dict[str, Any]] = []
    seen_quiz_ids: set[str] = set()
    for idx, item in enumerate(raw_quiz):
        q_path = f"content.quiz[{idx}]"
        if not isinstance(item, dict):
            raise InvalidTrainingSchemaError(
                f"Quiz item at '{q_path}' must be an object.",
                {"path": q_path},
            )
        q_id = _require_non_empty_str(item.get("id"), f"{q_path}.id")
        if q_id in seen_quiz_ids:
            raise InvalidTrainingSchemaError(
                f"Duplicate quiz id '{q_id}' at '{q_path}.id'.",
                {"path": f"{q_path}.id"},
            )
        seen_quiz_ids.add(q_id)
        question = _require_non_empty_str(item.get("question"), f"{q_path}.question")
        raw_options = item.get("options")
        if not isinstance(raw_options, list) or len(raw_options) < 2:
            raise InvalidTrainingSchemaError(
                f"Quiz options at '{q_path}.options' must be an array of at least 2 non-empty strings.",
                {"path": f"{q_path}.options"},
            )
        options = [
            _require_non_empty_str(opt, f"{q_path}.options[{opt_idx}]")
            for opt_idx, opt in enumerate(raw_options)
        ]
        correct_index = item.get("correct_index")
        if (
            isinstance(correct_index, bool)
            or not isinstance(correct_index, int)
            or correct_index < 0
            or correct_index >= len(options)
        ):
            raise InvalidTrainingSchemaError(
                f"Quiz 'correct_index' at '{q_path}.correct_index' must be an integer between 0 and {len(options) - 1}.",
                {"path": f"{q_path}.correct_index"},
            )
        explanation = _optional_nullable_str(item.get("explanation"), f"{q_path}.explanation")
        normalized_q: dict[str, Any] = {
            "id": q_id,
            "question": question,
            "options": options,
            "correct_index": correct_index,
        }
        if explanation is not None:
            normalized_q["explanation"] = explanation
        quiz.append(normalized_q)

    return {
        "schema_version": 1,
        "summary": summary,
        "cards": cards,
        "quiz": quiz,
    }


class TrainingCreateRequest(BaseModel):
    title: str
    description: Optional[str] = None
    category: str
    duration_minutes: int
    content: Any
    submit_for_review: bool = True


class TrainingUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    duration_minutes: Optional[int] = None
    content: Optional[Any] = None
    submit_for_review: Optional[bool] = None


class TrainingReviewRequest(BaseModel):
    decision: Literal["published", "rejected"]
    review_note: Optional[str] = None


class TrainingCompleteRequest(BaseModel):
    quiz_answers: Optional[dict[str, int]] = None
    show_badge: bool = False


class ShiftReminderRequest(BaseModel):
    kind: Literal["confirmation_72h", "reminder_24h"]


class ShiftConfirmRequest(BaseModel):
    status: Literal["confirmed", "declined"]
    reason: Optional[str] = Field(default=None, max_length=500)
    release_slot: bool = False
