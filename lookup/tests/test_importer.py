"""Importer: Uhtt TSV parsing, puzzle filtering, upserts."""

from pathlib import Path

from app.models import Corpus

SAMPLE = Path(__file__).parents[1] / "fixtures" / "sample-corpus.tsv"


def _tsv(tmp_path, lines: list[str]) -> str:
    path = tmp_path / "dump.tsv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


async def test_import_filters_non_puzzle_rows(tmp_path, db):
    from app.db import get_sessions
    from app.importer import import_tsv

    dump = _tsv(
        tmp_path,
        [
            "1\t4009991234567\tRavensburger Puzzle 1000 pcs. Sunset\t77\tPuzzles\t101\tRavensburger",
            "2\t4009994445555\tDove Soap Bar 250 g\t14\tBeauty\t104\tDove",
        ],
    )
    async with get_sessions()() as session:
        stats = await import_tsv(session, dump)
    assert stats.seen == 2
    assert stats.imported == 1
    assert stats.skipped == 1


async def test_import_all_keeps_every_row(tmp_path, db):
    from app.db import get_sessions
    from app.importer import import_tsv

    dump = _tsv(
        tmp_path,
        ["2\t4009994445555\tDove Soap Bar 250 g\t14\tBeauty\t104\tDove"],
    )
    async with get_sessions()() as session:
        await import_tsv(session, dump, all_rows=True)
        row = await session.get(Corpus, "4009994445555")
    assert row is not None
    assert row.brand == "Dove"
    assert row.piece_count == 0


async def test_header_row_is_skipped(tmp_path, db):
    from app.db import get_sessions
    from app.importer import import_tsv

    dump = _tsv(
        tmp_path,
        [
            "ID\tUPCEAN\tName\tCategoryID\tCategoryName\tBrandID\tBrandName",
            "1\t4009991234567\tRavensburger Puzzle 1000 pcs. Sunset\t77\tPuzzles\t101\tRavensburger",
        ],
    )
    async with get_sessions()() as session:
        stats = await import_tsv(session, dump)
    assert stats.seen == 2
    assert stats.imported == 1


async def test_reimport_upserts_new_details(tmp_path, db):
    from app.db import get_sessions
    from app.importer import import_tsv

    first = _tsv(
        tmp_path,
        ["1\t4009991234567\tRavensburger Puzzle 1000 pcs. Sunset\t77\tPuzzles\t101\tRavensburger"],
    )
    second = _tsv(
        tmp_path,
        [
            "1\t4009991234567\tRavensburger Puzzle 2000 pcs. Sunset Expanded\t77\tPuzzles\t101\tRavensburger"
        ],
    )
    async with get_sessions()() as session:
        await import_tsv(session, first)
        await import_tsv(session, second)
        row = await session.get(Corpus, "4009991234567")
    assert row is not None
    assert row.piece_count == 2000


async def test_sample_fixture_imports_cleanly(db):
    from app.db import get_sessions
    from app.importer import import_tsv

    async with get_sessions()() as session:
        stats = await import_tsv(session, str(SAMPLE))
    assert stats.imported == 4
    assert stats.skipped == 1
