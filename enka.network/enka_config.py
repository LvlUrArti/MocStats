"""Config file for enka.network."""

import csv
import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.append("../scripts/")
from comp_rates_config import (
    BASE_RESULT_PATH,
    CHARS_INFO,
    RECENT_PHASE,
    pf_filename,
)

skip_self = False
skip_random = False
print_chart = False

comp_stats = []
check_char = True
check_char_name = "Yanqing"
check_stats = []

# stat.py
run_all_chars = True
run_chars_name = ["Firefly", "Ruan Mei", "Gallagher", "Misha", "Xueyi"]

with open("../data/relics.json") as f:
    relics_data = json.load(f)

trailblazer_ids: set[str] = set()
for char in CHARS_INFO.values():
    if char.trailblazer_ids:
        trailblazer_ids.update(
            trailblazer_id for trailblazer_id in char.trailblazer_ids
        )

results_mode = pf_filename.replace("_", "")
state_db_path = Path(__file__).resolve().parents[2] / f"collect_state_{RECENT_PHASE}.db"


uids_csv_path = Path(__file__).resolve().parents[1] / BASE_RESULT_PATH / "uids.csv"


def load_uids_from_db(path: Path, mode: str) -> list[int] | None:
    """Return UIDs with collected results, ordered by when they were inserted."""
    try:
        with sqlite3.connect(
            f"{path.resolve().as_uri()}?mode=ro",
            uri=True,
            timeout=5,
        ) as conn:
            # `results` has no timestamp column, but its implicit rowid increases
            # with each INSERT, so MIN(rowid) per UID approximates insertion time.
            rows = conn.execute(
                """
                SELECT uid FROM results
                WHERE mode = ?
                GROUP BY uid
                ORDER BY MIN(rowid)
                """,
                (mode,),
            ).fetchall()
    except sqlite3.Error:
        # Missing, locked, or older database: caller may fall back to uids.csv.
        return None
    return [int(row[0]) for row in rows]


def load_uids_from_csv(path: Path) -> list[int]:
    """Return UIDs from an exported UID list."""
    if not path.exists():
        return []
    try:
        with open(path, encoding="UTF8") as f:
            return list(
                dict.fromkeys(
                    int(row[0]) for row in csv.reader(f, delimiter=",") if row
                ),
            )
    except (OSError, ValueError):
        return []


def load_uids() -> list[int]:
    """Load current UIDs from the state database, falling back to uids.csv."""
    if state_db_path.exists():
        for attempt in range(3):
            db_uids = load_uids_from_db(state_db_path, results_mode)
            if db_uids is not None:
                if db_uids:
                    return db_uids
                break
            if attempt < 2:
                time.sleep(0.5)
    return load_uids_from_csv(uids_csv_path)


uids: list[int] = load_uids()
if not uids:
    uids = [806411333]

filename = "../data/raw_csvs_real/" + RECENT_PHASE + "_build"
char_filename = filename + "_char.csv"
filename = filename + ".csv"


def get_start_index(id_list: list[int]) -> int:
    """Determine the index in `id_list` from which to start collecting new data."""
    # If CSV doesn't exist, start from the beginning
    if not Path(filename).exists():
        return 0

    # Read the last row of the CSV
    with open(filename, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        # Get the last row by iterating to the end
        last_row = None
        for row in reader:
            last_row = row
        if last_row is None:  # only header or empty
            return 0

    # Find the index of the last ID in the original list
    try:
        idx = id_list.index(int(last_row["uid"]))
    except ValueError:
        # ID is not in the list
        return 0

    # Resume from the next ID
    return idx + 1


start_index = get_start_index(uids)
