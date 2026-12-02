import asyncio

import pygame

pygame.init()
screen = pygame.display.set_mode((990, 540))
clock = pygame.time.Clock()


async def main():
    while True:
        screen.fill((255, 255, 0))
        screen.blit(pygame.Surface((100, 100)), (200, 200))
        clock.tick(60)
        pygame.display.update()
        await asyncio.sleep(0)  # You must include this statement in your main loop. Keep the argument at 0.

    pygame.quit()


asyncio.run(main())
