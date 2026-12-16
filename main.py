import asyncio
import pygame
from model import OthelloModel, BLACK, WHITE
from agent import MinimaxAgent

HUD_HEIGHT = 130
CELL_SIZE = 80
BOARD_SIZE = CELL_SIZE * 8
WIDTH = BOARD_SIZE
HEIGHT = HUD_HEIGHT + BOARD_SIZE
FPS = 60

BG_HUD = (30, 34, 40)
BOARD_GREEN = (24, 118, 60)
BOARD_SHADOW = (16, 82, 42)
GRID_LINE = (14, 60, 32)
BLACK_PIECE = (24, 24, 28)
BLACK_RIM = (65, 65, 72)
WHITE_PIECE = (242, 242, 245)
WHITE_RIM = (185, 185, 192)
HINT_COLOR = (160, 225, 175)
HOVER_COLOR = (255, 230, 120)
LAST_MOVE_COLOR = (235, 180, 50)
TEXT_COLOR = (240, 240, 245)
MUTED_TEXT = (180, 186, 196)
BTN_BG = (55, 63, 75)
BTN_HOVER = (75, 86, 102)
BTN_BORDER = (100, 112, 130)
BTN_DISABLED_BG = (42, 48, 57)
BTN_DISABLED_BORDER = (70, 78, 90)
BTN_DISABLED_TEXT = (120, 126, 136)


class _CancelFlag:
    def __init__(self):
        self._cancelled = False

    def set(self):
        self._cancelled = True

    def is_set(self):
        return self._cancelled


