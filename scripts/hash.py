# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false, reportUnknownMemberType=false
"""Hash function for comp rates."""

from itertools import count
from json import dumps, loads
from time import time

from comp_rates_config import RECENT_PHASE
from pandas import read_csv

start_time = time()

# 1. Use a list to manage your DataFrames and paths for cleaner processing
files = {
    "char": f"../data/raw_csvs_real/{RECENT_PHASE}_char.csv",
    "spiral": f"../data/raw_csvs_real/{RECENT_PHASE}.csv",
    "pf": f"../data/raw_csvs_real/{RECENT_PHASE}_pf.csv",
    "as": f"../data/raw_csvs_real/{RECENT_PHASE}_as.csv",
    "aa": f"../data/raw_csvs_real/{RECENT_PHASE}_aa.csv",
    "build": f"../data/raw_csvs_real/{RECENT_PHASE}_build.csv",
}

# 2. Load data without convert_dtypes (unless absolutely necessary)
# Force UID to string or int immediately to save memory/time
dfs = {name: read_csv(path, encoding="utf-8") for name, path in files.items()}

cw_rows: list[dict[str, object]] = []
with open(
    f"../data/raw_csvs_real/{RECENT_PHASE}_cw.jsonl",
    encoding="utf-8",
) as cw_file:
    cw_rows = [loads(raw_line) for raw_line in cw_file if raw_line.strip()]

# 3. Build the hash using set unions
all_uids: set[str] = set()
for df in dfs.values():
    all_uids.update(str(uid) for uid in df["uid"].unique())
all_uids.update(str(row["uid"]) for row in cw_rows)

# Create the mapping dictionary
id_generator = count(1000000)
pass_hash = {uid: next(id_generator) for uid in all_uids}

# 4. Apply the hash
for df in dfs.values():
    df["uid"] = df["uid"].astype(str).map(pass_hash)
for cw_row in cw_rows:
    cw_row["uid"] = pass_hash[str(cw_row["uid"])]

# 5. Save back
for name, df in dfs.items():
    # Constructing the output path to match your original logic
    suffix = f"_{name}" if name != "spiral" else ""
    out_path = f"../data/raw_csvs/{RECENT_PHASE}{suffix}.csv"

    df.to_csv(out_path, index=False)

with open(
    f"../data/raw_csvs/{RECENT_PHASE}_cw.jsonl",
    "w",
    encoding="utf-8",
) as cw_file:
    for cw_row in cw_rows:
        cw_file.write(dumps(cw_row, ensure_ascii=False) + "\n")

cur_time = time()
print("CSV processing complete:", round(cur_time - start_time, 2), "s")
