"""The few rules of French that every layer needs to speak to the person."""

SPACE = "\u00a0"  # the number stays with its word


def counted(count: int, one: str, many: str) -> str:
    """« 1 mail », « 3 mails »."""
    return f"{count}{SPACE}{many if count > 1 else one}"
