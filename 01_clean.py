"""
01_clean.py - Zippto Night Owl: data cleaning (M1)
Reads raw files from ./data_raw, writes cleaned files to ./data_clean and a cleaning log.
Every step records rows before / after / affected.
"""
import json
import pandas as pd

RAW, OUT = "data_raw", "data_clean"
LAUNCH = pd.Timestamp("2026-09-28")  # night service + experiment start (assigned_at in experiment file)
log = []


def step(name, before, after, affected, fix):
    log.append(dict(issue=name, rows_before=before, rows_after=after, rows_affected=affected, fix=fix))


o = pd.read_csv(f"{RAW}/orders.csv")
n0 = len(o)

# ---- 1. test orders ------------------------------------------------------------
t = o.is_test.astype(str).str.lower().eq("true")
step("Test orders (is_test=True, C_TEST_QA, GMV=1)", len(o), len(o) - t.sum(), int(t.sum()), "Dropped")
o = o[~t].copy()

# ---- 2. timestamps: legacy_pos is UTC ('Z'), app is IST ------------------------
ts = pd.to_datetime(o.created_at.str.replace("T", " ").str.replace("Z", "", regex=False))
legacy = o.source_system.eq("legacy_pos")
o["created_ist"] = ts.where(~legacy, ts + pd.Timedelta(hours=5, minutes=30))
step("Mixed UTC/IST timestamps (legacy_pos = UTC)", len(o), len(o), int(legacy.sum()),
     "Added 5h30m to legacy_pos rows; single column created_ist (IST)")

# ---- 3. city spellings ----------------------------------------------------------
cmap = {"bombay": "Mumbai", "mumbai": "Mumbai", "bengaluru": "Bengaluru", "bangalore": "Bengaluru",
        "blr": "Bengaluru", "gurgaon": "Gurugram", "gurugram": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
canon = o.city.str.strip().str.lower().map(cmap)
assert canon.notna().all(), o.loc[canon.isna(), "city"].unique()
changed = (canon != o.city).sum()
step(f"City spelling variants ({o.city.nunique()} raw values -> 4 cities)", len(o), len(o), int(changed),
     "Mapped to Bengaluru/Mumbai/Gurugram/Hyderabad")
o["city"] = canon

# ---- 4. duplicates (same order_id from app and legacy_pos) ---------------------
dup = o.order_id.duplicated(keep=False)
o = o.sort_values(["order_id", "source_system"]).drop_duplicates("order_id", keep="first")  # 'app' < 'legacy_pos'
step("Duplicate orders (same order_id twice: app+app, legacy+legacy or app+legacy)", len(o) + int(dup.sum() / 2), len(o),
     int(dup.sum() / 2), "Kept one row per order_id (app row preferred for app+legacy pairs); after tz + city fix all copies are identical")

# ---- 5. refunds stored as negative rows ----------------------------------------
ref = o.status.eq("REFUNDED")
assert o.loc[ref, "order_id"].str.endswith("-R").all()
refunds = o.loc[ref, ["order_id", "created_ist", "gmv"]].copy()
refunds["orig_order_id"] = refunds.order_id.str[:-2]
refunds["refund_gmv"] = -refunds.gmv  # positive amount refunded
assert refunds.orig_order_id.isin(o.order_id).all()
o = o[~ref].copy()
o = o.merge(refunds[["orig_order_id", "refund_gmv"]], left_on="order_id", right_on="orig_order_id", how="left")
o["refund_gmv"] = o.refund_gmv.fillna(0.0)
o = o.drop(columns="orig_order_id")
step("Refunds as negative rows (order_id suffix '-R')", len(o) + int(ref.sum()), len(o), int(ref.sum()),
     "Removed negative rows; refund amount attached to the original order as refund_gmv")

# ---- 6. cancelled orders --------------------------------------------------------
canc = o.status.eq("CANCELLED")
step("Cancelled orders (no delivery)", len(o), len(o), int(canc.sum()),
     "Kept in file with status; excluded from margin, AOV, on-time %")

# ---- derived fields ---------------------------------------------------------------
o["hour"] = o.created_ist.dt.hour
o["date"] = o.created_ist.dt.normalize()
o["week_start"] = (o.date - pd.to_timedelta(o.date.dt.weekday, unit="D"))
o["hour_band"] = pd.cut(o.hour, [-1, 3, 11, 17, 23], labels=["Night 00-04", "Morning 04-12", "Afternoon 12-18", "Evening 18-24"]).astype(str)
o["is_night"] = o.hour < 4
o["post_launch"] = o.created_ist >= LAUNCH
o["on_time"] = (o.delivered_minutes <= o.promised_minutes).where(o.status.eq("DELIVERED"))

# ---- other tables -----------------------------------------------------------------
c = pd.read_csv(f"{RAW}/customers.csv")
c["city"] = c.city.str.strip().str.lower().map(cmap)
e = pd.read_csv(f"{RAW}/experiment_assignment.csv")
step("customers.csv city spellings", len(c), len(c), int(c.city.isna().sum()), "Mapped to canonical names")
step("experiment_assignment duplicate customers", len(e), len(e.drop_duplicates("customer_id")),
     int(e.customer_id.duplicated().sum()), "None found" if not e.customer_id.duplicated().any() else "Dropped")

import os
os.makedirs(OUT, exist_ok=True)
o.to_csv(f"{OUT}/orders_clean.csv.gz", index=False)
refunds.to_csv(f"{OUT}/refunds.csv", index=False)
c.to_csv(f"{OUT}/customers_clean.csv", index=False)
pd.DataFrame(log).to_csv(f"{OUT}/cleaning_log.csv", index=False)
print(pd.DataFrame(log).to_string(index=False))
print("\nraw rows:", n0, " clean order rows:", len(o), " status:", o.status.value_counts().to_dict())
