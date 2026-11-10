from random import choice
import random
import time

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
        DRAW_SCORE: float,
        LOSS_SCORE,
    ) -> None:
        self.NUM_SIMULATIONS = NUM_SIMULATIONS
        self.C = C
        self.TIME_LIMIT = TIME_LIMIT
        self.WIN_SCORE = WIN_SCORE
        self.DRAW_SCORE = DRAW_SCORE
        self.LOSS_SCORE = LOSS_SCORE
        self.REWARD_MAP = {
            "win": WIN_SCORE,
            "loss": LOSS_SCORE,
            "draw": DRAW_SCORE,
        }
        self.REVERT_MAP = {
            "win": "loss",
            "loss": "win",
            "draw": "draw",
        }
        self.bitboard_manager = None
        self.root = None
        self.stats = {"simulations": 0, "strategy": "MCTS"}
        
    def get_random_move_from_bits(
        self,
        moves_bit: int,
    ) -> tuple[int, int]:

        index = random.randrange(moves_bit.bit_count())

        while index > 0:
            moves_bit &= moves_bit - 1
            index -= 1

        bit = moves_bit & -moves_bit
        pos = bit.bit_length() - 1

        return divmod(pos, self.bitboard_manager.stride)
        
    def select_rollout_move(
        self,
        board_bit: int,
        player_bit: int,
        win_length: int,
        candidate_moves: list[tuple[int, int]]
    ) -> tuple[int, int] | None:
        
        opponent_bit = self.bitboard_manager.get_opponent_bit(
            board_bit,
            player_bit
        )
        
        for length in range(win_length - 1, 2, -1):
            _, _, both_open_bit, one_open_bit = (
                self.bitboard_manager.get_extendable_info(
                    board_bit,
                    player_bit,
                    length,
                )
            )
            if both_open_bit:
                return self.get_random_move_from_bits(both_open_bit)

            if one_open_bit:
                return self.get_random_move_from_bits(one_open_bit)

            _, _, both_open_bit, one_open_bit = (
                self.bitboard_manager.get_extendable_info(
                    board_bit,
                    opponent_bit,
                    length,
                )
            )

            if both_open_bit:
                return self.get_random_move_from_bits(both_open_bit)

            if one_open_bit:
                return self.get_random_move_from_bits(one_open_bit)
        
        while candidate_moves:
            random_index = random.randrange(len(candidate_moves))
            move = candidate_moves[random_index]
            candidate_moves[random_index], candidate_moves[-1] = (
                candidate_moves[-1], candidate_moves[random_index]
            )
            candidate_moves.pop()
            if self.bitboard_manager.can_play(board_bit, move):
                return move
        return None

    def roll_out(
        self,
        board_bit: int,
        player_bit: int,
        win_length: int,
        is_agent_turn: bool,
    ) -> str:
        is_created_by_agent = not is_agent_turn
        turn = is_agent_turn
        candidate_moves = self.bitboard_manager.get_candidate_moves(board_bit)

        while candidate_moves and not self.bitboard_manager.is_draw(
            board_bit,
            player_bit,
            win_length,
        ):
            move = None
            if turn == is_agent_turn:
                move = self.select_rollout_move(
                    board_bit,
                    player_bit,
                    win_length,
                    candidate_moves
                )
            else:
                opponent_bit = self.bitboard_manager.get_opponent_bit(
                    board_bit,
                    player_bit
                )
                move = self.select_rollout_move(
                    board_bit,
                    opponent_bit,
                    win_length,
                    candidate_moves
                )

            board_bit, player_bit = self.bitboard_manager.play_move(
                board_bit,
                player_bit,
                move,
                turn
            )
            if self.bitboard_manager.is_win(
                player_bit, 
                win_length
            ):
                return "win" if is_created_by_agent else "loss"
            if self.bitboard_manager.is_opponent_win(
                board_bit,
                player_bit,
                win_length
            ):
                return "loss" if is_created_by_agent else "win"

            turn = not turn
            r, c = move
            mask_bit = self.bitboard_manager.get_mask_bit(r, c)
            next_moves = self.bitboard_manager.get_candidate_moves(mask_bit)
            candidate_moves.extend(next_moves)    

        return "draw"

    def simulate(
        self,
        node: MCTSNode,
        board_bit: int,
        player_bit: int,
        win_length: int,
        is_agent_turn: bool = True,
    ) -> str:
        node.n_visits += 1
        current_state = None
        is_agent_win = self.bitboard_manager.is_win(player_bit, win_length)
        is_opponent_win = self.bitboard_manager.is_opponent_win(
            board_bit,
            player_bit,
            win_length,
        )
        if is_agent_win or is_opponent_win:
            current_state = "win"
        if self.bitboard_manager.is_draw(board_bit, player_bit, win_length):
            current_state = "draw"
        if current_state is None and node.n_visits == 1:
            current_state = self.roll_out(
                board_bit,
                player_bit,
                win_length,
                is_agent_turn,
            )

        if current_state:
            return current_state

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
                candidate_moves = self.bitboard_manager.get_candidate_moves(
                    next_board_bit
                )
                child_node = MCTSNode(candidate_moves)
                self.bitboard_manager.set_element_to_table(
                    next_board_bit,
                    next_player_bit,
                    child_node,
                )
            next_edge = MCTSEdge(next_move, child_node)
            node.edges.append(next_edge)

        state = self.simulate(
            child_node,
            next_board_bit,
            next_player_bit,
            win_length,
            not is_agent_turn,
        )
        next_edge.total_reward += self.REWARD_MAP[state]
        next_edge.n_visits += 1
        return self.REVERT_MAP[state]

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

        start_time = time.perf_counter()
        simulations = 0
        while (
            simulations < self.NUM_SIMULATIONS
            and time.perf_counter() - start_time < self.TIME_LIMIT
        ):
            self.simulate(self.root, board_bit, player_bit, win_length)
            simulations += 1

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
                    "WIN_SCORE",
                    "Win score",
                    float,
                    1,
                    0,
                    1,
                ),
                ParameterSpec(
                    "DRAW_SCORE",
                    "Draw score",
                    float,
                    0.5,
                    0,
                    1,
                ),
                ParameterSpec(
                    "LOSS_SCORE",
                    "Loss score",
                    float,
                    0,
                    0,
                    1,
                ),
            ],
            statistics=["time_decide", "simulations"],
        )
    )
