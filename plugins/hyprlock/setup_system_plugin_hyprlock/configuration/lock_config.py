"""Generate Hyprlock's native fields from the shared authentication geometry."""

from __future__ import annotations

from setup_system_desktop_theme.palette import desktop_style, palette


def lock_config(fade_on_empty: bool) -> bytes:
    tokens = desktop_style().auth_screen.tokens(palette())
    font = str(tokens["font"])
    foreground = _color(tokens["foreground"])
    height = int(tokens["input_height"])
    border = int(tokens["border"])
    rounding = int(tokens["radius"])
    accent = _color(tokens["accent"])
    labels = {"font_family": font, "font_size": tokens["font_size"], "color": foreground}
    sections: tuple[tuple[str, dict[str, str | int]], ...] = (
        ("background", {"color": _color(tokens["background"])}),
        (
            "shape",
            {
                "size": f"{tokens['card_width']}, {tokens['card_height']}",
                "color": _color(tokens["card"]),
                "border_color": accent,
                "border_size": border,
                "rounding": rounding,
                "halign": "center",
                "valign": "center",
                "zindex": -1,
            },
        ),
        (
            "label",
            {
                "text": "$USER",
                **labels,
                "position": f"0, {height}",
                "halign": "center",
                "valign": "center",
            },
        ),
        (
            "input-field",
            {
                "size": f"{tokens['input_width']}, {height}",
                "position": "0, 0",
                "font_family": font,
                "outer_color": accent,
                "inner_color": _color(tokens["input"]),
                "font_color": foreground,
                "fail_color": _color(tokens["error"]),
                "outline_thickness": border,
                "rounding": rounding,
                "fade_on_empty": str(fade_on_empty).lower(),
                "placeholder_text": "Enter password",
                "fail_text": "Authentication failed",
            },
        ),
        (
            "label",
            {
                "text": "$LAYOUT",
                **labels,
                "onclick": "hyprctl switchxkblayout all next",
                "position": f"0, -{height}",
                "halign": "center",
                "valign": "center",
            },
        ),
    )
    return b"".join(_section(name, fields) for name, fields in sections)


def _color(value: str | int) -> str:
    return f"rgb({str(value)[1:]})"


def _section(name: str, fields: dict[str, str | int]) -> bytes:
    body = "".join(f"    {key} = {value}\n" for key, value in fields.items())
    return f"{name} {{\n{body}}}\n".encode()
