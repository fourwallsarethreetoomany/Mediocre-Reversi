import asyncio # midnight 22/12 final changes to bot, made it consider how many legal moves it and its opponent has, forcing the opponent to pass is considered to be almost as good as taking a corner. Hopefully forces the opponent to zugzwang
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

TIME_LIMIT = 8.0
YIELD_INTERVAL = 0.015
SYNC_CUTOFF_DEPTH = 3

TT_EXACT = 0
TT_LOWER = 1
TT_UPPER = 2

FULL_MASK = 0xFFFFFFFFFFFFFFFF
INNER_MASK = 0x7E7E7E7E7E7E7E7E

WEIGHT_LIST = tuple(WEIGHT_MATRIX[r][c] for r in range(8) for c in range(8))

ROW_SCORE_TABLES = tuple(
    tuple(
        sum(WEIGHT_MATRIX[r][c] for c in range(8) if (mask >> c) & 1)
        for mask in range(256)
    )
    for r in range(8)
)

CORNER_ADJ_DATA = tuple(
    (
        1 << (cr * 8 + cc),
        tuple((1 << (ar * 8 + ac), -WEIGHT_MATRIX[ar][ac] + 10) for ar, ac in adj_list),
    )
    for (cr, cc), adj_list in CORNER_ADJACENT.items()
)

if hasattr(int, "bit_count"):
    _popcount = int.bit_count
else:
    def _popcount(x):
        return bin(x).count("1")


def _get_moves_bb(me, opp):
    empty = FULL_MASK ^ (me | opp)
    opp_lr = opp & INNER_MASK
    moves = 0

    t = opp_lr & (me << 1)
    t |= opp_lr & (t << 1)
    t |= opp_lr & (t << 1)
    t |= opp_lr & (t << 1)
    t |= opp_lr & (t << 1)
    t |= opp_lr & (t << 1)
    moves |= empty & (t << 1)

    t = opp_lr & (me >> 1)
    t |= opp_lr & (t >> 1)
    t |= opp_lr & (t >> 1)
    t |= opp_lr & (t >> 1)
    t |= opp_lr & (t >> 1)
    t |= opp_lr & (t >> 1)
    moves |= empty & (t >> 1)

    t = opp & (me << 8)
    t |= opp & (t << 8)
    t |= opp & (t << 8)
    t |= opp & (t << 8)
    t |= opp & (t << 8)
    t |= opp & (t << 8)
    moves |= empty & (t << 8)

    t = opp & (me >> 8)
    t |= opp & (t >> 8)
    t |= opp & (t >> 8)
    t |= opp & (t >> 8)
    t |= opp & (t >> 8)
    t |= opp & (t >> 8)
    moves |= empty & (t >> 8)

    t = opp_lr & (me << 9)
    t |= opp_lr & (t << 9)
    t |= opp_lr & (t << 9)
    t |= opp_lr & (t << 9)
    t |= opp_lr & (t << 9)
    t |= opp_lr & (t << 9)
    moves |= empty & (t << 9)

    t = opp_lr & (me << 7)
    t |= opp_lr & (t << 7)
    t |= opp_lr & (t << 7)
    t |= opp_lr & (t << 7)
    t |= opp_lr & (t << 7)
    t |= opp_lr & (t << 7)
    moves |= empty & (t << 7)

    t = opp_lr & (me >> 7)
    t |= opp_lr & (t >> 7)
    t |= opp_lr & (t >> 7)
    t |= opp_lr & (t >> 7)
    t |= opp_lr & (t >> 7)
    t |= opp_lr & (t >> 7)
    moves |= empty & (t >> 7)

    t = opp_lr & (me >> 9)
    t |= opp_lr & (t >> 9)
    t |= opp_lr & (t >> 9)
    t |= opp_lr & (t >> 9)
    t |= opp_lr & (t >> 9)
    t |= opp_lr & (t >> 9)
    moves |= empty & (t >> 9)

    return moves


