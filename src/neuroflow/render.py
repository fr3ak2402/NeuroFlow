"""Images for the live view: event windows and frames as RGB, overlays, JPEG."""

from __future__ import annotations

import io
import typing

import numpy as np

TILE_COLOR = (90, 90, 110)
SELECTED_COLOR = (250, 204, 21)  # selected tiles of an agent
PIXEL_COLOR = (236, 72, 153)  # target pixels of a segmentation agent
DROPPED_COLOR = (130, 45, 45)  # tiles the tile filter dropped (the model does not see them)
MAX_WIDTH = 1920


def window_image(window) -> np.ndarray:
    """RGB image of an event window: ON events green, OFF events red."""
    bgr = window.to_frame("color")
    return np.ascontiguousarray(bgr[:, :, ::-1])


def frame_image(frame, tiles: bool = True) -> np.ndarray:
    """RGB image of an openNVE frame (time surface, binary or count), with the tile grid."""
    bgr = frame.to_image(draw_tiles=False)
    image = np.ascontiguousarray(bgr[:, :, ::-1])
    if tiles:
        for tile in frame.tiles:
            _rectangle(image, tile.x, tile.y, tile.width, tile.height, TILE_COLOR)
    return image


def draw_results(image: np.ndarray, results: typing.Iterable, tiles: bool = True, pixels: bool = True) -> dict:
    """Draws the selected predictions of agent results (openNVE AgentResult) into the image:
    selected tiles framed (tiles), target pixels of segmentation agents coloured (pixels).
    Returns the counts (also of what is not drawn)."""
    selected_tiles = 0
    target_pixels = 0
    labels: dict[str, int] = {}
    height, width = image.shape[:2]
    for result in results:
        for prediction in result.predictions:
            if not prediction.selected:
                continue
            if prediction.pixels is not None and len(prediction.pixels):
                if pixels:
                    xs = np.clip(prediction.pixels["x"].astype(np.intp), 0, width - 1)
                    ys = np.clip(prediction.pixels["y"].astype(np.intp), 0, height - 1)
                    image[ys, xs] = PIXEL_COLOR
                target_pixels += len(prediction.pixels)
            if prediction.tile is not None:
                if tiles:
                    tile = prediction.tile
                    _rectangle(image, tile.x, tile.y, tile.width, tile.height, SELECTED_COLOR, thickness=2)
                selected_tiles += 1
            if prediction.label:
                labels[prediction.label] = labels.get(prediction.label, 0) + 1
    return {"selected_tiles": selected_tiles, "target_pixels": target_pixels, "labels": labels}


def draw_dropped(image: np.ndarray, tiles) -> None:
    """Tiles the tile filter dropped: darkened, with a red frame (RGB image)."""
    height, width = image.shape[:2]
    for tile in tiles:
        y0, x0 = max(int(tile.y), 0), max(int(tile.x), 0)
        y1, x1 = min(int(tile.y + tile.height), height), min(int(tile.x + tile.width), width)
        if y1 > y0 and x1 > x0:
            region = image[y0:y1, x0:x1]
            region[...] = (region.astype(np.uint16) * 2 // 5).astype(np.uint8)
        _rectangle(image, tile.x, tile.y, tile.width, tile.height, DROPPED_COLOR)


def _rectangle(image: np.ndarray, x: int, y: int, w: int, h: int, color, thickness: int = 1) -> None:
    height, width = image.shape[:2]
    x0, y0 = max(int(x), 0), max(int(y), 0)
    x1, y1 = min(int(x + w), width) - 1, min(int(y + h), height) - 1
    if x1 < x0 or y1 < y0:
        return
    for offset in range(thickness):
        image[min(y0 + offset, y1), x0 : x1 + 1] = color
        image[max(y1 - offset, y0), x0 : x1 + 1] = color
        image[y0 : y1 + 1, min(x0 + offset, x1)] = color
        image[y0 : y1 + 1, max(x1 - offset, x0)] = color


def encode_jpeg(image: np.ndarray, quality: int = 80) -> bytes:
    """JPEG of an RGB image (Pillow). Images wider than MAX_WIDTH are scaled down."""
    from PIL import Image

    picture = Image.fromarray(image, "RGB")
    if picture.width > MAX_WIDTH:
        picture = picture.resize((MAX_WIDTH, round(picture.height * MAX_WIDTH / picture.width)))
    buffer = io.BytesIO()
    picture.save(buffer, "JPEG", quality=quality)
    return buffer.getvalue()
