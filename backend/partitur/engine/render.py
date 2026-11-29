"""Text grid per layer (for the CLI, golden tests and the LLM bundle)."""

from __future__ import annotations

from .model import KeyView, LayoutModel

TOP, HOME, BOTTOM = "top", "home", "bottom"


def key_label(kv: KeyView) -> str:
    """Short form as in appendix A: ``Tap/Hold (TH: x) (DT: y)``."""
    if kv.kind == "none":
        return "·"
    if kv.kind == "transparent":
        return "▽"
    tap = kv.slot("tap")
    hold = kv.slot("hold")
    parts = [tap.output.label if tap and tap.output.label else "·"]
    if tap and tap.output.kind == "dead":
        parts[0] += "†"
    if hold and hold.output.label:
        parts[0] += "/" + hold.output.label
    extra = []
    dt = kv.slot("double_tap")
    th = kv.slot("tap_hold")
    if th and th.output.label:
        extra.append(f"TH:{th.output.label}")
    if dt and dt.output.label:
        extra.append(f"DT:{dt.output.label}")
    if extra:
        parts.append("(" + " ".join(extra) + ")")
    return " ".join(parts)


def render_layer(model: LayoutModel, layer: int, width: int = 12) -> str:
    keys = model.layers[layer]

    def row(hand: str, row_name: str) -> list[str]:
        ks = sorted(
            (k for k in keys if k.phys.hand == hand and k.phys.row_name == row_name),
            key=lambda k: k.phys.x,
        )
        return [key_label(k) for k in ks]

    def fmt(cells: list[str]) -> str:
        return " ".join(c.ljust(width) for c in cells)

    lines = [f"L{layer}"]
    for r in (TOP, HOME, BOTTOM):
        lines.append(f"  {fmt(row('L', r))} │ {fmt(row('R', r))}")
    lt, rt = row("L", "thumb"), row("R", "thumb")
    pad = " " * ((width + 1) * 3)
    lines.append(f"  {pad}{fmt(lt)} │ {fmt(rt)}")
    return "\n".join(line.rstrip() for line in lines)


def render_all(model: LayoutModel, include_empty: bool = False) -> str:
    out = []
    for i in range(len(model.layers)):
        if model.is_empty(i) and not include_empty:
            continue
        out.append(render_layer(model, i))
    return "\n\n".join(out) + "\n"
