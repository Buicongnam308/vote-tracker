#!/usr/bin/env python3
"""Thu thap vote 1 lan (GitHub Actions chay file nay moi 5 phut).

- Mo trang bang trinh duyet an, bat API ma trang goi, lay (ten, so vote).
- Them 1 dong vao data/history.jsonl (lich su de tinh tang truong).
- Dung docs/data.json cho trang web doc.

Chay thu:  python collect.py --debug   (in ra moi API JSON ma trang goi)
"""
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG = json.loads(Path(os.environ.get("VOTE_CONFIG", BASE / "config.json")).read_text(encoding="utf-8"))
HISTORY = Path(os.environ.get("VOTE_HISTORY", BASE / "data" / "history.jsonl"))
OUT = Path(os.environ.get("VOTE_OUT", BASE / "docs" / "data.json"))
TARGET = CONFIG["target"]
MAX_POINTS = 4000  # so luot do toi da dua len trang (5 phut/lan ~ 14 ngay)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


# ---------------------------------------------------------------- helpers
def norm(s):
    s = unicodedata.normalize("NFD", str(s))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
    return re.sub(r"\s+", " ", s).strip().lower()


def is_target(name):
    return norm(TARGET) in norm(name)


def parse_int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str) and re.fullmatch(r"\d{1,3}([.,]\d{3})+|\d+", v.strip()):
        return int(re.sub(r"[.,]", "", v.strip()))
    return None


def active(board):
    return board["url"].startswith("http")


# ---------------------------------------------------------------- tach du lieu
NAME_KEY = re.compile(r"name|title|ten|label", re.I)
BAD_NAME_KEY = re.compile(r"url|image|img|slug|desc|avatar|photo|link|category", re.I)
VOTE_KEY = re.compile(r"vote|score|point|diem|count|total", re.I)
BAD_VOTE_KEY = re.compile(r"(^|\.)id$|rank|order|index|page|limit|size|percent|rate$", re.I)


def flat(d, prefix="", depth=0):
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict) and depth < 2:
            out.update(flat(v, key + ".", depth + 1))
        else:
            out[key] = v
    return out


def find_candidates(obj):
    """Tim mang doi tuong co (ten, so vote) trong JSON bat ky -> [(ten, vote)]."""
    best = []

    def walk(o):
        nonlocal best
        if isinstance(o, list) and len(o) >= 2 and all(isinstance(x, dict) for x in o):
            rows = []
            for x in o:
                f = flat(x)
                name = next((v for k, v in f.items()
                             if isinstance(v, str) and NAME_KEY.search(k) and not BAD_NAME_KEY.search(k)
                             and parse_int(v) is None and v.strip()), None)
                votes = None
                for k, v in f.items():
                    n = parse_int(v)
                    if n is not None and VOTE_KEY.search(k) and not BAD_VOTE_KEY.search(k):
                        votes = n if votes is None else max(votes, n)
                if name and votes is not None:
                    rows.append((name.strip(), votes))
            if len(rows) >= 2 and len(rows) > len(best):
                best = rows
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    return best


