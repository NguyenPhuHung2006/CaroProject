"""Small Gomoku/Caro rules engine used by the UI.

This is only board/move/win handling. It contains no Minimax, MCTS,
minimax tree, MCTS tree, or other search implementation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class GameState:
    board_size: int
    win_length: int
    board: list[list[int]] = field(init=False)
    current_player: int = 1
    winner: int | None = None  # 1, 2, or 0 for draw
    history: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.board = [[0 for _ in range(self.board_size)] for _ in range(self.board_size)]

    @property
    def is_over(self) -> bool:
        return self.winner is not None

    def play(self, row: int, col: int) -> bool:
        if self.is_over:
            return False
        if not (0 <= row < self.board_size and 0 <= col < self.board_size):
            return False
        if self.board[row][col] != 0:
            return False

        player = self.current_player
        self.board[row][col] = player
        self.history.append({"player": player, "row": row, "col": col})

        if self._has_won(row, col, player):
            self.winner = player
        elif all(cell != 0 for board_row in self.board for cell in board_row):
            self.winner = 0
        else:
            self.current_player = 2 if player == 1 else 1
        return True

    def _has_won(self, row: int, col: int, player: int) -> bool:
        directions = ((0, 1), (1, 0), (1, 1), (1, -1))
        for dr, dc in directions:
            count = 1
            for sign in (-1, 1):
                r, c = row + sign * dr, col + sign * dc
                while (
                    0 <= r < self.board_size
                    and 0 <= c < self.board_size
                    and self.board[r][c] == player
                ):
                    count += 1
                    r += sign * dr
                    c += sign * dc
            if count >= self.win_length:
                return True
        return False
