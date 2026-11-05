from random import choice
import random

from core.agent_registry import AgentSpec, ParameterSpec
from core.bitboard_manager import BitBoardManager

class MinimaxNode:
    def __init__(self, depth: int, score: float, candidate_moves: list[tuple[int, int]], best_move: tuple[int, int]):
        self.depth = depth
        self.score = score
        self.candidate_moves = candidate_moves
        self.best_move = best_move

class MinimaxAgent:
    def __init__(self, MAX_DEPTH: int, MAX_CANDIDATES: int,
                 WIN_SCORE: float, TIME_LIMIT: float) -> None:
        self.MAX_DEPTH = MAX_DEPTH
        self.MAX_CANDIDATES = MAX_CANDIDATES
        self.WIN_SCORE = WIN_SCORE
        self.TIME_LIMIT = TIME_LIMIT
        self.bitboard_manager = None
        self.stats = {"nodes_evaluated": 0, "cutoffs": 0, "strategy": "random placeholder"}
        
    def evaluate(self, board_bit: int, player_bit: int, win_length: int) -> float:
        if self.bitboard_manager.is_win(player_bit, win_length):
            return self.WIN_SCORE
        elif self.bitboard_manager.is_opponent_win(board_bit, player_bit, win_length):
            return -self.WIN_SCORE
        elif self.bitboard_manager.is_draw(board_bit, player_bit, win_length):
            return 0
        return 0
        
    def minimax(self, board_bit: int, player_bit: int, win_length: int, depth: int, alpha: float, beta: float, 
                maximizing: bool = True, is_agent_turn: bool = True) -> float:
        node = self.bitboard_manager.get_element_from_table(board_bit, player_bit)
        if node is not None:
            return node.score
            
        if depth == 0 or self.bitboard_manager.is_terminal(board_bit, player_bit, win_length):
            return self.evaluate(board_bit, player_bit, win_length)
        
        best_score = -float("inf") if maximizing else float("inf")
        candidate_moves = self.bitboard_manager.get_candidate_moves(board_bit, shuffle=True)
        best_move = None
        for i in range(min(self.MAX_CANDIDATES, len(candidate_moves))):
            move = candidate_moves[i]
            new_board_bit, new_player_bit = self.bitboard_manager.play_move(board_bit, player_bit, move, is_agent_turn)
            score = self.minimax(new_board_bit, new_player_bit, win_length, depth - 1, alpha, beta, not maximizing, not is_agent_turn)
            if maximizing:
                if score > best_score:
                    best_score = score
                    best_move = move
                alpha = max(alpha, best_score)
            else:
                if score < best_score:
                    best_score = score
                    best_move = move
                beta = min(beta, best_score)
            
            if alpha >= beta:
                break
        
        self.bitboard_manager.set_element_to_table(board_bit, player_bit, MinimaxNode(depth, best_score, candidate_moves, best_move))
        return best_score

    def choose_move(self, board: list[list[int]], player: int, win_length: int) -> tuple[int, int]:
        board_bit, player_bit = 0, 0
        self.bitboard_manager = BitBoardManager(len(board), len(board[0]))
        board_bit, player_bit, board_mask = self.bitboard_manager.convert_bitboard(board, player)
        self.bitboard_manager.board_mask = board_mask
        
        self.minimax(board_bit, player_bit, win_length, self.MAX_DEPTH, -float("inf"), float("inf"))
        return self.bitboard_manager.get_element_from_table(board_bit, player_bit).best_move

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