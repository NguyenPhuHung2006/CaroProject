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
    winning_line: list[tuple[int, int]] = field(default_factory=list)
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

        winning_line = self._get_winning_line(row, col, player)
        if len(winning_line) >= self.win_length:
            self.winner = player
            self.winning_line = winning_line
        elif all(cell != 0 for board_row in self.board for cell in board_row):
            self.winner = 0
        else:
            self.current_player = 2 if player == 1 else 1
        return True

    def _get_winning_line(self, row: int, col: int, player: int) -> list[tuple[int, int]]:
        """Return the full contiguous run through the latest move, if any."""
        directions = ((0, 1), (1, 0), (1, 1), (1, -1))
        for dr, dc in directions:
            negative: list[tuple[int, int]] = []
            r, c = row - dr, col - dc
            while (
                0 <= r < self.board_size
                and 0 <= c < self.board_size
                and self.board[r][c] == player
            ):
                negative.append((r, c))
                r -= dr
                c -= dc

            positive: list[tuple[int, int]] = []
            r, c = row + dr, col + dc
            while (
                0 <= r < self.board_size
                and 0 <= c < self.board_size
                and self.board[r][c] == player
            ):
                positive.append((r, c))
                r += dr
                c += dc

            line = list(reversed(negative)) + [(row, col)] + positive
            if len(line) >= self.win_length:
                return line
        return []
