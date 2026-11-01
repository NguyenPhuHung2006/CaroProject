from random import choice

from core.agent_registry import AgentSpec, ParameterSpec
from core.bitboard_manager import BitBoardManager

class MCTSAgent:
    def __init__(self, NUM_SIMULATIONS: int, C: float,
                 MAX_DEPTH: int, TIME_LIMIT: float) -> None:
        self.NUM_SIMULATIONS = NUM_SIMULATIONS
        self.C = C
        self.MAX_DEPTH = MAX_DEPTH
        self.TIME_LIMIT = TIME_LIMIT
        self.board_manager = None
        self.stats = {"simulations": 0, "strategy": "random placeholder"}

    def choose_move(self, board: list[list[int]], player: int,
                    win_length: int) -> tuple[int, int]:
        
        if self.board_manager is None:
            self.board_manager = BitBoardManager(board, player)
        return (0, 0)
            
    def get_stats(self) -> dict[str, object]:
        return dict(self.stats)


def register_agent(registry) -> None:
    registry.register(
        AgentSpec(
            key="mcts",
            name="MCTS",
            factory=MCTSAgent,
            description=(
                "Uses MCTS with UCT to select promising moves through simulations"
            ),
            parameters=[
                ParameterSpec(
                    "NUM_SIMULATIONS",
                    "Number of simulations",
                    int,
                    1000,
                    1,
                    10_000_000,
                ),
                ParameterSpec(
                    "C",
                    "Exploration constant (C)",
                    float,
                    1.414,
                    0
                ),
                ParameterSpec(
                    "MAX_DEPTH",
                    "Max depth",
                    int,
                    20,
                    1,
                    500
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
            statistics=["time_decide", "simulations"],
        )
    )
