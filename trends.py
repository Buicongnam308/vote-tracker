#!/usr/bin/env python3
"""Phan tich toc do vote Nam vs doi thu chinh (hang 2 / nguoi gan nhat).

Chi doc lai lich su da co (khong quet them). collect.py goi analysis_block();
ket qua nam trong key "analysis" -> thuoc PRIVATE_KEYS, khong bao gio ra trang cong khai.

Chay thu:  python trends.py   -> in JSON phan tich bang Male Icon
"""
import bisect
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=7))
H = 3600
DAY = 86400
GAP_EST = 1800      # 2 lan do cach nhau > 30 phut -> so lieu gio do la uoc tinh (noi suy)
BASE_DAYS = 3       # so ngay gan nhat lam co so du phong
PROFILE_DAYS = 7    # so ngay de tinh gio cao diem


def _ts(s):
    return datetime.fromisoformat(s).timestamp()


class Line:
    """Chuoi (ts, vote) cua 1 thi sinh, noi suy tuyen tinh giua 2 lan do."""

    def __init__(self, series):
        self.t = [t for t, _ in series]
        self.v = [v for _, v in series]

    def at(self, t):
        i = bisect.bisect_left(self.t, t)
        if i <= 0:
            return self.v[0]
        if i >= len(self.t):
            return self.v[-1]
        t0, t1, v0, v1 = self.t[i - 1], self.t[i], self.v[i - 1], self.v[i]
        return v0 + (v1 - v0) * (t - t0) / (t1 - t0)

    def gain(self, a, b):
        return self.at(b) - self.at(a)

    def covers(self, a):
        return bool(self.t) and self.t[0] <= a

    def max_gap(self, a, b):
        i = max(0, bisect.bisect_left(self.t, a) - 1)
        j = min(len(self.t) - 1, bisect.bisect_right(self.t, b))
        return max((self.t[k + 1] - self.t[k] for k in range(i, j)), default=0)


def make_mult(boosts):
    bs = [(_ts(a), _ts(b), k) for a, b, k in boosts]

    def mult(t):
        for a, b, k in bs:
            if a <= t < b:
                return k
        return 1
    return mult


def x1_gain(line, a, b, mult):
    """Vote tang trong [a,b) quy ve x1 (chia he so tung khuc 5 phut)."""
    tot, t = 0.0, a
    while t < b:
        t2 = min(t + 300, b)
        tot += line.gain(t, t2) / mult((t + t2) / 2)
        t = t2
    return tot


