
import random

from core.agent_registry import AgentSpec, ParameterSpec
from core.bitboard_manager import BitBoardManager


class RandomAgent:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.bitboard_manager = None
        self.stats = {"strategy": "Random"}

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
        
        candidate_moves_bit = self.bitboard_manager.get_candidate_moves_bit(board_bit)
        winning_moves_bit = self.bitboard_manager.get_winning_moves_bit(
            player_bit,
            candidate_moves_bit,
            win_length
        )
        if winning_moves_bit > 0:
            return self.bitboard_manager.get_random_move_from_bit(winning_moves_bit, self.rng)
        
        opponent_bit = self.bitboard_manager.get_opponent_bit(
            board_bit,
            player_bit
        )
        
        blocking_moves_bit = self.bitboard_manager.get_winning_moves_bit(
            opponent_bit,
            candidate_moves_bit,
            win_length
        )
        if blocking_moves_bit > 0:
            return self.bitboard_manager.get_random_move_from_bit(blocking_moves_bit)
        
        return self.bitboard_manager.get_random_move_from_bit(candidate_moves_bit)
        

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
            statistics=["time_decide"],
        )
    )