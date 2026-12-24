"""Zippto Night Owl - dashboard (M5). Run: streamlit run app.py"""
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")

COLS = ["order_id", "customer_id", "store_id", "city", "hour", "hour_band", "week_start", "date", "gmv",
        "discount", "refund_gmv", "delivery_fee", "net_revenue", "rider_cost", "packaging_cost", "store_cost",
        "contribution", "on_time", "post_launch"]


@st.cache_data
def load():
    d = pd.read_csv("data_clean/orders_margin.csv.gz", usecols=COLS, parse_dates=["week_start", "date"])
    g = pd.read_csv("data_clean/experiment_users.csv.gz", usecols=["customer_id", "experiment_group"])
    d = d.merge(g, on="customer_id", how="left")
    d["experiment_group"] = d.experiment_group.fillna("unassigned")
    d["week"] = d.week_start.dt.strftime("%Y-%m-%d")
    return d, pd.read_csv("data_clean/experiment_weekly.csv")


df, wk = load()

# ---------------- sidebar filters ------------------------------------------------------------
st.sidebar.header("Filters")
cities = st.sidebar.multiselect("City", sorted(df.city.unique()), default=sorted(df.city.unique()))
bands = st.sidebar.multiselect("Hour band", ["Night 00-04", "Morning 04-12", "Afternoon 12-18", "Evening 18-24"],
                               default=["Night 00-04", "Morning 04-12", "Afternoon 12-18", "Evening 18-24"])
weeks = sorted(df.week.unique())
w0, w1 = st.sidebar.select_slider("Week (start date)", options=weeks, value=(weeks[0], weeks[-1]))
groups = st.sidebar.multiselect("Experiment group", sorted(df.experiment_group.unique()),
                                default=sorted(df.experiment_group.unique()))
st.sidebar.caption("Orders = delivered orders, times in IST. Experiment started 28 Sep 2026; "
                   "pre-launch weeks have no night service.")

f = df[df.city.isin(cities) & df.hour_band.isin(bands) & df.week.between(w0, w1) & df.experiment_group.isin(groups)]


def kpis(x):
    n = len(x)
    if n == 0:
        return dict(orders=0, gmv=0, aov=0, cm=0, repeat=0, ontime=0)
    per_cust = x.groupby("customer_id").size()
    return dict(orders=n, gmv=x.gmv.sum(), aov=x.gmv.mean(), cm=x.contribution.mean(),
                repeat=(per_cust >= 2).mean(), ontime=x.on_time.mean())


k = kpis(f)
st.title("Zippto Night Owl: are late-night orders making money?")
c = st.columns(6)
c[0].metric("Orders", f"{k['orders']:,}")
c[1].metric("GMV (Rs)", f"{k['gmv']:,.0f}")
c[2].metric("AOV (Rs)", f"{k['aov']:,.0f}")
c[3].metric("Margin / order (Rs)", f"{k['cm']:,.2f}")
c[4].metric("Repeat rate", f"{k['repeat']:.1%}")
c[5].metric("On-time %", f"{k['ontime']:.1%}")
st.caption("Repeat rate = share of customers in the filter with 2 or more delivered orders. "
           "Margin = net revenue (22% of GMV after discount and refunds + delivery fee) minus rider, packaging "
           "and allocated night-store cost.")

t1, t2, t3, t4 = st.tabs(["Trend", "City x hour band", "Store drill-down", "Experiment"])

with t1:
    wkly = f.groupby("week").agg(orders=("order_id", "count"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
                                 margin_per_order=("contribution", "mean"), ontime=("on_time", "mean"))
    a, b = st.columns(2)
    a.subheader("Orders per week")
    a.bar_chart(wkly.orders)
    b.subheader("Margin per order (Rs)")
    b.line_chart(wkly.margin_per_order)
    st.subheader("By hour band")
    hb = f.groupby("hour_band").agg(orders=("order_id", "count"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
                                    margin_per_order=("contribution", "mean"), on_time=("on_time", "mean")).round(3)
    st.dataframe(hb)
    st.subheader("Margin waterfall per order (Rs, current filter)")
    if len(f):
        wf = pd.Series({"Goods margin (22%)": f.net_revenue.mean() - f.delivery_fee.mean(),
                        "+ Delivery fee": f.delivery_fee.mean(), "= Net revenue": f.net_revenue.mean(),
                        "- Rider": -f.rider_cost.mean(), "- Packaging": -f.packaging_cost.mean(),
                        "- Night store cost": -f.store_cost.mean(), "= Contribution": f.contribution.mean()})
        st.dataframe(wf.round(2).rename("Rs per order"))

with t2:
    st.subheader("Margin per order (Rs): city x hour band")
    pv = f.pivot_table(index="city", columns="hour_band", values="contribution", aggfunc="mean").round(2)
    st.dataframe(pv)
    st.subheader("Orders: city x hour band")
    st.dataframe(f.pivot_table(index="city", columns="hour_band", values="order_id", aggfunc="count"))

with t3:
    st.subheader("Drill into one city's stores")
    city = st.selectbox("City", sorted(f.city.unique()) if len(f) else cities)
    s = f[f.city == city].groupby("store_id").agg(orders=("order_id", "count"), gmv=("gmv", "sum"),
                                                  margin_per_order=("contribution", "mean"),
                                                  total_contribution=("contribution", "sum"),
                                                  on_time=("on_time", "mean")).round(2)
    st.dataframe(s.sort_values("total_contribution"))
    store = st.selectbox("Store", list(s.index)) if len(s) else None
    if store:
        sd = f[f.store_id == store].groupby("hour").agg(orders=("order_id", "count"),
                                                         margin_per_order=("contribution", "mean"))
        st.bar_chart(sd.orders)
        st.caption("Orders by hour of day (IST) for the selected store.")

with t4:
    st.subheader("Free night delivery vs control: weekly effect on night orders per user")
    st.caption("Weeks 1-8 since launch. Shaded band = 95% CI of the difference. Not affected by the filters.")
    w = wk.set_index("wk")[["diff", "lo", "hi"]]
    st.line_chart(w)
    st.dataframe(wk.round(4))
    st.markdown("**Reading:** the free-delivery lift fades from about +37% in week 1 to about 0% in week 8, "
                "which points to a novelty effect, not a lasting habit.")
