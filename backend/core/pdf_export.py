"""Pure-Python PDF 1.4 generator for WKBN analytics and business reports."""


def _escape_pdf_text(value: str) -> str:
    """Escape characters special to PDF literal strings and normalize ASCII."""
    safe = (
        str(value)
        .replace('\r', ' ')
        .replace('\n', ' ')
        .encode('latin-1', errors='replace')
        .decode('latin-1')
    )
    return safe.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def _truncate(value: str, width: int) -> str:
    text = str(value)
    if len(text) <= width:
        return text
    if width <= 3:
        return text[:width]
    return text[: width - 3] + '...'


def build_analytics_pdf(
    *,
    title: str,
    organization_name: str,
    organization_category: str,
    date_range_label: str,
    generated_at_label: str,
    summary_lines: list[str],
    headers: list[str],
    rows: list[list[str]],
    empty_message: str = 'No records matched the selected reporting period.',
) -> bytes:
    """Render a multi-page PDF 1.4 document containing org info and report table."""
    page_width = 612
    page_height = 792
    margin_x = 42
    line_height = 14

    col_count = max(1, len(headers))
    usable_chars = 92
    col_width = max(8, usable_chars // col_count)

    def _format_row(cells: list[str]) -> str:
        padded = []
        for idx, cell in enumerate(cells):
            w = col_width if idx < col_count - 1 else max(col_width, usable_chars - col_width * (col_count - 1))
            padded.append(_truncate(cell, w).ljust(w))
        return ' '.join(padded).rstrip()

    pages_commands: list[list[str]] = []

    def _new_page(is_first: bool) -> tuple[list[str], int]:
        cmds: list[str] = []
        y = page_height - 46

        # Header bar
        cmds.append('0.05 0.09 0.20 rg')
        cmds.append(f'{margin_x} {y - 8} {page_width - 2 * margin_x} 28 re f')
        cmds.append('1 1 1 rg')
        cmds.append('BT')
        cmds.append('/F2 12 Tf')
        cmds.append(f'{margin_x + 10} {y + 2} Td')
        cmds.append(f'({_escape_pdf_text(f"WKBN | {title}")}) Tj')
        cmds.append('ET')
        y -= 30

        cmds.append('0.15 0.18 0.25 rg')
        cmds.append('BT')
        cmds.append('/F1 9 Tf')
        cmds.append(f'{margin_x} {y} Td')
        cmds.append(
            f'({_escape_pdf_text(f"Organization: {organization_name} ({organization_category})  |  Period: {date_range_label}")}) Tj'
        )
        cmds.append('ET')
        y -= 14

        cmds.append('BT')
        cmds.append('/F1 8 Tf')
        cmds.append(f'{margin_x} {y} Td')
        cmds.append(f'({_escape_pdf_text(f"Generated: {generated_at_label}  |  Wait Ko Bolo NO - Wait Less. Live More.")}) Tj')
        cmds.append('ET')
        y -= 18

        if is_first and summary_lines:
            cmds.append('BT')
            cmds.append('/F2 9 Tf')
            cmds.append(f'{margin_x} {y} Td')
            cmds.append('(Summary Metrics) Tj')
            cmds.append('ET')
            y -= 13
            for line in summary_lines:
                cmds.append('BT')
                cmds.append('/F1 8.5 Tf')
                cmds.append(f'{margin_x} {y} Td')
                cmds.append(f'({_escape_pdf_text(line)}) Tj')
                cmds.append('ET')
                y -= 12
            y -= 8

        # Table header
        if headers:
            header_text = _format_row(headers)
            cmds.append('0.91 0.94 0.98 rg')
            cmds.append(f'{margin_x} {y - 4} {page_width - 2 * margin_x} 16 re f')
            cmds.append('0.08 0.12 0.22 rg')
            cmds.append('BT')
            cmds.append('/F3 7.5 Tf')
            cmds.append(f'{margin_x + 4} {y} Td')
            cmds.append(f'({_escape_pdf_text(header_text)}) Tj')
            cmds.append('ET')
            y -= 18

        return cmds, y

    current_cmds, y = _new_page(is_first=True)
    if not rows:
        current_cmds.append('0.35 0.40 0.48 rg')
        current_cmds.append('BT')
        current_cmds.append('/F1 9.5 Tf')
        current_cmds.append(f'{margin_x + 4} {y} Td')
        current_cmds.append(f'({_escape_pdf_text(empty_message)}) Tj')
        current_cmds.append('ET')
        pages_commands.append(current_cmds)
    else:
        for row in rows:
            if y < 56:
                pages_commands.append(current_cmds)
                current_cmds, y = _new_page(is_first=False)
            row_text = _format_row(row)
            current_cmds.append('0.12 0.15 0.22 rg')
            current_cmds.append('BT')
            current_cmds.append('/F3 7.2 Tf')
            current_cmds.append(f'{margin_x + 4} {y} Td')
            current_cmds.append(f'({_escape_pdf_text(row_text)}) Tj')
            current_cmds.append('ET')
            y -= line_height
        pages_commands.append(current_cmds)

    # Assemble PDF 1.4 objects
    # 1: Catalog, 2: Pages, 3: Helvetica, 4: Helvetica-Bold, 5: Courier
    objects: list[bytes] = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'',  # placeholder for Pages
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>',
    ]

    page_obj_ids: list[int] = []
    for cmds in pages_commands:
        stream_bytes = '\n'.join(cmds).encode('latin-1', errors='replace')
        content_id = len(objects) + 1
        objects.append(
            f'<< /Length {len(stream_bytes)} >>\nstream\n'.encode('ascii')
            + stream_bytes
            + b'\nendstream'
        )
        page_id = len(objects) + 1
        page_obj_ids.append(page_id)
        objects.append(
            (
                f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_width} {page_height}] '
                f'/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> '
                f'/Contents {content_id} 0 R >>'
            ).encode('ascii')
        )

    kids_str = ' '.join(f'{pid} 0 R' for pid in page_obj_ids)
    objects[1] = f'<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>'.encode('ascii')

    out = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = [0]
    for idx, obj_body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f'{idx} 0 obj\n'.encode('ascii'))
        out.extend(obj_body)
        out.extend(b'\nendobj\n')

    xref_pos = len(out)
    out.extend(f'xref\n0 {len(objects) + 1}\n'.encode('ascii'))
    out.extend(b'0000000000 65535 f \n')
    for offset in offsets[1:]:
        out.extend(f'{offset:010d} 00000 n \n'.encode('ascii'))

    out.extend(
        (
            f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n'
            f'startxref\n{xref_pos}\n%%EOF\n'
        ).encode('ascii')
    )
    return bytes(out)
