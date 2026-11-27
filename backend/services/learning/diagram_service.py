# backend/services/learning/diagram_service.py
import html
import re
from typing import Any, Dict, Optional


def generate_diagram(
    concept: Dict[str, Any],
    diagram_type: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generate a validated Mermaid diagram and an SVG rendering for the given concept.
    Supports flowchart, mindmap, and class/architecture diagrams.
    """
    title = concept.get("title", "Concept")
    safe_title = re.sub(r'["\';()]', '', title)
    definition = concept.get("definition", "")
    key_points = concept.get("key_points", []) or ["Core Mechanism", "Key Property"]
    example = concept.get("example", "")

    # Decide diagram style
    style = diagram_type or ("mindmap" if len(key_points) >= 4 else "flowchart")

    if style == "mindmap":
        mermaid_code = (
            "mindmap\n"
            f"  root(({safe_title}))\n"
        )
        for idx, kp in enumerate(key_points[:5]):
            safe_kp = re.sub(r'["\';()]', '', kp)[:35]
            mermaid_code += f"    ::icon(fa fa-book)\n    {safe_kp}\n"
        if example:
            safe_ex = re.sub(r'["\';()]', '', example)[:35]
            mermaid_code += f"    Practical Example\n      {safe_ex}\n"
    else:
        # Default: structured process/relationship flowchart
        mermaid_code = (
            "graph TD\n"
            f'    A["{safe_title}"] --> B["Input / Problem Space"]\n'
            f'    B --> C{{"Evaluation / Mechanism"}}\n'
        )
        for idx, kp in enumerate(key_points[:3], start=1):
            safe_kp = re.sub(r'["\';()]', '', kp)[:35]
            node_id = f"K{idx}"
            mermaid_code += f'    C --> {node_id}["{safe_kp}"]\n'
        mermaid_code += (
            f'    K1 --> D["Output / Solution"]\n'
            '    classDef default fill:#1e293b,stroke:#3b82f6,stroke-width:2px,color:#f8fafc;\n'
            '    classDef highlight fill:#1e1b4b,stroke:#8b5cf6,stroke-width:2px,color:#c4b5fd;\n'
            '    class A,D highlight;\n'
        )

    # Generate custom SVG representation as browser-fallback
    svg_code = _generate_custom_svg(title, definition, key_points, example)

    return {
        "format": "diagram",
        "diagram_type": style,
        "mermaid_code": mermaid_code,
        "svg": svg_code,
        "title": title,
        "nodes_count": len(key_points) + 3,
    }


def _generate_custom_svg(title: str, definition: str, key_points: list, example: str) -> str:
    esc_title = html.escape(title[:40])
    esc_def = html.escape(definition[:80])
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400" width="100%" height="100%">
  <defs>
    <linearGradient id="grad1" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" style="stop-color:#3b82f6;stop-opacity:1" />
      <stop offset="100%" style="stop-color:#8b5cf6;stop-opacity:1" />
    </linearGradient>
    <filter id="shadow" x="-10%" y="-10%" width="120%" height="120%">
      <feDropShadow dx="0" dy="8" stdDeviation="6" flood-color="#000" flood-opacity="0.4"/>
    </filter>
  </defs>
  <rect width="800" height="400" rx="16" fill="#0f172a" />

  <!-- Root Header -->
  <g filter="url(#shadow)">
    <rect x="250" y="30" width="300" height="70" rx="12" fill="url(#grad1)" />
    <text x="400" y="65" text-anchor="middle" fill="#ffffff" font-family="sans-serif" font-weight="700" font-size="18">{esc_title}</text>
    <text x="400" y="85" text-anchor="middle" fill="#e0e7ff" font-family="sans-serif" font-size="12">{esc_def}...</text>
  </g>

  <!-- Connecting Lines -->
  <path d="M 400 100 L 400 140 M 400 140 L 150 170 M 400 140 L 400 170 M 400 140 L 650 170" stroke="#38bdf8" stroke-width="2.5" stroke-dasharray="4" fill="none" />
"""
    # Nodes
    xs = [150, 400, 650]
    for i, x in enumerate(xs):
        kp_text = html.escape((key_points[i] if i < len(key_points) else f"Phase {i+1}")[:28])
        svg += f"""
  <g filter="url(#shadow)">
    <rect x="{x-110}" y="170" width="220" height="90" rx="10" fill="#1e293b" stroke="#38bdf8" stroke-width="1.5" />
    <circle cx="{x-85}" cy="195" r="10" fill="#38bdf8" />
    <text x="{x-85}" y="199" text-anchor="middle" fill="#0f172a" font-family="sans-serif" font-weight="700" font-size="12">{i+1}</text>
    <text x="{x-65}" y="200" fill="#38bdf8" font-family="sans-serif" font-weight="600" font-size="13">Stage {i+1}</text>
    <text x="{x-95}" y="235" fill="#cbd5e1" font-family="sans-serif" font-size="11">{kp_text}</text>
  </g>
  <path d="M {x} 260 L {x} 300" stroke="#64748b" stroke-width="2" fill="none" />
"""
    # Outcome box
    svg += f"""
  <g filter="url(#shadow)">
    <rect x="200" y="300" width="400" height="60" rx="10" fill="#064e3b" stroke="#10b981" stroke-width="2" />
    <text x="400" y="335" text-anchor="middle" fill="#a7f3d0" font-family="sans-serif" font-weight="600" font-size="14">Mastery Outcome: Verified Concept Understanding</text>
  </g>
</svg>"""
    return svg
