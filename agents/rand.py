
import random

from core.agent_registry import AgentSpec, ParameterSpec
from core.bitboard_manager import BitBoardManager


class RandomAgent:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.bitboard_manager = None
        self.moves = []
        self.stats = {"simulations": 0, "strategy": "random"}

    def choose_move(
        self,
        board: list[list[int]],
        player: int,
        win_length: int
    ) -> tuple[int, int]:

        board_bit, player_bit = 0, 0
        if self.bitboard_manager is None:
            self.bitboard_manager = BitBoardManager(len(board), len(board[0]))
        
        board_bit, player_bit, board_mask = self.bitboard_manager.convert_bitboard(board, player)
        self.bitboard_manager.board_mask = board_mask
        new_moves = self.bitboard_manager.get_candidate_moves(board_bit)
        self.moves.extend(new_moves)
        
        next_move = None
        while True:
            random_index = random.randrange(len(self.moves))
            next_move = self.moves[random_index]
            if self.bitboard_manager.can_play(board_bit, next_move):
                break
            self.moves[random_index], self.moves[-1] = self.moves[-1], self.moves[random_index]
            self.moves.pop()
            
        return next_move
        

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