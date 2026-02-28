# Word/Excel extractor
import logging
import os

logger = logging.getLogger(__name__)


def extract_lines(file_path: str) -> list[str]:
    """Extract text from .docx or .xlsx files and return lines."""
    ext = os.path.splitext(file_path)[1].lower()

    if ext == ".docx":
        return _extract_docx(file_path)
    elif ext == ".xlsx":
        return _extract_xlsx(file_path)
    else:
        raise ValueError(f"Unsupported office format: {ext}")


def _extract_docx(file_path: str) -> list[str]:
    import docx

    try:
        doc = docx.Document(file_path)
    except Exception as e:
        raise ValueError(f"Cannot read Word document {file_path}: {e}") from e

    lines: list[str] = []
    for para in doc.paragraphs:
        text = para.text
        if text:
            lines.extend(text.splitlines())
    return lines


def _extract_xlsx(file_path: str) -> list[str]:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    except Exception as e:
        raise ValueError(f"Cannot read Excel file {file_path}: {e}") from e

    lines: list[str] = []

    try:
        for sheet in wb.worksheets:
            for row in sheet.iter_rows(values_only=True):
                cells = [str(c) if c is not None else "" for c in row]
                line = "\t".join(cells)
                if line.strip():
                    lines.append(line)
    finally:
        wb.close()

    return lines
