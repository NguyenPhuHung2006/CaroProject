from __future__ import annotations

import pygame

from core.agent_registry import create_default_registry, discover_agent_plugins
from ui.game_screen import GameScreen
from ui.setup_screen import SetupScreen
from ui.widgets import FontCache


FPS = 60
MIN_WINDOW_WIDTH = 720
MIN_WINDOW_HEIGHT = 540


class CaroApplication:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Caro / Gomoku")

        desktop_sizes = pygame.display.get_desktop_sizes()
        if desktop_sizes:
            desktop_width, desktop_height = desktop_sizes[0]
            initial_size = (
                max(MIN_WINDOW_WIDTH, round(desktop_width * 0.82)),
                max(MIN_WINDOW_HEIGHT, round(desktop_height * 0.82)),
            )
        else:
            initial_size = (1280, 800)

        self.surface = pygame.display.set_mode(initial_size, pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.fonts = FontCache()

        self.registry = create_default_registry()
        try:
            loaded = discover_agent_plugins(self.registry)
            print("Loaded agent plugins:", ", ".join(loaded) if loaded else "none")
        except Exception as error:
            print(f"Warning: an agent plugin could not be loaded: {error}")

        self.game_screen = None
        self.config_screen = SetupScreen(
            self.surface,
            self.fonts,
            self.registry,
            on_start=self.start_game,
            on_exit=self.quit,
        )
        self.running = True

    def start_game(self, config):
        self.game_screen = GameScreen(
            self.surface,
            self.fonts,
            self.registry,
            config,
            on_exit=self.quit,
            on_restart=self.return_to_setup,
        )

    def return_to_setup(self):
        self.game_screen = None
        self.config_screen.set_surface(self.surface)

    def quit(self):
        self.running = False

    def _resize_window(self, width, height):
        width = max(MIN_WINDOW_WIDTH, int(width))
        height = max(MIN_WINDOW_HEIGHT, int(height))
        self.surface = pygame.display.set_mode((width, height), pygame.RESIZABLE)
        self.config_screen.set_surface(self.surface)
        if self.game_screen is not None:
            self.game_screen.set_surface(self.surface)

    def run(self):
        while self.running:
            self.clock.tick(FPS)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    if self.game_screen is not None:
                        self.game_screen.handle_application_exit()
                        self.game_screen.close()
                    self.running = False
                    break
                if event.type == pygame.VIDEORESIZE:
                    self._resize_window(event.w, event.h)
                    continue

                if self.game_screen is None:
                    self.config_screen.handle_event(event)
                else:
                    self.game_screen.handle_event(event)

            if not self.running:
                break

            if self.game_screen is None:
                self.config_screen.draw()
            else:
                self.game_screen.update()
                self.game_screen.draw()
            pygame.display.flip()

        if self.game_screen is not None:
            self.game_screen.close()
        pygame.quit()


if __name__ == "__main__":
    CaroApplication().run()
