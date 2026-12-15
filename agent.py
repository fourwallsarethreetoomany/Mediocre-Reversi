import asyncio
import time
from model import OthelloModel, EMPTY

WEIGHT_MATRIX = [
    [100, -20,  10,   5,   5,  10, -20, 100],
    [-20, -50,  -2,  -2,  -2,  -2, -50, -20],
    [ 10,  -2,   1,   1,   1,   1,  -2,  10],
    [  5,  -2,   1,   0,   0,   1,  -2,   5],
    [  5,  -2,   1,   0,   0,   1,  -2,   5],
    [ 10,  -2,   1,   1,   1,   1,  -2,  10],
    [-20, -50,  -2,  -2,  -2,  -2, -50, -20],
    [100, -20,  10,   5,   5,  10, -20, 100],
]

CORNER_ADJACENT = {
    (0, 0): [(0, 1), (1, 0), (1, 1)],
    (0, 7): [(0, 6), (1, 7), (1, 6)],
    (7, 0): [(6, 0), (7, 1), (6, 1)],
    (7, 7): [(7, 6), (6, 7), (6, 6)],
}


class MinimaxAgent:
    def __init__(self, player='B', depth=7):
        self.player = player
        self.opponent = OthelloModel.opponent(player)
        self.depth = depth

    def evaluate(self, state, is_terminal=False):
        counts = state.get_counts()
        piece_diff = counts[self.player] - counts[self.opponent]

        if is_terminal:
            if piece_diff > 0:
                return 100000 + piece_diff
            elif piece_diff < 0:
                return -100000 + piece_diff
            return 0

        positional_score = 0
        empty_squares = 0
        grid = state.grid

        for r in range(8):
            for c in range(8):
                cell = grid[r][c]
                if cell == self.player:
                    positional_score += WEIGHT_MATRIX[r][c]
                elif cell == self.opponent:
                    positional_score -= WEIGHT_MATRIX[r][c]
                else:
                    empty_squares += 1

        for (cr, cc), adj_list in CORNER_ADJACENT.items():
            corner_owner = grid[cr][cc]
            if corner_owner != EMPTY:
                for ar, ac in adj_list:
                    if grid[ar][ac] == corner_owner:
                        adjustment = -WEIGHT_MATRIX[ar][ac] + 10
                        if corner_owner == self.player:
                            positional_score += adjustment
                        else:
                            positional_score -= adjustment

        if empty_squares <= 12:
            return positional_score + piece_diff * 12

        return positional_score

    async def get_move(self, state):
        valid_moves = state.get_valid_moves(self.player)
        if not valid_moves:
            return None
        if len(valid_moves) == 1:
            return valid_moves[0]

        self._nodes = 0
        self._last_yield = time.monotonic()

        _, best_move = await self.minimax(
            state,
            self.depth,
            float('-inf'),
            float('inf'),
            maximizing_player=True,
            passed_last=False,
        )
        return best_move

    async def minimax(self, state, depth, alpha, beta, maximizing_player, passed_last=False):
        self._nodes += 1
        if (self._nodes & 63) == 0:
            now = time.monotonic()
            if now - self._last_yield >= 0.012:
                await asyncio.sleep(0)
                self._last_yield = time.monotonic()

        if depth == 0:
            empty_squares = sum(row.count(EMPTY) for row in state.grid)
            if empty_squares == 0:
                return self.evaluate(state, is_terminal=True), None
            if passed_last:
                current_player = self.player if maximizing_player else self.opponent
                if not state.get_valid_moves(current_player):
                    return self.evaluate(state, is_terminal=True), None
            return self.evaluate(state, is_terminal=False), None

        current_player = self.player if maximizing_player else self.opponent
        valid_moves = state.get_valid_moves(current_player)

        if not valid_moves:
            if passed_last:
                return self.evaluate(state, is_terminal=True), None
            score, _ = await self.minimax(
                state,
                depth - 1,
                alpha,
                beta,
                not maximizing_player,
                passed_last=True,
            )
            return score, None

        valid_moves.sort(key=lambda m: WEIGHT_MATRIX[m[0]][m[1]], reverse=True)

        best_move = valid_moves[0]
        if maximizing_player:
            best_score = float('-inf')
            for r, c in valid_moves:
                sim_state = state.clone()
                sim_state.make_move(r, c, current_player)
                score, _ = await self.minimax(
                    sim_state, depth - 1, alpha, beta, False, passed_last=False
                )
                if score > best_score:
                    best_score = score
                    best_move = (r, c)
                alpha = max(alpha, best_score)
                if beta <= alpha:
                    break
            return best_score, best_move
        else:
            best_score = float('inf')
            for r, c in valid_moves:
                sim_state = state.clone()
                sim_state.make_move(r, c, current_player)
                score, _ = await self.minimax(
                    sim_state, depth - 1, alpha, beta, True, passed_last=False
                )
                if score < best_score:
                    best_score = score
                    best_move = (r, c)
                beta = min(beta, best_score)
                if beta <= alpha:
                    break
            return best_score, best_move