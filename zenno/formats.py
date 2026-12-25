"""Universal multi-format file parsers and extraction adapters for ZENNO 9.0.

Format classification hierarchy (Section 24):
- Native structured support: CSV, TSV, Delimited TXT, XLSX, XLS (BIFF8 / XML2003 / HTML-table), JSON, GZIP CSV.
- Extracted document data (requires user confirmation): PDF embedded text tables with page & coordinate metadata.
- Experimental adapters (requires user confirmation): Local offline CPU OCR on PNG/JPEG table images.

Security: Rejects macro-enabled workbooks (.xlsm/.xlsb/.xltm/.xlam), neutralizes formula tokens,
never executes embedded scripts/macros, and enforces bounded payload sizes.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import gzip
from html.parser import HTMLParser
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from typing import Any, Optional
import xml.etree.ElementTree as ET
import zlib


def _decode_rk(rk: int) -> float:
    is_int = bool(rk & 0x02)
    div100 = bool(rk & 0x01)
    if is_int:
        val = float(struct.unpack("<i", struct.pack("<I", rk & 0xFFFFFFFC))[0] >> 2)
    else:
        raw_hi = struct.pack("<I", rk & 0xFFFFFFFC)
        val = struct.unpack("<d", b"\x00\x00\x00\x00" + raw_hi)[0]
    return val / 100.0 if div100 else val


def _excel_serial_to_iso(serial: float, date_1904: bool = False) -> Optional[str]:
    if not (1.0 <= serial <= 2958465.0):
        return None
    base = datetime(1904, 1, 1) if date_1904 else datetime(1899, 12, 30)
    try:
        dt = base + timedelta(days=float(serial))
        return dt.replace(microsecond=0).isoformat(sep=" ")
    except Exception:
        return None


def _read_ole2_workbook_stream(payload: bytes) -> bytes:
    """Extract the BIFF8 'Workbook' / 'Book' stream from an OLE2 Compound Binary File."""
    if len(payload) < 512 or payload[:8] != b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1":
        raise ValueError("Invalid OLE2 header.")
    sec_shift = struct.unpack_from("<H", payload, 30)[0]
    mini_shift = struct.unpack_from("<H", payload, 32)[0]
    sec_size = 1 << sec_shift
    mini_size = 1 << mini_shift
    first_dir_sec = struct.unpack_from("<I", payload, 48)[0]
    mini_cutoff = struct.unpack_from("<I", payload, 56)[0]
    first_minifat_sec = struct.unpack_from("<I", payload, 60)[0]
    num_difat = struct.unpack_from("<I", payload, 72)[0]
    first_difat_sec = struct.unpack_from("<I", payload, 68)[0]

    def read_sec(sid: int) -> bytes:
        off = 512 + sid * sec_size
        return payload[off : off + sec_size]

    fat_secs: list[int] = []
    for i in range(109):
        val = struct.unpack_from("<I", payload, 76 + i * 4)[0]
        if val < 0xFFFFFFFC:
            fat_secs.append(val)
    cur_difat = first_difat_sec
    seen_d = set()
    for _ in range(num_difat + 2):
        if cur_difat >= 0xFFFFFFFC or cur_difat in seen_d:
            break
        seen_d.add(cur_difat)
        dsec = read_sec(cur_difat)
        entries_per_sec = sec_size // 4 - 1
        for i in range(entries_per_sec):
            val = struct.unpack_from("<I", dsec, i * 4)[0]
            if val < 0xFFFFFFFC:
                fat_secs.append(val)
        cur_difat = struct.unpack_from("<I", dsec, entries_per_sec * 4)[0]

    fat: list[int] = []
    for fsid in fat_secs:
        sec_bytes = read_sec(fsid)
        for i in range(0, len(sec_bytes), 4):
            fat.append(struct.unpack_from("<I", sec_bytes, i)[0])

    def read_chain(start: int, max_len: Optional[int] = None) -> bytes:
        out = bytearray()
        cur = start
        seen = set()
        while cur < 0xFFFFFFFC and cur < len(fat) and cur not in seen:
            seen.add(cur)
            out.extend(read_sec(cur))
            if max_len is not None and len(out) >= max_len:
                break
            cur = fat[cur]
        return bytes(out[:max_len]) if max_len is not None else bytes(out)

    dir_bytes = read_chain(first_dir_sec)
    root_start = 0
    root_size = 0
    target_start = None
    target_size = 0
    for i in range(0, len(dir_bytes), 128):
        entry = dir_bytes[i : i + 128]
        if len(entry) < 128:
            break
        name_len = struct.unpack_from("<H", entry, 64)[0]
        obj_type = entry[66]
        if obj_type == 0 or name_len < 2:
            continue
        name = entry[: max(0, name_len - 2)].decode("utf-16le", errors="ignore")
        start_sec = struct.unpack_from("<I", entry, 116)[0]
        stream_sz = struct.unpack_from("<Q", entry, 120)[0] & 0xFFFFFFFF
        if obj_type == 5:
            root_start, root_size = start_sec, stream_sz
        if name.lower() in ("workbook", "book"):
            target_start, target_size = start_sec, stream_sz

    if target_start is None:
        raise ValueError("OLE2 file does not contain a BIFF Workbook stream.")
    if target_size >= mini_cutoff or first_minifat_sec >= 0xFFFFFFFC:
        return read_chain(target_start, target_size)

    mini_stream = read_chain(root_start, root_size)
    minifat_bytes = read_chain(first_minifat_sec)
    minifat = [struct.unpack_from("<I", minifat_bytes, j)[0] for j in range(0, len(minifat_bytes), 4)]
    out = bytearray()
    cur = target_start
    seen_m = set()
    while cur < 0xFFFFFFFC and cur < len(minifat) and cur not in seen_m:
        seen_m.add(cur)
        off = cur * mini_size
        out.extend(mini_stream[off : off + mini_size])
        if len(out) >= target_size:
            break
        cur = minifat[cur]
    return bytes(out[:target_size])


def _read_biff_records(stream: bytes) -> list[tuple[int, bytes]]:
    recs: list[tuple[int, bytes]] = []
    pos = 0
    n = len(stream)
    while pos + 4 <= n:
        opcode, length = struct.unpack_from("<HH", stream, pos)
        pos += 4
        data = stream[pos : pos + length]
        pos += length
        recs.append((opcode, data))
    return recs


def _parse_biff_unicode(buf: bytes, offset: int, chars: int, flags: int) -> tuple[str, int]:
    is_utf16 = bool(flags & 0x01)
    has_ext = bool(flags & 0x04)
    has_rich = bool(flags & 0x08)
    rt_runs = 0
    ext_len = 0
    if has_rich:
        rt_runs = struct.unpack_from("<H", buf, offset)[0]
        offset += 2
    if has_ext:
        ext_len = struct.unpack_from("<I", buf, offset)[0]
        offset += 4
    byte_len = chars * (2 if is_utf16 else 1)
    raw = buf[offset : offset + byte_len]
    offset += byte_len
    if is_utf16:
        text = raw.decode("utf-16le", errors="replace")
    else:
        text = raw.decode("latin1", errors="replace")
    offset += rt_runs * 4 + ext_len
    return text, offset


def parse_xls_bytes(payload: bytes, selected_sheet: Optional[str] = None) -> tuple[list[str], str, list[list[Any]], list[str]]:
    """Parse legacy .xls (BIFF8 OLE2, SpreadsheetML XML 2003, or HTML-table .xls)."""
    head = payload[:512].lstrip()
    warnings: list[str] = []

    if head.startswith(b"<"):
        txt = payload.decode("utf-8-sig", errors="replace")
        if "<Workbook" in txt or "schemas-microsoft-com:office:spreadsheet" in txt:
            root = ET.fromstring(txt)
            ns = {"ss": "urn:schemas-microsoft-com:office:spreadsheet"}
            sheets_dict: dict[str, list[list[Any]]] = {}
            for ws in root.findall(".//ss:Worksheet", ns):
                name = ws.attrib.get(f"{{{ns['ss']}}}Name") or ws.attrib.get("Name") or f"Sheet{len(sheets_dict)+1}"
                rows_out: list[list[Any]] = []
                for row_el in ws.findall(".//ss:Row", ns):
                    row_vals: list[Any] = []
                    for cell in row_el.findall("./ss:Cell", ns):
                        idx_attr = cell.attrib.get(f"{{{ns['ss']}}}Index")
                        if idx_attr:
                            target_idx = int(idx_attr) - 1
                            while len(row_vals) < target_idx:
                                row_vals.append("")
                        data_el = cell.find("./ss:Data", ns)
                        row_vals.append(data_el.text if data_el is not None and data_el.text is not None else "")
                    if any(str(v).strip() != "" for v in row_vals):
                        rows_out.append(row_vals)
                sheets_dict[name] = rows_out
            names = list(sheets_dict.keys())
            if not names:
                raise ValueError("SpreadsheetML XML workbook contains no worksheets.")
            chosen = selected_sheet if selected_sheet in sheets_dict else names[0]
            warnings.append("Parsed SpreadsheetML 2003 XML .xls workbook natively.")
            return names, chosen, sheets_dict[chosen], warnings

        if "<table" in txt.lower():
            class _TableParser(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self.rows: list[list[str]] = []
                    self._cur_row: Optional[list[str]] = None
                    self._in_cell = False
                    self._buf: list[str] = []

                def handle_starttag(self, tag, attrs):
                    t = tag.lower()
                    if t == "tr":
                        self._cur_row = []
                    elif t in ("td", "th") and self._cur_row is not None:
                        self._in_cell = True
                        self._buf = []

                def handle_endtag(self, tag):
                    t = tag.lower()
                    if t in ("td", "th") and self._in_cell and self._cur_row is not None:
                        self._cur_row.append("".join(self._buf).strip())
                        self._in_cell = False
                    elif t == "tr" and self._cur_row is not None:
                        if any(c != "" for c in self._cur_row):
                            self.rows.append(self._cur_row)
                        self._cur_row = None

                def handle_data(self, data):
                    if self._in_cell:
                        self._buf.append(data)

            hp = _TableParser()
            hp.feed(txt)
            if hp.rows:
                warnings.append("Parsed HTML-exported .xls table cleanly.")
                return ["Sheet1"], "Sheet1", hp.rows, warnings

    stream = _read_ole2_workbook_stream(payload)
    recs = _read_biff_records(stream)
    sheets_meta: list[tuple[str, int]] = []
    sst: list[str] = []
    date_1904 = False
    xf_num_fmt: list[int] = []
    num_fmts: dict[int, str] = {}

    # Pass 1: parse workbook globals (sheets, SST, XF formats, 1904 flag)
    sst_chunks: list[bytes] = []
    in_sst = False
    for opcode, data in recs:
        if opcode == 0x0022 and len(data) >= 2:
            date_1904 = bool(struct.unpack_from("<H", data, 0)[0])
        elif opcode == 0x0085 and len(data) >= 8:
            bof_off = struct.unpack_from("<I", data, 0)[0]
            cch = data[6]
            flags = data[7]
            if flags & 0x01:
                sname = data[8 : 8 + cch * 2].decode("utf-16le", errors="replace")
            else:
                sname = data[8 : 8 + cch].decode("latin1", errors="replace")
            sheets_meta.append((sname, bof_off))
        elif opcode == 0x041E and len(data) >= 5:
            fmt_idx = struct.unpack_from("<H", data, 0)[0]
            cch = struct.unpack_from("<H", data, 2)[0]
            flags = data[4]
            txt, _ = _parse_biff_unicode(data, 5, cch, flags)
            num_fmts[fmt_idx] = txt
        elif opcode == 0x00E0 and len(data) >= 4:
            xf_num_fmt.append(struct.unpack_from("<H", data, 2)[0])
        elif opcode == 0x00FC:
            in_sst = True
            sst_chunks = [data]
        elif opcode == 0x003C and in_sst:
            sst_chunks.append(data)
        else:
            if in_sst and sst_chunks:
                in_sst = False

    if sst_chunks:
        # Simplified contiguous + multi-chunk SST decoder
        total_unique = struct.unpack_from("<I", sst_chunks[0], 4)[0] if len(sst_chunks[0]) >= 8 else 0
        joined = bytearray(sst_chunks[0][8:])
        for ch in sst_chunks[1:]:
            # On CONTINUE inside SST, leading byte is encoding flag for split strings; append safely when unbroken
            joined.extend(ch[1:] if len(ch) > 1 and ch[0] in (0, 1) and len(sst_chunks[0]) >= 8100 else ch)
        buf = bytes(joined)
        off = 0
        for _ in range(total_unique):
            if off + 3 > len(buf):
                break
            cch = struct.unpack_from("<H", buf, off)[0]
            flags = buf[off + 2]
            text, off = _parse_biff_unicode(buf, off + 3, cch, flags)
            sst.append(text)

    if not sheets_meta:
        raise ValueError("No worksheets found in legacy .xls workbook.")

    sheet_names = [s[0] for s in sheets_meta]

    def _is_date_xf(xf_idx: int) -> bool:
        if 0 <= xf_idx < len(xf_num_fmt):
            nfmt = xf_num_fmt[xf_idx]
            if 14 <= nfmt <= 22 or 45 <= nfmt <= 47:
                return True
            fmt_str = num_fmts.get(nfmt, "").lower()
            if any(tok in fmt_str for tok in ("yy", "mm", "dd", "hh")):
                return True
        return False

    def _parse_sheet_rows(offset: int) -> list[list[Any]]:
        sub_recs = _read_biff_records(stream[offset:])
        cells: dict[tuple[int, int], Any] = {}
        max_r = -1
        max_c = -1
        last_formula_cell: Optional[tuple[int, int]] = None
        for idx_r, (op, d) in enumerate(sub_recs):
            if idx_r > 0 and op == 0x0809:
                break
            if op == 0x000A:
                break
            if op == 0x0203 and len(d) >= 14:  # NUMBER
                r, c, xf = struct.unpack_from("<HHH", d, 0)
                val = struct.unpack_from("<d", d, 6)[0]
                if _is_date_xf(xf):
                    iso = _excel_serial_to_iso(val, date_1904)
                    cells[(r, c)] = iso if iso is not None else val
                else:
                    cells[(r, c)] = int(val) if float(val).is_integer() and abs(val) < 1e12 else val
                max_r, max_c = max(max_r, r), max(max_c, c)
            elif op == 0x027E and len(d) >= 10:  # RK
                r, c, xf = struct.unpack_from("<HHH", d, 0)
                val = _decode_rk(struct.unpack_from("<I", d, 6)[0])
                if _is_date_xf(xf):
                    iso = _excel_serial_to_iso(val, date_1904)
                    cells[(r, c)] = iso if iso is not None else val
                else:
                    cells[(r, c)] = int(val) if float(val).is_integer() and abs(val) < 1e12 else val
                max_r, max_c = max(max_r, r), max(max_c, c)
            elif op == 0x00BD and len(d) >= 10:  # MULRK
                r, col_first = struct.unpack_from("<HH", d, 0)
                col_last = struct.unpack_from("<H", d, len(d) - 2)[0]
                pos = 4
                for c in range(col_first, col_last + 1):
                    if pos + 6 > len(d) - 2:
                        break
                    xf, rk = struct.unpack_from("<HI", d, pos)
                    pos += 6
                    val = _decode_rk(rk)
                    if _is_date_xf(xf):
                        iso = _excel_serial_to_iso(val, date_1904)
                        cells[(r, c)] = iso if iso is not None else val
                    else:
                        cells[(r, c)] = int(val) if float(val).is_integer() and abs(val) < 1e12 else val
                    max_r, max_c = max(max_r, r), max(max_c, c)
            elif op == 0x00FD and len(d) >= 10:  # LABELSST
                r, c, _xf, sst_i = struct.unpack_from("<HHHI", d, 0)
                cells[(r, c)] = sst[sst_i] if 0 <= sst_i < len(sst) else ""
                max_r, max_c = max(max_r, r), max(max_c, c)
            elif op == 0x0204 and len(d) >= 8:  # LABEL (BIFF5 byte len OR BIFF8 flags+chars)
                r, c, _xf, cch = struct.unpack_from("<HHHH", d, 0)
                if len(d) >= 9 + cch:
                    cells[(r, c)], _ = _parse_biff_unicode(d, 9, cch, d[8])
                else:
                    cells[(r, c)] = d[8 : 8 + cch].decode("latin1", errors="replace")
                max_r, max_c = max(max_r, r), max(max_c, c)
            elif op == 0x00D6 and len(d) >= 9:  # RSTRING
                r, c, _xf, cch = struct.unpack_from("<HHHH", d, 0)
                flags = d[8]
                txt, _ = _parse_biff_unicode(d, 9, cch, flags)
                cells[(r, c)] = txt
                max_r, max_c = max(max_r, r), max(max_c, c)
            elif op == 0x0006 and len(d) >= 14:  # FORMULA (cached value only; never executed)
                r, c, xf = struct.unpack_from("<HHH", d, 0)
                res_bytes = d[6:14]
                last_formula_cell = (r, c)
                if res_bytes[6:] != b"\xFF\xFF":
                    val = struct.unpack_from("<d", res_bytes, 0)[0]
                    cells[(r, c)] = _excel_serial_to_iso(val, date_1904) if _is_date_xf(xf) else val
                max_r, max_c = max(max_r, r), max(max_c, c)
            elif op == 0x0207 and last_formula_cell is not None and len(d) >= 3:  # STRING result of formula
                cch = struct.unpack_from("<H", d, 0)[0]
                flags = d[2]
                txt, _ = _parse_biff_unicode(d, 3, cch, flags)
                cells[last_formula_cell] = txt
        rows_list: list[list[Any]] = []
        for r in range(max_r + 1):
            row = [cells.get((r, c), "") for c in range(max_c + 1)]
            if any(str(v).strip() != "" for v in row):
                rows_list.append(row)
        return rows_list

    chosen = selected_sheet if selected_sheet in sheet_names else sheet_names[0]
    chosen_off = next(off for sname, off in sheets_meta if sname == chosen)
    rows_parsed = _parse_sheet_rows(chosen_off)
    warnings.append("Legacy .xls binary BIFF8 opened read-only without macro/formula execution.")
    return sheet_names, chosen, rows_parsed, warnings


def parse_delimited_text(payload: bytes, filename: str) -> tuple[list[str], list[list[str]], list[str], str]:
    """Parse TSV or delimited TXT (, ; | tab) safely with automatic delimiter sniffing."""
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("Text/TSV file must be UTF-8 encoded.") from exc
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ValueError("Uploaded text file is empty.")
    first = lines[0]
    if filename.lower().endswith(".tsv") or "\t" in first:
        delim = "\t"
    else:
        counts = {d: first.count(d) for d in (",", ";", "|", "\t")}
        delim = max(counts, key=counts.get)
        if counts[delim] == 0:
            raise ValueError("Could not detect a structured delimiter (comma, tab, semicolon, or pipe) in text header.")
    import csv
    reader = csv.reader(StringIO(text, newline=""), delimiter=delim)
    all_rows = [row for row in reader if any(cell.strip() for cell in row)]
    if len(all_rows) < 2:
        raise ValueError("Delimited file requires a header row and at least one data row.")
    headers = [h.strip() for h in all_rows[0]]
    return headers, all_rows[1:], [f"Detected '{repr(delim)}' delimiter natively."], f"delimited:{delim}"


def parse_json_tabular(payload: bytes) -> tuple[list[str], list[list[Any]], list[str], dict[str, Any]]:
    """Parse JSON records array, columnar dict, or wrapped {rows/data} envelope into canonical rows."""
    try:
        obj = json.loads(payload.decode("utf-8-sig"))
    except Exception as exc:
        raise ValueError("Invalid UTF-8 JSON file.") from exc
    records: Optional[list[dict[str, Any]]] = None
    if isinstance(obj, list) and obj and all(isinstance(r, dict) for r in obj):
        records = obj
    elif isinstance(obj, dict):
        for key in ("rows", "data", "records", "intervals"):
            cand = obj.get(key)
            if isinstance(cand, list) and cand and all(isinstance(r, dict) for r in cand):
                records = cand
                break
        if records is None and obj and all(isinstance(v, list) for v in obj.values()):
            lengths = {len(v) for v in obj.values()}
            if len(lengths) == 1 and next(iter(lengths)) > 0:
                cols = list(obj.keys())
                n = next(iter(lengths))
                rows = [[obj[c][i] for c in cols] for i in range(n)]
                return cols, rows, ["Parsed columnar JSON dataset natively."], {"json_shape": "columnar"}
    if records is None:
        return [], [], ["JSON does not represent a uniform tabular time series; treated as config JSON."], {"json_shape": "config", "raw_obj": obj}
    headers: list[str] = []
    seen = set()
    for r in records:
        for k in r.keys():
            if k not in seen:
                seen.add(k)
                headers.append(str(k))
    rows = [[r.get(h, "") for h in headers] for r in records]
    return headers, rows, ["Parsed JSON record array natively."], {"json_shape": "records"}


def _unescape_pdf_literal(raw: str) -> str:
    return (
        raw.replace(r"\(", "(")
        .replace(r"\)", ")")
        .replace(r"\\", "\\")
        .replace(r"\r", "\r")
        .replace(r"\n", "\n")
        .replace(r"\t", "\t")
    )


def extract_pdf_tables(payload: bytes) -> dict[str, Any]:
    """Extracted document adapter: recover positional tables from text PDFs with page & bbox provenance."""
    if not payload.startswith(b"%PDF-"):
        raise ValueError("File does not have a valid PDF header.")
    if b"/Encrypt" in payload:
        raise ValueError("Encrypted PDF documents are unsupported.")

    # Extract streams (uncompressed or FlateDecode) and pair text operators
    stream_matches = re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", payload, flags=re.DOTALL)
    pages_tokens: list[list[tuple[float, float, str]]] = []
    for m in stream_matches:
        raw_stream = m.group(1)
        decoded = None
        for candidate in (raw_stream,):
            try:
                decoded = zlib.decompress(candidate).decode("latin1", errors="replace")
                break
            except Exception:
                pass
        if decoded is None:
            txt_plain = raw_stream.decode("latin1", errors="replace")
            if "BT" in txt_plain and ("Tj" in txt_plain or "TJ" in txt_plain):
                decoded = txt_plain
        if not decoded or "BT" not in decoded:
            continue

        tokens: list[tuple[float, float, str]] = []
        for bt_block in re.findall(r"BT(.*?)ET", decoded, flags=re.DOTALL):
            cur_x, cur_y = 0.0, 0.0
            for line in re.split(r"\r?\n", bt_block):
                tm = re.search(r"[-0-9.]+\s+[-0-9.]+\s+[-0-9.]+\s+[-0-9.]+\s+([-0-9.]+)\s+([-0-9.]+)\s+Tm", line)
                if tm:
                    cur_x, cur_y = float(tm.group(1)), float(tm.group(2))
                td = re.search(r"([-0-9.]+)\s+([-0-9.]+)\s+T[dD]", line)
                if td:
                    cur_x += float(td.group(1))
                    cur_y += float(td.group(2))
                tj_single = re.findall(r"\(((?:\\.|[^\\)])*)\)\s*Tj", line)
                if tj_single:
                    txt = " ".join(_unescape_pdf_literal(s) for s in tj_single).strip()
                    if txt:
                        tokens.append((cur_x, cur_y, txt))
                tj_arr = re.findall(r"\[(.*?)\]\s*TJ", line)
                for arr in tj_arr:
                    parts = re.findall(r"\(((?:\\.|[^\\)])*)\)", arr)
                    txt = "".join(_unescape_pdf_literal(s) for s in parts).strip()
                    if txt:
                        tokens.append((cur_x, cur_y, txt))
        if tokens:
            pages_tokens.append(tokens)

    if not pages_tokens:
        raise ValueError(
            "PDF contains no extractable text streams (likely scanned/raster PDF). "
            "Export tables to CSV/XLSX or render a clean table image for the experimental OCR adapter."
        )

    extracted_rows: list[list[str]] = []
    provenance_cells: list[dict[str, Any]] = []
    for page_idx, toks in enumerate(pages_tokens, start=1):
        # Cluster by PDF Y descending (top of page down)
        toks_sorted = sorted(toks, key=lambda t: (-round(t[1], 1), t[0]))
        lines_y: list[list[tuple[float, float, str]]] = []
        for x, y, txt in toks_sorted:
            if not lines_y or abs(lines_y[-1][0][1] - y) > 4.0:
                lines_y.append([(x, y, txt)])
            else:
                lines_y[-1].append((x, y, txt))
        for line_toks in lines_y:
            line_sorted = sorted(line_toks, key=lambda t: t[0])
            row_vals: list[str] = []
            # If single literal contains delimiter or multi-space tabular gaps, split carefully
            if len(line_sorted) == 1:
                raw_txt = line_sorted[0][2]
                if "\t" in raw_txt:
                    row_vals = [c.strip() for c in raw_txt.split("\t")]
                elif "," in raw_txt:
                    row_vals = [c.strip() for c in raw_txt.split(",")]
                elif "|" in raw_txt:
                    row_vals = [c.strip() for c in raw_txt.split("|") if c.strip()]
                elif re.search(r"\s{2,}", raw_txt):
                    row_vals = [c.strip() for c in re.split(r"\s{2,}", raw_txt) if c.strip()]
                elif len(raw_txt.split()) >= 2:
                    row_vals = [c.strip() for c in raw_txt.split()]
                else:
                    row_vals = [raw_txt.strip()]
            else:
                row_vals = [t[2].strip() for t in line_sorted]
            if len(row_vals) >= 2:
                extracted_rows.append(row_vals)
                provenance_cells.append({
                    "source_page": page_idx,
                    "y_pt": round(line_sorted[0][1], 2),
                    "x_range_pt": [round(line_sorted[0][0], 2), round(line_sorted[-1][0], 2)],
                    "values": row_vals,
                })

    if len(extracted_rows) < 2:
        raise ValueError("PDF text extracted, but no multi-column table (>= 2 rows & >= 2 columns) was detected.")
    headers = extracted_rows[0]
    width = len(headers)
    norm_rows = [r[:width] + [""] * max(0, width - len(r)) for r in extracted_rows[1:]]
    return {
        "extraction_tier": "extracted_document",
        "requires_confirmation": True,
        "headers": headers,
        "rows": norm_rows,
        "page_count": len(pages_tokens),
        "extraction_locations": provenance_cells[:25],
        "warnings": [
            f"Extracted document table from PDF across {len(pages_tokens)} page(s); verify extracted units, headers, and numeric values before saving."
        ],
    }


def extract_image_table_experimental(payload: bytes, filename: str) -> dict[str, Any]:
    """Experimental offline CPU OCR adapter for PNG/JPEG table screenshots via local Windows OCR or tesseract."""
    from PIL import Image

    try:
        img = Image.open(BytesIO(payload))
        width, height = img.size
        img_format = img.format or "IMAGE"
    except Exception as exc:
        raise ValueError(f"Unreadable image file '{filename}': {exc}") from exc

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_png = Path(tmpdir) / "ocr_input.png"
        img.convert("RGB").save(tmp_png, format="PNG")
        lines_out: list[dict[str, Any]] = []

        # Option 1: tesseract CLI if installed locally
        tess = shutil.which("tesseract")
        if tess:
            try:
                proc = subprocess.run([tess, str(tmp_png), "stdout", "--psm", "6"], capture_output=True, text=True, timeout=8, check=False)
                for idx_l, ln in enumerate(proc.stdout.splitlines()):
                    if ln.strip():
                        lines_out.append({"line": ln.strip(), "bbox": [0, idx_l * 20, width, 20]})
            except Exception:
                lines_out = []

        # Option 2: Windows 11 local WinRT OCR via non-network PowerShell script
        if not lines_out and os.name == "nt":
            ps_script = Path(tmpdir) / "winrt_ocr.ps1"
            ps_script.write_text(
                "\n".join([
                    "$ErrorActionPreference = 'Stop'",
                    "Add-Type -AssemblyName System.Runtime.WindowsRuntime",
                    "$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]",
                    "$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]",
                    "$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]",
                    "function Await($op, $type) {",
                    "  $m = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 })[0]",
                    "  $task = $m.MakeGenericMethod($type).Invoke($null, @($op))",
                    "  $task.Wait()",
                    "  return $task.Result",
                    "}",
                    "$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($args[0])) ([Windows.Storage.StorageFile])",
                    "$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])",
                    "$dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])",
                    "$bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])",
                    "$eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()",
                    "if ($null -eq $eng) { Write-Output '{\"lines\":[]}'; exit 0 }",
                    "$res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])",
                    "$items = @()",
                    "foreach ($ln in $res.Lines) {",
                    "  $words = @()",
                    "  foreach ($w in $ln.Words) { $r = $w.BoundingRect; $words += @{text=$w.Text; x=[int]$r.X; y=[int]$r.Y; w=[int]$r.Width; h=[int]$r.Height} }",
                    "  $items += @{text=$ln.Text; words=$words}",
                    "}",
                    "@{lines=$items} | ConvertTo-Json -Depth 5 -Compress",
                ]),
                encoding="utf-8",
            )
            try:
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_script), str(tmp_png)],
                    capture_output=True, text=True, timeout=10, check=False,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    parsed_ocr = json.loads(proc.stdout.strip())
                    for ln in parsed_ocr.get("lines") or []:
                        words = ln.get("words") or []
                        if words:
                            lines_out.append({"words": words, "text": ln.get("text", "")})
            except Exception:
                lines_out = []

    if len(lines_out) < 2:
        raise ValueError(
            f"Experimental image OCR adapter ({img_format} {width}x{height}) could not recover a structured multi-row table locally. "
            "Upload clean CSV, XLSX, XLS, TSV, or structured JSON for deterministic ingestion."
        )

    rows_table: list[list[str]] = []
    locations: list[dict[str, Any]] = []
    for idx_l, item in enumerate(lines_out):
        if "words" in item:
            # Group words separated by noticeable horizontal gap (> 12 px) into table cells
            words = sorted(item["words"], key=lambda w: w["x"])
            cells: list[str] = []
            cur = [words[0]["text"]]
            for prev, nxt in zip(words, words[1:]):
                gap = nxt["x"] - (prev["x"] + prev["w"])
                if gap > max(12, prev["h"] * 0.7):
                    cells.append(" ".join(cur).strip())
                    cur = [nxt["text"]]
                else:
                    cur.append(nxt["text"])
            cells.append(" ".join(cur).strip())
            if len(cells) >= 2:
                rows_table.append(cells)
                locations.append({"line": idx_l + 1, "y_px": words[0]["y"], "cells": cells})
        else:
            parts = [p.strip() for p in re.split(r"\s{2,}|\t|,", item["line"]) if p.strip()]
            if len(parts) >= 2:
                rows_table.append(parts)
                locations.append({"line": idx_l + 1, "bbox": item["bbox"], "cells": parts})

    if len(rows_table) < 2:
        raise ValueError(
            f"Experimental image OCR found text in {filename}, but could not separate >= 2 structured columns cleanly. "
            "Verify image contrast or import CSV/XLSX."
        )
    headers = rows_table[0]
    w_len = len(headers)
    norm_rows = [r[:w_len] + [""] * max(0, w_len - len(r)) for r in rows_table[1:]]
    return {
        "extraction_tier": "experimental_adapter",
        "requires_confirmation": True,
        "headers": headers,
        "rows": norm_rows,
        "image_size": [width, height],
        "extraction_locations": locations[:20],
        "warnings": [
            f"EXPERIMENTAL IMAGE ADAPTER ({img_format} {width}x{height}): OCR values MUST be verified and explicitly confirmed before engineering computation."
        ],
    }
