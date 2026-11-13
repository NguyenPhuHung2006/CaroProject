"""Pure helpers for repeatable bot-vs-bot simulation scheduling."""


def get_agent_assignment(match_number: int, alternate_agents: bool) -> dict[int, int]:
    """Map player seats to the originally selected agent slots for one match.

    Match numbering is one-based: odd matches use the original assignment,
    while even matches swap the two agents when alternation is enabled.
    """
    if match_number < 1:
        raise ValueError("match_number must be at least 1")

    if alternate_agents and match_number % 2 == 0:
        return {1: 2, 2: 1}
    return {1: 1, 2: 2}
