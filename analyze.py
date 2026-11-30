#!/usr/bin/env python3
"""Uoc tinh doi thu nap tien vote: tach tung buoc nhay giua 2 lan do thanh cac goi.

Dung chung voi collect.py (goi spend_report) va chay doc lap:
    python analyze.py            -> in bao cao bang Male Icon
"""
import json
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=7))

# Mac dinh = goi Male Icon. collect.py truyen goi/khung x2 lay tu config.json ("packages", "boosts").
PACKAGES = [(11000, 3_000_000), (3500, 1_000_000), (1550, 500_000), (600, 200_000),
            (300, 100_000), (150, 50_000), (50, 20_000), (20, 10_000)]
BOOSTS = [("2026-11-26T20:00:00+07:00", "2026-11-27T20:00:00+07:00", 2)]
MIN_PACK = 150   # buoc nhay (sau khi tru vote le) nho hon 150*he so -> coi la vote le/free


def multiplier(ts, boosts=None):
    for a, b, k in (BOOSTS if boosts is None else boosts):
        if datetime.fromisoformat(a).timestamp() <= ts < datetime.fromisoformat(b).timestamp():
            return k
    return 1


def decompose(amount, mult, packages=None):
    """Tach `amount` vote thanh goi (tham lam, uu tien goi lon; cho phep sai so do vote le).
    Tra ve ([(goi_vote, so_luong)], tien, phan_du)."""
    picks, money, rest = [], 0, amount
    for v, price in sorted(packages or PACKAGES, reverse=True):
        size = v * mult
        if size < MIN_PACK * mult:
            break
        # cho phep thieu toi 3% (vote le cua nguoi khac roi vao cung luot do lam lech)
        n = int((rest + size * 0.03) // size)
        if n > 0:
            picks.append((v, n))
            money += n * price
            rest -= n * size
    return picks, money, rest


def series(history_path, board, name):
    out = []
    for line in Path(history_path).read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("board") != board:
            continue
        v = dict(d["rows"]).get(name)
        if v is not None:
            out.append((d["ts"], v))
    out.sort()
    return out


def spend_report(s, packages=None, boosts=None):
    """s = [(ts, vote)] -> dict tong hop + danh sach cac dot nap."""
    if len(s) < 3:
        return None
    steps = [(a[0], b[0], b[1] - a[1]) for a, b in zip(s, s[1:])]
    # toc do vote le "nen": trung vi vote/phut cua cac luot do binh thuong
    per_min = [d / max(1, (t1 - t0) / 60) for t0, t1, d in steps if t1 - t0 <= 900]
    base = statistics.median(per_min) if per_min else 0
    bursts, total_money, gap_votes = [], 0, 0
    for t0, t1, d in steps:
        mins = (t1 - t0) / 60
        # khung x2 lay theo dau luot do (neu luot do vat qua moc ket thuc thi van tinh x2)
        k = max(multiplier(t0, boosts), multiplier(t1, boosts))
        extra = d - base * mins
        if mins > 30:          # mat du lieu: khong biet la 1 dot hay nhieu dot
            if extra >= MIN_PACK * k:
                picks, money, rest = decompose(extra, k, packages)
                bursts.append({"t0": t0, "t1": t1, "votes": d, "mult": k, "picks": picks,
                               "money": money, "gap": True})
                total_money += money
                gap_votes += d
            continue
        if extra < MIN_PACK * k * 0.97:
            continue
        picks, money, rest = decompose(extra, k, packages)
        if not picks:
            continue
        bursts.append({"t0": t0, "t1": t1, "votes": d, "mult": k, "picks": picks,
                       "money": money, "gap": False})
        total_money += money
    paid_votes = sum(sum(v * n for v, n in b["picks"]) * b["mult"] for b in bursts)
    hours = {}
    for b in bursts:
        h = datetime.fromtimestamp(b["t1"], TZ).hour
        hours[h] = hours.get(h, 0) + b["money"]
    return {"from": s[0][0], "to": s[-1][0], "gain": s[-1][1] - s[0][1],
            "base_per_hour": base * 60, "bursts": bursts, "money": total_money,
            "paid_votes": paid_votes, "money_by_hour": hours, "gap_votes": gap_votes}


def free_accounts(s, report, boosts=None, small=20):
    """Uoc tinh so acc vote free theo ngay (gio VN). 1 acc = 1 luot/ngay, luot free cung duoc nhan he so.
    low  = chi dem buoc tang < `small`*he so (gan nhu chac chan la free)
    high = toan bo phan khong khop goi tu 150 tro len (co the lan goi 20/50 mua le)
    -> [(ngay 'dd/mm', low, high, so_gio_co_du_lieu)]"""
    paid = {b["t1"]: sum(v * n for v, n in b["picks"]) * b["mult"] for b in report["bursts"] if not b["gap"]}
    gaps = {b["t1"] for b in report["bursts"] if b["gap"]}
    days = {}
    for (t0, v0), (t1, v1) in zip(s, s[1:]):
        day = datetime.fromtimestamp(t1, TZ).strftime("%d/%m")
        e = days.setdefault(day, [0.0, 0.0, 0.0])
        e[2] += (t1 - t0) / 3600
        if t1 - t0 > 1800 or t1 in gaps:     # mat du lieu: khong tach duoc
            continue
        k = max(multiplier(t0, boosts), multiplier(t1, boosts))
        d = max(0, (v1 - v0) - paid.get(t1, 0))
        if d < small * k:
            e[0] += d / k
        e[1] += d / k
    return [(d, round(a), round(b), round(h, 1)) for d, (a, b, h) in days.items()]


def fmt_t(ts):
    return datetime.fromtimestamp(ts, TZ).strftime("%d/%m %H:%M")


def main():
    import sys
    hist = Path(__file__).resolve().parent / "data" / "history.jsonl"
    name = sys.argv[1] if len(sys.argv) > 1 else "Cheng"
    r = spend_report(series(hist, "maleicon", name))
    print(f"{name}: {fmt_t(r['from'])} -> {fmt_t(r['to'])}, tang {r['gain']:,} vote")
    print(f"vote le nen ~{r['base_per_hour']:.0f}/gio")
    for b in r["bursts"]:
        p = " + ".join(f"{n}x{v:,}" for v, n in b["picks"])
        tag = " (MAT DU LIEU, gop nhieu dot?)" if b["gap"] else ""
        print(f"  {fmt_t(b['t0'])}->{fmt_t(b['t1'])}  +{b['votes']:>6,}  x{b['mult']}  {p:<22} {b['money']:>10,}d{tag}")
    print(f"TONG uoc tinh: {r['money']:,} d cho ~{r['paid_votes']:,} vote mua")


if __name__ == "__main__":
    main()
