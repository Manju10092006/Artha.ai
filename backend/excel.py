"""Read a small, single-table workbook without running Excel or loading links."""

from csv import writer
from datetime import datetime
from io import BytesIO, StringIO
from zipfile import ZipFile
from pathlib import PurePosixPath


def normalize(raw, name):
    if not name.lower().endswith(".xlsx"):
        return raw
    try:
        return _xlsx(raw)
    except Exception as exc:
        if isinstance(exc, WorkbookError):
            raise ValueError(str(exc)) from None
        raise ValueError(
            "Cannot open this workbook. Use a valid, unprotected single-sheet XLSX."
        ) from None


class WorkbookError(Exception):
    pass


def _xlsx(raw):
    from defusedxml.ElementTree import iterparse
    from openpyxl import load_workbook
    from openpyxl.utils.cell import coordinate_to_tuple

    if len(raw) > 1048576:
        raise WorkbookError("Workbook exceeds 1 MiB.")
    with ZipFile(BytesIO(raw)) as archive:
        files = archive.infolist()
        if (
            len(files) > 96
            or sum(e.file_size for e in files) > 8 * 1024**2
            or len(set(archive.namelist())) != len(files)
        ):
            raise WorkbookError("Workbook is too complex. Export the data table as CSV.")
        nodes = 0
        for part in files:
            path = PurePosixPath(part.filename)
            if (
                path.is_absolute()
                or ".." in path.parts
                or (path.suffix not in {".xml", ".rels"} and path.name != ".rels")
            ):
                raise WorkbookError("Export a plain workbook without embedded files or macros.")
            with archive.open(part) as stream:
                for _, elem in iterparse(stream, events=("end",), forbid_dtd=True):
                    nodes += 1
                    kind = elem.tag.split("}")[-1]
                    if nodes > 250000 or len(elem.attrib) > 128:
                        raise WorkbookError("Workbook is too complex. Export as CSV.")
                    if kind in {"f", "mergeCell"} or elem.get("TargetMode") == "External":
                        raise WorkbookError(
                            "Use plain values without formulas, merged cells or external links."
                        )
                    if kind == "c" and elem.get("r"):
                        row, col = coordinate_to_tuple(elem.get("r"))
                        if row > 100001 or col > 100:
                            raise WorkbookError("The sheet exceeds the supported table size.")
                    elem.clear()
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        if len(book.sheetnames) != 1 or len(book.worksheets) != 1:
            raise WorkbookError("Keep one worksheet per XLSX or export the required sheet as CSV.")
        sheet = book.worksheets[0]
        sheet.reset_dimensions()
        out = StringIO(newline="")
        csv = writer(out)
        width = None
        for index, row in enumerate(sheet.rows):
            if index > 100000 or len(row) > 100 or index * (width or 1) > 1000000:
                raise WorkbookError("The worksheet exceeds the supported table size.")
            values = []
            for cell in row:
                value = cell.value
                if cell.data_type in {"e", "f"}:
                    raise WorkbookError("Remove Excel errors and formulas before import.")
                if isinstance(value, datetime):
                    value = value.isoformat()
                elif isinstance(value, (float, int)) and "%" in cell.number_format:
                    value = f"{value * 100:.12g}%"
                elif isinstance(value, int) and cell.number_format.strip("0") == "":
                    value = str(value).zfill(min(len(cell.number_format), 96))
                values.append("" if value is None else str(value))
            if not index:
                width = len(values)
                if not width:
                    raise WorkbookError("Place column headers on the first row.")
            if any(values):
                csv.writerow(values + [""] * (width - len(values)))
            if out.tell() > 1048576:
                raise WorkbookError("The normalized table must fit in 1 MiB.")
        return out.getvalue().encode("utf8")
    finally:
        book.close()
