"""Build a Pages snapshot from Chandler Police Department's bulk exports."""

import argparse
import csv
import gzip
import hashlib
import json
import shutil
import subprocess
import tempfile
from collections import Counter
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path


CATALOG = "https://data.chandlerpd.com/catalog"
DATASETS = {
    "calls-for-service": ("call_number", "call_year", "call_received_date_time"),
    "general-offenses": ("report_number", "report_year", "report_event_date_time"),
    "arrest-bookings": ("arrest_number", "arrest_year", "arrest_date_time"),
}
ARREST_LINK_COLUMNS = (
    "arrest_id", "arrestee_unique_number", "arrestee_age", "arrest_charge",
    "arrest_charge_severity", "arrest_charge_count", "arrest_class",
    "related_offense_report_number", "arrest_date_time",
)
SITE_LIMIT_BYTES = 1_000_000_000


def download(slug, destination):
    subprocess.run(
        [
            "curl", "--fail", "--silent", "--show-error", "--location",
            "--retry", "3", "--retry-max-time", "300", "--max-time", "180",
            "--output", str(destination), f"{CATALOG}/{slug}/download/csv",
        ],
        check=True,
    )


def open_year_file(stack, data, year, filename, headers):
    directory = data / year
    directory.mkdir(exist_ok=True)
    output = stack.enter_context(
        gzip.open(directory / filename, "wt", compresslevel=5, encoding="utf-8", newline="")
    )
    writer = csv.writer(output)
    writer.writerow(headers)
    return writer


def split_export(source, data, slug, required_columns):
    filename = f"{slug.replace('-', '_')}.csv.gz"
    _, year_column, _ = required_columns
    counts = Counter()
    # Some vendor rows contain non-UTF-8 bytes. Match the browser's CSV decoding.
    with source.open(encoding="utf-8-sig", errors="replace", newline="") as stream, ExitStack() as stack:
        reader = csv.reader(stream, strict=True)
        headers = next(reader, [])
        if not set(required_columns).issubset(headers):
            raise ValueError(f"{slug}: CSV is missing required columns")
        year_index = headers.index(year_column)
        source_width = len(headers)
        arrest_link_indexes = []
        if slug == "arrest-bookings":
            arrest_link_indexes = [headers.index(column) for column in ARREST_LINK_COLUMNS]
            headers.append("_arrest_link_id")
        writers = {}
        for row in reader:
            if not row:
                continue
            if len(row) != source_width:
                raise ValueError(f"{slug}: unexpected column count at line {reader.line_num}")
            year = row[year_index].strip()
            if len(year) != 4 or not year.isascii() or not year.isdecimal():
                raise ValueError(f"{slug}: invalid {year_column} at line {reader.line_num}")
            if year not in writers:
                writers[year] = open_year_file(stack, data, year, filename, headers)
            if arrest_link_indexes:
                # A booking ID can cover several rows. Use booking and charge details
                # to make the link independent of the city's export row numbering.
                identity = json.dumps([row[index].strip() for index in arrest_link_indexes])
                row.append(hashlib.sha256(identity.encode("utf-8")).hexdigest())
            writers[year].writerow(row)
            counts[year] += 1

    if not counts:
        raise ValueError(f"{slug}: CSV did not contain any records")
    print(f"{slug}: {sum(counts.values()):,} rows across {', '.join(sorted(counts))}", flush=True)
    return filename, headers, counts


def build_site(output):
    if output.exists():
        raise ValueError(f"Output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary)
        site = staging / "site"
        data = site / "data"
        data.mkdir(parents=True)
        shutil.copyfile(Path(__file__).resolve().parents[1] / "index.html", site / "index.html")

        exports = []
        source = staging / "source.csv"
        for slug, columns in DATASETS.items():
            download(slug, source)
            exports.append(split_export(source, data, slug, columns))
            source.unlink()

        years = sorted({year for _, _, counts in exports for year in counts}, reverse=True)
        # A dataset can start reporting in a new year before the others do.
        with ExitStack() as stack:
            for filename, headers, counts in exports:
                for year in years:
                    if year not in counts:
                        open_year_file(stack, data, year, filename, headers)

        (data / "snapshot.json").write_text(
            json.dumps({"years": years, "refreshedAt": datetime.now(timezone.utc).isoformat(timespec="seconds")}) + "\n",
            encoding="utf-8",
        )
        size = sum(path.stat().st_size for path in site.rglob("*") if path.is_file())
        if size >= SITE_LIMIT_BYTES:
            raise ValueError(f"Snapshot is {size:,} bytes, past the GitHub Pages size limit")
        site.rename(output)
        print(f"Built {output} ({size:,} bytes)", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New output directory for the site")
    build_site(parser.parse_args().output.resolve())
