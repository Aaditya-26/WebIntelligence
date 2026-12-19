import csv

from django.http import StreamingHttpResponse

FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def sanitize_csv_cell(value):
    """Prefix spreadsheet formula triggers with an apostrophe to prevent CSV injection."""
    if value is None:
        return ''
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


class _Echo:
    def write(self, value):
        return value


def stream_csv_response(filename: str, header: list[str], rows_iterable) -> StreamingHttpResponse:
    """Stream CSV rows using a generator so large exports never buffer in memory."""
    pseudo_buffer = _Echo()
    writer = csv.writer(pseudo_buffer)

    def row_generator():
        yield writer.writerow(header)
        for row in rows_iterable:
            yield writer.writerow([sanitize_csv_cell(cell) for cell in row])

    response = StreamingHttpResponse(row_generator(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response
