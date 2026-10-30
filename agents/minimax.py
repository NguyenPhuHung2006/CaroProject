"""Temporary random-move Minimax adapter.

Replace choose_move() with your actual Minimax call when the UI is ready.
The UI does not implement or depend on a search tree here.
"""
from random import choice

from core.agent_registry import AgentSpec, ParameterSpec


class MinimaxAgent:
    def __init__(self, max_depth: int, max_candidates: int,
                 win_score: float, time_limit: float) -> None:
        self.max_depth = max_depth
        self.max_candidates = max_candidates
        self.win_score = win_score
        self.time_limit = time_limit
        self.stats = {"nodes_evaluated": 0, "cutoffs": 0, "strategy": "random placeholder"}

    def choose_move(self, board: list[list[int]], player: int,
                    win_length: int) -> tuple[int, int]:
        empty_cells = [
            (row, col)
            for row in range(len(board))
            for col in range(len(board[row]))
            if board[row][col] == 0
        ]
        if not empty_cells:
            raise RuntimeError("No legal moves remain.")
        self.stats = {
            "nodes_evaluated": 0,
            "cutoffs": 0,
            "strategy": "random placeholder",
        }
        return choice(empty_cells)

    def get_stats(self) -> dict[str, object]:
        return dict(self.stats)


def register_agent(registry) -> None:
    registry.register(
        AgentSpec(
            key="minimax",
            name="Minimax",
            factory=MinimaxAgent,
            description="Temporary random-move agent; replace with your Minimax implementation.",
            parameters=[
                ParameterSpec("max_depth", "Max depth", int, 3, 1, 30),
                ParameterSpec("max_candidates", "Max candidates", int, 10, 1, 500),
                ParameterSpec("win_score", "Win score", float, 100000.0, 1),
                ParameterSpec("time_limit", "Time limit (seconds)", float, 5.0, 0.01, 3600),
            ],
            statistics=["time_decide", "nodes_evaluated", "cutoffs"],
        )
    )
