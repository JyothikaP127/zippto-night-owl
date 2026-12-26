"""Step 5: build report/Zippto_Night_Owl_Report.pdf (CFO memo on page 1) from outputs/*.json so numbers match the queries."""
import json
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether)
from config import ROOT, OUT_DIR

A = json.loads((OUT_DIR / "answers.json").read_text())
X = json.loads((OUT_DIR / "extended_results.json").read_text())
E, U, B = X["experiment"], X["unit_economics"], X["bonus"]
ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=15, spaceAfter=4, spaceBefore=0)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=11.5, spaceAfter=3, spaceBefore=8)
P = ParagraphStyle("p", parent=ss["BodyText"], fontSize=9, leading=11.5, spaceAfter=3)
S = ParagraphStyle("s", parent=P, fontSize=7.5, leading=9)
BL = ParagraphStyle("bl", parent=P, leftIndent=10, bulletIndent=0)
f2 = lambda v: f"{v:,.2f}"
f0 = lambda v: f"{v:,.0f}"

def tbl(rows, widths=None, fs=7.5, header=True):
    rows = [[Paragraph(str(c), ParagraphStyle("c", parent=S, fontSize=fs, leading=fs + 2)) for c in r] for r in rows]
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    st = [("GRID", (0, 0), (-1, -1), .25, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
          ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]
    if header:
        st.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7")))
    t.setStyle(TableStyle(st))
    return t

def img(name, w):
    from PIL import Image as PI
    p = OUT_DIR / "charts" / name
    iw, ih = PI.open(p).size
    return Image(str(p), width=w, height=w * ih / iw)

q = {k: v for k, v in A.items()}
net = {r["city"]: r["net_gmv"] for r in q["q02_net_gmv_by_city"]}
night_cm = {r["period"]: r["cm_per_order"] for r in q["q06_contribution_margin"]}
fr, fq, fv = E["frequency"], E["conversion"], E["margin_per_night_order"]
wk = E["weekly"]
byc = {r["city"]: r for r in q["q07_city_night_cm"]}

# ---- scenario: stop waiver (control-like margin + volume), Hyd/Gur 4->2 stores, demand retained
vol_factor = E["frequency"]["control"] / ((E["frequency"]["control"] + E["frequency"]["free"]) / 2)
vm_c = U["night_var_margin_control"]
scen = []
for c, r in byc.items():
    stores = 2 if c in ("Hyderabad", "Gurugram") else 4
    orders = r["orders"] * vol_factor
    cost = stores * 56 * 2300
    scen.append((c, stores, orders, orders * vm_c - cost))
scen_total = sum(s[3] for s in scen)
cur_total = sum((r["var_margin_per_order"] * r["orders"] - r["store_cost"]) for r in byc.values())

doc = SimpleDocTemplate(str(ROOT / "report" / "Zippto_Night_Owl_Report.pdf"), pagesize=A4,
                        leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.3 * cm, bottomMargin=1.2 * cm,
                        title="Zippto Night Owl: analysis report and CFO memo")
W = A4[0] - 3.2 * cm
s = []

# ===================== PAGE 1: CFO MEMO =====================
s += [Paragraph("M6 - CFO memo: Zippto Night Owl (midnight-4 AM delivery)", H1),
      Paragraph("<b>To:</b> CFO &nbsp; <b>Re:</b> Should nights continue, and should the free-delivery waiver scale? &nbsp; <b>Data:</b> 16 weeks of orders; launch 28 Sep (weeks 9-16)", S),
      Paragraph("Decision", H2),
      Paragraph(f"<b>I agree with the CFO: nights lose money today, and free delivery makes it worse. I would not scale the waiver. My recommendation is to end it now, keep nights running in "
                f"Bengaluru and Mumbai, and cut Hyderabad and Gurugram from 4 to 2 night stores for a 4-week re-test.</b> The kill rule I am proposing: if night contribution "
                f"margin per order is still negative in a city after 4 weeks, we close night there. I don't see support in the data for Growth's 'habit' claim.", P),
      Paragraph("Evidence", H2),
      Paragraph(f"<b>1. Nights lose money; days are very profitable.</b> Since launch, contribution margin per order is <b>INR {f2(night_cm['night'])} at night "
                f"vs +{f2(night_cm['day'])} in the day</b> (29,343 night orders, a total loss of about INR 0.63M over 8 weeks). Night AOV is lower (INR 475 vs 575), rider cost is higher (INR 58 vs 34), "
                f"and the INR 2.06M fixed store cost (16 stores x 56 nights x INR 2,300) gets spread over only {U['night_orders_per_store_night']} orders per store-night. "
                f"To break even we would need about {U['breakeven_orders_per_store_night']} at the current mix ({U['breakeven_control_orders_per_store_night']} without the waiver). "
                f"By city, per night order: Hyderabad {f2(byc['Hyderabad']['cm_per_night_order'])}, Gurugram {f2(byc['Gurugram']['cm_per_night_order'])}, Mumbai {f2(byc['Mumbai']['cm_per_night_order'])}, Bengaluru {f2(byc['Bengaluru']['cm_per_night_order'])}.", BL),
      Paragraph(f"<b>2. Free delivery buys volume, but it is expensive and it is fading.</b> It lifted night orders per assigned user by <b>{fr['lift_pct']:.1f}%</b> "
                f"(95% CI {fr['lift_ci'][0]:.1f}% to {fr['lift_ci'][1]:.1f}%, p&lt;0.001), but all of that came from people who already ordered at night ordering more often "
                f"(conversion {fq['diff_pp']:+.2f} pp, p={fq['p']:.2f}, not significant). Margin per night order drops by INR {abs(fv['diff']):.2f} "
                f"(CI {fv['diff_ci'][0]:.1f} to {fv['diff_ci'][1]:.1f}), and per assigned user the free arm earns INR {abs(E['variable_margin_per_assigned_user']['diff']):.2f} <i>less</i> "
                f"(about INR {abs(E['incremental_night_margin_total_free_arm'])/1000:.0f}k over 8 weeks). In other words, the waiver does not pay for itself.", BL),
      Paragraph(f"<b>3. The lift looks like a novelty effect, and I found no daytime halo.</b> Weekly lift fell from {wk[0]['lift_pct']:.0f}% in week 9 to {abs(round(wk[-1]['lift_pct'])):.0f}% in week 16, "
                f"a trend of {E['weekly_lift_trend']['slope_pp_per_week']:.1f} pp per week (p={E['weekly_lift_trend']['p']:.3f}). Free-delivery customers don't order more during the day "
                f"({E['day_orders_per_user']['diff']:+.3f} orders per user, p={E['day_orders_per_user']['p']:.2f}), and night customers' day ordering did not go up after launch. "
                f"Total night orders are also drifting down: my forecast is {B['forecast_night_orders'][0]['forecast']:,.0f} to {B['forecast_night_orders'][-1]['forecast']:,.0f} per week for weeks 17-20.", BL),
      Paragraph("Expected effect of the recommendation", H2),
      Paragraph(f"If I apply the control-arm margin (INR {vm_c:.0f} per night order), keep volume at control-arm levels and run 2 stores in Hyderabad and Gurugram, night moves from "
                f"about <b>INR {cur_total/1000:,.0f}k</b> to about <b>INR {scen_total/1000:+,.0f}k</b> per 8 weeks. This is a scenario I modelled, not something I measured.", P),
      tbl([["City", "Night stores", "Orders (8 wks, est.)", "CM, INR k (est.)"]] +
          [[c, n, f0(o), f"{m/1000:+,.0f}"] for c, n, o, m in scen] + [["Total", "12", f0(sum(x[2] for x in scen)), f"{scen_total/1000:+,.0f}"]],
          [3.5 * cm, 3 * cm, 4 * cm, 4 * cm]),
      Paragraph("Risks", H2),
      Paragraph("<b>Store consolidation:</b> I am assuming demand moves to the remaining stores, but capacity and on-time performance haven't been tested. Night on-time is currently 80% vs 66.6% by day, which is a real strength and I would want to protect it. "
                "<b>Habit upside:</b> the habit could take longer than 8 weeks to show. Night customers repeat at 85.7%, so cutting service could hurt retention, and I can't rule out long-run value from this data. "
                "<b>Cost-sheet assumptions:</b> I did not deduct refunds from margin (adjusting for them makes night INR -24.36), and counting a 57th night would give -22.78. "
                "<b>Experiment limits:</b> it ran for 8 weeks, assignment was by customer, and there is a small signup-date imbalance (p=0.009; pre-launch ordering is identical, 3.41 vs 3.41).", P),
      PageBreak()]

# ===================== PAGE 2+: M3 answers =====================
s += [Paragraph("1. The 12 business questions (answer table)", H1),
      Paragraph("I define since launch as on/after 28 Sep 2026 00:00 IST and night as 00:00-04:00 IST, and all figures use delivered, cleaned orders. Every query is in <font face='Courier'>sql/</font>, and I reproduce the results in <font face='Courier'>outputs/answers.md</font>.", P)]
nc = {r["city"]: r for r in q["q02_net_gmv_by_city"]}
q3, q4, q5, q8, q9, q12 = q["q03_night_order_share"][0], q["q04_aov"], q["q05_on_time"], q["q08_night_repeat_rate"][0], q["q09_refund_rate"], q["q12_experiment"]
pv = lambda rows, key: {r["period"]: r[key] for r in rows}
rows = [["#", "Question", "Answer", "Query file"],
        [1, "Delivered orders after cleaning (16 wks)", f0(q["q01_delivered_orders"][0]["delivered_orders"]), "q01_delivered_orders.sql"],
        [2, "Net GMV by city since launch (ranked)", "; ".join(f"{r['rnk']}. {r['city']} INR {f0(r['net_gmv'])}" for r in q["q02_net_gmv_by_city"]), "q02_net_gmv_by_city.sql"],
        [3, "Night share of orders", f"{q3['night_share_pct']}% ({q3['night_orders']:,} of {q3['total_orders']:,})", "q03_night_order_share.sql"],
        [4, "AOV night / day", f"INR {pv(q4,'aov')['night']} / {pv(q4,'aov')['day']}", "q04_aov.sql"],
        [5, "On-time % night / day", f"{pv(q5,'on_time_pct')['night']}% / {pv(q5,'on_time_pct')['day']}%", "q05_on_time.sql"],
        [6, "Contribution margin per order night / day", f"INR {night_cm['night']} / {night_cm['day']}", "q06_contribution_margin.sql"],
        [7, "City with most negative night CM per order", f"{q['q07_city_night_cm'][0]['city']} (INR {q['q07_city_night_cm'][0]['cm_per_night_order']})", "q07_city_night_cm.sql"],
        [8, "Night repeat rate", f"{q8['night_repeat_rate_pct']}% ({q8['repeaters']:,} of {q8['night_customers']:,})", "q08_night_repeat_rate.sql"],
        [9, "Refund rate night / day", f"{pv(q9,'refund_rate_pct')['night']}% / {pv(q9,'refund_rate_pct')['day']}%", "q09_refund_rate.sql"],
        [10, "Duplicate order rows removed", f"{q['q10_duplicates_removed'][0]['duplicate_rows_removed']:,}", "q10_duplicates_removed.sql"],
        [11, "Raw rows with UTC timestamps", f"{q['q11_utc_rows'][0]['utc_raw_rows']:,}", "q11_utc_rows.sql"],
        [12, "Night orders per assigned user: free vs control; lift",
         f"{[r for r in q12 if r['experiment_group']=='free_delivery'][0]['night_orders_per_user']} vs {[r for r in q12 if r['experiment_group']=='control'][0]['night_orders_per_user']}; lift {q['q12_lift_pct']}%", "q12_experiment.sql"]]
s += [tbl(rows, [0.7 * cm, 6 * cm, 7.3 * cm, 3.8 * cm], fs=8),
      Paragraph("<b>Definitions I chose where the brief is silent:</b> For Q4, AOV is gross GMV of delivered orders. For Q9, I attribute a refund to the period of the original order "
                "(refund rows are stamped exactly 6 hours after the order, so if I classified them by their own timestamp, 1,473 refund rows would land in pre-launch night hours). "
                "Q10 counts all raw rows I removed when de-duplicating on order_id (3,562 orders + 123 refund rows + 17 test rows). "
                "For Q6/Q7 I use 56 nights (weeks 9-16), charge the whole store cost to night orders, and don't deduct refunds.", P)]

# ===================== M1 =====================
s += [Paragraph("2. Data quality: issues, rows affected, fix (M1)", H1)]
dq = [["Issue", "Rows affected (raw)", "Fix", "Before / after"]] + [[d["issue"], f"{d['rows_affected_raw']:,}", d["fix"], d["before_after"]] for d in X["data_quality"]]
s += [tbl(dq, [6 * cm, 2.6 * cm, 5 * cm, 4.5 * cm]),
      Spacer(1, 4),
      tbl([["Row waterfall", "Rows"]] + [[k, f"{v:,}"] for k, v in X["waterfall"].items()], [9 * cm, 3 * cm]),
      Paragraph("<b>Why UTC matters:</b> legacy_pos stamps times in UTC ('...Z') while the app stamps IST. A midnight-4 AM IST window is 18:30-22:30 UTC the day before, so if I left UTC unconverted, "
                "17,710 legacy rows would end up in the wrong bucket between night and day. I verified the +5:30 shift on duplicate pairs: the app and legacy copies of the same order only match to the second after the shift is applied.", P),
      Paragraph("<b>Other checks I ran:</b> delivered_minutes is null only for cancelled and refund rows; every refund links to a delivered order; I found no gmv anomalies other than refund and test rows; and the assignment file has no duplicate customers.", P)]

# ===================== M2 =====================
bn = {r["band"]: r for r in U["by_band"]}
s += [Paragraph("3. Unit economics (M2)", H1),
      Paragraph("I calculate net revenue as 22% x (GMV - discount) + delivery fee. From that I subtract rider cost (based on IST order hour: 58 for 00-04, 42 for 22-24 and 04-06, 34 otherwise), INR 7 packaging, and "
                "night store cost (16 night-enabled stores x 56 nights x INR 2,300 = INR 2.06M, including store-nights with no orders), which I charge to the 00-04 band.", P),
      tbl([["Hour band", "Orders", "AOV", "Net rev/order", "Rider", "Store/order", "CM/order"]] +
          [[r["band"], f"{r['orders']:,}", f0(r["gmv"]), f2(r["net_rev"]), f0(r["rider"]), f2(r["store"]), f2(r["cm_per_order"])] for r in U["by_band"]],
          [3.6 * cm, 2 * cm, 2 * cm, 2.8 * cm, 1.8 * cm, 2.4 * cm, 2.4 * cm]),
      Spacer(1, 4)]
cb = {}
for r in U["by_city_band"]:
    cb.setdefault(r["band"], {})[r["city"]] = r["cm_per_order"]
cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
s += [tbl([["CM per order by band x city"] + cities] + [[b] + [f2(cb[b][c]) for c in cities] for b in ["Night 00-04", "Early 04-07", "Morning 07-12", "Afternoon 12-17", "Evening 17-22", "Late 22-24"]],
          [5 * cm, 2.8 * cm, 2.8 * cm, 2.8 * cm, 2.8 * cm]),
      Paragraph(f"<b>Are night orders margin-positive?</b> Before fixed costs, yes (INR {U['night_var_margin_per_order']} per order); after store cost, no (INR {night_cm['night']}). "
                f"The real problem is utilisation: we get {U['night_orders_per_store_night']} orders per store-night against roughly {U['breakeven_orders_per_store_night']} needed. "
                f"I also tested sensitivities: clawing back the 22% margin on refunds gives night {U['cm_refund_adjusted_night']} / day {U['cm_refund_adjusted_day']}, and using 57 nights gives night {U['cm_night_57_nights']}. In none of these does the sign change.", P),
      img("cm_by_band.png", 11.5 * cm), img("cm_night_by_city.png", 8.5 * cm)]

# ===================== M4 =====================
ed = E
s += [Paragraph("4. Experiment readout: free delivery vs control (M4)", H1),
      Paragraph("<b>Design.</b> Each customer was assigned once (21,098 free_delivery, 20,902 control, assigned on 28 Sep). Night orders in the free group carry a delivery fee of 0, while control pays INR 25. "
                "Day fees are INR 15 for both groups, so I use day behaviour as an untreated spill-over check. My unit of analysis is the assigned customer (users with no orders count as zero).", P),
      Paragraph("<b>Randomisation checks.</b>", P),
      tbl([["Check", "Result", "Verdict"],
           ["Sample-ratio (50/50 split)", f"21,098 vs 20,902, chi-square p={ed['srm_pvalue_50_50']:.2f}", "pass"],
           ["City mix by group", f"chi-square p={ed['city_balance_chi2_p']:.2f}", "pass"],
           ["Pre-launch orders per user", f"{ed['pre_launch_orders_per_user']['free_delivery']} vs {ed['pre_launch_orders_per_user']['control']}, p={ed['pre_launch_orders_per_user']['p']:.2f}", "pass (most relevant check)"],
           ["Signup date", f"t-test p={ed['signup_date_ttest_p']:.3f}", "small shift; only 1 of 4 checks, monthly mix looks even and behaviour is balanced, so I treat it as chance"]],
          [4.5 * cm, 6.5 * cm, 6.6 * cm]),
      Spacer(1, 4)]
d, c, a, m, v, dy = ed["frequency"], ed["conversion"], ed["aov_night"], ed["margin_per_night_order"], ed["variable_margin_per_assigned_user"], ed["day_orders_per_user"]
s += [tbl([["Outcome (since launch)", "Free delivery", "Control", "Difference (95% CI)", "p"],
           ["Conversion: share with 1+ night order", f"{c['free']*100:.2f}%", f"{c['control']*100:.2f}%", f"{c['diff_pp']:+.2f} pp ({c['diff_ci_pp'][0]:.2f} to {c['diff_ci_pp'][1]:.2f})", f"{c['p']:.2f}"],
           ["Frequency: night orders per assigned user", f"{d['free']:.4f}", f"{d['control']:.4f}", f"{d['diff']:+.4f} ({d['diff_ci'][0]:.3f} to {d['diff_ci'][1]:.3f}); lift {d['lift_pct']:.1f}% ({d['lift_ci'][0]:.1f} to {d['lift_ci'][1]:.1f}, bootstrap)", "&lt;0.001"],
           ["Orders per night buyer", f"{ed['orders_per_buyer']['free']:.2f}", f"{ed['orders_per_buyer']['control']:.2f}", "intensity drives the lift", "-"],
           ["AOV of night orders (INR)", f2(a["free"]), f2(a["control"]), f"{a['diff']:+.2f} ({a['diff_ci'][0]:.1f} to {a['diff_ci'][1]:.1f})", f"{a['p']:.2f}"],
           ["Variable margin per night order (INR)", f2(m["free"]), f2(m["control"]), f"{m['diff']:+.2f} ({m['diff_ci'][0]:.1f} to {m['diff_ci'][1]:.1f})", "&lt;0.001"],
           ["Variable margin per assigned user (INR)", f2(v["free"]), f2(v["control"]), f"{v['diff']:+.2f} ({v['diff_ci'][0]:.1f} to {v['diff_ci'][1]:.1f})", "&lt;0.001"],
           ["Day orders per assigned user (spill-over)", f"{dy['free']:.3f}", f"{dy['control']:.3f}", f"{dy['diff']:+.3f} ({dy['diff_ci'][0]:.3f} to {dy['diff_ci'][1]:.3f})", f"{dy['p']:.2f}"]],
          [5.2 * cm, 2.2 * cm, 2.2 * cm, 6 * cm, 1.8 * cm]),
      Paragraph("Store cost is fixed and the same in both arms (INR 49.07 per assigned user), so the margin difference between arms comes down to the variable-margin difference. "
                "Fully loaded, per assigned user: free -21.25, control -8.77.", S),
      Paragraph(f"<b>Novelty effect.</b> Weekly lift: " + ", ".join(f"wk{w['week']} {w['lift_pct']:.0f}%" for w in wk) +
                f". The linear trend is {ed['weekly_lift_trend']['slope_pp_per_week']:.1f} pp per week (p={ed['weekly_lift_trend']['p']:.3f}); the mean of weeks 9-12 is {ed['weekly_lift_trend']['first4_mean']:.1f}% vs {ed['weekly_lift_trend']['last4_mean']:.1f}% for weeks 13-16. "
                "By week 16 the effect is statistically zero, so I think the headline +14.9% overstates the steady state.", P),
      img("experiment_weekly.png", 15 * cm),
      Paragraph("<b>Could the result be wrong?</b> (a) The headline lift is an average of an effect that is decaying, so I wouldn't extrapolate it. (b) Users in the two arms may interact (they share stores and riders), which could bias the lift in either direction. "
                "(c) 8 weeks is not long enough to show long-run habit. (d) I looked at multiple outcomes (conversion, frequency, AOV, margin, day orders); the frequency and margin results hold at p&lt;0.001, well beyond multiplicity concerns, "
                "while the conversion null is the one I would revisit with more weeks. (e) The margin results depend on the cost sheet being right.", P)]

# ===================== Bonus =====================
fc = B["forecast_night_orders"]
tn = {r["night_user"]: r for r in B["night_vs_non_night_users_day_orders_per_week"]}
dd = B["day_orders_change_night_users_vs_others"]
s += [Paragraph("5. Bonus analyses", H1),
      Paragraph(f"<b>Do night users order more during the day too?</b> I found no evidence of that. Day orders per week, before vs after launch: night users went from {tn[True]['pre_per_week']} to {tn[True]['post_per_week']}, and "
                f"non-night users from {tn[False]['pre_per_week']} to {tn[False]['post_per_week']}. The difference in change is {dd['diff_per_week']:+.4f} per week (CI {dd['ci'][0]:.4f} to {dd['ci'][1]:.4f}, p={dd['p']:.2f}). "
                f"The randomised check agrees: free-delivery users do not order more during the day (p={dy['p']:.2f}).", P),
      Paragraph("<b>4-week night demand forecast.</b> I fitted a linear trend on weekly night orders (weeks 9-16, excluding the 36 orders stamped after 22 Nov), with a 95% prediction interval: " +
                "; ".join(f"wk{x['week']}: {x['forecast']:,.0f} ({x['lo']:,.0f}-{x['hi']:,.0f})" for x in fc) +
                f". The trend is {B['forecast_slope_per_week']:.0f} orders per week. It is based on only 8 points, so I would treat it as indicative.", P),
      img("night_forecast.png", 11 * cm)]

# ===================== M7 + M5 =====================
s += [Paragraph("6. AI judgment (M7)", H1),
      Paragraph("<b>Where AI helped.</b> I used Claude Code to profile the raw files and to write the cleaning pipeline, the SQL for each question, the experiment statistics, the Streamlit dashboard and this report. That let me cover the whole brief quickly.", P),
      Paragraph("<b>How I checked it.</b> (1) The row waterfall reconciles exactly: 340,249 - 3,702 - 900 - 10,005 - 8,661 = 316,981 (asserted in code). (2) Duplicates: the pairs match to the second only after +5:30, "
                "confirming the UTC rule. (3) The dashboard's night margin total (-631,513 over 29,343 orders = -21.52) ties to the Q6 SQL. (4) Every refund row links to a delivered order. "
                "(5) Experiment numbers were cross-checked: the Q12 SQL ratio equals the Python lift.", P),
      Paragraph("<b>One place AI was wrong or needed a correction.</b> The first reading of the refund rows assumed a refund shares its order's timestamp. The check (refund time minus order time) "
                "showed every refund is stamped exactly 6 hours later, which put 1,473 refund rows into pre-launch night hours and would have mis-attributed refunds to the wrong period; "
                "refunds are therefore attributed through the linked order_id. Separately, the first randomisation check flagged signup date (p=0.009); "
                "calling this a failed randomisation would have been wrong, because pre-launch ordering is identical and the monthly mix is even, so I report it as a minor, probably chance imbalance.", P),
      Paragraph("7. Dashboard (M5) and Ask the data", H1),
      Paragraph("<b>Live dashboard:</b> https://zippto-night-owl-bmae6r2fn9utq6l4ql2jl9.streamlit.app/ (Streamlit, opens without a login). Code: <font face='Courier'>dashboard/app.py</font>.", P),
      Paragraph("KPIs: orders, GMV, AOV, margin per order, repeat rate and on-time %. Filters: city, hour band, week and experiment group, plus a since-launch / all-weeks switch. "
                "Drill-down: a city x hour heatmap with a per-city hourly view, a store-level table, and an experiment tab with weekly lift by group. "
                "Margin includes the night store cost, spread over each city-week's night orders, so the dashboard total ties to Q6 (-21.52 per night order).", P),
      Paragraph("<b>Ask the data (bonus).</b> A chat tab answers plain-English questions and shows the SQL behind each answer. The default mode needs no API key or LLM: "
                "rules parse the metric (orders, GMV, net GMV, AOV, margin, on-time %, refund rate, repeat rate, night share), the split (city, hour band, hour, week, group, store, night vs day) and filters into a single read-only SELECT. "
                "Example: 'contribution margin per order by city for night orders' returns Hyderabad -52.14 first, matching Q7. If an Anthropic API key is configured, Claude writes the SQL instead; that mode is optional and was not used for this submission. "
                "Limits: only the listed metrics are understood, and the chat ignores the sidebar filters.", P)]

(ROOT / "report").mkdir(exist_ok=True)
doc.build(s)
print("built", doc.filename)

import pymupdf
d = pymupdf.open(doc.filename)
m = pymupdf.open()
m.insert_pdf(d, from_page=0, to_page=0)
m.save(str(ROOT / "report" / "CFO_Memo_Zippto_Night_Owl.pdf"))
print("pages in report:", len(d))
