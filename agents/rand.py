import random

from core.agent_registry import AgentSpec, ParameterSpec
from core.bitboard_manager import BitBoardManager


class RandomAgent:
    """Uniformly choose one of the currently empty board cells."""

    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.bitboard_manager: BitBoardManager | None = None
        self.stats = {}

    def choose_move(
        self,
        board: list[list[int]],
        player: int,
        win_length: int,
    ) -> tuple[int, int]:
        if not board or not board[0]:
            raise ValueError("The board must contain at least one cell.")

        n_rows = len(board)
        n_cols = len(board[0])
        if any(len(row) != n_cols for row in board):
            raise ValueError("The board must be rectangular.")

        if (
            self.bitboard_manager is None
            or self.bitboard_manager.n_rows != n_rows
            or self.bitboard_manager.n_cols != n_cols
        ):
            self.bitboard_manager = BitBoardManager(n_rows, n_cols)

        board_bit, _, board_mask = self.bitboard_manager.convert_bitboard(board, player)
        self.bitboard_manager.board_mask = board_mask

        empty_moves_bit = board_mask & ~board_bit
        if empty_moves_bit == 0:
            raise ValueError("No legal moves remain on the board.")

        return self.bitboard_manager.get_random_move_from_bit(
            empty_moves_bit,
            self.rng,
        )

    def get_stats(self) -> dict[str, object]:
        return dict(self.stats)


def register_agent(registry) -> None:
    registry.register(
        AgentSpec(
            key="rand",
            name="Random",
            factory=RandomAgent,
            description="Uniformly selects one of all currently empty cells using a configurable seed.",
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
            statistics=["time_decide"],
        )
    )