class OthelloPygame:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("gam")
        self.clock = pygame.time.Clock()

        self.font_lg = pygame.font.SysFont("verdana", 22, bold=True)
        self.font_md = pygame.font.SysFont("verdana", 17, bold=True)
        self.font_sm = pygame.font.SysFont("verdana", 15)

        self.modes = ["vs Clanker", "Human vs Human"]
        self.mode_idx = 0
        self.human_color = BLACK
        self.hvh_start_color = BLACK

        self.depths = [7, 6, 5, 4, 3, 2, 1]
        self.depth_idx = 0

        self.btn_new = pygame.Rect(340, 14, 139, 34)
        self.btn_takeback = pygame.Rect(487, 14, 139, 34)
        self.btn_mode = pygame.Rect(18, 56, 236, 34)
        self.btn_color = pygame.Rect(262, 56, 210, 34)
        self.btn_depth = pygame.Rect(480, 56, 146, 34)

        self.game_id = 0
        self.ai_task = None
        self.ai_cancel_event = None
        self.ai_thinking = False
        self.ai_result = None
        self.history = []

    def cancel_ai_task(self):
        was_thinking = self.ai_thinking
        if self.ai_cancel_event is not None:
            self.ai_cancel_event.set()
        if self.ai_task is not None and not self.ai_task.done():
            self.ai_task.cancel()

        self.ai_cancel_event = _CancelFlag()
        self.ai_thinking = False
        self.ai_result = None
        self.game_id += 1

        if was_thinking:
            depth = self.depths[self.depth_idx]
            self.bot_black = MinimaxAgent(player=BLACK, depth=depth)
            self.bot_white = MinimaxAgent(player=WHITE, depth=depth)

    def reset_game(self):
        self.cancel_ai_task()
        self.game = OthelloModel()
        self.current_player = BLACK if self.mode_idx == 0 else self.hvh_start_color
        self.last_move = None
        self.status_msg = ""
        self.game_over = False
        self.pass_pause_until = 0
        self.history = []

        depth = self.depths[self.depth_idx]
        self.bot_black = MinimaxAgent(player=BLACK, depth=depth)
        self.bot_white = MinimaxAgent(player=WHITE, depth=depth)

        self.advance_turn_state()

    def is_human_turn(self):
        if self.mode_idx == 0:
            return self.current_player == self.human_color
        return True

    def current_bot(self):
        return self.bot_black if self.current_player == BLACK else self.bot_white

    def can_takeback(self):
        if self.mode_idx == 0:
            return any(player == self.human_color for _, player, _ in self.history)
        return len(self.history) > 0

    def takeback(self):
        if not self.can_takeback():
            return

        self.cancel_ai_task()

        if self.mode_idx == 0:
            while self.history:
                restored_game, restored_player, restored_last_move = self.history.pop()
                if restored_player == self.human_color:
                    break
        else:
            restored_game, restored_player, restored_last_move = self.history.pop()

        self.game = restored_game
        self.current_player = restored_player
        self.last_move = restored_last_move
        self.game_over = False
        self.pass_pause_until = 0
        self.advance_turn_state()

    def advance_turn_state(self):
        if self.game.is_terminal():
            self.game_over = True
            winner = self.game.get_winner()
            if winner == 'Tie':
                self.status_msg = "Game Over: It's a Tie!"
            else:
                name = "Black" if winner == BLACK else "White"
                self.status_msg = f"Game Over: {name} Wins!"
            return

        valid_moves = self.game.get_valid_moves(self.current_player)
        if not valid_moves:
            name = "Black" if self.current_player == BLACK else "White"
            self.status_msg = f"{name} has no legal moves — Pass!"
            self.current_player = self.game.opponent(self.current_player)
            self.pass_pause_until = pygame.time.get_ticks() + 900
            return

        name = "Black" if self.current_player == BLACK else "White"
        if self.is_human_turn():
            self.status_msg = f"{name}'s Turn (Your Move)"
        else:
            eff_depth = self.current_bot().get_effective_depth(self.game)
            self.status_msg = f"{name} Bot thinking (depth {eff_depth})..."
            self.start_ai_task()

    def start_ai_task(self):
        self.cancel_ai_task()

        cancel_event = self.ai_cancel_event
        self.ai_thinking = True
        self.ai_result = None
        bot = self.current_bot()
        cloned_state = self.game.clone()
        active_game_id = self.game_id

        async def worker():
            try:
                move = await bot.get_move(cloned_state, cancel_event=cancel_event)
                if active_game_id == self.game_id and not cancel_event.is_set():
                    self.ai_result = (active_game_id, move)
            except asyncio.CancelledError:
                cancel_event.set()
            except Exception as exc:
                print(f"AI worker error: {exc}")
                if active_game_id == self.game_id:
                    self.ai_thinking = False
                    self.status_msg = "Bot error (see console)"

        self.ai_task = asyncio.create_task(worker())

    def apply_move(self, r, c):
        snapshot = (self.game.clone(), self.current_player, self.last_move)
        self.game.make_move(r, c, self.current_player)
        self.history.append(snapshot)
        self.last_move = (r, c)
        self.current_player = self.game.opponent(self.current_player)
        self.advance_turn_state()

    def handle_click(self, pos):
        mx, my = pos

        if self.btn_new.collidepoint(mx, my):
            self.reset_game()
            return
        if self.btn_takeback.collidepoint(mx, my):
            self.takeback()
            return
        if self.btn_mode.collidepoint(mx, my):
            self.mode_idx = (self.mode_idx + 1) % len(self.modes)
            self.reset_game()
            return
        if self.btn_color.collidepoint(mx, my):
            if self.mode_idx == 0:
                self.human_color = WHITE if self.human_color == BLACK else BLACK
            else:
                self.hvh_start_color = WHITE if self.hvh_start_color == BLACK else BLACK
            self.reset_game()
            return
        if self.btn_depth.collidepoint(mx, my):
            self.depth_idx = (self.depth_idx + 1) % len(self.depths)
            self.reset_game()
            return

        if self.game_over or self.ai_thinking or not self.is_human_turn():
            return
        if pygame.time.get_ticks() < self.pass_pause_until:
            return
        if my < HUD_HEIGHT:
            return

        r = (my - HUD_HEIGHT) // CELL_SIZE
        c = mx // CELL_SIZE
        valid_moves = self.game.get_valid_moves(self.current_player)
        if (r, c) in valid_moves:
            self.apply_move(r, c)

    def update(self):
        if self.game_over:
            return

        if self.pass_pause_until:
            if pygame.time.get_ticks() >= self.pass_pause_until:
                self.pass_pause_until = 0
                self.advance_turn_state()
            return

        if self.ai_thinking and self.ai_result is not None:
            result_game_id, move = self.ai_result
            self.ai_thinking = False
            self.ai_result = None
            if result_game_id == self.game_id and move is not None:
                self.apply_move(move[0], move[1])

    def draw_button(self, rect, label, mouse_pos, enabled=True):
        if enabled:
            hovered = rect.collidepoint(mouse_pos)
            bg = BTN_HOVER if hovered else BTN_BG
            border = BTN_BORDER
            text_color = TEXT_COLOR
        else:
            bg = BTN_DISABLED_BG
            border = BTN_DISABLED_BORDER
            text_color = BTN_DISABLED_TEXT

        pygame.draw.rect(self.screen, bg, rect, border_radius=6)
        pygame.draw.rect(self.screen, border, rect, width=1, border_radius=6)
        surf = self.font_sm.render(label, True, text_color)
        self.screen.blit(surf, surf.get_rect(center=rect.center))

    def draw_hud(self, mouse_pos):
        pygame.draw.rect(self.screen, BG_HUD, (0, 0, WIDTH, HUD_HEIGHT))
        counts = self.game.get_counts()

        pygame.draw.circle(self.screen, BLACK_PIECE, (28, 31), 14)
        pygame.draw.circle(self.screen, BLACK_RIM, (28, 31), 14, 2)
        b_surf = self.font_lg.render(f"Black: {counts[BLACK]}", True, TEXT_COLOR)
        self.screen.blit(b_surf, (48, 18))

        pygame.draw.circle(self.screen, WHITE_PIECE, (188, 31), 14)
        pygame.draw.circle(self.screen, WHITE_RIM, (188, 31), 14, 2)
        w_surf = self.font_lg.render(f"White: {counts[WHITE]}", True, TEXT_COLOR)
        self.screen.blit(w_surf, (208, 18))

        self.draw_button(self.btn_new, "New Game", mouse_pos)
        self.draw_button(self.btn_takeback, "Takebacks", mouse_pos, enabled=self.can_takeback())
        self.draw_button(self.btn_mode, f"Mode: {self.modes[self.mode_idx]}", mouse_pos)

        if self.mode_idx == 0:
            color_label = "You: B and Bot: W" if self.human_color == BLACK else "You: W and Bot: B"
        else:
            color_label = "Black To Move" if self.hvh_start_color == BLACK else "White To Move"
        self.draw_button(self.btn_color, color_label, mouse_pos)
        self.draw_button(self.btn_depth, f"AI Depth: {self.depths[self.depth_idx]}", mouse_pos)

        status_surf = self.font_md.render(self.status_msg, True, HOVER_COLOR if self.game_over else MUTED_TEXT)
        self.screen.blit(status_surf, (18, 99))

    def draw_board(self, mouse_pos):
        pygame.draw.rect(self.screen, BOARD_GREEN, (0, HUD_HEIGHT, BOARD_SIZE, BOARD_SIZE))

        for i in range(9):
            x = i * CELL_SIZE
            y = HUD_HEIGHT + i * CELL_SIZE
            pygame.draw.line(self.screen, GRID_LINE, (x, HUD_HEIGHT), (x, HEIGHT), 2)
            pygame.draw.line(self.screen, GRID_LINE, (0, y), (WIDTH, y), 2)

        for r in (2, 6):
            for c in (2, 6):
                pygame.draw.circle(
                    self.screen,
                    GRID_LINE,
                    (c * CELL_SIZE, HUD_HEIGHT + r * CELL_SIZE),
                    5,
                )

        valid_moves = set()
        if not self.game_over and not self.ai_thinking and self.is_human_turn() and not self.pass_pause_until:
            valid_moves = set(self.game.get_valid_moves(self.current_player))

        mx, my = mouse_pos
        hover_cell = None
        if my >= HUD_HEIGHT:
            hover_cell = ((my - HUD_HEIGHT) // CELL_SIZE, mx // CELL_SIZE)

        radius = CELL_SIZE // 2 - 8
        for r in range(8):
            for c in range(8):
                cx = c * CELL_SIZE + CELL_SIZE // 2
                cy = HUD_HEIGHT + r * CELL_SIZE + CELL_SIZE // 2
                cell = self.game.grid[r][c]

                if cell == BLACK:
                    pygame.draw.circle(self.screen, BOARD_SHADOW, (cx + 2, cy + 3), radius)
                    pygame.draw.circle(self.screen, BLACK_PIECE, (cx, cy), radius)
                    pygame.draw.circle(self.screen, BLACK_RIM, (cx, cy), radius, 2)
                elif cell == WHITE:
                    pygame.draw.circle(self.screen, BOARD_SHADOW, (cx + 2, cy + 3), radius)
                    pygame.draw.circle(self.screen, WHITE_PIECE, (cx, cy), radius)
                    pygame.draw.circle(self.screen, WHITE_RIM, (cx, cy), radius, 2)
                elif (r, c) in valid_moves:
                    if hover_cell == (r, c):
                        pygame.draw.circle(self.screen, HOVER_COLOR, (cx, cy), 12, 3)
                    else:
                        pygame.draw.circle(self.screen, HINT_COLOR, (cx, cy), 8)

                if self.last_move == (r, c):
                    pygame.draw.circle(self.screen, LAST_MOVE_COLOR, (cx, cy), 5)

    async def run(self):
        self.reset_game()
        running = True
        while running:
            mouse_pos = pygame.mouse.get_pos()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    self.handle_click(event.pos)
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_r:
                        self.reset_game()

            self.update()
            self.draw_hud(mouse_pos)
            self.draw_board(mouse_pos)

            pygame.display.flip()
            self.clock.tick(FPS)
            await asyncio.sleep(0)

        self.cancel_ai_task()
        pygame.quit()


if __name__ == "__main__":
    asyncio.run(OthelloPygame().run())