// Trả dữ liệu đầy đủ (gồm phần chiến lược) cho trang riêng.
// Chỉ tới được đây sau khi qua _middleware.js (đã nhập đúng mật khẩu).
export async function onRequestGet({ env }) {
  const headers = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };
  const v = await env.VOTE_DATA.get("data");
  if (!v) return new Response('{"error":"Chưa có dữ liệu, chờ lần chạy kế tiếp."}', { status: 503, headers });
  return new Response(v, { headers });
}
