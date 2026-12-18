"""Demographic source UID helpers."""

from __future__ import annotations

from csv import reader as csvreader
from dataclasses import dataclass
from os import path


@dataclass
class SourceUids:
    """UID collections for each demographic source."""

    self_uids: set[str]
    random_uids: set[str]
    star_db_uids: set[str]
    hoyobuddy_uids: set[str]


def _read_uid_file(file_path: str, *, first_row_only: bool) -> set[str]:
    """Read UIDs from a CSV file, returning an empty set if it is missing."""
    if not path.isfile(file_path):
        return set()
    with open(file_path, encoding="UTF8") as f:
        reader = csvreader(f, delimiter=",")
        if first_row_only:
            return set(next(iter(reader), []))
        return {item for sublist in list(reader) for item in sublist}


def load_source_uids() -> SourceUids:
    """Load the UID lists for each demographic source."""
    return SourceUids(
        self_uids=_read_uid_file("../../uids.csv", first_row_only=True),
        random_uids=_read_uid_file("../../random.csv", first_row_only=True),
        star_db_uids=_read_uid_file(
            "../../collect/collected_stardb.csv",
            first_row_only=False,
        ),
        hoyobuddy_uids=_read_uid_file(
            "../../collect/collected_hoyobuddy.csv",
            first_row_only=False,
        ),
    )


def count_source_uids(
    uids: set[str],
    sources: SourceUids,
) -> dict[str, int]:
    """Count unique UIDs in each demographic source."""
    return {
        "total": len(uids),
        "prydwen": len(uids & sources.self_uids),
        "random": len(uids & sources.random_uids),
        "stardb": len(uids & sources.star_db_uids),
        "hoyobuddy": len(uids & sources.hoyobuddy_uids),
    }
