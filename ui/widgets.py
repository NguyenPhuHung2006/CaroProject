from __future__ import annotations

import pygame


class Button:
    def __init__(
        self,
        rect=(0, 0, 1, 1),
        text="",
        callback=None,
        fill=(54, 75, 105),
        hover=(72, 98, 137),
        text_color=(245, 247, 250),
        border=(90, 115, 150),
        radius=10,
        font_size=20,
    ):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.callback = callback
        self.fill = fill
        self.hover = hover
        self.text_color = text_color
        self.border = border
        self.radius = radius
        self.font_size = font_size

    def draw(self, surface, fonts, mouse_pos):
        color = self.hover if self.rect.collidepoint(mouse_pos) else self.fill
        pygame.draw.rect(surface, color, self.rect, border_radius=self.radius)
        pygame.draw.rect(surface, self.border, self.rect, 1, border_radius=self.radius)
        label = fonts.get(self.font_size).render(self.text, True, self.text_color)
        if label.get_width() > self.rect.width * 0.92:
            label = pygame.transform.smoothscale(
                label,
                (max(1, int(self.rect.width * 0.92)), max(1, label.get_height())),
            )
        surface.blit(label, label.get_rect(center=self.rect.center))

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos) and self.callback:
                self.callback()
                return True
        return False


class TextInput:
    def __init__(self, rect=(0, 0, 1, 1), value="", placeholder="", max_length=40):
        self.rect = pygame.Rect(rect)
        self.value = str(value)
        self.placeholder = placeholder
        self.max_length = max_length
        self.focused = False

    def draw(self, surface, fonts, palette, font_size=18):
        border = palette["accent"] if self.focused else palette["border"]
        pygame.draw.rect(surface, palette["input"], self.rect, border_radius=7)
        pygame.draw.rect(surface, border, self.rect, 2 if self.focused else 1, border_radius=7)
        text = self.value if self.value else self.placeholder
        color = palette["text"] if self.value else palette["muted"]
        rendered = fonts.get(font_size).render(text, True, color)
        max_width = max(1, self.rect.width - 2 * max(4, self.rect.width // 24))
        if rendered.get_width() > max_width:
            rendered = pygame.transform.smoothscale(
                rendered, (max_width, max(1, rendered.get_height()))
            )
        padding_x = max(4, self.rect.width // 24)
        surface.blit(
            rendered,
            (self.rect.x + padding_x, self.rect.y + (self.rect.height - rendered.get_height()) // 2),
        )

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.rect.collidepoint(event.pos)
            return
        if event.type == pygame.KEYDOWN and self.focused:
            if event.key == pygame.K_BACKSPACE:
                self.value = self.value[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.focused = False
            elif event.unicode and event.unicode.isprintable() and len(self.value) < self.max_length:
                self.value += event.unicode


class FontCache:
    def __init__(self, name="arial"):
        self.name = name
        self.cache = {}

    def get(self, size, bold=False):
        size = max(8, int(size))
        key = (size, bold)
        if key not in self.cache:
            self.cache[key] = pygame.font.SysFont(self.name, size, bold=bold)
        return self.cache[key]


def relative_rect(surface, x, y, width, height):
    """Return a rectangle expressed as fractions of the current window size."""
    window_width, window_height = surface.get_size()
    return pygame.Rect(
        round(x * window_width),
        round(y * window_height),
        max(1, round(width * window_width)),
        max(1, round(height * window_height)),
    )


def ui_metrics(surface):
    """Font and spacing sizes derived from the current window dimensions."""
    width, height = surface.get_size()
    short_side = min(width, height)
    return {
        "title": max(17, round(short_side * 0.046)),
        "heading": max(13, round(short_side * 0.029)),
        "body": max(11, round(short_side * 0.022)),
        "small": max(9, round(short_side * 0.017)),
        "tiny": max(8, round(short_side * 0.014)),
        "padding": max(8, round(short_side * 0.022)),
        "radius": max(5, round(short_side * 0.012)),
    }


def draw_text(surface, fonts, text, pos, size=20, color=(230, 235, 242), bold=False,
              max_width=None):
    pos = (round(pos[0]), round(pos[1]))
    rendered = fonts.get(size, bold).render(str(text), True, color)
    if max_width is not None and rendered.get_width() > max_width:
        scale = max_width / rendered.get_width()
        rendered = pygame.transform.smoothscale(
            rendered,
            (max(1, int(rendered.get_width() * scale)), max(1, int(rendered.get_height() * scale))),
        )
    surface.blit(rendered, pos)
    return rendered.get_rect(topleft=pos)


def draw_panel(surface, rect, palette, radius=16):
    pygame.draw.rect(surface, palette["panel"], rect, border_radius=radius)
    pygame.draw.rect(surface, palette["border"], rect, 1, border_radius=radius)
