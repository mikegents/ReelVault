"""Content categories (spec FR-6.1).

Adding a category means adding a value here plus a handler registration (FR-6.2).
"""

from __future__ import annotations

from enum import StrEnum


class Category(StrEnum):
    VIDEO_GAME = "VIDEO_GAME"
    RECIPE = "RECIPE"
    FUNNY_CONTENT = "FUNNY_CONTENT"
    TRAVEL = "TRAVEL"
    PRODUCT = "PRODUCT"
    DIY_PROJECT = "DIY_PROJECT"
    EDUCATIONAL = "EDUCATIONAL"
    TECHNOLOGY = "TECHNOLOGY"
    FITNESS = "FITNESS"
    MUSIC = "MUSIC"
    MOVIE_OR_TV = "MOVIE_OR_TV"
    UNKNOWN = "UNKNOWN"
