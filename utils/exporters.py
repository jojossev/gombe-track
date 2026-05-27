import csv
import io
from datetime import datetime

from flask import Response


def csv_response(rows: list[dict], filename_prefix: str) -> Response:
    stream = io.StringIO()
    if rows:
        # Build a stable union of all keys so heterogeneous rows export correctly.
        fieldnames: list[str] = []
        seen: set[str] = set()
        for row in rows:
            for key in row.keys():
                if key not in seen:
                    seen.add(key)
                    fieldnames.append(key)
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction="ignore", restval="")
        writer.writeheader()
        writer.writerows(rows)
    else:
        writer = csv.writer(stream)
        writer.writerow(["no_data"])
    content = stream.getvalue()
    timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    response = Response(content, mimetype="text/csv")
    response.headers["Content-Disposition"] = f"attachment; filename={filename_prefix}-{timestamp}.csv"
    return response
