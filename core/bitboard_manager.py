class BitBoardManager:    
    def __init__(self, board: list[list[int]], player: int) -> None:
        self.n_rows, self.n_cols = len(board), len(board[0])
        self.stride = (self.n_cols + 1)
        self.board_bit, self.player_bit, self.board_mask = self.convert_bitboard(board, player)
        self.table = {}
        
    def convert_bitboard(self, board: list[list[int]], player: int) -> tuple[int, int, int]:
        board_bit, player_bit, board_mask = 0, 0
        for r in range(self.n_rows):
            for c in range(self.n_cols):
                cell = board[r][c]
                mask_index = c + r * self.stride
                mask_bit = 1 << mask_index
                board_bask |= mask_bit
                if cell != 0:
                    board_bit |= mask_bit
                if cell == player:
                    player_bit |= mask_bit
        
        return board_bit, player_bit, board_mask
        
    def get_opponent_pos(self, new_board: list[list[int]], player: int, save_bits: bool = True) -> tuple[int, int]:
        new_board_bit, new_player_bit = self.convert_bitboard(new_board, player)
        mask_bit = new_board_bit ^ self.board_bit
        
        if mask_bit == 0 or mask_bit & (mask_bit - 1):
            raise ValueError("Expected exactly one new move")
        
        mask_index = mask_bit.bit_length() - 1
        
        r, c = mask_index // self.stride, mask_index % self.stride
        if save_bits:
            self.board_bit = new_board_bit
            self.player_bit = new_player_bit
            
        return r, c
    
    def get_bits(self):
        return self.board_bit, self.player_bit
    
    def get_board_bit(self):
        return self.board_bit
    
    def get_player_bit(self):
        return self.player_bit
    
    def get_opponent_bit(self, board_bit: int, player_bit: int) -> int:
        return board_bit ^ player_bit
    
    def play_move(self, board_bit: int, player_bit: int, r: int, c: int) -> tuple[int, int]:
        if not (0 <= r < self.n_rows and 0 <= c < self.n_cols):
            raise ValueError(f"Invalid position ({r+1}, {c+1})")
        
        mask_index = c + r * self.stride
        mask_bit = 1 << mask_index
        
        if board_bit & mask_bit:
            raise ValueError(f"Cell ({r+1}, {c+1}) is already occupied")
        
        board_bit |= mask_bit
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
    
    def can_play(self, board_bit: int, r: int, c: int) -> bool:
        mask_index = c + r * self.stride
        mask_bit = 1 << mask_index
        return (board_bit & mask_bit) == 0
    
    def get_candidate_moves(self, board_bit: int, radius: int = 1) -> list[tuple[int, int]]:
        if radius < 1:
            return []

        stride = self.stride
        expanded = board_bit

        for _ in range(radius):
            expanded |= expanded << 1
            expanded |= expanded >> 1
            expanded |= expanded << stride
            expanded |= expanded >> stride
            expanded |= expanded << (stride + 1)
            expanded |= expanded >> (stride + 1)
            expanded |= expanded << (stride - 1)
            expanded |= expanded >> (stride - 1)
            
            expanded &= self.board_mask

        candidates = expanded & ~board_bit
        moves = []

        while candidates:
            mask_bit = candidates & -candidates
            mask_index = mask_bit.bit_length() - 1

            r, c = mask_index // self.stride, mask_index % self.stride
            moves.append((r, c))

            candidates ^= mask_bit

        return moves
    