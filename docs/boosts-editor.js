// Sửa khung x2/x3 ngay trong app (chỉ bản riêng). Nạp bằng 1 dòng <script src="boosts-editor.js"></script> cuối index.html.
(() => {
  if (typeof PRIVATE === "undefined" || !PRIVATE) return;
  const VN = 7 * 3600;
  const toIso = t => new Date((t + VN) * 1000).toISOString().slice(0, 19) + "+07:00";
  const toInp = t => new Date((t + VN) * 1000).toISOString().slice(0, 16);
  const fromInp = s => Date.parse(s + ":00+07:00") / 1000;
  let saved = null, draft = null, dirty = false, msg = "", own = false;
  const st = document.createElement("style");
  st.textContent = ".bedit{margin:0 0 14px}.bedit .r{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;margin:6px 0;font-size:13px}" +
    ".bedit input,.bedit select,.bedit button{font:inherit;font-size:13px;padding:5px 9px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink)}" +
    ".bedit button{cursor:pointer}.bedit .go{background:var(--ink);color:var(--bg);border-color:var(--ink)}";
  document.head.appendChild(st);

  const seed = () => {
    if (draft) return;
    if (saved) draft = saved.map(([a, b, k]) => ({ a: Date.parse(a) / 1000, b: Date.parse(b) / 1000, m: +k }));
    else {
      const bd = last && last.boards.find(x => x.id === active);
      draft = ((bd && bd.spend && bd.spend.boosts) || []).map(([a, b, k]) => ({ a: Date.parse(a) / 1000, b: Date.parse(b) / 1000, m: +k }));
    }
  };
  const editorHtml = () => {
    seed();
    const now = Date.now() / 1000, cur = draft.reduce((k, x) => now >= x.a && now < x.b ? Math.max(k, x.m) : k, 1);
    const rows = draft.map((x, i) => `<div class="r"><span>Từ</span><input type="datetime-local" class="ba" data-i="${i}" value="${toInp(x.a)}">
      <span>đến</span><input type="datetime-local" class="bb" data-i="${i}" value="${toInp(x.b)}">
      <select class="bm" data-i="${i}">${[2, 3, 4, 5].map(m => `<option value="${m}" ${x.m === m ? "selected" : ""}>x${m}</option>`).join("")}</select>
      <button class="bx" data-i="${i}" title="Xóa khung">✕</button>
      <span class="dim">${now >= x.b ? "đã hết" : now >= x.a ? "đang chạy" : "sắp tới"}</span></div>`).join("");
    return `<div class="strat bedit"><b>Khung nhận vote (x2/x3)</b>
      <div class="meta" style="margin:2px 0 4px">Giờ Việt Nam. Hệ số lúc này: <b>x${cur}</b>. Ngoài các khung là x1. Bấm Lưu thì số tiền và chiến lược bên dưới tính lại ở lần đo kế tiếp (tối đa khoảng 5 phút).</div>
      ${rows || '<div class="dim" style="font-size:13px">Chưa có khung nào.</div>'}
      <div class="r"><button class="badd">+ Thêm khung</button><button class="go bsave" ${dirty ? "" : "disabled"}>Lưu</button>
        <span class="${dirty ? "bad" : "dim"}">${dirty ? "Chưa lưu" : esc(msg)}</span></div></div>`;
  };
  const redraw = () => { own = true; render(); };
  const bind = () => {
    const box = document.querySelector(".bedit"); if (!box) return;
    const q = (s, f) => box.querySelectorAll(s).forEach(f);
    q(".ba", e => e.onchange = () => { const t = fromInp(e.value); if (isFinite(t)) { draft[+e.dataset.i].a = t; dirty = true; redraw(); } });
    q(".bb", e => e.onchange = () => { const t = fromInp(e.value); if (isFinite(t)) { draft[+e.dataset.i].b = t; dirty = true; redraw(); } });
    q(".bm", e => e.onchange = () => { draft[+e.dataset.i].m = +e.value; dirty = true; redraw(); });
    q(".bx", e => e.onclick = () => { draft.splice(+e.dataset.i, 1); dirty = true; redraw(); });
    box.querySelector(".badd").onclick = () => {
      const n = Math.floor(Date.now() / 1000), t0 = n - n % 3600; draft.push({ a: t0, b: t0 + 4 * 3600, m: 2 }); dirty = true; redraw(); };
    box.querySelector(".bsave").onclick = async () => {
      if (draft.some(x => x.a >= x.b)) { msg = "Có khung giờ bắt đầu sau giờ kết thúc."; dirty = true; return redraw(); }
      try {
        const r = await fetch("/api/boosts", { method: "POST", headers: { "content-type": "application/json" },
          body: JSON.stringify({ boosts: draft.map(x => [toIso(x.a), toIso(x.b), x.m]) }) });
        const j = await r.json();
        if (!r.ok) throw new Error(j.error || r.status);
        saved = j.boosts; dirty = false; msg = "Đã lưu lúc " + new Date().toLocaleTimeString("vi-VN");
      } catch (e) { msg = "Lưu không được: " + e.message; dirty = true; }
      redraw();
    };
  };
  const oSpend = spendHtml; spendHtml = b => editorHtml() + oSpend(b);
  const oRender = render;
  render = () => {                       // đang gõ trong khung thì không làm mới tự động mỗi 3 phút
    const f = document.activeElement;
    if (!own && f && f.closest && f.closest(".bedit")) return;
    own = false; oRender(); bind();
  };
  fetch("/api/boosts", { cache: "no-store" }).then(r => r.json()).then(j => { saved = j.boosts; if (!dirty) draft = null; render(); }).catch(() => {});
})();