def _make_move_bb(me, opp, move_bit):
    opp_lr = opp & INNER_MASK
    flips = 0

    t = opp_lr & (move_bit << 1)
    t |= opp_lr & (t << 1)
    t |= opp_lr & (t << 1)
    t |= opp_lr & (t << 1)
    t |= opp_lr & (t << 1)
    t |= opp_lr & (t << 1)
    if me & (t << 1):
        flips |= t

    t = opp_lr & (move_bit >> 1)
    t |= opp_lr & (t >> 1)
    t |= opp_lr & (t >> 1)
    t |= opp_lr & (t >> 1)
    t |= opp_lr & (t >> 1)
    t |= opp_lr & (t >> 1)
    if me & (t >> 1):
        flips |= t

    t = opp & (move_bit << 8)
    t |= opp & (t << 8)
    t |= opp & (t << 8)
    t |= opp & (t << 8)
    t |= opp & (t << 8)
    t |= opp & (t << 8)
    if me & (t << 8):
        flips |= t

    t = opp & (move_bit >> 8)
    t |= opp & (t >> 8)
    t |= opp & (t >> 8)
    t |= opp & (t >> 8)
    t |= opp & (t >> 8)
    t |= opp & (t >> 8)
    if me & (t >> 8):
        flips |= t

    t = opp_lr & (move_bit << 9)
    t |= opp_lr & (t << 9)
    t |= opp_lr & (t << 9)
    t |= opp_lr & (t << 9)
    t |= opp_lr & (t << 9)
    t |= opp_lr & (t << 9)
    if me & (t << 9):
        flips |= t

    t = opp_lr & (move_bit << 7)
    t |= opp_lr & (t << 7)
    t |= opp_lr & (t << 7)
    t |= opp_lr & (t << 7)
    t |= opp_lr & (t << 7)
    t |= opp_lr & (t << 7)
    if me & (t << 7):
        flips |= t

    t = opp_lr & (move_bit >> 7)
    t |= opp_lr & (t >> 7)
    t |= opp_lr & (t >> 7)
    t |= opp_lr & (t >> 7)
    t |= opp_lr & (t >> 7)
    t |= opp_lr & (t >> 7)
    if me & (t >> 7):
        flips |= t

    t = opp_lr & (move_bit >> 9)
    t |= opp_lr & (t >> 9)
    t |= opp_lr & (t >> 9)
    t |= opp_lr & (t >> 9)
    t |= opp_lr & (t >> 9)
    t |= opp_lr & (t >> 9)
    if me & (t >> 9):
        flips |= t

    return me | move_bit | flips, opp ^ flips


