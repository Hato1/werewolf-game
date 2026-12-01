"""Geometry helpers for polygon-based room objects."""

import pygame as pg

Point = tuple[float, float]
Polygon = tuple[Point, ...]


def point_in_polygon(point: Point | pg.Vector2, polygon: Polygon) -> bool:
    """Return whether ``point`` lies inside ``polygon`` using an even-odd ray cast.

    Points on the polygon boundary are not guaranteed to be included; room
    polygons are authored with enough margin that this is not significant.
    """
    if isinstance(point, pg.Vector2):
        x, y = point.x, point.y
    else:
        x, y = point
    inside = False
    vertex_count = len(polygon)
    for index in range(vertex_count):
        x1, y1 = polygon[index]
        x2, y2 = polygon[(index + 1) % vertex_count]
        if (y1 > y) != (y2 > y):
            crossing_x = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < crossing_x:
                inside = not inside
    return inside


def get_polygon_centroid(vertices: Polygon) -> Point:
    # Ensure the polygon is closed (first and last vertex match)
    if vertices[0] != vertices[-1]:
        vertices = (*vertices, vertices[0])

    area = 0.0
    cx = 0.0
    cy = 0.0

    for i in range(len(vertices) - 1):
        x0, y0 = vertices[i]
        x1, y1 = vertices[i + 1]

        cross = (x0 * y1) - (x1 * y0)
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross

    area *= 0.5
    if area == 0:
        raise ValueError("Polygon has zero area (collinear vertices).")

    cx /= 6.0 * area
    cy /= 6.0 * area

    return (cx, cy)
