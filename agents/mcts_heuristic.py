from random import choice
import random
import time
from math import log2

from core.agent_registry import AgentSpec, ParameterSpec
from core.bitboard_manager import BitBoardManager
import math

class MCTSEdge:
    def __init__(self, move: tuple[int, int], child):
        self.move = move
        self.child = child
        self.n_visits = 0
        self.total_reward = 0
        
    def compute_uct(self, C: float, n_prev_visits: int):
        exploitation = self.total_reward / self.n_visits
        exploration = C * math.sqrt(
            math.log(n_prev_visits) / self.n_visits
        )
        return exploitation + exploration

class MCTSNode:
    def __init__(self, untried_moves: list[tuple[int, int]]):
        self.n_visits = 0
        self.edges = []
        self.untried_moves = untried_moves

    def get_max_uct(self, C: float, eps=1e-5):
        best_node = None
        best_edge = None
        best_move = None
        max_uct = -float("inf")
        for edge in self.edges:
            uct = edge.compute_uct(C, self.n_visits)
            if uct > max_uct:
                max_uct = uct
                best_node = edge.child
                best_edge = edge
                best_move = edge.move
            elif abs(uct - max_uct) <= eps:
                if random.randrange(2) == 0:
                    best_node = edge.child
                    best_edge = edge
                    best_move = edge.move

        return best_node, best_edge, best_move

    def get_max_visit_move(self):
        best_move = None
        max_visit = -float("inf")
        for edge in self.edges:
            if edge.n_visits > max_visit:
                best_move = edge.move
                max_visit = edge.n_visits
            elif edge.n_visits == max_visit:
                if random.randrange(2) == 0:
                    best_move = edge.move
                    max_visit = edge.n_visits

        return best_move


