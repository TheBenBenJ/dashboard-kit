"""The models the « Discuter » panel offers: Claude's by its own program, or those plugged in around this one.

The page shows no conversation when the list is empty.
"""

from __future__ import annotations

from core.given import AiModel, given_ai

CLAUDE_MODELS = (AiModel("sonnet", "Sonnet", "claude.ai"), AiModel("opus", "Opus", "claude.ai"))


def chat_models() -> tuple[AiModel, ...]:
    """The models a message can be sent to, the first one by default."""
    around = given_ai()
    return CLAUDE_MODELS if around is None else around.models


def is_chat_model(name: object) -> bool:
    """Whether a message can be sent to this one."""
    return any(model.id == name for model in chat_models())
