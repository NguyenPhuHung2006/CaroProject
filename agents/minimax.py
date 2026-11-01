from random import choice

from core.agent_registry import AgentSpec, ParameterSpec


class MinimaxAgent:
    def __init__(self, MAX_DEPTH: int, MAX_CANDIDATES: int,
                 WIN_SCORE: float, TIME_LIMIT: float) -> None:
        self.max_depth = MAX_DEPTH
        self.max_candidates = MAX_CANDIDATES
        self.win_score = WIN_SCORE
        self.time_limit = TIME_LIMIT
        self.stats = {"nodes_evaluated": 0, "cutoffs": 0, "strategy": "random placeholder"}

    def choose_move(self, board: list[list[int]], player: int,
                    win_length: int) -> tuple[int, int]:
        return (0, 0)

    def get_stats(self) -> dict[str, object]:
        return dict(self.stats)


def register_agent(registry) -> None:
    registry.register(
        AgentSpec(
            key="minimax",
            name="Minimax",
            factory=MinimaxAgent,
            description=(
                "Uses Minimax with alpha-beta pruning to find the best move."
            ),
            parameters=[
                ParameterSpec(
                    "MAX_DEPTH",
                    "Max depth",
                    int,
                    3,
                    1,
                    30
                ),
                ParameterSpec(
                    "MAX_CANDIDATES",
                    "Max candidates",
                    int,
                    10,
                    1,
                    500
                ),
                ParameterSpec(
                    "WIN_SCORE",
                    "Win score",
                    float,
                    100000.0,
                    1
                ),
                ParameterSpec(
                    "TIME_LIMIT",
                    "Time limit (seconds)",
                    float,
                    5.0,
                    0.01,
                    3600
                ),
            ],
            statistics=["time_decide", "nodes_evaluated", "cutoffs"],
        )
    )