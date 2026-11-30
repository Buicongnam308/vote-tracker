// Trả dữ liệu đầy đủ (gồm phần chiến lược) cho trang riêng.
// Cả tên miền đã được Cloudflare Access chặn, chỉ người đăng nhập bằng email được phép mới tới được đây.
export async function onRequestGet({ request, env }) {
  const headers = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };
  // Lớp chặn phụ: yêu cầu không đi qua Cloudflare Access thì không có header này.
  if (!request.headers.get("cf-access-jwt-assertion"))
    return new Response('{"error":"Chưa đăng nhập."}', { status: 403, headers });
  const v = await env.VOTE_DATA.get("data");
  if (!v) return new Response('{"error":"Chưa có dữ liệu, chờ lần chạy kế tiếp."}', { status: 503, headers });
  return new Response(v, { headers });
}