def parse_text(text):
    """Du phong: doc van ban trang. Dang: ten / hang / so vote."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    rows = {}
    for i, l in enumerate(lines):
        if not re.fullmatch(r"\d{1,3}(\.\d{3})+|\d{2,}", l):
            continue
        votes = parse_int(l)
        if votes is None or votes < 10:
            continue
        for j in range(i - 1, max(i - 4, -1), -1):
            c = lines[j]
            if re.search(r"[^\W\d_]", c):
                rows[c] = max(votes, rows.get(c, 0))
                break
    return list(rows.items())


# ---------------------------------------------------------------- thu thap

SECTION_JS = r"""
(want) => {
  const norm = t => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\u0111/g, "d").replace(/\u0110/g, "D")
                     .replace(/\s+/g, " ").trim().toLowerCase();
  const w = norm(want);
  const secs = [...document.querySelectorAll("[data-category-id]")];
  const sec = secs.find(s => { const h = s.querySelector("h1,h2,h3"); return h && norm(h.textContent) === w; })
           || secs.find(s => { const h = s.querySelector("h1,h2,h3"); return h && norm(h.textContent).includes(w); });
  if (!sec) return { found: false, titles: secs.map(s => (s.querySelector("h1,h2,h3") || {}).textContent) };
  sec.scrollIntoView({ block: "start" });
  const rows = {};
  sec.querySelectorAll("article").forEach(a => {
    const link = a.querySelector("a[href*='/candidate/']");
    if (!link) return;
    const lines = a.innerText.split("\n").map(x => x.trim()).filter(Boolean);
    const name = (link.getAttribute("aria-label") || (a.querySelector("img[alt]:not([alt=''])") || {}).alt || "").trim();
    const i = lines.findIndex(x => x === name);
    const num = lines.slice(i < 0 ? 0 : i + 1).find(x => /^\d{1,3}(\.\d{3})*$/.test(x));
    if (name && num) rows[link.getAttribute("href")] = [name, num];
  });
  return { found: true, rows: Object.values(rows) };
}
"""


def read_section(page, title):
    """Doc (ten, vote) cua dung hang muc `title`. Trang Male Icon hien MOI hang muc trong 1 trang dai,
    nen phai khoanh dung khoi, neu khong ten Nam o hang muc khac se bi lan vao."""
    last = None
    for _ in range(6):
        res = page.evaluate(SECTION_JS, title)
        last = res
        if res["found"] and len(res["rows"]) >= 2:
            return [(n, parse_int(v)) for n, v in res["rows"] if parse_int(v) is not None]
        page.mouse.wheel(0, 2500)          # keo xuong de trang ve not cac khoi tai cham
        page.wait_for_timeout(1200)
    if last and not last["found"]:
        print(f"  [chan doan] khong thay hang muc '{title}'. Cac hang muc co tren trang: {last['titles']}")
    return []


def click_text(page, text, required):
    """Bam vao phan tu DANG HIEN THI co chu `text` (uu tien khop nguyen cum, roi khop mot phan)."""
    for exact in (True, False):
        loc = page.get_by_text(text, exact=exact)
        try:
            page.wait_for_timeout(300)
            for i in range(min(loc.count(), 12)):
                el = loc.nth(i)
                if el.is_visible():
                    el.click(timeout=8000)
                    return True
        except Exception:  # noqa: BLE001
            pass
    if required:
        raise RuntimeError(f"Khong bam duoc '{text}' tren trang")
    return False


def fetch_board(ctx, board, debug=False):
    page = ctx.new_page()
    hits = []

    def on_response(r):
        try:
            if r.request.resource_type not in ("fetch", "xhr"):
                return
            if "json" not in r.headers.get("content-type", ""):
                return
            rows = find_candidates(r.json())
            if debug:
                print(f"  [json] {r.status} {r.url} -> {len(rows)} thi sinh")
            if rows:
                hits.append((r.url, rows))
        except Exception:
            pass

    page.on("response", on_response)
    try:
        page.goto(board["url"], wait_until="networkidle", timeout=60000)
        if board.get("section"):
            page.wait_for_selector("[data-category-id]", timeout=30000)
            page.wait_for_timeout(1500)
            return read_section(page, board["section"])
        steps = board.get("click") or []
        if isinstance(steps, str):
            steps = [steps] if steps else []
        for k, text in enumerate(steps):
            hits.clear()
            # buoc cuoi (hang muc) bat buoc; cac buoc truoc (VD "Binh chon") bo qua neu da o san trang do
            ok = click_text(page, text, required=(k == len(steps) - 1))
            print(f"  click '{text}': {'ok' if ok else 'khong thay, bo qua'}")
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:  # noqa: BLE001
                pass
            page.wait_for_timeout(1500)
        page.wait_for_timeout(2500)
        good = [h for h in hits if any(is_target(n) for n, _ in h[1])]
        if good:
            if debug:
                print(f"  => API chon: {good[-1][0]}")
            return good[-1][1]
        if debug:
            print("  => khong thay API chua ten muc tieu, doc van ban trang")
        text = page.inner_text("body")
        rows = parse_text(text)
        if not any(is_target(n) for n, _ in rows):
            flat_text = " | ".join(l.strip() for l in text.splitlines() if l.strip())
            print(f"  [chan doan] url={page.url} so_thi_sinh_doc_duoc={len(rows)}")
            print(f"  [chan doan] van ban trang: {flat_text[:1200]}")
        return rows
    finally:
        page.close()


# ---------------------------------------------------------------- lich su
def load_history(board_id):
    snaps = []
    if HISTORY.exists():
        for line in HISTORY.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("board") == board_id:
                snaps.append((d["ts"], {n: v for n, v in d["rows"]}))
    snaps.sort(key=lambda s: s[0])
    return snaps


def append_history(board_id, rows):
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": int(time.time()), "board": board_id,
                            "rows": [[n, v] for n, v in rows]}, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- uoc tinh nap tien + chien luoc
def cheapest(votes, mult, packages):
    """Cach mua re nhat de co >= `votes` diem (luc he so `mult`). -> (tien, [(goi, so_luong)])."""
    packs = sorted(((v * mult, v, p) for v, p in packages), reverse=True)
    best = None
    def go(i, need, money, picks):
        nonlocal best
        if best and money >= best[0]:
            return
        if need <= 0:
            best = (money, picks)
            return
        if i == len(packs):
            return
        size, v, p = packs[i]
        n_max = -(-need // size)
        for n in range(n_max, -1, -1):
            go(i + 1, need - n * size, money + n * p, picks + ([(v, n)] if n else []))
            if n_max - n >= 2:      # du de tim ra to hop re nhat, tranh duyet qua nhieu
                break
    go(0, votes, 0, [])
    return best or (0, [])


BOOST_LINE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}):(\d{2})\s*[-–>]+\s*"
                        r"(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}):(\d{2})\s*[xX×]\s*(\d+)")


def load_boosts(board):
    """Doc khung x2/x3. Uu tien khung sua trong app (Cloudflare KV, qua kv_boosts.py);
    chua co thi doc file chu (boosts_file), cong them muc "boosts" trong config neu co."""
    out = [tuple(x) for x in board.get("boosts", [])]
    import kv_boosts
    kv = kv_boosts.fetch()
    if kv is not None:
        return out + kv
    f = board.get("boosts_file")
    if f and (BASE / f).exists():
        for i, line in enumerate((BASE / f).read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = BOOST_LINE.search(line)
            if not m:
                print(f"  [canh bao] {f} dong {i} sai mau, bo qua: {line}")
                continue
            d1, mo1, y1, h1, mi1, d2, mo2, y2, h2, mi2, k = map(int, m.groups())
            a = f"{y1:04d}-{mo1:02d}-{d1:02d}T{h1:02d}:{mi1:02d}:00+07:00"
            b = f"{y2:04d}-{mo2:02d}-{d2:02d}T{h2:02d}:{mi2:02d}:00+07:00"
            out.append((a, b, k))
    return out


def spend_block(board, series, tname, cur, now, hours_left):
    if not board.get("packages"):
        return None
    import analyze
    packages = [tuple(x) for x in board["packages"]]
    boosts = load_boosts(board)
    mult_now = analyze.multiplier(now, boosts)
    best_rate = max(v / p for v, p in packages)          # vote/dong cua goi loi nhat
    rivals = sorted((n for n in cur if n != tname), key=lambda n: -cur[n])[:3]
    WINDOW = 3 * 86400          # "cu nap manh nhat" chi xet 3 ngay gan nhat
    boost_secs = lambda t0, t1: sum(max(0, min(t1, datetime.fromisoformat(b).timestamp())
                                            - max(t0, datetime.fromisoformat(a).timestamp()))
                                    for a, b, k in boosts if k > 1)
    people = []
    for n in [tname] + rivals:
        r = analyze.spend_report(series[n], packages, boosts)
        if not r:
            continue
        bs = r["bursts"]
        recent = [x for x in bs if x["t1"] >= now - WINDOW]
        # cua so 60 phut nap nhieu tien nhat (trong 3 ngay gan nhat)
        win = max((sum(x["money"] for x in recent if 0 <= x["t1"] - b["t1"] < 3600) for b in recent), default=0)
        days = max(1 / 24, (r["to"] - r["from"]) / 86400)
        m24 = sum(x["money"] for x in bs if x["t1"] >= now - 86400)
        bh = boost_secs(r["from"], r["to"]) / 3600
        m_boost = sum(x["money"] for x in bs if analyze.multiplier(x["t1"], boosts) > 1
                      or analyze.multiplier(x["t0"], boosts) > 1)
        free = analyze.free_accounts(series[n], r, boosts)
        people.append({
            "name": n, "me": n == tname, "money": r["money"], "paid_votes": r["paid_votes"],
            "gain": r["gain"], "from": r["from"], "base_per_hour": r["base_per_hour"],
            "money_per_day": r["money"] / days, "money_24h": m24,
            "money_per_day_boost": m_boost / bh * 24 if bh >= 6 else None,
            "max_hour_money": win, "r1": rate(series[n], 1),
            "last_burst": bs[-1]["t1"] if bs else None,
            "biggest": max((x["votes"] for x in bs), default=0),
            "by_hour": [r["money_by_hour"].get(h, 0) for h in range(24)],
            "free": free[-3:],
            "bursts": [{"t0": x["t0"], "t1": x["t1"], "votes": x["votes"], "mult": x["mult"],
                        "picks": x["picks"], "money": x["money"], "gap": x["gap"]} for x in bs[-25:]][::-1],
        })
    me = next((p for p in people if p["me"]), None)
    others = [p for p in people if not p["me"]]
    if not me or not others:
        return {"people": people, "mult_now": mult_now}
    H = hours_left or 0
    to_votes = lambda money: money * best_rate * mult_now

    # ---- canh bao: ai co the vuot Nam trong thoi gian ngan
    alerts = []
    for p in others:
        lead_p = cur[tname] - cur[p["name"]]
        if lead_p <= 0:
            continue
        shock_p = int(to_votes(p["max_hour_money"]))
        diff = (p["r1"] or 0) - (me["r1"] or 0)
        eta = lead_p / diff if diff > 0 else None
        if eta is not None and eta <= 6:
            alerts.append({"level": "high", "name": p["name"], "lead": lead_p, "eta": eta,
                           "why": "pace"})

    # ---- doi thu chinh: nguoi gan Nam nhat (tren hoac duoi)
    main = min(others, key=lambda p: abs(cur[p["name"]] - cur[tname]))
    lead = cur[tname] - cur[main["name"]]
    shock = int(to_votes(main["max_hour_money"]))
    proj_me = cur[tname] + me["base_per_hour"] * H
    def scenario(money_per_day):
        if money_per_day is None:
            return None
        rv = cur[main["name"]] + main["base_per_hour"] * H + to_votes(money_per_day * H / 24)
        need = max(0, int(rv - proj_me) + 1)
        return {"money_per_day": money_per_day, "rival": rv, "need": need,
                "cost": cheapest(need, mult_now, packages) if need else (0, [])}
    buf = max(0, shock - max(0, lead)) + 1 if shock else 0
    strat = {
        "rival": main["name"], "lead": lead, "mult_now": mult_now,
        "shock_votes": shock, "shock_money": main["max_hour_money"],
        "buffer_need": buf, "buffer_cost": cheapest(buf, mult_now, packages) if buf > 1 else (0, []),
        "proj_me": proj_me,
        "sc_24h": scenario(main["money_24h"]),
        "sc_boost": scenario(main["money_per_day_boost"]),
        "hot_hours": sorted(range(24), key=lambda h: -main["by_hour"][h])[:3],
        "quiet_hours": (now - main["last_burst"]) / 3600 if main["last_burst"] else None,
    }
    order = {"high": 0, "mid": 1, "low": 2}
    return {"people": people, "mult_now": mult_now, "strategy": strat,
            "alerts": sorted(alerts, key=lambda x: order[x["level"]])}


# ---------------------------------------------------------------- tinh toan
def rate(series, hours):
    """Toc do tang (vote/gio) trong cua so `hours` gan nhat; None neu chua du du lieu."""
    t1, v1 = series[-1]
    cutoff = t1 - hours * 3600
    base = None
    for t, v in series:
        if t <= cutoff:
            base = (t, v)
        else:
            break
    if base is None:
        base = series[0]
    dt = t1 - base[0]
    if dt < 120:
        return None
    return (v1 - base[1]) / (dt / 3600)


def compute(board, snaps, now, error=None):
    out = {"id": board["id"], "title": board["title"], "error": error,
           "active": active(board), "empty": not snaps}
    if not snaps:
        return out
    series = {}
    for ts, d in snaps:
        for n, v in d.items():
            series.setdefault(n, []).append((ts, v))
    latest = snaps[-1][0]
    cur = {n: s[-1][1] for n, s in series.items() if s[-1][0] == latest}
    ranked = sorted(cur.items(), key=lambda x: -x[1])
    tname = next((n for n, _ in ranked if is_target(n)), None)
    if tname is None:
        out["empty"] = True
        return out
    tv = cur[tname]
    deadline = hours_left = None
    if board.get("deadline"):
        deadline = datetime.fromisoformat(board["deadline"]).timestamp()
        hours_left = max(0.0, (deadline - now) / 3600)

    r1 = lambda n: rate(series[n], 1)
    r6 = lambda n: rate(series[n], 6)
    r24 = lambda n: rate(series[n], 24)
    t6 = r6(tname)

    table = []
    for i, (n, v) in enumerate(ranked, 1):
        row = {"rank": i, "name": n, "votes": v, "me": n == tname, "r1": r1(n), "r24": r24(n)}
        if v > tv:
            gap = v - tv + 1
            c6 = r6(n)
            row["gap"] = gap
            if hours_left:
                row["need_rate"] = (gap + (c6 or 0) * hours_left) / hours_left
            if t6 is not None and c6 is not None and t6 > c6:
                h = gap / (t6 - c6)
                row["eta_hours"] = h
                row["eta_ts"] = now + h * 3600
                row["eta_in_time"] = deadline is None or now + h * 3600 <= deadline
        elif v < tv:
            row["lead"] = tv - v
        table.append(row)

    # Cac cot hien thi: Nam + nguoi sat ngay tren Nam + them cho du 4 nguoi (gan Nam nhat)
    others = sorted((n for n in cur if n != tname), key=lambda n: abs(cur[n] - tv))
    above = [n for n in others if cur[n] > tv]
    first = min(above, key=lambda n: cur[n]) if above else None
    near = ([first] if first else []) + [n for n in others if n != first]
    names = [tname] + near[:3]

    # Chuoi thoi gian day du (moi luot do 1 diem): ts + v[ten][luot] (None neu luot do thieu ten)
    snaps_tl = snaps[-MAX_POINTS:]
    tl = {"names": names, "ts": [ts for ts, _ in snaps_tl],
          "v": [[d.get(n) for _, d in snaps_tl] for n in names]}
    # Bang bien dong tung luot do: TAT CA thi sinh dang co trong bang xep hang (theo hang hien tai)
    all_names = [n for n, _ in ranked]
    tl["all"] = {"names": all_names, "v": [[d.get(n) for _, d in snaps_tl] for n in all_names]}

    out["spend"] = spend_block(board, series, tname, cur, now, hours_left)
    if out["spend"] is not None:
        out["spend"]["boosts"] = load_boosts(board)     # de app hien san khung dang dung
    saf = safety_block(board, cur, tname, now)
    if saf is not None:
        out["unsafe"] = not saf["safe"]          # phan cong khai chi biet co/khong
        if out["spend"]:
            out["spend"]["safety"] = saf
            if not saf["safe"]:
                out["spend"].setdefault("alerts", []).insert(0, dict(saf, level="high", name=saf["rival"], why="threshold"))
    out["analysis"] = analysis(board, series, cur, tname, now, deadline, saf)
    out.update(updated=latest, my_name=tname, my_rank=[r["rank"] for r in table if r["me"]][0],
               my_votes=tv, my_r1=r1(tname), my_r6=t6, my_r24=r24(tname),
               deadline=deadline, hours_left=hours_left, table=table, tl=tl,
               snapshots=len(snaps))
    return out


# ---------------------------------------------------------------- phan tich toc do (trends.py)
def analysis(board, series, cur, tname, now, deadline, saf):
    """Nam vs doi thu chinh (nguoi dung ngay sau/truoc Nam). Loi o day khong duoc lam hong ca lan chay."""
    others = [n for n in cur if n != tname]
    if not others:
        return None
    rival = min(others, key=lambda n: abs(cur[n] - cur[tname]))
    # nguong an toan ngay x2: safe_packs.boost goi lon nhat x 2 (vd 5 x 11.000 x 2 = 110.000)
    sp, pk = board.get("safe_packs") or {}, board.get("packages") or []
    gap_boost = sp.get("boost", 0) * max((v for v, _ in pk), default=0) * 2 or None
    try:
        import trends
        return trends.rounded(trends.analysis_block(series[tname], series[rival], tname, rival, now, deadline,
                                                    load_boosts(board), saf["threshold"] if saf else 0, gap_boost))
    except Exception as e:  # noqa: BLE001
        print(f"  [canh bao] phan tich loi: {e}")
        return None


# ---------------------------------------------------------------- nguong an toan
def safety_block(board, cur, tname, now):
    """Nam phai hon hang 2 it nhat `so goi lon nhat` x he so.
    Ngay thuong: safe_packs.normal goi; trong khung nhan vote: safe_packs.boost goi x he so."""
    sp = board.get("safe_packs")
    if not sp or not board.get("packages"):
        return None
    import analyze
    k = analyze.multiplier(now, load_boosts(board))
    maxpack = max(v for v, _ in board["packages"])
    packs = sp["boost"] if k > 1 else sp["normal"]
    threshold = packs * maxpack * k
    others = [(n, v) for n, v in cur.items() if n != tname]
    if not others:
        return None
    rival, rv = max(others, key=lambda x: x[1])
    lead = cur[tname] - rv
    need = max(0, threshold - lead)
    return {"safe": lead >= threshold, "threshold": threshold, "lead": lead, "packs": packs,
            "mult": k, "maxpack": maxpack, "rival": rival, "need": need,
            "cost": cheapest(need, k, [tuple(x) for x in board["packages"]]) if need else (0, [])}


PRIVATE_KEYS = ("spend", "analysis")   # moi thu do luong doi thu/chien luoc nam o day, khong bao gio ra trang cong khai


def write_site(errors):
    now = time.time()
    full = {"now": now, "target": TARGET,
            "boards": [compute(b, load_history(b["id"]), now, errors.get(b["id"]))
                       for b in CONFIG["boards"]]}
    # ban day du chi ghi ra file ngoai repo (PRIVATE_OUT), workflow gui len Cloudflare roi bo
    priv = os.environ.get("PRIVATE_OUT", "").strip()
    if priv:
        Path(priv).write_text(json.dumps(full, ensure_ascii=False), encoding="utf-8")
    payload = {"now": now, "target": TARGET,
               "boards": [{k: v for k, v in b.items() if k not in PRIVATE_KEYS} for b in full["boards"]]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- main
def main():
    debug = "--debug" in sys.argv
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.touch(exist_ok=True)
    errors = {}
    boards = [b for b in CONFIG["boards"] if active(b)]
    if boards:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(locale="vi-VN", user_agent=UA)
            for b in boards:
                print(f"[{b['id']}] {b['url']}")
                rows, err = [], None
                for attempt in (1, 2):
                    try:
                        rows = fetch_board(ctx, b, debug)
                        if rows and any(is_target(n) for n, _ in rows):
                            break
                        err = f"Khong thay '{TARGET}' trong du lieu lay duoc"
                    except Exception as e:  # noqa: BLE001
                        err = str(e)[:200]
                    time.sleep(3)
                if rows and any(is_target(n) for n, _ in rows):
                    for n, v in sorted(rows, key=lambda x: -x[1]):
                        print(f"   {'>>' if is_target(n) else '  '} {n}: {v:,}")
                    append_history(b["id"], rows)
                else:
                    errors[b["id"]] = f"Lan do gan nhat loi: {err}"
                    print("   !!", err)
            browser.close()
    write_site(errors)
    print("Da dung", OUT)


if __name__ == "__main__":
    main()