def analysis_block(series_me, series_rv, me, rival, now, deadline, boosts, safe_gap, gap_boost=None):
    B, C = Line(series_me), Line(series_rv)
    mult = make_mult(boosts)
    last = min(B.t[-1], C.t[-1])
    cur_b, cur_c = B.at(last), C.at(last)
    out = {"me": me, "rival": rival, "at": last, "lead": cur_b - cur_c,
           "mult_now": mult(now), "safe_gap": safe_gap}

    # ---- 1. Trend nhieu khung
    trend = []
    for label, hrs in (("25 phút", 25 / 60), ("1 giờ", 1), ("3 giờ", 3), ("5 giờ", 5), ("12 giờ", 12), ("24 giờ", 24)):
        a = last - hrs * H
        if not (B.covers(a) and C.covers(a)):
            trend.append({"label": label, "b": None, "c": None})
            continue
        trend.append({"label": label, "b": B.gain(a, last) / hrs, "c": C.gain(a, last) / hrs})
    out["trend"] = trend

    # ---- 2. Bang tung gio (gio tron), 48 gio gan nhat (trang hien 24, bam xem them)
    end = datetime.fromtimestamp(last, TZ).replace(minute=0, second=0, microsecond=0).timestamp()
    hourly = []
    for k in range(48, 0, -1):
        a = end - k * H
        if not (B.covers(a) and C.covers(a)):
            continue
        hourly.append({"t": a, "b": B.gain(a, a + H), "c": C.gain(a, a + H), "mult": mult(a + H / 2),
                       "est": max(B.max_gap(a, a + H), C.max_gap(a, a + H)) > GAP_EST})
    out["hourly"] = hourly

    # ---- 3. Gio cao diem 2 nha (trung binh theo gio trong ngay, quy ve x1)
    day0 = datetime.fromtimestamp(last, TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    prof_b, prof_c, nd = [0.0] * 24, [0.0] * 24, 0
    for d in range(1, PROFILE_DAYS + 1):
        s = day0 - d * DAY
        if not (B.covers(s) and C.covers(s)):
            break
        nd += 1
        for h in range(24):
            prof_b[h] += x1_gain(B, s + h * H, s + (h + 1) * H, mult)
            prof_c[h] += x1_gain(C, s + h * H, s + (h + 1) * H, mult)
    if nd:
        prof_b = [x / nd for x in prof_b]
        prof_c = [x / nd for x in prof_c]
        order_c = sorted(range(24), key=lambda h: -prof_c[h])
        med_c = sorted(prof_c)[12]
        # gio noi: Cheng thap (<= trung vi), uu tien gio Nam van con nguoi vote (de keu goi duoc)
        widen = sorted((h for h in range(24) if prof_c[h] <= med_c), key=lambda h: (prof_c[h] - prof_b[h]))[:4]
        out["profile"] = {"days": nd, "b": prof_b, "c": prof_c,
                          "rival_peak": sorted(order_c[:3]), "widen": sorted(widen),
                          "block": sorted(h for h in order_c[:3] if prof_c[h] > prof_b[h] * 0.5)}

    # ---- co so du phong: toc do x1 theo gio trong ngay cua BASE_DAYS ngay gan nhat
    base = []
    for d in range(1, BASE_DAYS + 1):
        s = day0 - d * DAY
        if not (B.covers(s) and C.covers(s)):
            break
        base.append([(x1_gain(B, s + h * H, s + (h + 1) * H, mult), x1_gain(C, s + h * H, s + (h + 1) * H, mult))
                     for h in range(24)])
    if not base:
        return out

    def rate_at(t, who, how):
        h = datetime.fromtimestamp(t, TZ).hour
        vs = [day[h][who] for day in base]
        return {"lo": min(vs), "mid": sum(vs) / len(vs), "hi": max(vs)}[how]

    # ---- 4. Du phong tung khung 3 gio den 23:59 hom nay
    midnight = day0 + DAY - 60
    proj, cb, cc, t = [], cur_b, cur_c, last
    while t < midnight:
        t2 = min(t + 3 * H, midnight)
        gb = gc = 0.0
        x = t
        while x < t2:
            x2 = min(x + 300, t2)
            k, fr = mult((x + x2) / 2), (x2 - x) / H
            gb += rate_at(x, 0, "mid") * k * fr
            gc += rate_at(x, 1, "mid") * k * fr
            x = x2
        cb, cc = cb + gb, cc + gc
        hrs = (t2 - t) / H
        proj.append({"t0": t, "t1": t2, "b": gb / hrs, "c": gc / hrs, "cb": cb, "cc": cc,
                     "mult": max(mult(t + 1), mult(t2 - 1))})
        t = t2
    out["proj"] = proj

    # ---- 5. Du phong theo ngay den han chot, 4 kich ban
    if deadline and deadline > last:
        # kich ban "doi thu bao nhu ngay x2": muc x1 cao nhat 1 ngay cua doi thu trong cac ngay co khung x
        surge = None
        for d in range(1, 30):
            s = day0 - d * DAY
            if not C.covers(s):
                break
            if any(mult(s + h * H + 1) > 1 for h in range(24)):
                g = x1_gain(C, s, s + DAY, mult)
                surge = g if surge is None else max(surge, g)
        scen = {}
        for how in ("lo", "mid", "hi", "surge"):
            if how == "surge" and not surge:
                continue
            rows, cb, cc, t, key, db, dc, mx = [], cur_b, cur_c, last, None, 0.0, 0.0, 1
            while t < deadline:
                t2 = min(t + 300, deadline)
                k, fr = mult((t + t2) / 2), (t2 - t) / H
                gb = rate_at(t, 0, "mid" if how == "surge" else how) * k * fr
                gc = (surge / 24 if how == "surge" else rate_at(t, 1, how)) * k * fr
                d = datetime.fromtimestamp(t, TZ).strftime("%d/%m")
                if d != key:
                    if key:
                        rows.append({"day": key, "b": db, "c": dc, "lead": cb - cc, "mult": mx})
                    key, db, dc, mx = d, 0.0, 0.0, 1
                db, dc, cb, cc, mx, t = db + gb, dc + gc, cb + gb, cc + gc, max(mx, k), t2
            rows.append({"day": key, "b": db, "c": dc, "lead": cb - cc, "mult": mx})
            scen[how] = rows
        out["daily"] = scen
        out["surge_per_day"] = surge

        # ---- 6. KPI
        hl = (deadline - last) / H
        peak = 0.0
        t = last - BASE_DAYS * DAY
        while t + H <= last:
            peak = max(peak, B.gain(t, t + H))
            t += 300
        b24 = trend[5]["b"] or 0
        c24 = trend[5]["c"] or 0
        # cu nap 1 gio manh nhat cua doi thu tu truoc toi nay (so that, da gom ca ngay x2)
        shock, t = 0.0, C.t[0]
        while t + H <= last:
            shock = max(shock, C.gain(t, t + H))
            t += 300
        out["kpi"] = {"hours_left": hl, "peak_me": peak, "b24": b24, "c24": c24, "rival_shock": shock,
                      "rival_need": max(0, (cur_b - cur_c - safe_gap) / hl + b24) if hl > 0 else None}

        # ---- 7. Rate an toan cho Nam: vote/h toi thieu de luc chot van hon doi thu >= nguong
        def rival_gain(how, extra_x2_last=0):
            g, t = 0.0, last
            while t < deadline:
                t2 = min(t + 300, deadline)
                k = mult((t + t2) / 2)
                in_x2 = extra_x2_last and t >= deadline - extra_x2_last * H
                if in_x2:
                    k = max(k, 2)
                storm = how == "surge" or (how == "storm_in_x2" and in_x2)
                per_h = (surge / 24) if storm else rate_at(t, 1, "mid")
                g += per_h * k * (t2 - t) / H
                t = t2
            return g
        my_mid = sum(r["b"] for r in scen["mid"])
        gb = gap_boost or safe_gap
        cases = [("normal", f"{rival} giữ nhịp 3 ngày qua", rival_gain("mid"), safe_gap)]
        if surge:
            cases.append(("surge", f"{rival} bão như ngày x2 suốt tới chốt", rival_gain("surge"), safe_gap))
            cases.append(("x2end", f"BTC mở x2 24 giờ cuối, {rival} bão trong khung đó", rival_gain("storm_in_x2", 24), gb))
            cases.append(("worst", f"Xấu nhất: {rival} bão suốt + x2 24 giờ cuối", rival_gain("surge", 24), gb))
        safe = []
        for key, label, cg, thr in cases:
            need = max(0.0, cg + thr - (cur_b - cur_c))
            safe.append({"key": key, "label": label, "rival_gain": cg, "threshold": thr,
                         "need": need, "rate": need / hl if hl > 0 else None, "per_day": need / hl * 24 if hl > 0 else None,
                         "ok": my_mid >= need})
        # ---- 8. KPI theo ngay cho Nam den moc 24 gio truoc chot (de ngay cuoi chi can giu)
        plan = None
        cp = deadline - 24 * H
        if surge and cp > last:
            def gain_until(fn, a, b):
                g, t = 0.0, a
                while t < b:
                    t2 = min(t + 300, b)
                    g += fn(t) * mult((t + t2) / 2) * (t2 - t) / H
                    t = t2
                return g
            me_last = gain_until(lambda t: rate_at(t, 0, "mid"), cp, deadline)       # Nam ngay cuoi: nhip thuong, khong tinh x2
            rv_last = surge * 2                                                     # doi thu ngay cuoi: bao x2
            lead_cp = gb + rv_last - me_last                                        # khoang cach can co luc cp
            plan = {"checkpoint": cp, "lead_cp": lead_cp, "rival_last": rv_last, "me_last": me_last, "levels": []}
            for key, label, rv_fn in (("keep", f"Mức giữ ({rival} nhịp thường tới lúc đó)", lambda t: rate_at(t, 1, "mid")),
                                      ("guard", f"Mức phòng thủ ({rival} bão suốt tới lúc đó)", lambda t: surge / 24)):
                rv_g = gain_until(rv_fn, last, cp)
                need = max(0.0, lead_cp - (cur_b - cur_c - rv_g))
                per_h = need / ((cp - last) / H)
                rows, t, cb, cc, k0, db = [], last, cur_b, cur_c, None, 0.0
                while t < cp:
                    t2 = min(t + 300, cp)
                    fr = (t2 - t) / H
                    gbv = per_h * fr
                    cb += gbv
                    cc += rv_fn(t) * mult((t + t2) / 2) * fr
                    d = datetime.fromtimestamp(t, TZ).strftime("%d/%m")
                    if d != k0:
                        if k0:
                            rows.append({"day": k0, "target": db, "lead": cb_prev - cc_prev})
                        k0, db = d, 0.0
                    db += gbv
                    cb_prev, cc_prev = cb, cc
                    t = t2
                rows.append({"day": k0, "target": db, "lead": cb - cc})
                plan["levels"].append({"key": key, "label": label, "rival_gain": rv_g, "need": need,
                                       "per_hour": per_h, "per_day": per_h * 24, "rows": rows,
                                       "ok": base_me_per_h(base) >= per_h})
        if plan:
            plan["my_per_day"] = base_me_per_h(base) * 24
        out["plan"] = plan
        out["safe"] = {"cases": safe, "my_mid": my_mid, "my_rate": my_mid / hl if hl > 0 else None,
                       "shock_ok": cur_b - cur_c - shock >= safe_gap}
    return out


def base_me_per_h(base):
    return sum(sum(h[0] for h in day) for day in base) / len(base) / 24


def rounded(o):
    """Lam tron so de data.json gon (vote -> so nguyen, gio -> 1 so le)."""
    if isinstance(o, float):
        return round(o) if abs(o) >= 10 else round(o, 1)
    if isinstance(o, dict):
        return {k: rounded(v) for k, v in o.items()}
    if isinstance(o, list):
        return [rounded(v) for v in o]
    return o


if __name__ == "__main__":
    import json
    import time
    import collect
    b = collect.CONFIG["boards"][0]
    snaps = collect.load_history(b["id"])
    r = collect.compute(b, snaps, time.time())
    print(json.dumps(r.get("analysis"), ensure_ascii=False, indent=1)[:4000])
