from __future__ import annotations

import pygame

from core.agent_registry import AgentRegistry
from ui.widgets import (
    Button,
    TextInput,
    draw_panel,
    draw_text,
    relative_rect,
    ui_metrics,
)


class SetupScreen:
    """Responsive setup screen with scrollable board/simulation settings."""

    def __init__(self, surface, fonts, registry: AgentRegistry, on_start, on_exit):
        self.surface = surface
        self.fonts = fonts
        self.registry = registry
        self.on_start = on_start
        self.on_exit = on_exit
        self.palette = {
            "bg": (18, 23, 34), "panel": (29, 37, 53), "input": (19, 27, 41),
            "text": (237, 241, 248), "muted": (151, 164, 184),
            "border": (65, 80, 105), "accent": (92, 163, 255),
            "green": (45, 145, 112), "red": (180, 75, 84),
        }
        self.player_agent = {1: "user", 2: "user"}
        self.parameter_inputs: dict[int, dict[str, TextInput]] = {1: {}, 2: {}}
        # Keep parameter values separate for each agent. Parameters such as
        # WIN_SCORE have different meanings and defaults in different agents.
        self.parameter_values: dict[int, dict[str, dict[str, str]]] = {1: {}, 2: {}}
        # Each player card has one scrollable content viewport. This allows the
        # agent selector, description, and any number of parameters to be browsed.
        self.player_scroll = {1: 0, 2: 0}
        self.player_viewports: dict[int, pygame.Rect] = {}
        self.player_content_height = {1: 0, 2: 0}
        self.player_max_scroll = {1: 0, 2: 0}
        self.player_parameter_labels: dict[int, dict[str, int]] = {1: {}, 2: {}}
        self.player_text_positions: dict[int, dict[str, int]] = {1: {}, 2: {}}

        self.board_size_input = TextInput(value="9")
        self.win_length_input = TextInput(value="5")
        self.num_games_input = TextInput(value="1")

        # A single switch controls both automatic bot moves and automatic next matches.
        self.automatic = True
        # Detailed simulation logs include the move-by-move history. The board,
        # result, and per-agent summary statistics are always written.
        self.store_detailed_log = True
        self.board_scroll = 0
        self.board_settings_viewport = pygame.Rect(0, 0, 1, 1)
        self.board_content_height = 0
        self.board_max_scroll = 0
        self.board_labels: dict[str, tuple[str, int, tuple[int, int], int, bool]] = {}
        self.board_option_buttons: dict[str, dict[bool, Button]] = {}

        self.picker_for: int | None = None
        self.picker_scroll = 0
        self.picker_item_rects: list[tuple[str, pygame.Rect]] = []
        self.agent_button_rects: dict[int, pygame.Rect] = {}
        self.notice = "Choose an agent for each player, then configure the board."
        self.metrics = ui_metrics(surface)
        self.start_button = Button(text="START GAME", callback=self._start,
                                   fill=self.palette["green"], hover=(58, 170, 132))
        self.exit_button = Button(text="EXIT", callback=self.on_exit,
                                  fill=(75, 83, 99), hover=(100, 110, 128))
        self._rebuild_parameter_inputs(1)
        self._rebuild_parameter_inputs(2)
        self.layout()

    def set_surface(self, surface):
        self.surface = surface
        self.layout()

    @property
    def simulation_visible(self) -> bool:
        return all(not self.registry.get(self.player_agent[player]).is_human for player in (1, 2))

    def _save_parameter_inputs(self, player: int):
        agent_key = self.player_agent[player]
        self.parameter_values[player][agent_key] = {
            name: field.value for name, field in self.parameter_inputs[player].items()
        }

    def _rebuild_parameter_inputs(self, player: int):
        agent_key = self.player_agent[player]
        spec = self.registry.get(agent_key)
        saved_values = self.parameter_values[player].get(agent_key, {})
        self.parameter_inputs[player] = {
            parameter.name: TextInput(
                value=saved_values.get(parameter.name, str(parameter.default))
            )
            for parameter in spec.parameters
        }

    def _select_agent(self, player: int, key: str):
        self._save_parameter_inputs(player)
        self.player_agent[player] = key
        self.player_scroll[player] = 0
        self._rebuild_parameter_inputs(player)
        self.picker_for = None
        self.picker_scroll = 0
        self.board_scroll = 0
        self.notice = f"Player {player} selected {self.registry.get(key).name}."
        self.layout()

    def _collect_parameters(self, player: int) -> dict:
        spec = self.registry.get(self.player_agent[player])
        return {
            parameter.name: parameter.parse(self.parameter_inputs[player][parameter.name].value)
            for parameter in spec.parameters
        }

    def _set_automatic(self, value: bool):
        self.automatic = value
        self.layout()

    def _set_store_detailed_log(self, value: bool):
        self.store_detailed_log = value
        self.layout()

    def _start(self):
        try:
            board_size = int(self.board_size_input.value)
            win_length = int(self.win_length_input.value)
            if not 5 <= board_size <= 20:
                raise ValueError("Board size must be between 5 and 20.")
            if not 3 <= win_length <= board_size:
                raise ValueError("Winning length must be between 3 and board size.")

            players = {}
            for player in (1, 2):
                spec = self.registry.get(self.player_agent[player])
                players[player] = {
                    "agent_key": spec.key,
                    "agent_name": spec.name,
                    "parameters": self._collect_parameters(player),
                    "is_human": spec.is_human,
                }

            simulation = self.simulation_visible
            num_games = 1
            if simulation:
                num_games = int(self.num_games_input.value)
                if not 1 <= num_games <= 100000:
                    raise ValueError("Number of simulation games must be between 1 and 100000.")

            self.on_start({
                "board_size": board_size,
                "win_length": win_length,
                "players": players,
                "simulation": simulation,
                "num_games": num_games,
                "automatic": self.automatic,
                # This is a simulation-only option. Normal games keep their
                # existing detailed move history regardless of the last
                # simulation setting selected in this setup session.
                "store_detailed_log": self.store_detailed_log if simulation else True,
            })
        except (ValueError, KeyError) as error:
            self.notice = str(error)

    def _layout_board_settings(self, rect):
        """Lay out board/simulation settings in a scrollable vertical viewport."""
        pad_x = rect.width * 0.07
        viewport = pygame.Rect(
            round(rect.x + pad_x),
            round(rect.y + rect.height * 0.135),
            round(rect.width - 2 * pad_x),
            round(rect.height * 0.815),
        )
        self.board_settings_viewport = viewport

        label_h = max(round(rect.height * 0.055), round(self.metrics["small"] * 1.45))
        field_h = max(round(rect.height * 0.075), round(self.metrics["body"] * 1.55))
        button_h = max(round(rect.height * 0.072), round(self.metrics["body"] * 1.5))
        gap = max(4, round(rect.height * 0.018))
        section_gap = max(5, round(rect.height * 0.025))
        cursor = round(rect.height * 0.015)

        self.board_labels = {}
        field_offsets: dict[str, int] = {}
        option_offsets: dict[str, int] = {}

        def add_label(key: str, value: str, color=None, bold=False, height=None):
            nonlocal cursor
            self.board_labels[key] = (
                value, cursor, color or self.palette["text"], self.metrics["small"], bold
            )
            cursor += height if height is not None else label_h

        def add_field(key: str):
            nonlocal cursor
            field_offsets[key] = cursor
            cursor += field_h + gap

        add_label("board_size", "Board size (5–20)")
        add_field("board_size")
        add_label("win_length", "Consecutive pieces to win")
        add_field("win_length")

        if self.simulation_visible:
            cursor += section_gap
            add_label("simulation_heading", "SIMULATION", self.palette["accent"], True)
            add_label(
                "simulation_description",
                "Both players are bots. Configure the match sequence below.",
                self.palette["muted"],
                False,
                max(label_h, round(rect.height * 0.065)),
            )
            add_label("num_games", "Number of games")
            add_field("num_games")

            cursor += gap
            add_label("detailed_log_label", "STORE DETAILED LOG", self.palette["accent"], True)
            add_label(
                "detailed_log_description",
                "Yes: save every move. No: omit move history from the TXT report.",
                self.palette["muted"],
                False,
                max(label_h, round(rect.height * 0.065)),
            )
            option_offsets["detailed_log"] = cursor
            cursor += button_h + gap

            add_label("automatic_label", "AUTOMATIC", self.palette["accent"], True)
            add_label(
                "automatic_description",
                "No: press Enter after each bot move and match.",
                self.palette["muted"],
                False,
                max(label_h, round(rect.height * 0.065)),
            )
            option_offsets["automatic"] = cursor
            cursor += button_h + section_gap

        add_label("plugins_heading", "AGENT PLUGINS", self.palette["accent"], True)
        add_label(
            "plugins_count",
            f"{len(self.registry.all())} agents registered.",
            self.palette["text"],
        )
        add_label(
            "plugins_hint",
            "Add an agent module in agents/ to extend the list.",
            self.palette["muted"],
            False,
            max(label_h, round(rect.height * 0.065)),
        )

        self.board_content_height = cursor + section_gap
        self.board_max_scroll = max(0, self.board_content_height - viewport.height)
        self.board_scroll = max(0, min(self.board_scroll, self.board_max_scroll))

        for field in (self.board_size_input, self.win_length_input, self.num_games_input):
            field.rect = pygame.Rect(-1000, -1000, 1, 1)

        def scrolled_y(offset):
            return round(viewport.y + offset - self.board_scroll)

        self.board_size_input.rect = pygame.Rect(
            viewport.x, scrolled_y(field_offsets["board_size"]), viewport.width, field_h
        )
        self.win_length_input.rect = pygame.Rect(
            viewport.x, scrolled_y(field_offsets["win_length"]), viewport.width, field_h
        )
        if self.simulation_visible:
            self.num_games_input.rect = pygame.Rect(
                viewport.x, scrolled_y(field_offsets["num_games"]), viewport.width, field_h
            )

        # Do not leave keyboard focus on a field that has been scrolled out of view.
        for field in (self.board_size_input, self.win_length_input, self.num_games_input):
            if not field.rect.colliderect(viewport):
                field.focused = False

        button_width = round(viewport.width * 0.27)
        button_gap = round(viewport.width * 0.055)
        buttons_x = viewport.x + max(0, (viewport.width - 2 * button_width - button_gap) // 2)
        self.board_option_buttons = {}
        if self.simulation_visible:
            y = scrolled_y(option_offsets["automatic"])
            self.board_option_buttons["automatic"] = {
                True: Button(
                    rect=(buttons_x, y, button_width, button_h),
                    text="YES",
                    callback=lambda: self._set_automatic(True),
                    fill=self.palette["green"] if self.automatic else (38, 54, 77),
                    hover=(58, 170, 132) if self.automatic else (49, 69, 98),
                    font_size=self.metrics["small"],
                    radius=self.metrics["radius"],
                ),
                False: Button(
                    rect=(buttons_x + button_width + button_gap, y, button_width, button_h),
                    text="NO",
                    callback=lambda: self._set_automatic(False),
                    fill=self.palette["green"] if not self.automatic else (38, 54, 77),
                    hover=(58, 170, 132) if not self.automatic else (49, 69, 98),
                    font_size=self.metrics["small"],
                    radius=self.metrics["radius"],
                ),
            }
            detailed_log_y = scrolled_y(option_offsets["detailed_log"])
            self.board_option_buttons["detailed_log"] = {
                True: Button(
                    rect=(buttons_x, detailed_log_y, button_width, button_h),
                    text="YES",
                    callback=lambda: self._set_store_detailed_log(True),
                    fill=self.palette["green"] if self.store_detailed_log else (38, 54, 77),
                    hover=(58, 170, 132) if self.store_detailed_log else (49, 69, 98),
                    font_size=self.metrics["small"],
                    radius=self.metrics["radius"],
                ),
                False: Button(
                    rect=(buttons_x + button_width + button_gap, detailed_log_y,
                          button_width, button_h),
                    text="NO",
                    callback=lambda: self._set_store_detailed_log(False),
                    fill=self.palette["green"] if not self.store_detailed_log else (38, 54, 77),
                    hover=(58, 170, 132) if not self.store_detailed_log else (49, 69, 98),
                    font_size=self.metrics["small"],
                    radius=self.metrics["radius"],
                ),
            }

        self.board_label_positions = {
            key: (value, scrolled_y(offset), color, font_size, bold)
            for key, (value, offset, color, font_size, bold) in self.board_labels.items()
        }

    def layout(self):
        width, height = self.surface.get_size()
        self.metrics = ui_metrics(self.surface)
        self.start_button.font_size = self.metrics["body"]
        self.exit_button.font_size = self.metrics["body"]
        self.start_button.radius = self.metrics["radius"]
        self.exit_button.radius = self.metrics["radius"]

        margin = 0.025
        gap = 0.018
        card_y = 0.17
        card_h = 0.68
        card_w = (1.0 - 2 * margin - 2 * gap) / 3
        self.card_rects = {
            1: relative_rect(self.surface, margin, card_y, card_w, card_h),
            2: relative_rect(self.surface, margin + card_w + gap, card_y, card_w, card_h),
            3: relative_rect(self.surface, margin + 2 * (card_w + gap), card_y, card_w, card_h),
        }
        self.start_button.rect = relative_rect(self.surface, 0.82, 0.89, 0.15, 0.075)
        self.exit_button.rect = relative_rect(self.surface, 0.03, 0.89, 0.13, 0.075)

        self.agent_button_rects = {}
        self.player_viewports = {}
        for player in (1, 2):
            rect = self.card_rects[player]
            spec = self.registry.get(self.player_agent[player])
            viewport = pygame.Rect(
                round(rect.x + rect.width * 0.065),
                round(rect.y + rect.height * 0.105),
                round(rect.width * 0.87),
                round(rect.height * 0.84),
            )
            self.player_viewports[player] = viewport

            # All dimensions below are relative to the card, not fixed pixels.
            agent_label_offset = rect.height * 0.005
            selector_offset = rect.height * 0.045
            selector_height = rect.height * 0.085
            description_offset = rect.height * 0.145
            parameter_heading_offset = rect.height * 0.205
            parameter_start_offset = rect.height * 0.265
            parameter_row_height = rect.height * 0.135

            content_height = parameter_start_offset
            if spec.parameters:
                content_height += len(spec.parameters) * parameter_row_height
            else:
                content_height += rect.height * 0.12
            content_height += rect.height * 0.025
            self.player_content_height[player] = content_height
            self.player_max_scroll[player] = max(0, round(content_height - viewport.height))
            self.player_scroll[player] = max(
                0, min(self.player_scroll[player], self.player_max_scroll[player])
            )
            scroll = self.player_scroll[player]

            def player_y(offset):
                return round(viewport.y + offset - scroll)

            self.player_text_positions[player] = {
                "agent_label": player_y(agent_label_offset),
                "description": player_y(description_offset),
                "parameters_heading": player_y(parameter_heading_offset),
                "no_parameters": player_y(parameter_start_offset),
            }
            self.agent_button_rects[player] = pygame.Rect(
                viewport.x, player_y(selector_offset), viewport.width,
                max(1, round(selector_height)),
            )

            self.player_parameter_labels[player] = {}
            for parameter_index, parameter in enumerate(spec.parameters):
                row_y = parameter_start_offset + parameter_index * parameter_row_height
                label_y = player_y(row_y)
                self.player_parameter_labels[player][parameter.name] = label_y
                field = self.parameter_inputs[player][parameter.name]
                field.rect = pygame.Rect(
                    viewport.x,
                    player_y(row_y + rect.height * 0.052),
                    viewport.width,
                    max(1, round(rect.height * 0.065)),
                )
                if not field.rect.colliderect(viewport):
                    field.focused = False

        self._layout_board_settings(self.card_rects[3])

    @staticmethod
    def _is_visible(rect: pygame.Rect, viewport: pygame.Rect) -> bool:
        return rect.width > 1 and rect.height > 1 and rect.colliderect(viewport)

    def handle_event(self, event):
        self.layout()
        if self.picker_for is not None:
            self._handle_picker_event(event)
            return

        if event.type == pygame.MOUSEWHEEL:
            mouse_position = pygame.mouse.get_pos()
            if self.board_settings_viewport.collidepoint(mouse_position):
                step = max(24, self.metrics["body"] * 2)
                self.board_scroll = max(
                    0, min(self.board_max_scroll, self.board_scroll - event.y * step)
                )
                self.layout()
                return
            for player in (1, 2):
                viewport = self.player_viewports.get(player)
                if viewport is not None and viewport.collidepoint(mouse_position):
                    step = max(24, self.metrics["body"] * 2)
                    self.player_scroll[player] = max(
                        0, min(
                            self.player_max_scroll[player],
                            self.player_scroll[player] - event.y * step,
                        )
                    )
                    self.layout()
                    return

        self.start_button.handle_event(event)
        self.exit_button.handle_event(event)

        viewport = self.board_settings_viewport
        if self._is_visible(self.board_size_input.rect, viewport):
            self.board_size_input.handle_event(event)
        if self._is_visible(self.win_length_input.rect, viewport):
            self.win_length_input.handle_event(event)
        if self.simulation_visible and self._is_visible(self.num_games_input.rect, viewport):
            self.num_games_input.handle_event(event)

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if viewport.collidepoint(event.pos):
                for option_buttons in self.board_option_buttons.values():
                    for button in option_buttons.values():
                        if button.handle_event(event):
                            return

        for player in (1, 2):
            player_viewport = self.player_viewports[player]
            for field in self.parameter_inputs[player].values():
                if self._is_visible(field.rect, player_viewport):
                    field.handle_event(event)

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for player, rect in self.agent_button_rects.items():
                if (self.player_viewports[player].collidepoint(event.pos)
                        and rect.collidepoint(event.pos)):
                    self.picker_for = player
                    self.picker_scroll = 0
                    return

    def _picker_geometry(self):
        panel = relative_rect(self.surface, 0.19, 0.12, 0.62, 0.76)
        pad = panel.width * 0.07
        list_rect = pygame.Rect(
            round(panel.x + pad), round(panel.y + panel.height * 0.22),
            round(panel.width - 2 * pad), round(panel.height * 0.66),
        )
        return panel, list_rect

    def _handle_picker_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.picker_for = None
            return
        if event.type == pygame.MOUSEWHEEL:
            self.picker_scroll = max(0, self.picker_scroll - event.y)
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            panel, list_rect = self._picker_geometry()
            if not panel.collidepoint(event.pos):
                self.picker_for = None
                return
            if not list_rect.collidepoint(event.pos):
                return
            for key, item_rect in self.picker_item_rects:
                if item_rect.collidepoint(event.pos):
                    self._select_agent(self.picker_for, key)
                    return

    def draw(self):
        self.layout()
        p = self.palette
        m = self.metrics
        self.surface.fill(p["bg"])
        draw_text(self.surface, self.fonts, "CARO",
                  (round(self.surface.get_width() * 0.03), round(self.surface.get_height() * 0.025)),
                  m["title"], p["text"], True)
        draw_text(self.surface, self.fonts, "GAME SETUP",
                  (round(self.surface.get_width() * 0.032), round(self.surface.get_height() * 0.105)),
                  m["small"], p["accent"], True)
        self._draw_player_card(1)
        self._draw_player_card(2)
        self._draw_board_card()

        notice_rect = relative_rect(self.surface, 0.18, 0.895, 0.60, 0.065)
        draw_text(self.surface, self.fonts, self.notice,
                  (notice_rect.x, notice_rect.y + notice_rect.height // 3),
                  m["small"], p["muted"], max_width=notice_rect.width)
        self.start_button.draw(self.surface, self.fonts, pygame.mouse.get_pos())
        self.exit_button.draw(self.surface, self.fonts, pygame.mouse.get_pos())
        if self.picker_for is not None:
            self._draw_picker()

    def _draw_card_heading(self, rect, heading):
        p = self.palette
        m = self.metrics
        draw_panel(self.surface, rect, p, m["radius"])
        pad = round(rect.width * 0.065)
        draw_text(self.surface, self.fonts, heading,
                  (rect.x + pad, rect.y + round(rect.height * 0.045)),
                  m["heading"], p["text"], True)

    def _draw_player_card(self, player):
        p = self.palette
        m = self.metrics
        rect = self.card_rects[player]
        self._draw_card_heading(rect, f"PLAYER {player}")

        viewport = self.player_viewports[player]
        positions = self.player_text_positions[player]
        agent = self.registry.get(self.player_agent[player])
        self.surface.set_clip(viewport)

        draw_text(self.surface, self.fonts, "AGENT",
                  (viewport.x, positions["agent_label"]),
                  m["small"], p["muted"], True, max_width=viewport.width)
        selector = Button(
            self.agent_button_rects[player], f"{agent.name}     v",
            fill=(38, 54, 77), hover=(49, 69, 98),
            font_size=m["body"], radius=m["radius"],
        )
        selector.draw(self.surface, self.fonts, pygame.mouse.get_pos())

        draw_text(
            self.surface, self.fonts, agent.description or "No description provided.",
            (viewport.x, positions["description"]), m["tiny"], p["muted"],
            max_width=viewport.width,
        )
        draw_text(
            self.surface, self.fonts, "PARAMETERS",
            (viewport.x, positions["parameters_heading"]),
            m["small"], p["accent"], True, max_width=viewport.width,
        )

        if agent.is_human:
            draw_text(
                self.surface, self.fonts, "No parameters required.",
                (viewport.x, positions["no_parameters"]), m["body"], p["muted"],
                max_width=viewport.width,
            )
        elif not agent.parameters:
            draw_text(
                self.surface, self.fonts, "No configurable parameters.",
                (viewport.x, positions["no_parameters"]), m["body"], p["muted"],
                max_width=viewport.width,
            )
        else:
            for parameter in agent.parameters:
                label_y = self.player_parameter_labels[player][parameter.name]
                draw_text(
                    self.surface, self.fonts, parameter.label,
                    (viewport.x, label_y), m["small"], p["text"],
                    max_width=viewport.width,
                )
                field = self.parameter_inputs[player][parameter.name]
                if self._is_visible(field.rect, viewport):
                    field.draw(self.surface, self.fonts, p, m["small"])

        self.surface.set_clip(None)
        self._draw_scrollbar(
            viewport, self.player_content_height[player], self.player_scroll[player]
        )

    def _draw_scrollbar(self, viewport: pygame.Rect, content_height: int, scroll: int):
        """Draw the same slim scrollbar for player cards and board settings."""
        maximum = max(0, content_height - viewport.height)
        if maximum <= 0:
            return
        track = pygame.Rect(viewport.right - 3, viewport.y, 3, viewport.height)
        pygame.draw.rect(self.surface, self.palette["border"], track, border_radius=2)
        thumb_height = max(18, round(
            viewport.height * viewport.height / max(viewport.height, content_height)
        ))
        scroll_ratio = scroll / maximum
        thumb_y = viewport.y + round((viewport.height - thumb_height) * scroll_ratio)
        thumb = pygame.Rect(track.x, thumb_y, track.width, thumb_height)
        pygame.draw.rect(self.surface, self.palette["accent"], thumb, border_radius=2)

    def _draw_board_card(self):
        rect = self.card_rects[3]
        self._draw_card_heading(rect, "BOARD SETTINGS")
        viewport = self.board_settings_viewport
        self.surface.set_clip(viewport)

        for value, y, color, font_size, bold in self.board_label_positions.values():
            draw_text(
                self.surface, self.fonts, value,
                (viewport.x, y), font_size, color,
                bold, max_width=viewport.width,
            )

        self.board_size_input.draw(self.surface, self.fonts, self.palette, self.metrics["body"])
        self.win_length_input.draw(self.surface, self.fonts, self.palette, self.metrics["body"])
        if self.simulation_visible:
            self.num_games_input.draw(self.surface, self.fonts, self.palette, self.metrics["body"])
            mouse_pos = pygame.mouse.get_pos()
            for option_buttons in self.board_option_buttons.values():
                for button in option_buttons.values():
                    button.draw(self.surface, self.fonts, mouse_pos)

        self.surface.set_clip(None)
        self._draw_scrollbar(viewport, self.board_content_height, self.board_scroll)

    def _draw_picker(self):
        width, height = self.surface.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.surface.blit(overlay, (0, 0))
        panel, list_rect = self._picker_geometry()
        m = self.metrics
        draw_panel(self.surface, panel, self.palette, m["radius"] * 2)
        draw_text(self.surface, self.fonts, f"SELECT AGENT — PLAYER {self.picker_for}",
                  (panel.x + round(panel.width * 0.06), panel.y + round(panel.height * 0.055)),
                  m["heading"], self.palette["text"], True)
        self.picker_item_rects = []
        specs = self.registry.all()
        row_h = max(1, round(list_rect.height * 0.16))
        gap = max(1, round(list_rect.height * 0.025))
        total_step = row_h + gap
        visible_count = max(1, list_rect.height // total_step)
        max_scroll = max(0, len(specs) - visible_count)
        self.picker_scroll = min(self.picker_scroll, max_scroll)
        self.surface.set_clip(list_rect)
        for visible_index, spec in enumerate(specs[self.picker_scroll:self.picker_scroll + visible_count + 1]):
            item_y = list_rect.y + visible_index * total_step
            item_rect = pygame.Rect(list_rect.x, item_y, list_rect.width, row_h)
            self.picker_item_rects.append((spec.key, item_rect))
            pygame.draw.rect(self.surface, (39, 52, 73), item_rect, border_radius=m["radius"])
            pygame.draw.rect(self.surface, self.palette["border"], item_rect, 1,
                             border_radius=m["radius"])
            draw_text(self.surface, self.fonts, spec.name,
                      (item_rect.x + round(item_rect.width * 0.025),
                       item_rect.y + round(item_rect.height * 0.12)),
                      m["body"], self.palette["text"], True,
                      max_width=round(item_rect.width * 0.92))
            draw_text(self.surface, self.fonts, spec.description,
                      (item_rect.x + round(item_rect.width * 0.025),
                       item_rect.y + round(item_rect.height * 0.55)),
                      m["tiny"], self.palette["muted"],
                      max_width=round(item_rect.width * 0.92))
        self.surface.set_clip(None)
        draw_text(self.surface, self.fonts, "Scroll to see more agents · ESC to close",
                  (panel.x + round(panel.width * 0.06),
                   panel.y + round(panel.height * 0.91)),
                  m["small"], self.palette["muted"])
