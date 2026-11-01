
import random

from core.agent_registry import AgentSpec, ParameterSpec


class RandomAgent:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.stats = {"simulations": 0, "strategy": "random"}

    def choose_move(
        self,
        board: list[list[int]],
        player: int,
        win_length: int
    ) -> tuple[int, int]:

        empty_cells = [
            (row, col)
            for row in range(len(board))
            for col in range(len(board[row]))
            if board[row][col] == 0
        ]

        if not empty_cells:
            raise RuntimeError("No legal moves remain.")

        self.stats = {
            "simulations": 0,
            "strategy": "random"
        }

        return self.rng.choice(empty_cells)

    def get_stats(self) -> dict[str, object]:
        return dict(self.stats)


def register_agent(registry) -> None:
    registry.register(
        AgentSpec(
            key="rand",
            name="Random",
            factory=RandomAgent,
            description="Randomly selects a legal move using a configurable seed.",
            parameters=[
                ParameterSpec(
                    "seed",
                    "Random seed (same seed produces reproducible choices)",
                    int,
                    42,
                    0,
                    2**32 - 1,
                ),
            ],
            statistics=["time_decide", "simulations"],
        )
    )