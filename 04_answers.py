"""
04_answers.py - the 12 business questions (M3). Each answer is produced by the SQL shown next to it.
Tables: orders (cleaned, delivered only, with margin columns), raw_orders (original file), users (experiment, per assigned user).
Night = 00:00-03:59 IST. Since launch = on/after 2026-09-28 IST (post_launch = 1).
"""
import sqlite3
import pandas as pd

con = sqlite3.connect(":memory:")
pd.read_csv("data_clean/orders_margin.csv.gz").to_sql("orders", con, index=False)
pd.read_csv("data_raw/orders.csv").to_sql("raw_orders", con, index=False)
pd.read_csv("data_clean/experiment_users.csv.gz").to_sql("users", con, index=False)

Q = {
 1: ("Delivered orders after cleaning (16 weeks)",
     "SELECT COUNT(*) AS delivered_orders FROM orders;"),
 2: ("Net GMV (GMV - refunds) by city since launch, ranked",
     "SELECT city, ROUND(SUM(gmv - refund_gmv),0) AS net_gmv FROM orders WHERE post_launch=1 GROUP BY city ORDER BY net_gmv DESC;"),
 3: ("Night share of orders since launch (%)",
     "SELECT ROUND(100.0*SUM(is_night)/COUNT(*),2) AS night_share_pct, SUM(is_night) AS night_orders, COUNT(*) AS all_orders FROM orders WHERE post_launch=1;"),
 4: ("AOV (GMV) night vs day since launch",
     "SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS period, ROUND(AVG(gmv),2) AS aov FROM orders WHERE post_launch=1 GROUP BY is_night;"),
 5: ("On-time % night vs day since launch",
     "SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS period, ROUND(100.0*AVG(on_time),2) AS on_time_pct FROM orders WHERE post_launch=1 GROUP BY is_night;"),
 6: ("Contribution margin per order night vs day since launch",
     "SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS period, ROUND(AVG(contribution),2) AS contribution_per_order, COUNT(*) AS orders FROM orders WHERE post_launch=1 GROUP BY is_night;"),
 "6b": ("Check: night store cost allocated vs total (16 stores x 56 nights x Rs 2,300) and store-nights with orders (of 896)",
        "SELECT ROUND(SUM(store_cost),0) AS allocated, 16*56*2300 AS total, (SELECT COUNT(*) FROM (SELECT DISTINCT store_id, date FROM orders WHERE post_launch=1 AND is_night=1 AND store_cost>0)) AS store_nights_with_orders FROM orders WHERE post_launch=1;"),
 7: ("Most negative night contribution per order by city",
     "SELECT city, ROUND(AVG(contribution),2) AS night_contribution_per_order FROM orders WHERE post_launch=1 AND is_night=1 GROUP BY city ORDER BY 2 ASC;"),
 8: ("Night repeat rate: % of customers with >=1 night order (since launch) who placed >=2",
     "SELECT ROUND(100.0*SUM(n>=2)/COUNT(*),2) AS repeat_pct, COUNT(*) AS night_customers FROM (SELECT customer_id, COUNT(*) n FROM orders WHERE post_launch=1 AND is_night=1 GROUP BY customer_id);"),
 9: ("Refund rate (refunded GMV / GMV) night vs day since launch",
     "SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS period, ROUND(100.0*SUM(refund_gmv)/SUM(gmv),2) AS refund_rate_pct FROM orders WHERE post_launch=1 GROUP BY is_night;"),
 10: ("Duplicate rows removed (raw rows minus distinct order_id; and excluding test orders)",
      "SELECT COUNT(*)-COUNT(DISTINCT order_id) AS duplicate_rows_raw, (SELECT COUNT(*)-COUNT(DISTINCT order_id) FROM raw_orders WHERE is_test NOT IN (1,'True','true')) AS duplicate_rows_real_orders FROM raw_orders;"),
 11: ("Raw rows stamped in UTC (created_at ends with Z) and legacy_pos rows",
      "SELECT SUM(created_at LIKE '%Z') AS utc_rows, SUM(source_system='legacy_pos') AS legacy_pos_rows, COUNT(*) AS raw_rows FROM raw_orders;"),
 12: ("Night orders per assigned user since launch, by group, and % lift",
      "SELECT experiment_group, COUNT(*) AS users, ROUND(AVG(night_orders),4) AS night_orders_per_user, SUM(night_orders) AS night_orders FROM users GROUP BY experiment_group;"),
}

rows = []
for k, (title, sql) in Q.items():
    r = pd.read_sql(sql, con)
    print(f"\nQ{k}. {title}\n{sql}\n{r.to_string(index=False)}")
    rows.append(dict(q=k, question=title, query=sql, answer=r.to_csv(index=False).strip().replace("\n", " | ")))

u = pd.read_sql("SELECT experiment_group, AVG(night_orders) m FROM users GROUP BY 1", con).set_index("experiment_group").m
print(f"\nQ12 lift: {u['free_delivery'] / u['control'] - 1:.2%}")
pd.DataFrame(rows).to_csv("data_clean/answers_12_questions.csv", index=False)
