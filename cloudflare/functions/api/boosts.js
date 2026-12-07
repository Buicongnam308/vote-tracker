// Đọc / lưu khung x2, x3 (nằm sau _middleware.js nên phải đăng nhập mới tới được).
// Lưu trong cùng KV với dữ liệu, khóa "boosts": [[tu_iso, den_iso, he_so], ...] (giờ Việt Nam).
const KEY = "boosts";
const H = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };
const reply = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: H });
const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+07:00$/;

export async function onRequestGet({ env }) {
  const v = await env.VOTE_DATA.get(KEY);
  return reply({ boosts: v ? JSON.parse(v) : null });
}

export async function onRequestPost({ request, env }) {
  const origin = request.headers.get("origin");
  if (origin && origin !== new URL(request.url).origin) return reply({ error: "Sai nguồn gửi" }, 403);
  let body;
  try { body = await request.json(); } catch { return reply({ error: "Dữ liệu gửi lên không đọc được" }, 400); }
  const a = body && body.boosts;
  if (!Array.isArray(a) || a.length > 60) return reply({ error: "Danh sách khung không hợp lệ" }, 400);
  const out = [];
  for (const x of a) {
    const k = Array.isArray(x) ? Number(x[2]) : NaN;
    if (!Array.isArray(x) || x.length !== 3 || !ISO.test(x[0]) || !ISO.test(x[1])) return reply({ error: "Một khung sai định dạng" }, 400);
    if (!Number.isInteger(k) || k < 2 || k > 10) return reply({ error: "Hệ số phải từ x2 đến x10" }, 400);
    if (Date.parse(x[0]) >= Date.parse(x[1])) return reply({ error: "Giờ bắt đầu phải trước giờ kết thúc" }, 400);
    out.push([x[0], x[1], k]);
  }
  await env.VOTE_DATA.put(KEY, JSON.stringify(out));
  return reply({ ok: true, boosts: out });
}
