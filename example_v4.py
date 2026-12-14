import os
import sys
import cv2
import pygame
import numpy as np

# La raíz contiene la copia v3 de eyeGestures; se quita del path para usar el
# paquete v4 instalado (si no, EyeGestures_v4 no existe).
_ROOT = os.path.dirname(os.path.realpath(__file__))
for _entry in ("", _ROOT, os.getcwd()):
    while _entry in sys.path:
        sys.path.remove(_entry)

pygame.init()
pygame.font.init()

# Get the display dimensions
screen_info = pygame.display.Info()
screen_width = screen_info.current_w
screen_height = screen_info.current_h

# Set up the screen
screen = pygame.display.set_mode((screen_width, screen_height))
pygame.display.set_caption("EyeGestures v4 example")
font_size = 48
bold_font = pygame.font.Font(None, font_size)
bold_font.set_bold(True)  # Set the font to bold

dir_path = os.path.dirname(os.path.realpath(__file__))
sys.path.append(os.path.join(dir_path, ".."))

from eyeGestures.utils import VideoCapture
from eyeGestures import EyeGestures_v4

gestures = EyeGestures_v4()
cap = VideoCapture(0)

# Initialize Pygame
# Set up colors
RED = (255, 0, 100)
BLUE = (100, 0, 255)
GREEN = (0, 255, 0)
BLANK = (0,0,0)
WHITE = (255, 255, 255)

clock = pygame.time.Clock()

# Main game loop
running = True
iterator = 0
prev_x = 0
prev_y = 0
while running:
    # Event handling
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_q and pygame.key.get_mods() & pygame.KMOD_CTRL:
                running = False


    # Generate new random position for the cursor
    ret, frame = cap.read()
    if not ret or frame is None:
        clock.tick(60)
        continue
    # EyeGestures v4's FaceFinder converts BGR->RGB internally, so pass raw BGR.
    point, calibrate, calib_point = gestures.step(frame, screen_width, screen_height - 100)
    
    screen.fill((0, 0, 0))
    # Display frame on Pygame 
    if calibrate and calib_point is not None:
        if calib_point[0] != prev_x or calib_point[1] != prev_y:
            iterator += 1
            prev_x = calib_point[0]
            prev_y = calib_point[1]
        # pygame.draw.circle(screen, GREEN, fit_point, calibration_radius)
        pygame.draw.circle(
            screen, BLUE, (int(calib_point[0]), int(calib_point[1])), 50
        )

    # Sin rostro, step devuelve point=None: no hay nada que dibujar.
    if point is not None:
        pygame.draw.circle(screen, RED, (int(point[0]), int(point[1])), 50)
    pygame.display.flip()

    # Cap the frame rate
    clock.tick(60)

# Quit Pygame
pygame.quit()
