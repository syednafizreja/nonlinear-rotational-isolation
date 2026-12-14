#!/usr/bin/env python3
"""Build the README hero graphic from the saved El Centro results."""
from __future__ import annotations

import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results_opensees_elcentro" / "results.json"
OUTPUT = ROOT / "assets" / "readme_board.svg"
TEXT_STYLES = {
    "eyebrow": 'fill="#9fd8dc" font-family="Segoe UI Mono, Consolas, monospace" font-size="12" letter-spacing="2"',
    "title": 'fill="#f4f1ea" font-family="Georgia, Times New Roman, serif" font-size="42"',
    "stat": 'fill="#f4f1ea" font-family="Georgia, Times New Roman, serif" font-size="74"',
    "body": 'fill="#c5d0d8" font-family="Segoe UI, Arial, sans-serif" font-size="16"',
    "small": 'fill="#93a0b0" font-family="Segoe UI Mono, Consolas, monospace" font-size="12" letter-spacing=".5"',
    "label": 'fill="#93a0b0" font-family="Segoe UI Mono, Consolas, monospace" font-size="11" letter-spacing="1.2"',
    "number": 'fill="#f4f1ea" font-family="Georgia, Times New Roman, serif" font-size="18"',
}


def text(x: int, y: int, value: str, style: str, extra: str = "") -> str:
    return (
        f'<text x="{x}" y="{y}" {TEXT_STYLES[style]} {extra}>'
        f"{escape(value)}</text>"
    )


def main() -> None:
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    fixed = data["fixed_base"]
    isolated = data["rate_independent_response"]
    reduction = isolated["base_moment_reduction_percent"]
    fixed_moment = fixed["peak_base_moment_kNm"]
    isolated_moment = isolated["peak_base_moment_kNm"]
    top = fixed["peak_top_displacement_m"]
    pga = fixed["peak_ground_acceleration_g"]
    dt = data["time_step_s"]
    bar_width = 274
    isolated_width = bar_width * isolated_moment / fixed_moment

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 500" role="img">',
        "<title>Same peak top displacement, 48 percent lower peak base moment</title>",
        "<desc>A one-mass structure with a rotational spring at its base, alongside the fixed-base and isolated peak moments from the El Centro north-south record.</desc>",
        "<defs>",
        '<pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">',
        '<path d="M24 0H0V24" fill="none" stroke="#121a26" stroke-width="1"/>',
        "</pattern>",
        '<clipPath id="board"><rect width="1200" height="500" rx="22"/></clipPath>',
        '<marker id="arrow" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto">',
        '<path d="M0 0L8 4L0 8" fill="none" stroke="#9fd8dc" stroke-width="1.5"/>',
        "</marker>",
        '<marker id="arrow-sand" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto">',
        '<path d="M0 0L8 4L0 8" fill="none" stroke="#d2c0a0" stroke-width="1.5"/>',
        "</marker>",
        "</defs>",
        '<g clip-path="url(#board)">',
        '<rect width="1200" height="500" fill="#07090f"/>',
        '<rect width="1200" height="500" fill="url(#grid)"/>',
        '<path d="M28 28H72M28 28V72M1172 28H1128M1172 28V72M28 472H72M28 472V428M1172 472H1128M1172 472V428" fill="none" stroke="#314458"/>',
        text(48, 62, "STRUCTURAL DYNAMICS  ·  EL CENTRO N-S", "eyebrow"),
        text(48, 132, "Same peak.", "title"),
        text(48, 180, "Less moment.", "title"),
        text(48, 280, f"{reduction:.1f}%", "stat"),
        text(52, 310, "PEAK BASE-MOMENT REDUCTION", "eyebrow"),
        text(48, 365, f"{top:.5f} m", "number"),
        text(183, 365, "fixed-base peak top displacement", "body"),
        text(48, 448, f"PGA {pga:.5f} g   ·   dt {dt:.2f} s   ·   unscaled record", "small"),
        '<rect x="548" y="24" width="620" height="452" rx="16" fill="#0c121b" stroke="#243246"/>',
        text(572, 57, "ONE MASS  ·  ROTATING BASE", "eyebrow"),
        # Lateral mass, flexible member, and base spring.
        '<rect x="667" y="104" width="74" height="38" rx="4" fill="#183247" stroke="#9fd8dc" stroke-width="1.5"/>',
        text(704, 128, "4,000 kg", "small", 'text-anchor="middle"'),
        '<path d="M704 142V326" fill="none" stroke="#526273" stroke-width="1.5" stroke-dasharray="5 6"/>',
        '<path d="M704 142C706 205 733 254 725 326" fill="none" stroke="#9fd8dc" stroke-width="4" stroke-linecap="round"/>',
        '<line x1="603" y1="201" x2="653" y2="201" stroke="#9fd8dc" stroke-width="1.5" marker-end="url(#arrow)"/>',
        text(602, 188, "a_g(t)", "small"),
        '<line x1="669" y1="151" x2="669" y2="326" stroke="#66778a" stroke-width="1.2"/>',
        '<path d="M664 151h10M664 326h10" stroke="#66778a" stroke-width="1.2"/>',
        text(648, 247, "h = 5 m", "small", 'text-anchor="middle" transform="rotate(-90 648 247)"'),
        '<circle cx="725" cy="326" r="7" fill="#07090f" stroke="#d2c0a0" stroke-width="2"/>',
        '<line x1="687" y1="342" x2="763" y2="342" stroke="#7f93a3" stroke-width="2"/>',
        '<path d="M692 342l-7 9M707 342l-7 9M722 342l-7 9M737 342l-7 9M752 342l-7 9" stroke="#7f93a3" stroke-width="1"/>',
        '<path d="M696 326A29 29 0 0 1 715 301" fill="none" stroke="#9fd8dc" stroke-width="1.5" marker-end="url(#arrow)"/>',
        text(680, 300, "theta", "small"),
        '<path d="M725 294A32 32 0 0 1 756 326" fill="none" stroke="#d2c0a0" stroke-width="2" marker-end="url(#arrow-sand)"/>',
        text(760, 319, "M_iso", "small"),
        text(744, 370, "K_theta", "small"),
        '<line x1="800" y1="78" x2="800" y2="424" stroke="#243246"/>',
        text(834, 108, "PEAK BASE MOMENT", "eyebrow"),
        text(834, 158, "FIXED", "label"),
        f'<rect x="834" y="170" width="{bar_width}" height="12" rx="6" fill="#263544"/>',
        f'<rect x="834" y="170" width="{bar_width}" height="12" rx="6" fill="#7f93a3"/>',
        text(1128, 159, f"{fixed_moment:.2f} kN m", "number", 'text-anchor="end"'),
        text(834, 224, "ROTATIONAL SPRING", "label"),
        f'<rect x="834" y="236" width="{bar_width}" height="12" rx="6" fill="#263544"/>',
        f'<rect x="834" y="236" width="{isolated_width:.1f}" height="12" rx="6" fill="#e08a68"/>',
        text(1128, 225, f"{isolated_moment:.2f} kN m", "number", 'text-anchor="end"'),
        '<line x1="834" y1="284" x2="1128" y2="284" stroke="#243246"/>',
        text(834, 320, "ROOF PEAK", "label"),
        text(834, 356, f"{top:.5f} m", "number"),
        text(834, 384, "fixed base = isolated", "small"),
        text(834, 433, "one record   ·   no device calibration", "small"),
        "</g>",
        '<rect x="0.5" y="0.5" width="1199" height="499" rx="22" fill="none" stroke="#243246"/>',
        "</svg>",
    ]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("\n".join(parts) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
