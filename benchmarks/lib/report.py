"""Tab-separated report renderer for the anonymization benchmark."""


def _cell(value) -> str:
    return "" if value is None else str(value)


def _row(values) -> str:
    return "\t".join(_cell(v) for v in values)


def render_report(sections: list) -> str:
    """Render a list of {title, header, rows} sections as TSV text."""
    blocks = []
    for sec in sections:
        lines = [f"# {sec['title']}", _row(sec["header"])]
        for r in sec["rows"]:
            lines.append(_row(r))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
