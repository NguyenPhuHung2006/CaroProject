from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import multiprocessing
import threading
import time

import pygame

from core.agent_registry import AgentRegistry
from core.exporter import save_game, save_simulation
from core.game_state import GameState
from core.simulation import get_agent_assignment
from ui.widgets import Button, draw_panel, draw_text, relative_rect, ui_metrics


def _agent_worker(connection, agent):
    """Keep one agent alive in a killable process for the duration of a match."""
    while True:
        try:
            request = connection.recv()
        except (EOFError, OSError):
            break

        if request is None:
            break

        request_id, board, player, win_length = request
        try:
            result = GameScreen._decide_move(agent, board, player, win_length)
            response = (request_id, True, result)
        except BaseException as error:
            response = (request_id, False, f"{type(error).__name__}: {error}")

        try:
            connection.send(response)
        except (BrokenPipeError, EOFError, OSError):
            break

    connection.close()


class GameScreen:
    """Responsive game UI supporting human games and bot-vs-bot simulations."""

    def __init__(self, surface, fonts, registry: AgentRegistry, config: dict,
                 on_exit, on_restart):
        self.surface = surface
        self.fonts = fonts
        self.registry = registry
        self.config = config
        self.on_exit = on_exit
        self.on_restart = on_restart
        self.palette = {
            "bg": (18, 23, 34), "panel": (29, 37, 53), "text": (237, 241, 248),
            "muted": (151, 164, 184), "border": (65, 80, 105),
            "accent": (92, 163, 255), "board": (213, 181, 129),
            "grid": (91, 67, 44), "p1": (45, 125, 245), "p2": (220, 55, 65),
            "winning": (255, 225, 105),
            "green": (45, 145, 112), "warning": (220, 165, 65),
        }
        self.simulation = bool(config.get("simulation", False))
        self.num_games = max(1, int(config.get("num_games", 1))) if self.simulation else 1
        # One Automatic setting controls both bot-turn pacing and next-match pacing.
        # Fall back to older config keys so previously saved configs remain compatible.
        self.automatic = bool(config.get(
            "automatic",
            config.get("auto_start_next_match", config.get("auto_bot_moves", True)),
        ))
        self.alternate_agents = bool(config.get("alternate_agents", False)) and self.simulation
        self.awaiting_next_match = False
        self.waiting_for_bot_step = False
        self.completed_games = 0
        self.matches: list[dict] = []
        self.scores = {
            "1": {"wins": 0, "losses": 0, "ties": 0},
            "2": {"wins": 0, "losses": 0, "ties": 0},
        }
        self.simulation_finished = False
        self.simulation_finalized = False
        self.simulation_saved_path = None
        self.match_number = 1
        self.next_match_at: float | None = None
        self.next_move_at = 0.0
        self.details_open = False
        # Statistics are displayed in independently scrollable viewports.  The
        # offsets are kept per player so adding agent metrics never truncates
        # the list or causes the two players' statistics to overlap.
        self.stat_scroll_offsets = {1: 0, 2: 0}
        self.details_stat_scroll_offsets = {1: 0, 2: 0}
        self.stat_viewports = {}
        self.details_stat_viewports = {}
        self.ai_error: str | None = None
        # Invalid human moves are recoverable: show a temporary warning without
        # putting the whole game into the bot-error/paused state.
        self.move_warning: str | None = None
        self.move_warning_until = 0.0
        self.notice = ""
        self.pending: int | None = None
        self.pending_player: int | None = None
        self.next_request_id = 0
        self.agent_processes = {}
        self.agent_connections = {}
        self.process_context = multiprocessing.get_context()
        self._closed = False

        # Keep the originally selected agents as stable identities (Agent 1/2).
        # During alternate-agent simulations their seat assignment changes, but
        # each match record and aggregate score remain associated with identity.
        self.base_agent_configs = {
            slot: deepcopy(config["players"][slot]) for slot in (1, 2)
        }
        self.base_agent_specs = {
            slot: registry.get(config["players"][slot]["agent_key"])
            for slot in (1, 2)
        }
        self.alternate_agents = self.alternate_agents and all(
            not self.base_agent_specs[slot].is_human for slot in (1, 2)
        )
        self.agent_assignment = {1: 1, 2: 2}
        self.agent_specs = dict(self.base_agent_specs)
        self.restart_button = Button(text="RESTART", callback=self._restart,
                                     fill=(54, 75, 105), hover=(72, 98, 137))
        self.exit_button = Button(text="EXIT", callback=self._exit,
                                  fill=(75, 83, 99), hover=(100, 110, 128))
        self.save_button = Button(
            text="SAVE REPORT" if self.simulation else "SAVE TXT",
            callback=self._save,
            fill=self.palette["green"],
            hover=(58, 170, 132),
        )
        self.details_button = Button(text="AGENT DETAILS", callback=self._toggle_details,
                                     fill=(38, 54, 77), hover=(49, 69, 98))
        self.layout()
        self._start_match()

    def set_surface(self, surface):
        self.surface = surface
        self.layout()

    def layout(self):
        width, height = self.surface.get_size()
        self.metrics = ui_metrics(self.surface)
        self.restart_button.font_size = self.metrics["small"]
        self.exit_button.font_size = self.metrics["small"]
        self.save_button.font_size = self.metrics["small"]
        self.details_button.font_size = self.metrics["tiny"]
        for button in (self.restart_button, self.exit_button, self.save_button,
                       self.details_button):
            button.radius = self.metrics["radius"]

        # The board is always a square fitted inside a window-relative region.
        board_region = relative_rect(self.surface, 0.025, 0.19, 0.635, 0.68)
        board_size = max(1, min(round(board_region.width * 0.98),
                                round(board_region.height * 0.98)))
        self.board_rect = pygame.Rect(0, 0, board_size, board_size)
        self.board_rect.center = board_region.center
        self.side_rect = relative_rect(self.surface, 0.685, 0.19, 0.29, 0.68)

        button_y = 0.895
        button_w = 0.13
        button_h = 0.075
        button_gap = 0.018
        start_x = 0.975 - (3 * button_w + 2 * button_gap)
        self.restart_button.rect = relative_rect(self.surface, start_x, button_y,
                                                 button_w, button_h)
        self.exit_button.rect = relative_rect(self.surface, start_x + button_w + button_gap,
                                              button_y, button_w, button_h)
        self.save_button.rect = relative_rect(self.surface,
                                              start_x + 2 * (button_w + button_gap),
                                              button_y, button_w, button_h)
        detail_x = self.side_rect.x + round(self.side_rect.width * 0.60)
        self.details_button.rect = pygame.Rect(
            detail_x,
            self.side_rect.y + round(self.side_rect.height * 0.035),
            round(self.side_rect.width * 0.36),
            round(self.side_rect.height * 0.075),
        )
        self.details_modal_rect = relative_rect(self.surface, 0.17, 0.12, 0.66, 0.76)

        # Give each player's statistics all the vertical space available before
        # the next player's heading / panel bottom.  In particular, Player 2's
        # list extends to the bottom of the side panel instead of being limited
        # to the nominal player-row height.  Scrolling is only needed when the
        # resulting content is taller than its actual viewport.
        panel = self.side_rect
        player_positions, _ = self._get_player_detail_positions()
        self.stat_viewports = {}
        stat_x = round(panel.x + panel.width * 0.11)
        stat_width = max(1, round(panel.width * 0.82))
        stat_top_offset = round(panel.height * 0.095)
        bottom_padding = round(panel.height * 0.025)
        player_one_bottom_padding = round(panel.height * 0.035)

        for player in (1, 2):
            player_y = player_positions[player]
            stat_top = player_y + stat_top_offset
            if player == 1:
                # Stop before Player 2's heading so the two players' details
                # never overlap, while allowing Player 1 to use the full gap.
                stat_bottom = player_positions[2] - player_one_bottom_padding
            else:
                # Use the otherwise-empty space below Player 2's heading.
                stat_bottom = panel.bottom - bottom_padding

            self.stat_viewports[player] = pygame.Rect(
                stat_x,
                stat_top,
                stat_width,
                max(1, stat_bottom - stat_top),
            )

        # The details modal uses two player columns with a scrollable metrics
        # area in each column.
        modal = self.details_modal_rect
        modal_pad = round(modal.width * 0.045)
        modal_gap = round(modal.width * 0.035)
        column_width = max(1, (modal.width - 2 * modal_pad - modal_gap) // 2)
        self.details_stat_viewports = {}
        for player in (1, 2):
            column_x = modal.x + modal_pad + (player - 1) * (column_width + modal_gap)
            self.details_stat_viewports[player] = pygame.Rect(
                column_x + round(column_width * 0.045),
                modal.y + round(modal.height * 0.405),
                max(1, round(column_width * 0.91)),
                max(1, round(modal.height * 0.355)),
            )

    def _get_player_detail_positions(self):
        """Return player row positions with balanced lower spacing.

        Player 1 stays at the existing content anchor. The remaining space
        after both rows is split evenly between the gap separating the players
        and the empty space beneath Player 2.
        """
        panel = self.side_rect
        if self.simulation:
            content_top = panel.y + panel.height * 0.31
            row_height = panel.height * 0.245
        else:
            content_top = panel.y + panel.height * 0.15
            row_height = panel.height * 0.29

        remaining_space = max(
            0.0,
            panel.bottom - (content_top + 2 * row_height),
        )
        player_gap = remaining_space / 2
        positions = {
            1: round(content_top),
            2: round(content_top + row_height + player_gap),
        }
        return positions, row_height

    def _start_match(self):
        self._stop_agent_workers()
        self.agent_assignment = get_agent_assignment(
            self.match_number,
            self.alternate_agents,
        )
        self.agent_specs = {
            player: self.base_agent_specs[self.agent_assignment[player]]
            for player in (1, 2)
        }
        self.state = GameState(self.config["board_size"], self.config["win_length"])
        try:
            for player in (1, 2):
                spec = self.agent_specs[player]
                if spec.is_human:
                    continue

                agent_config = self.base_agent_configs[self.agent_assignment[player]]
                agent = self.registry.create(
                    agent_config["agent_key"],
                    agent_config["parameters"],
                )
                parent_connection, child_connection = self.process_context.Pipe(duplex=True)
                process = self.process_context.Process(
                    target=_agent_worker,
                    args=(child_connection, agent),
                    name=f"caro-agent-player-{player}",
                    daemon=True,
                )
                try:
                    process.start()
                except Exception:
                    parent_connection.close()
                    child_connection.close()
                    raise
                child_connection.close()
                self.agent_connections[player] = parent_connection
                self.agent_processes[player] = process
        except BaseException:
            self._stop_agent_workers()
            raise

        self.agent_stats = {
            player: {
                "turns": 0,
                "total_time_decide": 0.0,
                "last_time_decide": None,
                "last_stats": {},
                "accumulated_stats": {},
                "last_move": None,
            }
            for player in (1, 2)
        }
        self.stat_scroll_offsets = {1: 0, 2: 0}
        self.details_stat_scroll_offsets = {1: 0, 2: 0}
        self.match_started_at = datetime.now().isoformat(timespec="milliseconds")
        self.match_finished_at = None
        # Human decision time is measured from the moment the turn becomes active
        # until a valid move is submitted. Agent time remains measured inside choose_move().
        self.turn_started_at = time.perf_counter()
        self.match_recorded = False
        self.ai_error = None
        self.move_warning = None
        self.move_warning_until = 0.0
        self.pending = None
        self.pending_player = None
        self.awaiting_next_match = False
        self.waiting_for_bot_step = False
        self.next_move_at = time.monotonic() + (0.20 if self.simulation else 0.0)
        self.status = self._turn_status()

    def _turn_status(self):
        player = self.state.current_player
        spec = self.agent_specs[player]
        if self.simulation:
            return f"MATCH {self.match_number}/{self.num_games}  |  {spec.name}'s turn"
        return f"Player {player} ({spec.name}) to move"

    def _agent_config_for_player(self, player: int) -> dict:
        """Return the original configuration assigned to this seat this match."""
        return self.base_agent_configs[self.agent_assignment[player]]

    def _stop_agent_workers(self):
        """Stop all agent processes without blocking the UI for long periods."""
        processes = list(self.agent_processes.values())
        connections = list(self.agent_connections.values())

        # Closing the parent pipe prevents an idle worker from waiting for more
        # requests. A worker currently inside choose_move() is terminated below.
        for connection in connections:
            try:
                connection.close()
            except (OSError, ValueError):
                pass

        # Terminate every worker first, then reap them with short bounded waits.
        # The previous 250 ms + 250 ms waits per process could add up during a
        # restart, especially when both bot workers were active.
        for process in processes:
            try:
                if process.is_alive():
                    process.terminate()
            except (OSError, ValueError):
                pass

        for process in processes:
            try:
                process.join(timeout=0.05)
            except (OSError, ValueError):
                pass

        for process in processes:
            try:
                if process.is_alive():
                    process.kill()
            except (OSError, ValueError):
                pass

        for process in processes:
            try:
                process.join(timeout=0.05)
                if not process.is_alive():
                    process.close()
            except (OSError, ValueError):
                # A process that has not finished exiting is already killed;
                # do not hold up the UI waiting for its OS-level cleanup.
                pass

        self.agent_processes.clear()
        self.agent_connections.clear()
        self.pending = None
        self.pending_player = None

    def close(self):
        if not self._closed:
            self._closed = True
            self._stop_agent_workers()

    def handle_application_exit(self):
        """Save an interrupted simulation without delaying window closure."""
        if self.simulation and not self.simulation_finalized:
            self.simulation_finalized = True
            self._save_simulation_snapshot(
                "interrupted (window closed)", include_current=True, background=True
            )

    def _restart(self):
        if self.simulation and not self.simulation_finalized:
            self.simulation_finalized = True
            self._save_simulation_snapshot(
                "interrupted (returned to setup)", include_current=True, background=True
            )
        self.close()
        self.on_restart()

    def _exit(self):
        if self.simulation and not self.simulation_finalized:
            self.simulation_finalized = True
            self._save_simulation_snapshot(
                "interrupted (user exited)", include_current=True, background=True
            )
        self.close()
        self.on_exit()

    def _save(self):
        try:
            if self.simulation:
                path = self._save_simulation_snapshot(
                    "completed" if self.simulation_finished else "checkpoint",
                    include_current=not self.match_recorded,
                )
            else:
                path = save_game(self._build_game_report())
            self.notice = f"Saved report: {path}"
        except OSError as error:
            self.notice = f"Save failed: {error}"

    def _toggle_details(self):
        self.details_open = not self.details_open

    def _build_game_report(self):
        players = {}
        for player in (1, 2):
            configured = self._agent_config_for_player(player)
            players[str(player)] = {
                "agent_key": configured["agent_key"],
                "agent_name": self.agent_specs[player].name,
                "is_human": self.agent_specs[player].is_human,
                "parameters": configured["parameters"],
                "statistics": deepcopy(self.agent_stats[player]),
            }
        if self.state.winner is None:
            result = "Game unfinished"
        elif self.state.winner == 0:
            result = "Draw"
        else:
            result = f"Player {self.state.winner} wins"
        return {
            "board_size": self.state.board_size,
            "win_length": self.state.win_length,
            "started_at": self.match_started_at,
            "finished_at": self.match_finished_at,
            "players": players,
            "result": result,
            "history": deepcopy(self.state.history),
            "move_count": len(self.state.history),
            "board": deepcopy(self.state.board),
            "winning_line": deepcopy(self.state.winning_line),
        }

    def _build_match_record(self, status="completed", result_override=None):
        winner = self.state.winner
        if result_override is not None:
            result = result_override
        elif winner == 0:
            result = "Draw"
        elif winner in (1, 2):
            result = f"Player {winner} ({self.agent_specs[winner].name}) wins"
        else:
            result = "Unfinished"
        players = {}
        for player in (1, 2):
            configured = self._agent_config_for_player(player)
            players[str(player)] = {
                "agent_slot": self.agent_assignment[player],
                "agent_key": configured["agent_key"],
                "agent_name": self.agent_specs[player].name,
                "parameters": deepcopy(configured["parameters"]),
                "statistics": deepcopy(self.agent_stats[player]),
            }
        return {
            "match_number": self.match_number,
            "starting_player": 1,
            "winner_player": winner if winner in (1, 2) else winner,
            "winner_agent_slot": self.agent_assignment[winner] if winner in (1, 2) else ("draw" if winner == 0 else None),
            "status": status,
            "result": result,
            "winner": "Draw" if winner == 0 else (f"Player {winner}" if winner in (1, 2) else "None"),
            "started_at": self.match_started_at,
            "finished_at": datetime.now().isoformat(timespec="milliseconds"),
            "board_size": self.state.board_size,
            "win_length": self.state.win_length,
            "players": players,
            "history": deepcopy(self.state.history),
            "move_count": len(self.state.history),
            "board": deepcopy(self.state.board),
            "winning_line": deepcopy(self.state.winning_line),
        }

    def _record_finished_match(self):
        if self.match_recorded:
            return
        if self.state.winner is None:
            return
        winner = self.state.winner
        if winner == 0:
            for agent_slot in ("1", "2"):
                self.scores[agent_slot]["ties"] += 1
        else:
            winner_slot = str(self.agent_assignment[winner])
            loser_slot = "2" if winner_slot == "1" else "1"
            self.scores[winner_slot]["wins"] += 1
            self.scores[loser_slot]["losses"] += 1
        self.matches.append(self._build_match_record(status="completed"))
        self.match_recorded = True
        self.completed_games += 1

        self.waiting_for_bot_step = False
        if self.completed_games >= self.num_games:
            self._finish_simulation()
        else:
            if winner == 0:
                result = "DRAW"
            else:
                result = f"PLAYER {winner} WINS"

            next_match_message = (
                f"{result}  |  Match {self.completed_games + 1}/{self.num_games} is ready"
            )
            if self.automatic:
                self.status = f"{next_match_message} — starting automatically..."
                self.awaiting_next_match = False
                self.next_match_at = time.monotonic() + 0.65
            else:
                self.status = f"{next_match_message} — press ENTER to start"
                self.awaiting_next_match = True
                self.next_match_at = None

    def _finish_simulation(self):
        self.simulation_finished = True
        self.awaiting_next_match = False
        self.waiting_for_bot_step = False
        self.next_match_at = None
        self.simulation_finalized = True
        try:
            self._save_simulation_snapshot(
                "completed", include_current=False, background=True
            )
            self.notice = "Simulation report is being generated in game_logs."
            self.status = f"SIMULATION COMPLETE — {self.completed_games}/{self.num_games} games"
        except (OSError, RuntimeError) as error:
            self.status = "Simulation complete, but the report could not be saved."
            self.notice = f"Save failed: {error}"

    def _save_simulation_snapshot(self, status, include_current=True, background=False):
        """Save now, or move snapshot construction and chart rendering off the UI thread."""
        if background:
            report_thread = threading.Thread(
                target=self._save_simulation_snapshot_background,
                args=(status, include_current),
                name="caro-simulation-report-writer",
                daemon=False,
            )
            report_thread.start()
            return None
        return self._build_and_save_simulation_snapshot(status, include_current)

    def _save_simulation_snapshot_background(self, status, include_current):
        try:
            path = self._build_and_save_simulation_snapshot(status, include_current)
            print(f"Simulation report saved: {path}", flush=True)
        except Exception as error:
            print(f"Failed to save simulation report: {error}", flush=True)

    def _build_and_save_simulation_snapshot(self, status, include_current=True):
        match_records = deepcopy(self.matches)
        if include_current and not self.match_recorded and self.state.history:
            match_records.append(
                self._build_match_record(
                    status="interrupted", result_override="Unfinished (interrupted)"
                )
            )
        agents = {}
        for agent_slot in (1, 2):
            configured = self.base_agent_configs[agent_slot]
            agents[str(agent_slot)] = {
                "agent_key": configured["agent_key"],
                "agent_name": self.base_agent_specs[agent_slot].name,
                "parameters": deepcopy(configured["parameters"]),
            }
        simulation_data = {
            "status": status,
            "num_games": self.num_games,
            "completed_games": self.completed_games,
            "board_size": self.config["board_size"],
            "win_length": self.config["win_length"],
            "automatic": self.automatic,
            "alternate_agents": self.alternate_agents,
            "agents": agents,
            # Backward-compatible alias for older report consumers.
            "players": deepcopy(agents),
            "scores": deepcopy(self.scores),
            "matches": match_records,
        }
        path = save_simulation(simulation_data)
        self.simulation_saved_path = path
        return path

    def handle_event(self, event):
        self.layout()

        # Support both pygame's MOUSEWHEEL event and the older button-4/5
        # wheel events.  Scrolling is scoped to the statistics viewport under
        # the pointer and works in both the side panel and Agent Details.
        wheel_direction = 0
        wheel_position = pygame.mouse.get_pos()
        if event.type == pygame.MOUSEWHEEL:
            wheel_direction = event.y
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (4, 5):
            wheel_direction = 1 if event.button == 4 else -1
            wheel_position = event.pos
        if wheel_direction and self._scroll_statistics(wheel_direction, wheel_position):
            return

        if self.details_open:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.details_open = False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if not self.details_modal_rect.collidepoint(event.pos):
                    self.details_open = False
            return

        self.restart_button.handle_event(event)
        self.exit_button.handle_event(event)
        self.save_button.handle_event(event)
        self.details_button.handle_event(event)

        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.simulation and self.awaiting_next_match:
                self.awaiting_next_match = False
                self.next_match_at = time.monotonic()
                self.status = (
                    f"Starting match {self.completed_games + 1}/{self.num_games}..."
                )
                return
            if self.simulation and self.waiting_for_bot_step:
                self.waiting_for_bot_step = False
                self.next_move_at = time.monotonic()
                self.status = self._turn_status()
                return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if (self.state.is_over or self.pending is not None or self.ai_error
                    or self.simulation_finished):
                return
            player = self.state.current_player
            if self.agent_specs[player].is_human:
                cell = self._screen_to_cell(event.pos)
                if cell is not None:
                    self._apply_move(cell[0], cell[1], player, None, {})

    def update(self):
        if self.move_warning and time.monotonic() >= self.move_warning_until:
            self.move_warning = None

        if self.pending is not None:
            player = self.pending_player
            connection = self.agent_connections.get(player)
            process = self.agent_processes.get(player)
            try:
                if connection is not None and connection.poll():
                    request_id, succeeded, payload = connection.recv()
                    expected_request_id = self.pending
                    self.pending = None
                    self.pending_player = None
                    if request_id == expected_request_id:
                        if succeeded:
                            row, col, elapsed, stats = payload
                            self._apply_move(row, col, player, elapsed, stats)
                        else:
                            self.ai_error = f"Agent error: {payload}"
                            self.status = "Agent failed — check the adapter code."
                elif process is None or not process.is_alive():
                    self.pending = None
                    self.pending_player = None
                    self.ai_error = "Agent process stopped before returning a move."
                    self.status = "Agent failed — check the adapter code."
            except (EOFError, OSError) as error:
                self.pending = None
                self.pending_player = None
                self.ai_error = f"Agent process communication failed: {error}"
                self.status = "Agent failed — check the adapter code."

        now = time.monotonic()
        if (self.simulation and not self.awaiting_next_match
                and self.next_match_at is not None and now >= self.next_match_at):
            self.match_number = self.completed_games + 1
            self.next_match_at = None
            self._start_match()

        if (not self.state.is_over and not self.simulation_finished
                and not self.awaiting_next_match and not self.waiting_for_bot_step
                and self.pending is None and self.ai_error is None and now >= self.next_move_at):
            player = self.state.current_player
            if not self.agent_specs[player].is_human:
                connection = self.agent_connections.get(player)
                process = self.agent_processes.get(player)
                if connection is None or process is None or not process.is_alive():
                    self.ai_error = f"No active agent process is registered for Player {player}."
                    self.status = "Agent failed — check the adapter code."
                else:
                    board_copy = deepcopy(self.state.board)
                    self.next_request_id += 1
                    self.pending_player = player
                    self.pending = self.next_request_id
                    try:
                        connection.send((self.pending, board_copy, player, self.state.win_length))
                    except (BrokenPipeError, EOFError, OSError) as error:
                        self.pending = None
                        self.pending_player = None
                        self.ai_error = f"Agent process error: {error}"
                        self.status = "Agent failed — check the adapter code."
                    else:
                        self.status = f"Player {player} ({self.agent_specs[player].name}) is thinking..."
                    if self.simulation and self.pending is not None:
                        self.status = f"MATCH {self.match_number}/{self.num_games}  |  {self.agent_specs[player].name} is thinking..."

        if self.state.is_over and not self.simulation:
            if self.state.winner == 0:
                self.status = "DRAW!"
            else:
                self.status = f"PLAYER {self.state.winner} WINS!"

    @staticmethod
    def _decide_move(agent, board, player, win_length):
        start = time.perf_counter()
        result = agent.choose_move(board, player, win_length)
        elapsed = time.perf_counter() - start
        stats = {}
        move = result
        if isinstance(result, dict):
            move = result.get("move")
            stats.update(result.get("stats", {}))
        elif hasattr(result, "move"):
            move = result.move
            stats.update(getattr(result, "stats", {}) or {})
        if hasattr(agent, "get_stats") and callable(agent.get_stats):
            agent_stats = agent.get_stats()
            if isinstance(agent_stats, dict):
                stats.update(agent_stats)
        elif isinstance(getattr(agent, "stats", None), dict):
            stats.update(agent.stats)
        if not isinstance(move, (tuple, list)) or len(move) != 2:
            raise ValueError("choose_move() must return (row, col) or {'move': (row, col)}")
        return int(move[0]), int(move[1]), elapsed, stats

    def _apply_move(self, row, col, player, elapsed, stats):
        if player != self.state.current_player:
            return False

        if not self.state.play(row, col):
            message = (
                f"Invalid move: square ({row + 1}, {col + 1}) is outside the board "
                "or is already occupied."
            )
            if self.agent_specs[player].is_human:
                # A human can immediately try another square. Do not set ai_error:
                # that flag deliberately pauses bot execution after a bad bot move.
                self.move_warning = message
                self.move_warning_until = time.monotonic() + 3.0
                return False

            # A bot returning an illegal move is an agent/adapter failure. Pause
            # the game rather than silently skipping its turn or switching players.
            self.ai_error = f"Bot error — {message}"
            self.status = self.ai_error
            return False

        self.move_warning = None
        self.move_warning_until = 0.0

        if elapsed is None and self.agent_specs[player].is_human:
            turn_started_at = self.turn_started_at
            elapsed = (
                max(0.0, time.perf_counter() - turn_started_at)
                if turn_started_at is not None else 0.0
            )

        move_record = self.state.history[-1]
        move_record["time_decide"] = elapsed
        move_record["stats"] = dict(stats)
        summary = self.agent_stats[player]
        summary["turns"] += 1
        summary["last_time_decide"] = elapsed
        if elapsed is not None:
            summary["total_time_decide"] += elapsed
        summary["last_stats"] = dict(stats)
        accumulated_stats = summary.setdefault("accumulated_stats", {})
        for stat_name, stat_value in stats.items():
            if isinstance(stat_value, (int, float)) and not isinstance(stat_value, bool):
                accumulated_stats[stat_name] = accumulated_stats.get(stat_name, 0) + stat_value
            else:
                accumulated_stats[stat_name] = deepcopy(stat_value)
        summary["last_move"] = (row, col)

        if self.state.is_over:
            self.turn_started_at = None
            self.match_finished_at = datetime.now().isoformat(timespec="milliseconds")
            if self.simulation:
                self._record_finished_match()
            else:
                self.status = "DRAW!" if self.state.winner == 0 else f"PLAYER {self.state.winner} WINS!"
        else:
            self.turn_started_at = time.perf_counter()
            if self.simulation and not self.automatic:
                # Pause after each bot move. Enter authorizes the next bot turn.
                self.waiting_for_bot_step = True
                self.next_move_at = float("inf")
                next_player = self.state.current_player
                self.status = (
                    f"Player {next_player} ({self.agent_specs[next_player].name}) is ready — "
                    "press ENTER for its move"
                )
            else:
                self.status = self._turn_status()
                self.next_move_at = time.monotonic() + (0.055 if self.simulation else 0.015)
        return True

    def _board_geometry(self):
        return self.board_rect

    def _grid_geometry(self):
        """Return the top-left corner and size of each playable square.

        The board contains N x N *cells*, not N x N intersection points.
        Pieces are therefore placed at cell centers rather than on grid crosses.
        """
        board_rect = self._board_geometry()
        padding = board_rect.width * 0.055
        cell_size = (board_rect.width - 2 * padding) / self.state.board_size
        return board_rect.x + padding, board_rect.y + padding, cell_size

    def _screen_to_cell(self, position):
        """Convert a mouse position inside the grid area to a (row, col) cell."""
        left, top, cell_size = self._grid_geometry()
        x, y = position
        local_x = x - left
        local_y = y - top
        grid_extent = cell_size * self.state.board_size
        if not (0 <= local_x < grid_extent and 0 <= local_y < grid_extent):
            return None

        col = int(local_x // cell_size)
        row = int(local_y // cell_size)
        if not (0 <= row < self.state.board_size and 0 <= col < self.state.board_size):
            return None
        return row, col

    def draw(self):
        self.layout()
        p = self.palette
        m = self.metrics
        width, height = self.surface.get_size()
        self.surface.fill(p["bg"])
        draw_text(self.surface, self.fonts, "CARO",
                  (round(width * 0.025), round(height * 0.018)),
                  m["title"], p["text"], True)

        p1_name = self.agent_specs[1].name
        p2_name = self.agent_specs[2].name
        board_summary = (
            f"Board {self.state.board_size} x {self.state.board_size}  |  "
            f"Win: {self.state.win_length} in a row  |  P1: {p1_name}  vs  P2: {p2_name}"
        )
        draw_text(self.surface, self.fonts, board_summary,
                  (round(width * 0.027), round(height * 0.085)),
                  m["small"], p["muted"], max_width=round(width * 0.93))
        if self.state.is_over and self.state.winner in (1, 2):
            status_color = p["p1"] if self.state.winner == 1 else p["p2"]
        elif self.simulation_finished:
            status_color = p["green"]
        else:
            status_color = p["warning"] if self.pending else p["accent"]
        status_size = m["heading"] if self.state.is_over or self.simulation_finished else m["body"]
        draw_text(self.surface, self.fonts, self.status,
                  (round(width * 0.027), round(height * 0.119)),
                  status_size, status_color, True,
                  max_width=round(width * 0.93))

        self._draw_board()
        self._draw_side_panel()
        self.restart_button.draw(self.surface, self.fonts, pygame.mouse.get_pos())
        self.exit_button.draw(self.surface, self.fonts, pygame.mouse.get_pos())
        self.save_button.draw(self.surface, self.fonts, pygame.mouse.get_pos())
        self.details_button.draw(self.surface, self.fonts, pygame.mouse.get_pos())

        if self.notice:
            draw_text(self.surface, self.fonts, self.notice,
                      (round(width * 0.025), round(height * 0.91)),
                      m["tiny"], p["muted"], max_width=round(width * 0.48))
        warning_message = self.ai_error or self.move_warning
        if warning_message:
            warning_rect = relative_rect(self.surface, 0.025, 0.865, 0.62, 0.035)
            pygame.draw.rect(self.surface, (92, 35, 43), warning_rect,
                             border_radius=m["radius"])
            draw_text(self.surface, self.fonts, warning_message,
                      (warning_rect.x + warning_rect.width * 0.02, warning_rect.y),
                      m["tiny"], (255, 215, 218),
                      max_width=round(warning_rect.width * 0.96))
        # The result is already displayed in the status area at the top; do not
        # cover the board with a centered result overlay.
        if self.details_open:
            self._draw_details_modal()

    def _draw_board(self):
        p = self.palette
        m = self.metrics
        board_rect = self._board_geometry()
        pygame.draw.rect(self.surface, p["board"], board_rect, border_radius=m["radius"])
        left, top, cell_size = self._grid_geometry()
        board_size = self.state.board_size
        right = left + cell_size * board_size
        bottom = top + cell_size * board_size
        line_width = max(1, round(board_rect.width * 0.0018))

        # Draw the boundaries of N x N squares. Each piece belongs to one square.
        for index in range(board_size + 1):
            pos_x = round(left + index * cell_size)
            pos_y = round(top + index * cell_size)
            pygame.draw.line(self.surface, p["grid"], (pos_x, top),
                             (pos_x, bottom), line_width)
            pygame.draw.line(self.surface, p["grid"], (left, pos_y),
                             (right, pos_y), line_width)

        # Keep every piece fully opaque and darken only the latest move.
        # GameState.history is updated for both human and bot moves.
        piece_layer = pygame.Surface(board_rect.size, pygame.SRCALPHA)
        last_move = self.state.history[-1] if self.state.history else None
        piece_radius = max(2, round(cell_size * 0.27))
        piece_width = max(2, round(cell_size * 0.075))
        for row in range(board_size):
            for col in range(board_size):
                value = self.state.board[row][col]
                if value == 0:
                    continue

                center_x = round(left - board_rect.x + (col + 0.5) * cell_size)
                center_y = round(top - board_rect.y + (row + 0.5) * cell_size)
                color = p["p1"] if value == 1 else p["p2"]
                is_last_move = (
                    last_move is not None
                    and last_move["row"] == row
                    and last_move["col"] == col
                )
                if is_last_move:
                    color = tuple(round(channel * 0.65) for channel in color)
                piece_color = (*color, 255)

                if value == 1:
                    pygame.draw.line(
                        piece_layer, piece_color,
                        (center_x - piece_radius, center_y - piece_radius),
                        (center_x + piece_radius, center_y + piece_radius),
                        piece_width,
                    )
                    pygame.draw.line(
                        piece_layer, piece_color,
                        (center_x - piece_radius, center_y + piece_radius),
                        (center_x + piece_radius, center_y - piece_radius),
                        piece_width,
                    )
                else:
                    pygame.draw.circle(
                        piece_layer, piece_color, (center_x, center_y),
                        piece_radius, piece_width,
                    )

        self.surface.blit(piece_layer, board_rect.topleft)

        # Highlight the complete winning run after drawing all pieces, so the
        # line is visibly on top of the winning X/O sequence.
        winning_line = getattr(self.state, "winning_line", [])
        if len(winning_line) >= 2:
            first_row, first_col = winning_line[0]
            last_row, last_col = winning_line[-1]
            start = (
                round(left + (first_col + 0.5) * cell_size),
                round(top + (first_row + 0.5) * cell_size),
            )
            end = (
                round(left + (last_col + 0.5) * cell_size),
                round(top + (last_row + 0.5) * cell_size),
            )
            pygame.draw.line(
                self.surface, p["winning"], start, end,
                max(3, round(cell_size * 0.065)),
            )

    def _draw_side_panel(self):
        p = self.palette
        m = self.metrics
        panel = self.side_rect
        draw_panel(self.surface, panel, p, m["radius"])
        draw_text(self.surface, self.fonts, "MATCH OVERVIEW",
                  (panel.x + panel.width * 0.045, panel.y + panel.height * 0.035),
                  m["heading"], p["text"], True,
                  max_width=round(panel.width * 0.54))

        if self.simulation:
            score_y = panel.y + round(panel.height * 0.13)
            draw_text(self.surface, self.fonts,
                      f"Match {min(self.match_number, self.num_games)}/{self.num_games}  ·  "
                      f"Finished: {self.completed_games}",
                      (panel.x + panel.width * 0.045, score_y),
                      m["small"], p["accent"], True)
            self._draw_score_summary(panel.x + panel.width * 0.045,
                                     score_y + round(panel.height * 0.065),
                                     max_width=round(panel.width * 0.90))

        player_positions, _ = self._get_player_detail_positions()
        for player in (1, 2):
            spec = self.agent_specs[player]
            color = p["p1"] if player == 1 else p["p2"]
            y = player_positions[player]
            dot_radius = max(3, round(m["small"] * 0.38))
            pygame.draw.circle(self.surface, color,
                               (round(panel.x + panel.width * 0.06), y + m["body"]), dot_radius)
            stats = self.agent_stats[player]
            draw_text(self.surface, self.fonts, f"PLAYER {player} — {spec.name}",
                      (round(panel.x + panel.width * 0.11), y),
                      m["small"], p["text"], True,
                      max_width=round(panel.width * 0.82))
            draw_text(self.surface, self.fonts, f"Moves: {stats['turns']}",
                      (round(panel.x + panel.width * 0.11), y + round(panel.height * 0.055)),
                      m["tiny"], p["muted"])
            if spec.is_human:
                draw_text(self.surface, self.fonts, "Human input",
                          (round(panel.x + panel.width * 0.11), y + round(panel.height * 0.095)),
                          m["tiny"], p["muted"])
            else:
                self._draw_stat_lines(
                    spec, stats,
                    player,
                    self.stat_viewports[player],
                    self.stat_scroll_offsets,
                )


    def _draw_score_summary(self, x, y, max_width):
        p = self.palette
        m = self.metrics
        for agent_slot in (1, 2):
            score = self.scores[str(agent_slot)]
            agent_name = self.base_agent_specs[agent_slot].name
            line = (f"A{agent_slot} {agent_name}: {score['wins']}W  "
                    f"{score['losses']}L  {score['ties']}T")
            draw_text(self.surface, self.fonts, line,
                      (x, y + (agent_slot - 1) * round(m["body"] * 1.5)),
                      m["small"], p["text"], max_width=max_width)

    def _get_stat_items(self, spec, stats):
        """Return all metrics except the obsolete presentation-only strategy."""
        last_stats = stats.get("last_stats", {})
        keys = list(dict.fromkeys(
            ["time_decide"]
            + [key for key in spec.statistics if key != "strategy"]
        ))

        # AgentSpec.statistics controls ordering, not visibility or capacity.
        # Pick up new values returned by get_stats() automatically, but never
        # expose the old strategy label even if stale data still contains it.
        for key in last_stats:
            if key != "strategy" and key not in keys:
                keys.append(key)

        items = []
        for key in keys:
            if key == "time_decide":
                value = stats.get("last_time_decide")
                value = "—" if value is None else f"{value:.4f}s"
            else:
                value = last_stats.get(key, "—")
            items.append((key, value))
        return items

    def _stat_line_height(self):
        return max(12, round(self.metrics["tiny"] * 1.65))

    def _scroll_statistics(self, direction, position):
        """Scroll only when the pointer is over a list that actually overflows."""
        if self.details_open:
            viewports = self.details_stat_viewports
            offsets = self.details_stat_scroll_offsets
        else:
            viewports = self.stat_viewports
            offsets = self.stat_scroll_offsets

        line_height = self._stat_line_height()
        for player, viewport in viewports.items():
            if not viewport.collidepoint(position):
                continue

            spec = self.agent_specs[player]
            stats = self.agent_stats[player]
            content_height = len(self._get_stat_items(spec, stats)) * line_height
            max_offset = max(0, content_height - viewport.height)
            if max_offset == 0:
                # No overflow: reset stale scroll state and let the event pass.
                offsets[player] = 0
                return False

            offsets[player] = max(
                0,
                min(max_offset, offsets[player] - direction * line_height * 3),
            )
            return True

        return False

    def _draw_stat_lines(self, spec, stats, player, viewport, offsets):
        """Draw normally when all metrics fit; clip and scroll only on overflow."""
        p = self.palette
        line_height = self._stat_line_height()
        items = self._get_stat_items(spec, stats)
        content_height = len(items) * line_height
        max_offset = max(0, content_height - viewport.height)

        if max_offset == 0:
            # There is enough room for every row. Do not create a scrollable
            # surface region, show a scrollbar, or preserve an old scroll offset.
            offsets[player] = 0
            for index, (key, value) in enumerate(items):
                row_y = viewport.y + index * line_height
                draw_text(
                    self.surface,
                    self.fonts,
                    f"{key}: {value}",
                    (viewport.x, row_y),
                    self.metrics["tiny"],
                    p["muted"],
                    max_width=viewport.width,
                )
            return

        offset = max(0, min(offsets[player], max_offset))
        offsets[player] = offset

        old_clip = self.surface.get_clip()
        self.surface.set_clip(viewport)
        text_width = viewport.width - 7
        first_visible = max(0, offset // line_height)
        last_visible = min(
            len(items),
            (offset + viewport.height + line_height - 1) // line_height,
        )
        for index in range(first_visible, last_visible):
            key, value = items[index]
            row_y = viewport.y + index * line_height - offset
            draw_text(
                self.surface,
                self.fonts,
                f"{key}: {value}",
                (viewport.x, row_y),
                self.metrics["tiny"],
                p["muted"],
                max_width=text_width,
            )
        self.surface.set_clip(old_clip)

        # Only overflowing lists display a scrollbar.
        track = pygame.Rect(viewport.right - 4, viewport.y, 3, viewport.height)
        pygame.draw.rect(self.surface, p["border"], track, border_radius=2)
        thumb_height = max(
            12,
            round(viewport.height * viewport.height / content_height),
        )
        thumb_height = min(viewport.height, thumb_height)
        thumb_travel = viewport.height - thumb_height
        thumb_y = viewport.y + round(thumb_travel * offset / max_offset)
        thumb = pygame.Rect(track.x, thumb_y, track.width, thumb_height)
        pygame.draw.rect(self.surface, p["accent"], thumb, border_radius=2)

    def _has_scrollable_statistics(self):
        """Return whether any currently visible metric list needs scrolling."""
        if self.details_open:
            viewports = self.details_stat_viewports
        else:
            viewports = self.stat_viewports

        line_height = self._stat_line_height()
        for player, viewport in viewports.items():
            spec = self.agent_specs[player]
            stats = self.agent_stats[player]
            content_height = len(self._get_stat_items(spec, stats)) * line_height
            if content_height > viewport.height:
                return True
        return False

    def _draw_details_modal(self):
        p = self.palette
        m = self.metrics
        width, height = self.surface.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 190))
        self.surface.blit(overlay, (0, 0))
        panel = self.details_modal_rect
        draw_panel(self.surface, panel, p, m["radius"] * 2)
        pad_x = round(panel.width * 0.055)
        draw_text(self.surface, self.fonts, "AGENT DETAILS",
                  (panel.x + pad_x, panel.y + panel.height * 0.045),
                  m["heading"] * 1.2, p["text"], True)
        modal_pad = round(panel.width * 0.045)
        modal_gap = round(panel.width * 0.035)
        column_width = max(1, (panel.width - 2 * modal_pad - modal_gap) // 2)
        for player in (1, 2):
            spec = self.agent_specs[player]
            configured = self._agent_config_for_player(player)
            stats = self.agent_stats[player]
            column_x = panel.x + modal_pad + (player - 1) * (column_width + modal_gap)
            card_rect = pygame.Rect(
                column_x,
                panel.y + round(panel.height * 0.13),
                column_width,
                round(panel.height * 0.65),
            )
            pygame.draw.rect(
                self.surface,
                p["bg"],
                card_rect,
                border_radius=m["radius"],
            )
            pygame.draw.rect(
                self.surface,
                p["border"],
                card_rect,
                1,
                border_radius=m["radius"],
            )
            inner_x = card_rect.x + round(column_width * 0.06)
            inner_width = round(column_width * 0.88)
            draw_text(self.surface, self.fonts, f"PLAYER {player}: {spec.name}",
                      (inner_x, card_rect.y + round(panel.height * 0.025)),
                      m["body"], p["accent"], True, max_width=inner_width)
            parameters = str(configured["parameters"])
            draw_text(self.surface, self.fonts, f"Parameters: {parameters}",
                      (inner_x, card_rect.y + round(panel.height * 0.085)),
                      m["tiny"], p["text"], max_width=inner_width)
            draw_text(self.surface, self.fonts,
                      f"Moves: {stats['turns']}  |  Total decision time: "
                      f"{stats['total_time_decide']:.5f}s",
                      (inner_x, card_rect.y + round(panel.height * 0.14)),
                      m["tiny"], p["muted"], max_width=inner_width)
            if spec.is_human:
                draw_text(self.surface, self.fonts, "Human-controlled player",
                          (inner_x, card_rect.y + round(panel.height * 0.20)),
                          m["tiny"], p["muted"])
            else:
                draw_text(
                    self.surface,
                    self.fonts,
                    "LAST DECISION STATISTICS",
                    (inner_x, card_rect.y + round(panel.height * 0.235)),
                    m["tiny"],
                    p["muted"],
                    True,
                )
                self._draw_stat_lines(
                    spec,
                    stats,
                    player,
                    self.details_stat_viewports[player],
                    self.details_stat_scroll_offsets,
                )

        if self.simulation:
            y = panel.y + panel.height * 0.80
            draw_text(self.surface, self.fonts,
                      f"Simulation: {self.completed_games}/{self.num_games} matches completed",
                      (panel.x + pad_x, round(y)), m["small"], p["accent"], True)
            y += panel.height * 0.055
            for agent_slot in (1, 2):
                score = self.scores[str(agent_slot)]
                agent_name = self.base_agent_specs[agent_slot].name
                draw_text(self.surface, self.fonts,
                          f"Agent {agent_slot} ({agent_name}): {score['wins']} wins, "
                          f"{score['losses']} losses, {score['ties']} ties",
                          (panel.x + pad_x, round(y)), m["tiny"], p["text"])
                y += panel.height * 0.04
        hint = (
            "Scroll over a statistics list to see more. Press ESC or click outside to close."
            if self._has_scrollable_statistics()
            else "Press ESC or click outside to close."
        )
        draw_text(self.surface, self.fonts, hint,
                  (panel.x + pad_x, panel.y + round(panel.height * 0.94)),
                  m["tiny"], p["muted"])
