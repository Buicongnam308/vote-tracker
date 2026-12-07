// Khoá toàn bộ trang riêng bằng một mật khẩu chung, kiểm tra trên máy chủ Cloudflare.
// - Mật khẩu nằm trong biến bí mật PRIVATE_PASS của dự án Pages (workflow tự đặt từ GitHub Secret).
// - Đăng nhập đúng: cấp cookie có chữ ký. Tích "Ghi nhớ" thì dùng 30 ngày, không tích thì hết khi đóng trình duyệt (tối đa 1 ngày).
//   Đổi mật khẩu thì mọi cookie cũ tự mất hiệu lực.
// - Form có ô tên đăng nhập ẩn để trình duyệt / trình quản lý mật khẩu hỏi lưu và tự điền mật khẩu.
// - Sai quá 5 lần trong 15 phút từ cùng một địa chỉ: chặn 15 phút (đếm trong kho KV).

const COOKIE = "vt_s";
const DAYS = 30;
const MAX_FAIL = 5;
const BLOCK_SECONDS = 15 * 60;

const enc = new TextEncoder();
const hex = buf => [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, "0")).join("");

async function sign(pass, msg) {
  const key = await crypto.subtle.importKey("raw", enc.encode(pass), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, enc.encode(msg)));
}

function safeEqual(a, b) {             // so sánh không lộ thời gian
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

async function validCookie(request, pass) {
  const m = (request.headers.get("cookie") || "").match(new RegExp(COOKIE + "=([0-9]+)\\.([0-9a-f]{64})"));
  if (!m) return false;
  const exp = Number(m[1]);
  if (!(exp > Date.now() / 1000)) return false;
  return safeEqual(m[2], await sign(pass, "v1|" + exp));
}

function loginPage(msg, status = 200) {
  const html = `<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow">
<title>Đăng nhập</title><style>
:root{--bg:#f6f5f2;--card:#fff;--ink:#1c1917;--muted:#78716c;--line:#e7e5e4;--bad:#b91c1c}
@media (prefers-color-scheme:dark){:root{--bg:#1c1917;--card:#292524;--ink:#f5f5f4;--muted:#a8a29e;--line:#44403c;--bad:#f87171}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);
font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;padding:16px}
form{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px;width:100%;max-width:360px;display:grid;gap:12px}
h1{font-size:18px;margin:0}p{margin:0;color:var(--muted);font-size:14px}
input[type=password],input[type=text]{font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);width:100%}
label.chk{display:flex;align-items:center;gap:8px;font-size:14px;color:var(--muted);cursor:pointer}
label.chk input{width:16px;height:16px;margin:0}
.ghost{position:absolute;left:-9999px;width:1px;height:1px;opacity:0}
button{font:inherit;padding:10px;border:0;border-radius:8px;background:var(--ink);color:var(--bg);cursor:pointer}
.bad{color:var(--bad);font-size:14px;font-weight:600}</style></head><body>
<form method="post" action="/login" autocomplete="on"><h1>Trang nội bộ</h1><p>Nhập mật khẩu để xem.</p>
<input class="ghost" type="text" name="user" value="vote-rieng" autocomplete="username" tabindex="-1" aria-hidden="true">
<input type="password" id="pw" name="pw" autocomplete="current-password" autofocus required>
<label class="chk"><input type="checkbox" onclick="document.getElementById('pw').type=this.checked?'text':'password'"> Hiện mật khẩu</label>
<label class="chk"><input type="checkbox" name="remember" value="1" checked> Ghi nhớ đăng nhập trên máy này (30 ngày)</label>
${msg ? `<div class="bad">${msg}</div>` : ""}<button type="submit">Vào</button></form></body></html>`;
  return new Response(html, { status, headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store",
                                                 "x-robots-tag": "noindex, nofollow" } });
}

export async function onRequest(context) {
  const { request, env, next } = context;
  const url = new URL(request.url);
  const pass = (env.PRIVATE_PASS || "").trim();
  if (!pass) return new Response("Trang chưa được cài mật khẩu (PRIVATE_PASS).", { status: 503 });

  if (url.pathname === "/logout") {
    return new Response(null, { status: 303, headers: { location: "/",
      "set-cookie": `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict` } });
  }

  if (url.pathname === "/login" && request.method === "POST") {
    const ip = request.headers.get("cf-connecting-ip") || "unknown";
    const failKey = "fail:" + ip;
    const fails = Number((await env.VOTE_DATA.get(failKey)) || 0);
    if (fails >= MAX_FAIL) return loginPage("Nhập sai quá nhiều lần. Thử lại sau 15 phút.", 429);
    const form = await request.formData();
    const pw = String(form.get("pw") || "");
    const remember = form.get("remember") === "1";
    // so sánh qua HMAC để độ dài mật khẩu không ảnh hưởng thời gian
    if (!safeEqual(await sign(pass, "pw|" + pw), await sign(pass, "pw|" + pass))) {
      await env.VOTE_DATA.put(failKey, String(fails + 1), { expirationTtl: BLOCK_SECONDS });
      return loginPage("Sai mật khẩu.", 401);
    }
    const life = remember ? DAYS * 86400 : 86400;
    const exp = Math.floor(Date.now() / 1000) + life;
    const val = exp + "." + (await sign(pass, "v1|" + exp));
    const age = remember ? `; Max-Age=${life}` : "";   // không tích ghi nhớ: cookie phiên, đóng trình duyệt là mất
    return new Response(null, { status: 303, headers: { location: "/",
      "set-cookie": `${COOKIE}=${val}; Path=/${age}; HttpOnly; Secure; SameSite=Strict` } });
  }

  if (await validCookie(request, pass)) {
    const res = await next();
    const out = new Response(res.body, res);
    out.headers.set("x-robots-tag", "noindex, nofollow");
    out.headers.set("cache-control", "no-store");
    return out;
  }

  if (url.pathname.startsWith("/api/"))
    return new Response('{"error":"Chưa đăng nhập."}', { status: 401, headers: { "content-type": "application/json; charset=utf-8" } });
  return loginPage("");
}
