# Theo dõi vote Bùi Công Nam (chạy online, 5 phút/lần)

GitHub tự chạy script mỗi 5 phút, lưu số vote kèm mốc thời gian, rồi cập nhật trang web.
Bạn chỉ cần cài đặt một lần, sau đó không cần bật máy.

## Cài đặt (làm một lần, khoảng 10 phút)

1. Đăng ký tài khoản miễn phí tại https://github.com/signup
2. Tạo repo: bấm dấu **+** góc phải trên, chọn **New repository**.
   - Repository name: `vote-tracker`
   - Chọn **Public** (bắt buộc để Actions và Pages miễn phí)
   - Bấm **Create repository**
3. Tải file lên: trong repo mới, bấm **uploading an existing file**.
   - Giải nén file zip, mở thư mục `vote_tracker_online`, chọn **tất cả** bên trong
     (kể cả thư mục `.github`, `docs`, và các file `collect.py`, `config.json`, `README.md`) rồi kéo thả vào trang.
   - Nếu không thấy thư mục `.github` (do Windows ẩn), vào tab View của File Explorer, tick **Hidden items**.
   - Bấm **Commit changes**.
4. Bật Pages: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
5. Chạy lần đầu: tab **Actions** → chọn **track-votes** ở cột trái → **Run workflow** → **Run workflow**.
   Nếu GitHub hỏi "I understand my workflows, go ahead and enable them", bấm đồng ý.
6. Chờ khoảng 2–3 phút. Trang web nằm ở `https://<tên-tài-khoản>.github.io/vote-tracker/`.
   Từ đó GitHub tự chạy mỗi 5 phút (đôi khi trễ vài phút vào giờ cao điểm).

## Thêm bảng Song Write

Trong repo bấm file `config.json`, bấm biểu tượng cây bút (Edit), thay `DAN_LINK_SONG_WRITE_VAO_DAY`
bằng link bảng Song Write, điền `deadline` nếu có (dạng `2026-11-30T23:59:00+07:00`), rồi **Commit changes**.

## Nếu có vấn đề

- Tab **Actions** có dấu X đỏ: bấm vào lần chạy đó, mở bước "Lay so vote va dung trang web",
  chép toàn bộ chữ trong bước đó gửi cho Claude.
- Trang báo "Lần đo gần nhất lỗi": script mở được trang nhưng chưa thấy tên Bùi Công Nam trong dữ liệu.
- Lỗi ở bước "Luu lich su vao repo" (không push được): vào **Settings → Actions → General →
  Workflow permissions**, chọn **Read and write permissions**, bấm Save, rồi chạy lại.
- Số hiển thị có thể là điểm quy đổi chứ không phải vote thô. Cần đọc thể lệ bình chọn để biết tỷ lệ.

## Ghi chú

- Repo công khai nên ai có link cũng xem được số liệu. Dữ liệu chỉ là số vote công khai trên trang bình chọn.
- Không cần xóa hay sửa file `data/history.jsonl`: đó là lịch sử các lần đo, dùng để tính tăng trưởng.

## Trang riêng (Tiền nạp & chiến lược) trên Cloudflare

- **Trang công khai** (GitHub Pages): xếp hạng, biểu đồ, biến động; khi Nam hơn hạng 2 dưới ngưỡng thì chỉ hiện "Chưa trong vùng an toàn".
  Ngưỡng = số gói lớn nhất × hệ số: ngày thường 3 gói, ngày nhân vote 5 gói (sửa `safe_packs` trong `config.json`).
- **Trang riêng** (Cloudflare Pages + Access): toàn bộ phần trên + tiền nạp, đợt nạp, acc vote free, chiến lược, cảnh báo chi tiết.
  Đăng nhập bằng email nhận mã 6 số. Dữ liệu riêng gửi thẳng vào kho KV, **không bao giờ nằm trong repo**.

Cài một lần (làm đúng thứ tự, khoảng 15–20 phút):

1. Đăng ký tài khoản miễn phí ở cloudflare.com.
2. Vào **Zero Trust**, đặt tên nhóm (team name), chọn gói **Free**. Cloudflare bắt nhập thẻ nhưng gói Free không bị trừ tiền.
3. **Storage & Databases → KV → Create**: đặt tên `vote-data`. Chép **Namespace ID**.
4. Chép **Account ID** (trang tổng quan Workers & Pages, cột bên phải).
5. **My Profile → API Tokens → Create Token → Custom token**, cấp 2 quyền:
   `Account · Cloudflare Pages · Edit` và `Account · Workers KV Storage · Edit`. Chép token.
6. GitHub → repo → **Settings → Secrets and variables → Actions → Secrets**, thêm 3 secret:
   `CF_API_TOKEN` (token bước 5), `CF_ACCOUNT_ID` (bước 4), `CF_KV_ID` (bước 3).
7. GitHub → **Actions → deploy-private-page → Run workflow**. Chạy xong, Cloudflare có dự án `vote-rieng`
   (địa chỉ dạng `vote-rieng.pages.dev`, có thể kèm đuôi nếu tên đã có người dùng).
8. Bật đăng nhập: Cloudflare → **Workers & Pages → vote-rieng → Settings → General → Enable access policy → Manage**.
   Ở **Public hostname**, xoá dấu `*` trong ô **Subdomain**, bấm **Save** (đổi tên Application nếu báo trùng).
   Trong **Policies**, mục Include chọn **Emails** và điền các email được phép xem.
   Quay lại **Settings → General**, bấm **Enable access policy** lần nữa để khoá cả bản xem trước.
9. Mở địa chỉ trang riêng bằng tab ẩn danh: phải hiện màn hình đăng nhập của Cloudflare. Nếu vào thẳng được là chưa khoá, làm lại bước 8.
10. Khi bước 9 đã đúng: GitHub → **Settings → Secrets and variables → Actions → Variables**, thêm biến `CF_ENABLED` = `true`.
    Từ lần chạy kế tiếp, dữ liệu riêng mới bắt đầu được gửi lên.

Thêm/bớt người xem: sửa danh sách email trong policy ở Cloudflare Zero Trust → Access → Applications.
Tạm ngừng gửi dữ liệu riêng: đổi `CF_ENABLED` thành `false`.

## Khung nhân vote (x2, x3)

Sửa file `khung_nhan_vote.txt`, mỗi dòng một khung, ví dụ: `01/12/2026 20:00 - 02/12/2026 08:00 x3`.
