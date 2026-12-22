"""
03_experiment.py - free night delivery vs control (M4)
Unit of analysis = customer (intention-to-treat: everyone assigned counts, ordered or not).
"""
import numpy as np
import pandas as pd
from scipy import stats

RAW, CLEAN = "data_raw", "data_clean"
LAUNCH = pd.Timestamp("2026-09-28")
rng = np.random.default_rng(42)

e = pd.read_csv(f"{RAW}/experiment_assignment.csv")
c = pd.read_csv(f"{CLEAN}/customers_clean.csv", parse_dates=["signup_date"])
m = pd.read_csv(f"{CLEAN}/orders_margin.csv.gz", parse_dates=["created_ist", "date", "week_start"])
u = e.merge(c[["customer_id", "city", "signup_date"]], on="customer_id")
u["treat"] = (u.experiment_group == "free_delivery").astype(int)

# variable contribution (before fixed night store cost) is what the experiment can move
m["var_contrib"] = m.contribution + m.store_cost
pre = m[~m.post_launch]
post = m[m.post_launch]
night = post[post.is_night]
day = post[~post.is_night]


def diff_ci(a, b):
    """difference in means (a - b), Welch 95% CI and p-value"""
    d = a.mean() - b.mean()
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return d, d - 1.96 * se, d + 1.96 * se, stats.ttest_ind(a, b, equal_var=False).pvalue


def prop_ci(x1, n1, x0, n0):
    p1, p0 = x1 / n1, x0 / n0
    d = p1 - p0
    se = np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    pp = (x1 + x0) / (n1 + n0)
    z = d / np.sqrt(pp * (1 - pp) * (1 / n1 + 1 / n0))
    return p1, p0, d, d - 1.96 * se, d + 1.96 * se, 2 * (1 - stats.norm.cdf(abs(z)))


# ---------------- 1. randomisation checks -----------------------------------------------------
n1, n0 = u.treat.sum(), (1 - u.treat).sum()
chi = stats.chisquare([n1, n0])
print(f"SRM: free={n1} control={n0}  chi2 p={chi.pvalue:.3f}  (p>0.01 -> no mismatch)")
print("\nCity balance (share of group):")
ct = pd.crosstab(u.city, u.experiment_group)
print((ct / ct.sum()).round(3).to_string(), "  chi2 p=%.3f" % stats.chi2_contingency(ct)[1])
u["tenure_days"] = (LAUNCH - u.signup_date).dt.days
pre_u = pre[pre.status == "DELIVERED"].groupby("customer_id").agg(pre_orders=("order_id", "count"), pre_gmv=("gmv", "mean"))
pre_day = pre.groupby("customer_id").size().rename("pre_n")
u = u.merge(pre_u, on="customer_id", how="left")
u[["pre_orders"]] = u[["pre_orders"]].fillna(0)
for col, lab in [("tenure_days", "tenure (days)"), ("pre_orders", "pre-launch orders/user"), ("pre_gmv", "pre-launch AOV")]:
    a, b = u.loc[u.treat == 1, col].dropna(), u.loc[u.treat == 0, col].dropna()
    d, lo, hi, p = diff_ci(a, b)
    print(f"Balance {lab}: free {a.mean():.2f} vs ctrl {b.mean():.2f}  diff {d:.3f} [{lo:.3f},{hi:.3f}] p={p:.3f}")
print("Pre-launch active users:", (u.pre_orders > 0).mean().round(3))

# ---------------- 2. outcomes per assigned user (ITT) -----------------------------------------
dn = night[night.status == "DELIVERED"].groupby("customer_id").agg(
    night_orders=("order_id", "count"), night_gmv=("gmv", "sum"), night_vc=("var_contrib", "sum"))
dd = day.groupby("customer_id").agg(day_orders=("order_id", "count"), day_vc=("var_contrib", "sum"))
u = u.merge(dn, on="customer_id", how="left").merge(dd, on="customer_id", how="left")
for col in ["night_orders", "night_gmv", "night_vc", "day_orders", "day_vc"]:
    u[col] = u[col].fillna(0)
u["night_conv"] = (u.night_orders > 0).astype(int)
u["any_conv"] = ((u.night_orders + u.day_orders) > 0).astype(int)
T, C = u[u.treat == 1], u[u.treat == 0]

print("\n=== NIGHT outcomes (post-launch, per assigned user) ===")
p1, p0, d, lo, hi, p = prop_ci(T.night_conv.sum(), len(T), C.night_conv.sum(), len(C))
print(f"Conversion (>=1 night order): free {p1:.3%} vs ctrl {p0:.3%}  diff {d*100:.2f}pp [{lo*100:.2f},{hi*100:.2f}] p={p:.4g}  rel lift {d/p0:.1%}")
for col, lab in [("night_orders", "Night orders per user"), ("night_gmv", "Night GMV per user"), ("night_vc", "Night variable contribution per user (Rs)")]:
    d, lo, hi, p = diff_ci(T[col], C[col])
    print(f"{lab}: free {T[col].mean():.3f} vs ctrl {C[col].mean():.3f}  diff {d:.3f} [{lo:.3f},{hi:.3f}] p={p:.4g}")
