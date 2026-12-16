import asyncio
import time
from model import OthelloModel, EMPTY

WEIGHT_MATRIX = [
    [120, -25,  20,   5,   5,  20, -25, 120],
    [-25, -50,  -5,  -5,  -5,  -5, -50, -25],
    [ 20,  -5,  15,   3,   3,  15,  -5,  20],
    [  5,  -5,   3,   3,   3,   3,  -5,   5],
    [  5,  -5,   3,   3,   3,   3,  -5,   5],
    [ 20,  -5,  15,   3,   3,  15,  -5,  25],
    [-25, -50,  -5,  -5,  -5,  -5, -50, -20],
    [120, -25,  20,   5,   5,  20, -25, 120],
]

CORNER_ADJACENT = {
    (0, 0): [(0, 1), (1, 0), (1, 1)],
    (0, 7): [(0, 6), (1, 7), (1, 6)],
    (7, 0): [(6, 0), (7, 1), (6, 1)],
    (7, 7): [(7, 6), (6, 7), (6, 6)],
}

TIME_LIMIT = 25.0
YIELD_INTERVAL = 0.015

TT_EXACT = 0
TT_LOWER = 1
TT_UPPER = 2


class _SearchTimeout(Exception):
    pass


class _SearchCancelled(Exception):
    pass


class MinimaxAgent:
    def __init__(self, player='B', depth=7):
        self.player = player
        self.opponent = OthelloModel.opponent(player)
        self.depth = depth
        self._nodes = 0
        self._tt = {}
        self._next_yield = 0.0

    def get_effective_depth(self, state):
        empty_squares = sum(row.count(EMPTY) for row in state.grid)
        if empty_squares <= 60 and empty_squares >= 58:
            return self.depth + 1
        if empty_squares <= 12:
            return self.depth + 5
        if empty_squares <= 14:
            return self.depth + 4
        if empty_squares <= 16:
            return self.depth + 3
        if empty_squares <= 20:
            return self.depth + 2
        if empty_squares <= 26:
            return self.depth + 1
        return self.depth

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
            row = grid[r]
            w_row = WEIGHT_MATRIX[r]
            for c in range(8):
                cell = row[c]
                if cell == self.player:
                    positional_score += w_row[c]
                elif cell == self.opponent:
                    positional_score -= w_row[c]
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

    def get_move_sync(self, state, cancel_event=None):
        return asyncio.run(self.get_move(state, cancel_event))

    async def get_move(self, state, cancel_event=None):
        valid_moves = state.get_valid_moves(self.player)
        if not valid_moves:
            return None
        if len(valid_moves) == 1:
            return valid_moves[0]

        valid_moves.sort(key=lambda m: WEIGHT_MATRIX[m[0]][m[1]], reverse=True)
        best_move = valid_moves[0]

        target_depth = self.get_effective_depth(state)
        now = time.monotonic()
        deadline = now + TIME_LIMIT
        self._next_yield = now + YIELD_INTERVAL
        self._nodes = 0
        self._tt = {}

        for curr_depth in range(1, target_depth + 1):
            if time.monotonic() >= deadline:
                break
            if cancel_event is not None and cancel_event.is_set():
                return best_move

            ordered_moves = valid_moves[:]
            if best_move in ordered_moves:
                ordered_moves.remove(best_move)
                ordered_moves.insert(0, best_move)

            try:
                iter_best_score = float('-inf')
                iter_best_move = ordered_moves[0]
                alpha = float('-inf')
                beta = float('inf')

                for r, c in ordered_moves:
                    sim_state = state.clone()
                    sim_state.make_move(r, c, self.player)
                    score, _ = await self._minimax(
                        sim_state,
                        curr_depth - 1,
                        alpha,
                        beta,
                        maximizing_player=False,
                        passed_last=False,
                        deadline=deadline,
                        cancel_event=cancel_event,
                    )
                    if score > iter_best_score:
                        iter_best_score = score
                        iter_best_move = (r, c)
                    if iter_best_score > alpha:
                        alpha = iter_best_score

                best_move = iter_best_move
            except _SearchTimeout:
                break
            except _SearchCancelled:
                return best_move

            await asyncio.sleep(0)
            self._next_yield = time.monotonic() + YIELD_INTERVAL

        return best_move

    async def _minimax(
        self,
        state,
        depth,
        alpha,
        beta,
        maximizing_player,
        passed_last,
        deadline,
        cancel_event,
    ):
        self._nodes += 1
        if (self._nodes & 127) == 0:
            if cancel_event is not None and cancel_event.is_set():
                raise _SearchCancelled()
            now = time.monotonic()
            if now >= deadline:
                raise _SearchTimeout()
            if now >= self._next_yield:
                await asyncio.sleep(0)
                if cancel_event is not None and cancel_event.is_set():
                    raise _SearchCancelled()
                now = time.monotonic()
                if now >= deadline:
                    raise _SearchTimeout()
                self._next_yield = now + YIELD_INTERVAL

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
            score, _ = await self._minimax(
                state,
                depth - 1,
                alpha,
                beta,
                not maximizing_player,
                passed_last=True,
                deadline=deadline,
                cancel_event=cancel_event,
            )
            return score, None

        orig_alpha = alpha
        orig_beta = beta
        board_key = (
            tuple(tuple(row) for row in state.grid),
            maximizing_player,
            passed_last,
        )
        tt_entry = self._tt.get(board_key)
        tt_move = None
        if tt_entry is not None:
            e_depth, e_flag, e_val, e_move = tt_entry
            tt_move = e_move
            if e_depth >= depth:
                if e_flag == TT_EXACT:
                    return e_val, e_move
                elif e_flag == TT_LOWER:
                    if e_val > alpha:
                        alpha = e_val
                elif e_flag == TT_UPPER:
                    if e_val < beta:
                        beta = e_val
                if alpha >= beta:
                    return e_val, e_move

        valid_moves.sort(key=lambda m: WEIGHT_MATRIX[m[0]][m[1]], reverse=True)
        if tt_move is not None and tt_move in valid_moves:
            valid_moves.remove(tt_move)
            valid_moves.insert(0, tt_move)

        best_move = valid_moves[0]
        if maximizing_player:
            best_score = float('-inf')
            for r, c in valid_moves:
                sim_state = state.clone()
                sim_state.make_move(r, c, current_player)
                score, _ = await self._minimax(
                    sim_state,
                    depth - 1,
                    alpha,
                    beta,
                    False,
                    passed_last=False,
                    deadline=deadline,
                    cancel_event=cancel_event,
                )
                if score > best_score:
                    best_score = score
                    best_move = (r, c)
                if best_score > alpha:
                    alpha = best_score
                if beta <= alpha:
                    break
        else:
            best_score = float('inf')
            for r, c in valid_moves:
                sim_state = state.clone()
                sim_state.make_move(r, c, current_player)
                score, _ = await self._minimax(
                    sim_state,
                    depth - 1,
                    alpha,
                    beta,
                    True,
                    passed_last=False,
                    deadline=deadline,
                    cancel_event=cancel_event,
                )
                if score < best_score:
                    best_score = score
                    best_move = (r, c)
                if best_score < beta:
                    beta = best_score
                if beta <= alpha:
                    break

        if best_score <= orig_alpha:
            flag = TT_UPPER
        elif best_score >= orig_beta:
            flag = TT_LOWER
        else:
            flag = TT_EXACT

        if len(self._tt) < 250000:
            self._tt[board_key] = (depth, flag, best_score, best_move)

        return best_score, best_move