"""xlsx → markdown-таблицы, по одной на лист."""

import io

from openpyxl import load_workbook

MAX_ROWS = 500


def _cell(v) -> str:
    if v is None:
        return ""
    return str(v).replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def xlsx_to_markdown(data: bytes) -> tuple[str, list[str]]:
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out, warnings = [], []
    for ws in wb.worksheets:
        rows = [[_cell(v) for v in row] for row in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(r)]
        if not rows:
            continue
        if len(rows) > MAX_ROWS + 1:
            warnings.append(
                f"лист «{ws.title}»: показаны первые {MAX_ROWS} строк из {len(rows) - 1}"
            )
            rows = rows[: MAX_ROWS + 1]
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        lines = [f"### {ws.title}", ""]
        lines.append("| " + " | ".join(rows[0]) + " |")
        lines.append("|" + "---|" * width)
        lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
        out.append("\n".join(lines))
    wb.close()
    return "\n\n".join(out), warnings
