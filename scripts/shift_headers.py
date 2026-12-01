"""Shift ATX Markdown headings in place using a simple fence-aware helper."""

import argparse
import re
from pathlib import Path

START_LINE = 2


def shift_headers_from_line(markdown_text: str, start_line: int = START_LINE) -> str:
    """Add one heading marker to matching lines outside triple-backtick fences.

    Args:
        markdown_text: Markdown source, including original line endings.
        start_line: One-based first line eligible for heading changes.

    Returns:
        Updated Markdown text; headings before the start line are unchanged.
    """
    in_code_fence = False
    output_lines = []

    for line_num, line in enumerate(markdown_text.splitlines(keepends=True), start=1):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            output_lines.append(line)
            continue

        if line_num >= start_line and not in_code_fence:
            line = re.sub(r"^(#{1,6})(\s+.*)$", r"#\1\2", line)

        output_lines.append(line)

    return "".join(output_lines)


def main() -> None:
    """Read a UTF-8 Markdown file and overwrite it with shifted headings.

    Raises:
        OSError: If the file cannot be read or written.
        UnicodeError: If the input is not valid UTF-8.
    """
    parser = argparse.ArgumentParser(
        description="Add a leading '#' to ATX Markdown headers from a given line onward."
    )
    parser.add_argument("file", type=Path, help="Path to the Markdown file")
    parser.add_argument(
        "--start-line",
        type=int,
        default=START_LINE,
        help=f"1-based line number to start shifting headers (default: {START_LINE})",
    )
    args = parser.parse_args()

    updated = shift_headers_from_line(
        args.file.read_text(encoding="utf-8"),
        start_line=args.start_line,
    )
    args.file.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
