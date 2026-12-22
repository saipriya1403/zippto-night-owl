"""
02_unit_economics.py - contribution margin per delivered order (M2)

GMV
 - discount
 - refunded GMV                       -> goods value actually kept
 x 22% gross margin on goods          -> goods margin
 + delivery fee (as recorded; free-delivery group = 0, so the waiver is already in here)
 = net revenue
 - rider cost (by hour of order, cost_rider_by_hour.csv)
 - packaging (Rs 7)
 - night store cost (Rs 2,300 per night-enabled store per night since launch,
   spread over that store-night's delivered orders)
 = contribution margin
"""
import json
import pandas as pd

RAW, CLEAN = "data_raw", "data_clean"
cost = json.load(open(f"{RAW}/cost_sheet.json"))
rider = pd.read_csv(f"{RAW}/cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
stores = pd.read_csv(f"{RAW}/stores.csv")
LAUNCH = pd.Timestamp("2026-09-28")

o = pd.read_csv(f"{CLEAN}/orders_clean.csv.gz", parse_dates=["created_ist", "date", "week_start"])
d = o[o.status == "DELIVERED"].copy()

# ---- revenue ----------------------------------------------------------------------
d["net_goods"] = d.gmv - d.discount - d.refund_gmv
d["goods_margin"] = cost["gross_margin_on_goods"] * d.net_goods
d["net_revenue"] = d.goods_margin + d.delivery_fee

# ---- costs ------------------------------------------------------------------------
d["rider_cost"] = d.hour.map(rider)
d["packaging_cost"] = cost["packaging_cost_per_order"]

d = d.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
night_post = d.is_night & d.post_launch & d.night_enabled
grp = d[night_post].groupby(["store_id", "date"]).order_id.transform("count")
d["store_cost"] = 0.0
d.loc[night_post, "store_cost"] = cost["night_store_cost_per_store_per_night_inr"] / grp

# store-nights with zero delivered orders still cost money -> kept as unallocated cost
nights = pd.date_range(LAUNCH, d.date.max().normalize(), freq="D")
n_enabled = int(stores.night_enabled.sum())
total_store_cost = n_enabled * len(nights) * cost["night_store_cost_per_store_per_night_inr"]
allocated = d.store_cost.sum()
unallocated = total_store_cost - allocated

d["contribution"] = d.net_revenue - d.rider_cost - d.packaging_cost - d.store_cost
d.to_csv(f"{CLEAN}/orders_margin.csv.gz", index=False)

cols = ["gmv", "discount", "refund_gmv", "goods_margin", "delivery_fee", "net_revenue",
        "rider_cost", "packaging_cost", "store_cost", "contribution"]


def summarise(df, by):
    g = df.groupby(by).agg(orders=("order_id", "count"), **{c: (c, "mean") for c in cols})
    return g.round(2)


post = d[d.post_launch]
print("store nights:", len(nights), " enabled stores:", n_enabled,
      " total night store cost:", total_store_cost, " allocated:", round(allocated), " unallocated:", round(unallocated))
print("\n== Post-launch, by hour band (per-order averages, Rs) ==")
print(summarise(post, "hour_band").to_string())
print("\n== Post-launch NIGHT by city ==")
print(summarise(post[post.is_night], "city").to_string())
print("\n== Post-launch by city x hour band: contribution/order ==")
print(post.pivot_table(index="city", columns="hour_band", values="contribution", aggfunc="mean").round(2).to_string())
print("\n== Pre-launch night (no store cost) ==")
print(summarise(d[d.is_night & ~d.post_launch], "hour_band").to_string())

n = post[post.is_night]
tot_contrib = n.contribution.sum() - unallocated
print(f"\nNight total contribution (post-launch): allocated {n.contribution.sum():,.0f}; "
      f"after unallocated store cost {tot_contrib:,.0f}; per order {tot_contrib / len(n):.2f}")
print("night orders from non-night-enabled stores (post-launch):", int((n.night_enabled == False).sum()))
print("refund_gmv / gmv on refunded orders:", (d.loc[d.refund_gmv > 0, "refund_gmv"] / d.loc[d.refund_gmv > 0, "gmv"]).describe().round(2).to_dict())