# frequency among converters (post-treatment selection -> descriptive only)
Tc, Cc = T[T.night_conv == 1], C[C.night_conv == 1]
d, lo, hi, p = diff_ci(Tc.night_orders, Cc.night_orders)
print(f"Frequency among night users: free {Tc.night_orders.mean():.2f} vs ctrl {Cc.night_orders.mean():.2f}  diff {d:.2f} [{lo:.2f},{hi:.2f}] (selected sample)")
# AOV at order level, cluster-bootstrap by customer
no = night[night.status == "DELIVERED"].merge(u[["customer_id", "treat"]], on="customer_id")
a, b = no[no.treat == 1].gmv, no[no.treat == 0].gmv
d, lo, hi, p = diff_ci(a, b)
print(f"AOV (night orders): free {a.mean():.1f} vs ctrl {b.mean():.1f}  diff {d:.1f} [{lo:.1f},{hi:.1f}] p={p:.4g}")
print("Contribution per night ORDER excl store cost: free %.2f vs ctrl %.2f" % (
    no[no.treat == 1].var_contrib.mean(), no[no.treat == 0].var_contrib.mean()))
# winsorised check (heavy users)
cap = u.night_orders.quantile(0.99)
d, lo, hi, p = diff_ci(T.night_orders.clip(upper=cap), C.night_orders.clip(upper=cap))
print(f"Robustness: night orders/user winsorised at p99={cap:.0f}: diff {d:.3f} [{lo:.3f},{hi:.3f}] p={p:.4g}")

print("\n=== DAY outcomes (spillover) ===")
for col, lab in [("day_orders", "Day orders per user"), ("day_vc", "Day contribution per user (Rs)")]:
    d, lo, hi, p = diff_ci(T[col], C[col])
    print(f"{lab}: free {T[col].mean():.3f} vs ctrl {C[col].mean():.3f}  diff {d:.3f} [{lo:.3f},{hi:.3f}] p={p:.4g}")
p1, p0, d, lo, hi, p = prop_ci(T.any_conv.sum(), len(T), C.any_conv.sum(), len(C))
print(f"Any-order conversion: free {p1:.3%} vs ctrl {p0:.3%}  diff {d*100:.2f}pp [{lo*100:.2f},{hi*100:.2f}] p={p:.4g}")

# ---------------- 3. total economics of the free fee ----------------------------------------
tot_vc = u.groupby("treat")[["night_vc", "day_vc"]].sum()
print("\nTotal variable contribution (night+day) per assigned user: free %.2f vs ctrl %.2f" % (
    (T.night_vc.sum() + T.day_vc.sum()) / len(T), (C.night_vc.sum() + C.day_vc.sum()) / len(C)))
d, lo, hi, p = diff_ci(T.night_vc + T.day_vc, C.night_vc + C.day_vc)
print(f"  diff {d:.2f} [{lo:.2f},{hi:.2f}] p={p:.4g}")

# ---------------- 4. novelty: effect by week --------------------------------------------------
print("\n=== Weekly effect on night orders per user ===")
weeks = sorted(night.week_start.unique())
nw = night[night.status == "DELIVERED"].merge(u[["customer_id", "treat"]], on="customer_id")
rows = []
for i, w in enumerate(weeks):
    x = nw[nw.week_start == w]
    cnt = x.groupby(["customer_id", "treat"]).size().rename("n").reset_index()
    t = u[["customer_id", "treat"]].merge(cnt[["customer_id", "n"]], on="customer_id", how="left").fillna({"n": 0})
    a, b = t[t.treat == 1].n, t[t.treat == 0].n
    d, lo, hi, p = diff_ci(a, b)
    conv_t, conv_c = (a > 0).mean(), (b > 0).mean()
    rows.append(dict(week=pd.Timestamp(w).date(), wk=i + 1, free=a.mean(), ctrl=b.mean(), diff=d, lo=lo, hi=hi,
                     conv_free=conv_t, conv_ctrl=conv_c, rel_lift=d / b.mean()))
wk = pd.DataFrame(rows)
print(wk.round(4).to_string(index=False))
full = wk[wk.wk.between(1, 8)]
slope = stats.linregress(full.wk, full["diff"])
print(f"Trend in weekly diff (weeks 1-8): slope {slope.slope:.5f}/wk, p={slope.pvalue:.3f}")
slope2 = stats.linregress(full.wk, full.rel_lift)
print(f"Trend in relative lift: slope {slope2.slope:.4f}/wk, p={slope2.pvalue:.3f}")

wk.to_csv(f"{CLEAN}/experiment_weekly.csv", index=False)
u.to_csv(f"{CLEAN}/experiment_users.csv.gz", index=False)