class MCTSHeuristicAgent:
    def __init__(
        self,
        NUM_SIMULATIONS: int,
        C: float,
        TIME_LIMIT: float,
        WIN_SCORE: float,
        MAX_ROLLOUT_LENGTH: int,
    ) -> None:
        self.NUM_SIMULATIONS = NUM_SIMULATIONS
        self.C = C
        self.TIME_LIMIT = TIME_LIMIT
        self.WIN_SCORE = WIN_SCORE
        self.LOSS_SCORE = -WIN_SCORE
        self.DRAW_SCORE = 0
        self.MAX_ROLLOUT_LENGTH = MAX_ROLLOUT_LENGTH
        self.bitboard_manager = None
        self.root = None
        self.stats = {"simulations": 0, "reused_nodes": 0, "nodes_evaluated": 0, "strategy": "MCTS"}
        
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
        win_length: int
    ) -> float:
        opponent_bit = self.bitboard_manager.get_opponent_bit(
            board_bit,
            player_bit
        )
        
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

        normalized_score = math.tanh(score_diff / scale)

        return self.WIN_SCORE * 0.95 * normalized_score
        
    def get_rollout_move(
        self,
        board_bit: int,
        player_bit: int,
        win_length: int,
        candidate_moves_bit: int
    ) -> tuple[int, int]:
        
        opponent_bit = self.bitboard_manager.get_opponent_bit(
            board_bit,
            player_bit
        )
        
        player_winning_moves_bit = self.bitboard_manager.get_winning_moves_bit(
            player_bit,
            candidate_moves_bit,
            win_length
        )
        if player_winning_moves_bit > 0:
            return self.bitboard_manager.get_random_move_from_bit(player_winning_moves_bit)
        
        opponent_winning_moves_bit = self.bitboard_manager.get_winning_moves_bit(
            opponent_bit,
            candidate_moves_bit,
            win_length
        )
        if opponent_winning_moves_bit > 0:
            return self.bitboard_manager.get_random_move_from_bit(opponent_winning_moves_bit)
        
        for length in range(win_length - 2, 1, -1):
            _, _, both_open_bit, one_open_bit = (
                self.bitboard_manager.get_extendable_info(
                    board_bit,
                    player_bit,
                    length,
                )
            )
            if both_open_bit:
                return self.bitboard_manager.get_random_move_from_bit(both_open_bit)

            if one_open_bit:
                return self.bitboard_manager.get_random_move_from_bit(one_open_bit)

            _, _, both_open_bit, one_open_bit = (
                self.bitboard_manager.get_extendable_info(
                    board_bit,
                    opponent_bit,
                    length,
                )
            )

            if both_open_bit:
                return self.bitboard_manager.get_random_move_from_bit(both_open_bit)

            if one_open_bit:
                return self.bitboard_manager.get_random_move_from_bit(one_open_bit)
        
        return self.bitboard_manager.get_random_move_from_bit(candidate_moves_bit)
    
    def roll_out(
        self,
        board_bit: int,
        player_bit: int,
        win_length: int,
        is_agent_turn: bool,
    ) -> float:
        is_created_by_agent = not is_agent_turn
        agent_turn = is_agent_turn
        candidate_moves_bit = self.bitboard_manager.get_candidate_moves_bit(board_bit)

        for _ in range(self.MAX_ROLLOUT_LENGTH):
            if candidate_moves_bit == 0:
                break
            move = None
            opponent_bit = self.bitboard_manager.get_opponent_bit(
                board_bit,
                player_bit
            )
            current_player_bit = player_bit if agent_turn else opponent_bit
            move = self.get_rollout_move(
                board_bit,
                current_player_bit,
                win_length,
                candidate_moves_bit
            )
            
            board_bit, player_bit = self.bitboard_manager.play_move(
                board_bit,
                player_bit,
                move,
                agent_turn
            )
            if self.bitboard_manager.is_win(
                player_bit, 
                win_length
            ):
                return self.WIN_SCORE if is_created_by_agent else self.LOSS_SCORE
            if self.bitboard_manager.is_opponent_win(
                board_bit,
                player_bit,
                win_length
            ):
                return self.LOSS_SCORE if is_created_by_agent else self.WIN_SCORE

            agent_turn = not agent_turn
            candidate_moves_bit = self.bitboard_manager.get_candidate_moves_bit(board_bit)
            
        if self.bitboard_manager.is_draw(
            board_bit,
            player_bit,
            win_length
        ):
            return self.DRAW_SCORE

        heuristic_score = self.evaluate(
            board_bit,
            player_bit,
            win_length
        )
        return heuristic_score if is_created_by_agent else -heuristic_score

    def simulate(
        self,
        node: MCTSNode,
        board_bit: int,
        player_bit: int,
        win_length: int,
        is_agent_turn: bool = True,
    ) -> float:
        self.stats["nodes_evaluated"] += 1
        node.n_visits += 1
        current_score = None
        is_agent_win = self.bitboard_manager.is_win(player_bit, win_length)
        is_opponent_win = self.bitboard_manager.is_opponent_win(
            board_bit,
            player_bit,
            win_length,
        )
        if is_agent_win or is_opponent_win:
            current_score = self.WIN_SCORE
        if self.bitboard_manager.is_draw(board_bit, player_bit, win_length):
            current_score = self.DRAW_SCORE
        if current_score is None and node.n_visits == 1:
            current_score = self.roll_out(
                board_bit,
                player_bit,
                win_length,
                is_agent_turn,
            )

        if current_score is not None:
            return current_score

        next_move = None
        next_edge = None
        child_node = None
        if node.untried_moves:
            random_index = random.randrange(len(node.untried_moves))
            next_move = node.untried_moves[random_index]
            node.untried_moves[random_index], node.untried_moves[-1] = (
                node.untried_moves[-1],
                node.untried_moves[random_index],
            )
            node.untried_moves.pop()
        else:
            child_node, next_edge, next_move = node.get_max_uct(self.C)

        next_board_bit, next_player_bit = self.bitboard_manager.play_move(
            board_bit,
            player_bit,
            next_move,
            is_agent_turn,
        )
        if child_node is None:
            child_node = self.bitboard_manager.get_element_from_table(
                next_board_bit,
                next_player_bit,
            )
            if child_node is None:
                candidate_moves = self.bitboard_manager.get_candidate_moves(next_board_bit)
                child_node = MCTSNode(candidate_moves)
                self.bitboard_manager.set_element_to_table(
                    next_board_bit,
                    next_player_bit,
                    child_node,
                )
            else:
                self.stats["reused_nodes"] += 1
            next_edge = MCTSEdge(next_move, child_node)
            node.edges.append(next_edge)

        score = self.simulate(
            child_node,
            next_board_bit,
            next_player_bit,
            win_length,
            not is_agent_turn,
        )
        next_edge.total_reward += score
        next_edge.n_visits += 1
        return -score

    def choose_move(
        self,
        board: list[list[int]],
        player: int,
        win_length: int,
    ) -> tuple[int, int]:
        board_bit, player_bit = 0, 0
        if self.bitboard_manager is None or self.root is None:
            self.bitboard_manager = BitBoardManager(len(board), len(board[0]))
            board_bit, player_bit, board_mask = self.bitboard_manager.convert_bitboard(
                board,
                player,
            )
            self.bitboard_manager.board_mask = board_mask
            candidate_moves = self.bitboard_manager.get_candidate_moves(board_bit)
            self.root = MCTSNode(candidate_moves)
            self.root.n_visits = 1
        else:
            board_bit, player_bit, _ = self.bitboard_manager.convert_bitboard(
                board,
                player,
            )
            opponent_node = self.bitboard_manager.get_element_from_table(
                board_bit,
                player_bit,
            )
            if opponent_node:
                self.root = opponent_node
            else:
                candidate_moves = self.bitboard_manager.get_candidate_moves(board_bit)
                self.root = MCTSNode(candidate_moves)
                self.root.n_visits = 1

        self.stats["reused_nodes"] = 0
        self.stats["nodes_evaluated"] = 0
        start_time = time.perf_counter()
        simulations = 0
        while (
            simulations < self.NUM_SIMULATIONS
            and time.perf_counter() - start_time < self.TIME_LIMIT
        ):
            self.simulate(self.root, board_bit, player_bit, win_length)
            simulations += 1

        self.stats["simulations"] = simulations
        best_move = self.root.get_max_visit_move()
        return best_move

    def get_stats(self) -> dict[str, object]:
        return dict(self.stats)


def register_agent(registry) -> None:
    registry.register(
        AgentSpec(
            key="mcts_heuristic",
            name="MCTS (Heuristic)",
            factory=MCTSHeuristicAgent,
            description=(
                "Uses MCTS with UCT to select promising moves through simulations, rollout is heuristic"
            ),
            parameters=[
                ParameterSpec(
                    "NUM_SIMULATIONS",
                    "Number of simulations",
                    int,
                    3000,
                    1,
                    10_000_000,
                ),
                ParameterSpec(
                    "C",
                    "Exploration constant (C)",
                    float,
                    1.414,
                    0,
                ),
                ParameterSpec(
                    "TIME_LIMIT",
                    "Time limit (seconds)",
                    float,
                    5.0,
                    0.01,
                    3600,
                ),
                ParameterSpec(
                    "MAX_ROLLOUT_LENGTH",
                    "Max rollout length",
                    int,
                    9,
                    3,
                    400,
                ),
                ParameterSpec(
                    "WIN_SCORE",
                    "Win score",
                    float,
                    1,
                    0,
                    1,
                ),
            ],
            statistics=["time_decide", "simulations", "reused_nodes", "nodes_evaluated"],
        )
    )
