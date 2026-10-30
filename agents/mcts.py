"""Temporary random-move MCTS adapter.

Replace choose_move() with your actual MCTS call when the UI is ready.
The UI does not implement or depend on an MCTS tree here.
"""
from random import choice

from core.agent_registry import AgentSpec, ParameterSpec


class MCTSAgent:
    def __init__(self, NUM_SIMULATIONS: int, C: float,
                 MAX_DEPTH: int, TIME_LIMIT: float) -> None:
        self.NUM_SIMULATIONS = NUM_SIMULATIONS
        self.C = C
        self.MAX_DEPTH = MAX_DEPTH
        self.TIME_LIMIT = TIME_LIMIT
        self.stats = {"simulations": 0, "strategy": "random placeholder"}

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
        # Zero is intentional: the temporary policy does not run MCTS simulations.
        self.stats = {"simulations": 0, "strategy": "random placeholder"}
        return choice(empty_cells)

    def get_stats(self) -> dict[str, object]:
        return dict(self.stats)


def register_agent(registry) -> None:
    registry.register(
        AgentSpec(
            key="mcts",
            name="MCTS",
            factory=MCTSAgent,
            description="Temporary random-move agent; replace with your MCTS implementation.",
            parameters=[
                ParameterSpec("NUM_SIMULATIONS", "Number of simulations", int, 1000, 1, 10_000_000),
                ParameterSpec("C", "Exploration constant (C)", float, 1.414, 0),
                ParameterSpec("MAX_DEPTH", "Max depth", int, 20, 1, 500),
                ParameterSpec("TIME_LIMIT", "Time limit (seconds)", float, 5.0, 0.01, 3600),
            ],
            statistics=["time_decide", "simulations"],
        )
    )
