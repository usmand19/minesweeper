"""Entry point.  Async loop keeps the pygbag path open."""

from __future__ import annotations

import asyncio

import pygame
from ui.app import App


async def main() -> None:
    app = App()
    while app.running:
        for event in pygame.event.get():
            app.handle_event(event)
        app.tick()
        app.render()
        await asyncio.sleep(0)
    pygame.quit()


if __name__ == "__main__":
    asyncio.run(main())
