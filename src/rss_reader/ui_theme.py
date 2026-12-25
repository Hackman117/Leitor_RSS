"""Tokens visuais e paletas Material Design 3 do Leitor RSS."""

from __future__ import annotations

from dataclasses import dataclass

import flet as ft

SIDEBAR_WIDTH = 230
ARTICLE_LIST_WIDTH = 320
READING_MAX_WIDTH = 720


@dataclass(frozen=True)
class Palette:
    """Cores semânticas usadas pela interface nos temas escuro e claro."""

    background: str
    sidebar: str
    panel: str
    card: str
    card_selected: str
    border: str
    accent: str
    accent_soft: str
    text: str
    muted: str
    orange: str
    danger: str
    input_bg: str
    button: str


DARK_PALETTE = Palette(
    background="#0B0F14",
    sidebar="#10151C",
    panel="#11161D",
    card="#19212B",
    card_selected="#293D55",
    border="#243040",
    accent="#9CC5F7",
    accent_soft="#1E3047",
    text="#EEF3F8",
    muted="#96A5B8",
    orange="#F29B4B",
    danger="#F28B82",
    input_bg="#1C232D",
    button="#2D4E70",
)

LIGHT_PALETTE = Palette(
    background="#F3F6FA",
    sidebar="#EAF0F6",
    panel="#F7F9FC",
    card="#FFFFFF",
    card_selected="#E4EEFA",
    border="#D5DFEA",
    accent="#2F5E96",
    accent_soft="#D8E6F7",
    text="#16212E",
    muted="#5C6D80",
    orange="#D97706",
    danger="#B3261E",
    input_bg="#FFFFFF",
    button="#D9E8F8",
)


def palette_for(theme_mode: ft.ThemeMode) -> Palette:
    """Escolhe a paleta correspondente ao modo de tema ativo."""
    return DARK_PALETTE if theme_mode == ft.ThemeMode.DARK else LIGHT_PALETTE
