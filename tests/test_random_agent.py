"""Quick standalone checks for the uniform RandomAgent baseline."""
from agents.rand import RandomAgent


def test_random_agent_can_choose_any_empty_cell():
    board = [[0 for _ in range(9)] for _ in range(9)]
    board[4][4] = 1
    board[0][0] = 2

    move = RandomAgent(seed=7).choose_move(board, player=1, win_length=5)

    assert 0 <= move[0] < 9
    assert 0 <= move[1] < 9
    assert board[move[0]][move[1]] == 0


def test_random_agent_is_reproducible_with_same_seed():
    board = [[0 for _ in range(9)] for _ in range(9)]
    board[4][4] = 1
    board[0][0] = 2

    first = RandomAgent(seed=1234)
    second = RandomAgent(seed=1234)
    moves_first = [first.choose_move(board, 1, 5) for _ in range(5)]
    moves_second = [second.choose_move(board, 1, 5) for _ in range(5)]

    assert moves_first == moves_second


def test_random_agent_raises_when_board_is_full():
    board = [[1, 2], [2, 1]]
    try:
        RandomAgent(seed=1).choose_move(board, player=1, win_length=3)
    except ValueError as error:
        assert "No legal moves" in str(error)
    else:
        raise AssertionError("Expected a ValueError when no legal moves remain")
