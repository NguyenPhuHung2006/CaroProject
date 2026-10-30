"""MCTS UI adapter template. Put no tree/search implementation here.

Connect this class to your existing MCTS implementation by changing
choose_move() and, if necessary, __init__().
"""
from core.agent_registry import AgentSpec, ParameterSpec


class MCTSAgent:
    def __init__(self, NUM_SIMULATIONS: int, C: float,
                 MAX_DEPTH: int, TIME_LIMIT: float) -> None:
        self.NUM_SIMULATIONS = NUM_SIMULATIONS
        self.C = C
        self.MAX_DEPTH = MAX_DEPTH
        self.TIME_LIMIT = TIME_LIMIT
        self.stats: dict[str, object] = {"simulations": 0}

    def choose_move(self, board: list[list[int]], player: int,
                    win_length: int) -> tuple[int, int]:
        """Return (row, col) using your existing MCTS agent."""
        raise NotImplementedError(
            "Connect MCTSAgent.choose_move() to your existing MCTS implementation."
        )

    def get_stats(self) -> dict[str, object]:
        return self.stats


def register_agent(registry) -> None:
    registry.register(
        AgentSpec(
            key="temp",
            name="temp",
            factory=MCTSAgent,
            description="test",
            parameters=[
                ParameterSpec("NUM_SIMULATIONS", "Number of simulations", int, 1000, 1, 10_000_000),
                ParameterSpec("C", "Exploration constant (C)", float, 1.414, 0),
                ParameterSpec("MAX_DEPTH", "Max depth", int, 20, 1, 500),
                ParameterSpec("TIME_LIMIT", "Time limit (seconds)", float, 5.0, 0.01, 3600),
            ],
            statistics=["time_decide", "simulations"],
        )
    )
