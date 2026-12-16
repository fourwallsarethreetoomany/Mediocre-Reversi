DIRECTIONS = [
    (-1, -1), (-1, 0), (-1, 1),
    (0, -1),           (0, 1),
    (1, -1),  (1, 0),  (1, 1),
]

EMPTY = '.'
BLACK = 'B'
WHITE = 'W'


class OthelloModel:
    def __init__(self, grid=None):
        if grid is not None:
            self.grid = [row[:] for row in grid]
        else: # turns out this is the actual starting position and the one with bill has it wrong?
            self.grid = [[EMPTY for _ in range(8)] for _ in range(8)]
            self.grid[3][3] = WHITE
            self.grid[3][4] = BLACK
            self.grid[4][3] = BLACK
            self.grid[4][4] = WHITE

    @staticmethod
    def opponent(player):
        return WHITE if player == BLACK else BLACK

    def _in_bounds(self, r, c):
        return 0 <= r < 8 and 0 <= c < 8

    def _get_flips_in_direction(self, r, c, dr, dc, player):
        flips = []
        curr_r, curr_c = r + dr, c + dc
        opp = self.opponent(player)

        while self._in_bounds(curr_r, curr_c):
            cell = self.grid[curr_r][curr_c]
            if cell == EMPTY:
                return []
            elif cell == opp:
                flips.append((curr_r, curr_c))
                curr_r += dr
                curr_c += dc
            elif cell == player:
                return flips

        return []

    def get_flips(self, r, c, player): 
        if not self._in_bounds(r, c) or self.grid[r][c] != EMPTY:
            return []

        all_flips = []
        for dr, dc in DIRECTIONS:
            all_flips.extend(self._get_flips_in_direction(r, c, dr, dc, player))
        return all_flips

    def get_valid_moves(self, player): 
        valid = []
        for r in range(8):
            for c in range(8):
                if self.grid[r][c] == EMPTY and self.get_flips(r, c, player):
                    valid.append((r, c))
        return valid

    def get_most_flips_move(self, player): 
        best_move = None
        max_flips = 0
        for r in range(8):
            for c in range(8):
                if self.grid[r][c] == EMPTY:
                    flips = self.get_flips(r, c, player)
                    if len(flips) > max_flips:
                        max_flips = len(flips)
                        best_move = (r, c)
        return best_move

    def make_move(self, r, c, player): 
        flips = self.get_flips(r, c, player)
        if not flips:
            raise ValueError(f"Illegal move ({r}, {c}) for player {player}")

        self.grid[r][c] = player
        for fr, fc in flips:
            self.grid[fr][fc] = player
        return len(flips)

    def clone(self): 
        return OthelloModel(self.grid)

    def is_terminal(self): 
        return (
            len(self.get_valid_moves(BLACK)) == 0
            and len(self.get_valid_moves(WHITE)) == 0
        )

    def get_counts(self): 
        black_count = sum(row.count(BLACK) for row in self.grid)
        white_count = sum(row.count(WHITE) for row in self.grid)
        return {BLACK: black_count, WHITE: white_count}

    def get_winner(self): 
        if not self.is_terminal():
            return None
        counts = self.get_counts()
        if counts[BLACK] > counts[WHITE]:
            return BLACK
        elif counts[WHITE] > counts[BLACK]:
            return WHITE
        return 'Tie'