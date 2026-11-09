import random


class BitBoardManager:
    def __init__(self, n_rows: int, n_cols: int) -> None:
        self.n_rows, self.n_cols = n_rows, n_cols
        self.stride = self.n_cols + 1
        self.board_mask = 0
        self.transposition_table = {}

    def convert_bitboard(
        self,
        board: list[list[int]],
        player: int,
    ) -> tuple[int, int, int]:
        board_bit, player_bit, board_mask = 0, 0, 0
        for r in range(self.n_rows):
            for c in range(self.n_cols):
                cell = board[r][c]
                mask_bit = self.get_mask_bit(r, c)
                board_mask |= mask_bit
                if cell != 0:
                    board_bit |= mask_bit
                if cell == player:
                    player_bit |= mask_bit

        return board_bit, player_bit, board_mask

    def get_opponent_bit(self, board_bit: int, player_bit: int) -> int:
        return board_bit ^ player_bit

    def get_element_from_table(
        self,
        board_bit: int,
        player_bit: int,
    ) -> int | None:
        key = (board_bit, player_bit)
        return self.transposition_table.get(key)

    def set_element_to_table(self, board_bit: int, player_bit: int, element) -> None:
        key = (board_bit, player_bit)
        self.transposition_table[key] = element

    def get_mask_bit(self, r: int, c: int):
        mask_index = c + r * self.stride
        return 1 << mask_index

    def play_move(
        self,
        board_bit: int,
        player_bit: int,
        move: tuple[int, int],
        is_player: bool = True,
    ) -> tuple[int, int]:
        r, c = move
        if not (0 <= r < self.n_rows and 0 <= c < self.n_cols):
            raise ValueError(f"Invalid position ({r+1}, {c+1})")

        mask_bit = self.get_mask_bit(r, c)
        if board_bit & mask_bit:
            raise ValueError(f"Cell ({r+1}, {c+1}) is already occupied")

        board_bit |= mask_bit
        if is_player:
            player_bit |= mask_bit
        return board_bit, player_bit

    def is_win(self, player_bit: int, win_length: int) -> bool:
        dirs = (1, self.stride, self.stride + 1, self.stride - 1)
        for d in dirs:
            bit = player_bit
            for _ in range(win_length - 1):
                bit = bit & (bit >> d)
                if bit == 0:
                    break
            if bit != 0:
                return True

        return False

    def is_opponent_win(
        self,
        board_bit: int,
        player_bit: int,
        win_length: int,
    ) -> bool:
        opponent_bit = self.get_opponent_bit(board_bit, player_bit)
        return self.is_win(opponent_bit, win_length)

    def is_draw(
        self,
        board_bit: int,
        player_bit: int,
        win_length: int,
    ) -> bool:
        opponent_bit = self.get_opponent_bit(board_bit, player_bit)
        occupied_bit = player_bit | opponent_bit
        is_full = occupied_bit.bit_count() == self.n_rows * self.n_cols
        return (
            is_full
            and (not self.is_win(player_bit, win_length))
            and (not self.is_win(opponent_bit, win_length))
        )

    def is_terminal(
        self,
        board_bit: int,
        player_bit: int,
        win_length: int,
    ) -> bool:
        return (
            self.is_win(player_bit, win_length)
            or self.is_opponent_win(board_bit, player_bit, win_length)
            or self.is_draw(board_bit, player_bit, win_length)
        )

    def can_play(self, board_bit: int, position: tuple[int, int]) -> bool:
        r, c = position
        mask_bit = self.get_mask_bit(r, c)
        return (board_bit & mask_bit) == 0

    def get_candidate_moves(
        self,
        board_bit: int,
        radius: int = 1,
        max_candidates: int | None = None,
        shuffle: bool = False,
    ) -> list[tuple[int, int]]:
        if radius < 1:
            return []

        if board_bit == 0:
            return [(self.n_rows // 2, self.n_cols // 2)]

        stride = self.stride
        expanded = board_bit

        for _ in range(radius):
            expanded |= expanded << 1
            expanded |= expanded >> 1
            expanded |= expanded << stride
            expanded |= expanded >> stride
            expanded &= self.board_mask

        candidates = expanded & ~board_bit
        moves = []

        while candidates:
            mask_bit = candidates & -candidates
            mask_index = mask_bit.bit_length() - 1
            r, c = mask_index // self.stride, mask_index % self.stride
            moves.append((r, c))
            candidates ^= mask_bit

        if shuffle:
            random.shuffle(moves)
        if max_candidates:
            moves = moves[:max_candidates]
        return moves

    def get_extendable_info(
        self,
        board_bit: int,
        player_bit: int,
        length: int,
        require_one_blocked_end: bool = False,
    ) -> tuple[int, list[tuple[int, int]]]:
        dirs = (1, self.stride, self.stride + 1, self.stride - 1)

        count = 0
        moves_bit = 0
        empty_bit = self.board_mask & ~board_bit

        for d in dirs:
            consecutive_bit = player_bit
            
            for _ in range(length - 1):
                consecutive_bit &= consecutive_bit >> d

            while consecutive_bit:
                bit = consecutive_bit & -consecutive_bit
                consecutive_bit ^= bit

                left_bit = (bit >> d)
                right_bit = (bit << (d * length))

                if left_bit & player_bit or right_bit & player_bit:
                    continue
                
                left_open_bit = left_bit & empty_bit
                right_open_bit = right_bit & empty_bit

                is_left_open = bool(left_open_bit)
                is_right_open = bool(right_open_bit)

                if require_one_blocked_end:
                    if is_left_open == is_right_open:
                        continue
                else:
                    if not (is_left_open and is_right_open):
                        continue

                count += 1
                moves_bit |= left_open_bit | right_open_bit
        
        moves = []
        while moves_bit:
            bit = moves_bit & -moves_bit
            moves_bit ^= bit

            pos = bit.bit_length() - 1
            moves.append(divmod(pos, self.stride))

        return count, list(moves)
