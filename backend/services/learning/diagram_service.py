# backend/services/learning/diagram_service.py
import html
import re
from typing import Any, Dict, Optional


_PROCESS_TERMS = {
    "algorithm", "process", "workflow", "pipeline", "step", "iteration",
    "loop", "traversal", "search", "sort", "execution", "lifecycle",
    "recursion", "transition", "state machine",
}
_HIERARCHY_TERMS = {
    "hierarchy", "taxonomy", "classification", "tree", "category",
    "categories", "layer", "layers", "architecture", "relationship",
    "structure", "types of", "components",
}
def generate_diagram(
    concept: Dict[str, Any],
    diagram_type: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generate a validated Mermaid diagram and an SVG rendering for the given concept.
    Supports concept maps, processes, comparisons, and hierarchies.
    """
    title = concept.get("title", "Concept")
    safe_title = re.sub(r'["\';()]', '', title)
    definition = concept.get("definition", "")
    key_points = concept.get("key_points", []) or ["Core Mechanism", "Key Property"]
    example = concept.get("example", "")

    # Choose a visual structure that matches the concept instead of drawing every
    # topic as a fictitious input -> mechanism -> output pipeline.
    # Long explanations often use comparison words while describing a single
    # algorithm step. Prefer the concept name and definition to classify its shape.
    searchable = f"{title} {definition}".lower()
    style = diagram_type or _suggest_diagram_type(searchable)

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
    elif style == "comparison":
        labels = key_points[:5] or ["Option A", "Option B"]
        mermaid_code = "graph LR\n"
        mermaid_code += f'    A["{safe_title}"]\n'
        for idx, point in enumerate(labels, start=1):
            safe_point = re.sub(r'["\';()]', '', point)[:45]
            mermaid_code += f'    A --- O{idx}["{safe_point}"]\n'
    else:
        # Process maps use ordered steps; other concepts use a central idea
        # with supporting points, without inventing input/output semantics.
        mermaid_code = ("graph TD\n" if style == "flowchart" else "graph LR\n")
        mermaid_code += f'    A["{safe_title}"]\n'
        for idx, kp in enumerate(key_points[:3], start=1):
            safe_kp = re.sub(r'["\';()]', '', kp)[:35]
            mermaid_code += f'    A {"-->" if style == "flowchart" else "---"} K{idx}["{safe_kp}"]\n'

    if style != "mindmap":
        mermaid_code += (
            '    classDef default fill:#1e293b,stroke:#3b82f6,stroke-width:2px,color:#f8fafc;\n'
            '    classDef highlight fill:#1e1b4b,stroke:#8b5cf6,stroke-width:2px,color:#c4b5fd;\n'
            '    class A highlight;\n'
        )

    # Generate custom SVG representation as browser-fallback
    svg_code = _generate_custom_svg(title, definition, key_points, style)

    return {
        "format": "diagram",
        "diagram_type": style,
        "mermaid_code": mermaid_code,
        "svg": svg_code,
        "title": title,
        "nodes_count": len(key_points) + 3,
        "text_alternative": _build_text_alternative(title, definition, key_points, example, style),
    }


def _suggest_diagram_type(searchable_text: str) -> str:
    # Match whole words: algorithm explanations commonly say an operation
    # "compares" values, which does not make the concept a comparison chart.
    if re.search(r"\b(comparison|versus|vs|tradeoff)\b|difference between|trade-off", searchable_text):
        return "comparison"
    if any(term in searchable_text for term in _PROCESS_TERMS):
        return "flowchart"
    if any(term in searchable_text for term in _HIERARCHY_TERMS):
        return "mindmap"
    return "concept_map"


def _build_text_alternative(title: str, definition: str, key_points: list, example: str, style: str) -> str:
    """Provide a concise linear equivalent of the generated visual."""
    description = f"{title}. {definition}".strip()
    if key_points:
        relation = {
            "flowchart": "The process steps are",
            "comparison": "The concepts being compared are",
            "mindmap": "The related branches are",
            "concept_map": "The supporting ideas are",
        }.get(style, "The supporting ideas are")
        description += f" {relation}: " + "; ".join(key_points[:5]) + "."
    if example:
        description += f" Example: {example}"
    return description


def _generate_custom_svg(title: str, definition: str, key_points: list, style: str) -> str:
    esc_title = html.escape(title[:52])
    points = key_points[:5] or ["Core idea"]
    gap = 28 if len(points) <= 3 else 14
    node_width = min(200, (752 - gap * (len(points) - 1)) // len(points))
    total_width = len(points) * node_width + (len(points) - 1) * gap
    start_x = max(24, (800 - total_width) // 2)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 300" width="100%" height="100%" role="img" aria-label="{esc_title} {html.escape(definition[:160])}">
  <rect width="800" height="300" rx="16" fill="#0f172a" />
  <text x="400" y="48" text-anchor="middle" fill="#ffffff" font-family="sans-serif" font-weight="700" font-size="20">{esc_title}</text>
'''
    for index, point in enumerate(points):
        x = start_x + index * (node_width + gap)
        label = html.escape(str(point)[:44])
        center_x = x + node_width // 2
        if style == "flowchart":
            # Sequential arrows show that order matters for a process.
            svg += f'<path d="M {center_x} 80 L {center_x} 118" stroke="#38bdf8" stroke-width="2" fill="none" />\n'
            if index < len(points) - 1:
                next_x = x + node_width + gap
                svg += f'<path d="M {x + node_width} 174 L {next_x} 174" stroke="#38bdf8" stroke-width="2" marker-end="url(#arrow)" />\n'
        else:
            # Non-process concepts are shown as peer ideas, without implied order.
            svg += f'<path d="M 400 80 L {center_x} 118" stroke="#64748b" stroke-width="2" />\n'
        svg += f'''<rect x="{x}" y="126" width="{node_width}" height="96" rx="12" fill="#1e293b" stroke="#38bdf8" stroke-width="1.5" />
  <text x="{center_x}" y="180" text-anchor="middle" fill="#cbd5e1" font-family="sans-serif" font-size="14">{label}</text>
'''
    svg += '</svg>'
    # SVG marker is only needed for sequential arrows. Defined here to keep the
    # same fallback markup valid for the other templates too.
    svg = svg.replace('<rect width="800"', '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto"><path d="M0,0 L0,6 L7,3 z" fill="#38bdf8" /></marker></defs>\n  <rect width="800"')
    return svg
