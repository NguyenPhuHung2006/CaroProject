import pytest

from core.simulation import get_agent_assignment


def test_alternating_agents_swap_every_other_match():
    assert get_agent_assignment(1, True) == {1: 1, 2: 2}
    assert get_agent_assignment(2, True) == {1: 2, 2: 1}
    assert get_agent_assignment(3, True) == {1: 1, 2: 2}
    assert get_agent_assignment(4, True) == {1: 2, 2: 1}


def test_agent_assignment_stays_fixed_when_alternation_is_disabled():
    for match_number in range(1, 8):
        assert get_agent_assignment(match_number, False) == {1: 1, 2: 2}


def test_match_number_must_be_positive():
    with pytest.raises(ValueError):
        get_agent_assignment(0, True)
