from random import choice
from math import log2, tanh

from core.agent_registry import AgentSpec, ParameterSpec
from core.bitboard_manager import BitBoardManager


class MinimaxNode:
    def __init__(
        self,
        score: float,
        flag: str,
        candidate_moves: list[tuple[int, int]] | None = None,
        best_move: tuple[int, int] | None = None,
    ):
        self.score = score
        self.flag = flag
        self.untried_moves = candidate_moves
        self.best_move = best_move


class MinimaxAgent:
    def __init__(
        self,
        MAX_DEPTH: int,
        MAX_CANDIDATES: int,
        WIN_SCORE: float,
        TIME_LIMIT: float,
    ) -> None:
        self.MAX_DEPTH = MAX_DEPTH
        self.MAX_CANDIDATES = MAX_CANDIDATES
        self.WIN_SCORE = WIN_SCORE
        self.TIME_LIMIT = TIME_LIMIT
        self.bitboard_manager = None
        self.stats = {
            "nodes_evaluated": 0,
            "cutoffs": 0,
            "reused_nodes": 0,
            "strategy": "Minimax",
        }

    def compute_score(
        self, 
        board_bit: int, 
        player_bit: int, 
        win_length: int
    ) -> float:
        score = 0.0
        
        for length in range(2, win_length):
            count_both_open, count_one_open, _, _ = (
                self.bitboard_manager.get_extendable_info(
                    board_bit,
                    player_bit,
                    length
                )
            )
            
            pattern_weight = 4.0 ** (length - 2)
        
            both_open_score = log2(1 + count_both_open)
            one_open_score = log2(1 + count_one_open)
        
            score += pattern_weight * (
                both_open_score
                + 0.5 * one_open_score
            )
        return score

    def evaluate(
        self,
        board_bit: int,
        player_bit: int,
        win_length: int,
        depth: int | None = None
    ) -> float:
        
        opponent_bit = self.bitboard_manager.get_opponent_bit(
            board_bit,
            player_bit,
        )
        
        max_score = self.WIN_SCORE - (0 if depth is None else depth)
        
        if self.bitboard_manager.is_win(player_bit, win_length):
            return max_score
        if self.bitboard_manager.is_win(opponent_bit, win_length):
            return -max_score
        
        player_score = self.compute_score(
            board_bit, 
            player_bit, 
            win_length
        )
        opponent_score = self.compute_score(
            board_bit, 
            opponent_bit, 
            win_length
        )
        score_diff = player_score - opponent_score
        
        max_pattern_weight = 4.0 ** (win_length - 3)
        
        scale = max(0.5, 0.5 * max_pattern_weight)
        
        normalized_score = tanh(score_diff / scale)
        
        return max_score * 0.95 * normalized_score

    def minimax(
        self,
        board_bit: int,
        player_bit: int,
        win_length: int,
        depth: int = 0,
        alpha: float = -float("inf"),
        beta: float = float("inf"),
        maximizing: bool = True,
        is_agent_turn: bool = True,
    ) -> float:
        self.stats["nodes_evaluated"] += 1
        node = self.bitboard_manager.get_element_from_table(
            board_bit,
            player_bit,
        )
        if node is not None:
            self.stats["reused_nodes"] += 1
            if node.flag == "terminal":
                return node.score
            if node.flag == "upper_bound":
                beta = min(beta, node.score)
            elif node.flag == "lower_bound":
                alpha = max(alpha, node.score)
            if alpha >= beta:
                self.stats["cutoffs"] += 1
                return node.score

        if depth >= self.MAX_DEPTH or self.bitboard_manager.is_terminal(
            board_bit,
            player_bit,
            win_length,
        ):
            flag = "terminal"
            score = self.evaluate(
                board_bit, 
                player_bit, 
                win_length,
                depth,
            )
            node = MinimaxNode(score, flag)
            self.bitboard_manager.set_element_to_table(
                board_bit,
                player_bit,
                node,
            )
            return score

        best_score = None
        untried_moves = None
        best_move = None
        if node:
            best_score = node.score
            untried_moves = node.untried_moves
            best_move = node.best_move
        else:
            best_score = -float("inf") if maximizing else float("inf")
            untried_moves = self.bitboard_manager.get_candidate_moves(
                board_bit,
                max_candidates=self.MAX_CANDIDATES,
                shuffle=True,
            )

        while untried_moves:
            move = untried_moves[-1]
            new_board_bit, new_player_bit = self.bitboard_manager.play_move(
                board_bit,
                player_bit,
                move,
                is_agent_turn,
            )
            score = self.minimax(
                new_board_bit,
                new_player_bit,
                win_length,
                depth + 1,
                alpha,
                beta,
                not maximizing,
                not is_agent_turn,
            )
            untried_moves.pop()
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
                self.stats["cutoffs"] += 1
                break

        flag = "lower_bound" if maximizing else "upper_bound"
        node = MinimaxNode(best_score, flag, untried_moves, best_move)
        self.bitboard_manager.set_element_to_table(
            board_bit,
            player_bit,
            node,
        )
        return best_score

    def choose_move(
        self,
        board: list[list[int]],
        player: int,
        win_length: int,
    ) -> tuple[int, int]:
        board_bit, player_bit = 0, 0
        self.bitboard_manager = BitBoardManager(len(board), len(board[0]))
        board_bit, player_bit, board_mask = self.bitboard_manager.convert_bitboard(
            board,
            player,
        )
        self.bitboard_manager.board_mask = board_mask

        self.stats["nodes_evaluated"] = 0
        self.stats["cutoffs"] = 0
        self.stats["reused_nodes"] = 0

        self.minimax(
            board_bit,
            player_bit,
            win_length,
        )
        return self.bitboard_manager.get_element_from_table(
            board_bit,
            player_bit,
        ).best_move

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
                    30,
                ),
                ParameterSpec(
                    "MAX_CANDIDATES",
                    "Max candidates",
                    int,
                    50,
                    1,
                    500,
                ),
                ParameterSpec(
                    "WIN_SCORE",
                    "Win score",
                    float,
                    1_000_000.0,
                    1,
                ),
                ParameterSpec(
                    "TIME_LIMIT",
                    "Time limit (seconds)",
                    float,
                    5.0,
                    0.01,
                    3600,
                ),
            ],
            statistics=["time_decide", "nodes_evaluated", "cutoffs", "reused_nodes"],
        )
    )