def _evaluate_bb(player_bb, opp_bb, is_terminal=False):
    my_count = _popcount(player_bb)
    opp_count = _popcount(opp_bb)
 
    piece_diff = my_count - opp_count

    if is_terminal:
        if piece_diff > 0:
            return 100000 + piece_diff
        if piece_diff < 0:
            return -100000 + piece_diff
        return 0

    my_mob = _popcount(_get_moves_bb(player_bb, opp_bb))
    opp_mob = _popcount(_get_moves_bb(opp_bb, player_bb))
    total_mob = my_mob + opp_mob    
    if total_mob == 0:
        if piece_diff > 0:
            return 100000 + piece_diff
        if piece_diff < 0:
            return -100000 + piece_diff
        return 0
    mobility_score = (100 * (my_mob - opp_mob)) // total_mob

    t0, t1, t2, t3, t4, t5, t6, t7 = ROW_SCORE_TABLES
    positional_score = (
        t0[player_bb & 0xFF] - t0[opp_bb & 0xFF]
        + t1[(player_bb >> 8) & 0xFF] - t1[(opp_bb >> 8) & 0xFF]
        + t2[(player_bb >> 16) & 0xFF] - t2[(opp_bb >> 16) & 0xFF]
        + t3[(player_bb >> 24) & 0xFF] - t3[(opp_bb >> 24) & 0xFF]
        + t4[(player_bb >> 32) & 0xFF] - t4[(opp_bb >> 32) & 0xFF]
        + t5[(player_bb >> 40) & 0xFF] - t5[(opp_bb >> 40) & 0xFF]
        + t6[(player_bb >> 48) & 0xFF] - t6[(opp_bb >> 48) & 0xFF]
        + t7[(player_bb >> 56) & 0xFF] - t7[(opp_bb >> 56) & 0xFF]
    )

    for c_bit, adj_items in CORNER_ADJ_DATA:
        if player_bb & c_bit:
            for a_bit, adj in adj_items:
                if player_bb & a_bit:
                    positional_score += adj
        elif opp_bb & c_bit:
            for a_bit, adj in adj_items:
                if opp_bb & a_bit:
                    positional_score -= adj

    empty_squares = 64 - (my_count + opp_count)
    if empty_squares <= 12:
        return positional_score + piece_diff * 12 + mobility_score // 2

    return positional_score + mobility_score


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

    def _grid_to_bb(self, state):
        player_bb = 0
        opp_bb = 0
        player = self.player
        opponent = self.opponent
        grid = state.grid
        for r in range(8):
            row = grid[r]
            base = r * 8
            for c in range(8):
                cell = row[c]
                if cell == player:
                    player_bb |= 1 << (base + c)
                elif cell == opponent:
                    opp_bb |= 1 << (base + c)
        return player_bb, opp_bb

    def evaluate(self, state, is_terminal=False):
        player_bb, opp_bb = self._grid_to_bb(state)
        return _evaluate_bb(player_bb, opp_bb, is_terminal=is_terminal)

    def get_move_sync(self, state, cancel_event=None):
        player_bb, opp_bb = self._grid_to_bb(state)
        moves_bb = _get_moves_bb(player_bb, opp_bb)
        if moves_bb == 0:
            return None
        if (moves_bb & (moves_bb - 1)) == 0:
            idx = moves_bb.bit_length() - 1
            return (idx >> 3, idx & 7)

        valid_moves = []
        m = moves_bb
        while m:
            lsb = m & -m
            valid_moves.append(lsb.bit_length() - 1)
            m ^= lsb
        valid_moves.sort(key=WEIGHT_LIST.__getitem__, reverse=True)
        best_move = valid_moves[0]

        target_depth = self.get_effective_depth(state)
        deadline = time.monotonic() + TIME_LIMIT
        self._nodes = 0
        tt = {}
        self._tt = tt

        for curr_depth in range(1, target_depth + 1):
            if time.monotonic() >= deadline:
                break
            if cancel_event is not None and cancel_event.is_set():
                return (best_move >> 3, best_move & 7)

            ordered_moves = valid_moves[:]
            if best_move in ordered_moves:
                ordered_moves.remove(best_move)
                ordered_moves.insert(0, best_move)

            try:
                iter_best_score = -10**9
                iter_best_move = ordered_moves[0]
                alpha = -10**9
                beta = 10**9

                for idx in ordered_moves:
                    next_p, next_o = _make_move_bb(player_bb, opp_bb, 1 << idx)
                    score, _ = self._minimax_bb_sync(
                        next_p,
                        next_o,
                        curr_depth - 1,
                        alpha,
                        beta,
                        False,
                        False,
                        deadline,
                        cancel_event,
                        tt,
                    )
                    if score > iter_best_score:
                        iter_best_score = score
                        iter_best_move = idx
                    if iter_best_score > alpha:
                        alpha = iter_best_score

                best_move = iter_best_move
            except _SearchTimeout:
                break
            except _SearchCancelled:
                return (best_move >> 3, best_move & 7)

        return (best_move >> 3, best_move & 7)

    async def get_move(self, state, cancel_event=None):
        player_bb, opp_bb = self._grid_to_bb(state)
        moves_bb = _get_moves_bb(player_bb, opp_bb)
        if moves_bb == 0:
            return None
        if (moves_bb & (moves_bb - 1)) == 0:
            idx = moves_bb.bit_length() - 1
            return (idx >> 3, idx & 7)

        valid_moves = []
        m = moves_bb
        while m:
            lsb = m & -m
            valid_moves.append(lsb.bit_length() - 1)
            m ^= lsb
        valid_moves.sort(key=WEIGHT_LIST.__getitem__, reverse=True)
        best_move = valid_moves[0]

        target_depth = self.get_effective_depth(state)
        now = time.monotonic()
        deadline = now + TIME_LIMIT
        self._next_yield = now + YIELD_INTERVAL
        self._nodes = 0
        tt = {}
        self._tt = tt

        for curr_depth in range(1, target_depth + 1):
            if time.monotonic() >= deadline:
                break
            if cancel_event is not None and cancel_event.is_set():
                return (best_move >> 3, best_move & 7)

            ordered_moves = valid_moves[:]
            if best_move in ordered_moves:
                ordered_moves.remove(best_move)
                ordered_moves.insert(0, best_move)

            try:
                iter_best_score = -10**9
                iter_best_move = ordered_moves[0]
                alpha = -10**9
                beta = 10**9

                for idx in ordered_moves:
                    next_p, next_o = _make_move_bb(player_bb, opp_bb, 1 << idx)
                    if curr_depth - 1 <= SYNC_CUTOFF_DEPTH:
                        score, _ = self._minimax_bb_sync(
                            next_p,
                            next_o,
                            curr_depth - 1,
                            alpha,
                            beta,
                            False,
                            False,
                            deadline,
                            cancel_event,
                            tt,
                        )
                    else:
                        score, _ = await self._minimax_bb(
                            next_p,
                            next_o,
                            curr_depth - 1,
                            alpha,
                            beta,
                            False,
                            False,
                            deadline,
                            cancel_event,
                            tt,
                        )
                    if score > iter_best_score:
                        iter_best_score = score
                        iter_best_move = idx
                    if iter_best_score > alpha:
                        alpha = iter_best_score

                    if time.monotonic() >= self._next_yield:
                        await asyncio.sleep(0.001)
                        if cancel_event is not None and cancel_event.is_set():
                            return (best_move >> 3, best_move & 7)
                        self._next_yield = time.monotonic() + YIELD_INTERVAL

                best_move = iter_best_move
            except _SearchTimeout:
                break
            except _SearchCancelled:
                return (best_move >> 3, best_move & 7)

            await asyncio.sleep(0.001)
            self._next_yield = time.monotonic() + YIELD_INTERVAL

        return (best_move >> 3, best_move & 7)

    async def _minimax_bb(
        self,
        player_bb,
        opp_bb,
        depth,
        alpha,
        beta,
        maximizing_player,
        passed_last,
        deadline,
        cancel_event,
        tt,
    ):
        if cancel_event is not None and cancel_event.is_set():
            raise _SearchCancelled()
        now = time.monotonic()
        if now >= deadline:
            raise _SearchTimeout()
        if now >= self._next_yield:
            await asyncio.sleep(0.001)
            if cancel_event is not None and cancel_event.is_set():
                raise _SearchCancelled()
            now = time.monotonic()
            if now >= deadline:
                raise _SearchTimeout()
            self._next_yield = now + YIELD_INTERVAL

        if depth <= SYNC_CUTOFF_DEPTH:
            return self._minimax_bb_sync(
                player_bb,
                opp_bb,
                depth,
                alpha,
                beta,
                maximizing_player,
                passed_last,
                deadline,
                cancel_event,
                tt,
            )

        self._nodes += 1
        cur_moves = (
            _get_moves_bb(player_bb, opp_bb)
            if maximizing_player
            else _get_moves_bb(opp_bb, player_bb)
        )

        if cur_moves == 0:
            if passed_last:
                return _evaluate_bb(player_bb, opp_bb, True), None
            score, _ = await self._minimax_bb(
                player_bb,
                opp_bb,
                depth - 1,
                alpha,
                beta,
                not maximizing_player,
                True,
                deadline,
                cancel_event,
                tt,
            )
            return score, None

        orig_alpha = alpha
        orig_beta = beta
        board_key = (player_bb, opp_bb, maximizing_player, passed_last)
        tt_entry = tt.get(board_key)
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

        moves = []
        m = cur_moves
        while m:
            lsb = m & -m
            moves.append(lsb.bit_length() - 1)
            m ^= lsb
        if len(moves) > 1:
            moves.sort(key=WEIGHT_LIST.__getitem__, reverse=True)
            if tt_move is not None and tt_move in moves:
                moves.remove(tt_move)
                moves.insert(0, tt_move)

        best_move = moves[0]
        child_depth = depth - 1
        use_sync = child_depth <= SYNC_CUTOFF_DEPTH

        if maximizing_player:
            best_score = -10**9
            for idx in moves:
                next_p, next_o = _make_move_bb(player_bb, opp_bb, 1 << idx)
                if use_sync:
                    score, _ = self._minimax_bb_sync(
                        next_p, next_o, child_depth, alpha, beta,
                        False, False, deadline, cancel_event, tt,
                    )
                else:
                    score, _ = await self._minimax_bb(
                        next_p, next_o, child_depth, alpha, beta,
                        False, False, deadline, cancel_event, tt,
                    )
                if score > best_score:
                    best_score = score
                    best_move = idx
                if best_score > alpha:
                    alpha = best_score
                if beta <= alpha:
                    break
        else:
            best_score = 10**9
            for idx in moves:
                next_o, next_p = _make_move_bb(opp_bb, player_bb, 1 << idx)
                if use_sync:
                    score, _ = self._minimax_bb_sync(
                        next_p, next_o, child_depth, alpha, beta,
                        True, False, deadline, cancel_event, tt,
                    )
                else:
                    score, _ = await self._minimax_bb(
                        next_p, next_o, child_depth, alpha, beta,
                        True, False, deadline, cancel_event, tt,
                    )
                if score < best_score:
                    best_score = score
                    best_move = idx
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

        if len(tt) < 250000:
            tt[board_key] = (depth, flag, best_score, best_move)

        return best_score, best_move

    def _minimax_bb_sync(
        self,
        player_bb,
        opp_bb,
        depth,
        alpha,
        beta,
        maximizing_player,
        passed_last,
        deadline,
        cancel_event,
        tt,
    ):
        self._nodes += 1
        if (self._nodes & 255) == 0:
            if cancel_event is not None and cancel_event.is_set():
                raise _SearchCancelled()
            if time.monotonic() >= deadline:
                raise _SearchTimeout()

        if depth == 0:
            if (player_bb | opp_bb) == FULL_MASK:
                return _evaluate_bb(player_bb, opp_bb, True), None
            if passed_last:
                cur_moves = (
                    _get_moves_bb(player_bb, opp_bb)
                    if maximizing_player
                    else _get_moves_bb(opp_bb, player_bb)
                )
                if cur_moves == 0:
                    return _evaluate_bb(player_bb, opp_bb, True), None
            return _evaluate_bb(player_bb, opp_bb, False), None

        cur_moves = (
            _get_moves_bb(player_bb, opp_bb)
            if maximizing_player
            else _get_moves_bb(opp_bb, player_bb)
        )

        if cur_moves == 0:
            if passed_last:
                return _evaluate_bb(player_bb, opp_bb, True), None
            score, _ = self._minimax_bb_sync(
                player_bb,
                opp_bb,
                depth - 1,
                alpha,
                beta,
                not maximizing_player,
                True,
                deadline,
                cancel_event,
                tt,
            )
            return score, None

        orig_alpha = alpha
        orig_beta = beta
        board_key = (player_bb, opp_bb, maximizing_player, passed_last)
        tt_entry = tt.get(board_key)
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

        moves = []
        m = cur_moves
        while m:
            lsb = m & -m
            moves.append(lsb.bit_length() - 1)
            m ^= lsb
        if len(moves) > 1:
            moves.sort(key=WEIGHT_LIST.__getitem__, reverse=True)
            if tt_move is not None and tt_move in moves:
                moves.remove(tt_move)
                moves.insert(0, tt_move)

        best_move = moves[0]
        if maximizing_player:
            best_score = -10**9
            for idx in moves:
                next_p, next_o = _make_move_bb(player_bb, opp_bb, 1 << idx)
                score, _ = self._minimax_bb_sync(
                    next_p,
                    next_o,
                    depth - 1,
                    alpha,
                    beta,
                    False,
                    False,
                    deadline,
                    cancel_event,
                    tt,
                )
                if score > best_score:
                    best_score = score
                    best_move = idx
                if best_score > alpha:
                    alpha = best_score
                if beta <= alpha:
                    break
        else:
            best_score = 10**9
            for idx in moves:
                next_o, next_p = _make_move_bb(opp_bb, player_bb, 1 << idx)
                score, _ = self._minimax_bb_sync(
                    next_p,
                    next_o,
                    depth - 1,
                    alpha,
                    beta,
                    True,
                    False,
                    deadline,
                    cancel_event,
                    tt,
                )
                if score < best_score:
                    best_score = score
                    best_move = idx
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

        if len(tt) < 250000:
            tt[board_key] = (depth, flag, best_score, best_move)

        return best_score, best_move
