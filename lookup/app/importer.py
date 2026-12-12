"""Corpus importer for UhttBarcodeReference TSV dumps.

Format (tab-separated, UTF-8, no header):
    ID <tab> UPCEAN <tab> Name <tab> CategoryID <tab> CategoryName <tab> BrandID <tab> BrandName

By default only puzzle-like rows are kept (category or title says "puzzle"):
the corpus exists to answer puzzle scans, and a filtered import turns
5.7M retail rows into a compact, high-precision puzzle set. ``--all``
imports everything for a generic barcode cache.

Usage:
    python -m app.importer <dump.tsv> [--all] [--source uhtt]
"""

import argparse
import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_sessions, init_db
from app.models import Corpus
from app.normalize import clean_title, extract_piece_count, looks_puzzle_like

BATCH = 10_000


@dataclass
class ImportStats:
    seen: int = 0
    imported: int = 0
    skipped: int = 0

    def log(self, path: str) -> None:
        print(
            f"{path}: {self.seen} rows seen, {self.imported} imported, "
            f"{self.skipped} skipped (non-puzzle or invalid)"
        )


def _is_header(line: str) -> bool:
    fields = line.split("\t")
    return len(fields) >= 2 and not fields[1].strip().isdigit()


def _row_dict(fields: list[str], source: str) -> dict[str, object] | None:
    """One TSV line -> corpus row, or None when it should not be imported."""
    if len(fields) < 7:
        return None
    barcode = fields[1].strip()
    name = clean_title(fields[2])
    category = clean_title(fields[5])
    brand = clean_title(fields[6])
    if not barcode or not barcode.isdigit() or not name:
        return None
    return {
        "barcode": barcode,
        "brand": brand,
        "title": name,
        "piece_count": 0,
        "source": source,
        "_category": category,
    }


async def import_tsv(
    session: AsyncSession, path: str, *, source: str = "uhtt", all_rows: bool = False
) -> ImportStats:
    """Stream one TSV dump into the corpus, batched; safe to re-run (upsert)."""
    stats = ImportStats()
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"import file not found: {path}")

    stmt = sqlite_insert(Corpus).on_conflict_do_update(
        index_elements=["barcode"],
        set_={
            "brand": sqlite_insert(Corpus).excluded.brand,
            "title": sqlite_insert(Corpus).excluded.title,
            "piece_count": sqlite_insert(Corpus).excluded.piece_count,
            "source": sqlite_insert(Corpus).excluded.source,
        },
    )
    batch: list[dict[str, object]] = []

    async def flush() -> None:
        if not batch:
            return
        await session.execute(stmt, batch)
        await session.commit()
        batch.clear()

    # Blocking reads are fine here: import_tsv runs from the CLI importer
    # (never the request path), and line-buffered sync IO beats any loop-hop
    # wrapper for a 5.7M-row stream.
    with file_path.open(encoding="utf-8", errors="replace") as handle:  # noqa: ASYNC230
        for line in handle:
            line = line.rstrip("\r\n")  # the Uhtt dump ships CRLF
            if not line:
                continue
            stats.seen += 1
            if stats.seen == 1 and _is_header(line):
                continue
            row = _row_dict(line.split("\t"), source)
            if row is None:
                stats.skipped += 1
                continue
            category = str(row.pop("_category"))
            title = str(row["title"])
            if not all_rows and not looks_puzzle_like(title, category):
                stats.skipped += 1
                continue
            pieces = extract_piece_count(title, category, is_puzzle=not all_rows)
            row["piece_count"] = pieces or 0
            batch.append(row)
            stats.imported += 1
            if len(batch) >= BATCH:
                await flush()
    await flush()
    return stats


async def _run(path: str, *, source: str, all_rows: bool) -> None:
    await init_db()
    async with get_sessions()() as session:
        stats = await import_tsv(session, path, source=source, all_rows=all_rows)
    async with get_sessions()() as session:
        total = (await session.execute(select(func.count()).select_from(Corpus))).scalar_one()
    stats.log(path)
    print(f"corpus now holds {total} rows")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="TSV file to import")
    parser.add_argument("--all", action="store_true", help="keep non-puzzle rows too")
    parser.add_argument("--source", default="uhtt", help="corpus source tag")
    args = parser.parse_args(argv)
    asyncio.run(_run(args.path, source=args.source, all_rows=args.all))


if __name__ == "__main__":
    main(sys.argv[1:])
