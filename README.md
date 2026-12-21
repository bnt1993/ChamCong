# Chấm công V6

Ứng dụng web dùng chung cho nhân viên, Supervisor, Head of và Admin. Bảng công dự kiến lấy giờ phân ca từ Thứ Hai đến Thứ Bảy, loại ngày công ty nghỉ và trừ phép đã duyệt cuối. Không trừ thời gian nghỉ giữa ca.

| Mã | Ca | Giờ | Thời lượng |
|---|---|---|---|
| C1 | Ca 1 | 06:00–14:30 | 8 giờ 30 phút |
| C2 | Ca 2 | 14:30–23:00 | 8 giờ 30 phút |
| HC1 | Hành chính dài | 08:00–17:30 | 9 giờ 30 phút |
| HC2 | Hành chính ngắn | 08:00–16:30 | 8 giờ 30 phút |

## Chạy thử trên Windows

1. Cài Python 3.11 trở lên và giải nén mã nguồn vào thư mục có quyền ghi.
2. Mở `MoApp.bat`. Nếu thiếu thư viện Excel, trình khởi chạy sẽ dùng pip để cài thư viện trên máy chủ, cần Internet lần đầu. Cũng có thể chạy `py -3 -m pip install -r requirements.txt` rồi `py -3 app.py`.
3. Vào [ứng dụng trên máy này](http://127.0.0.1:8765), đặt mật khẩu cho `ADMIN`, đăng nhập và tạo tài khoản. Đặt đúng tên bộ phận và nhóm.

## Tài khoản và lịch

Admin vào **Tài khoản → Tải mẫu Excel**. Điền trang Nhân sự theo trang Hướng dẫn rồi bấm Nhập Excel. Tệp .xlsx tối đa 5 MB, 500 dòng. Nếu có mã trùng hoặc lỗi, không tạo tài khoản nào. Mật khẩu trong tệp là thông tin nhạy cảm, hãy giữ kín và xóa bản đã điền sau khi bàn giao. Không tải danh sách thật lên GitHub.

Bảng công hiển thị theo tháng. Xanh lá là ngày làm việc, đỏ là Chủ nhật hoặc công ty nghỉ, vàng là có đơn phép đang chờ hoặc đã duyệt. Chỉ trừ giờ đã duyệt. Chọn nhóm và người để xem lịch. Khi nâng cấp từ V4, đơn nhân viên chờ Head of đã được Supervisor xác nhận sẽ tự hoàn tất. Đơn thiếu xác nhận chuyển về chờ Supervisor. Hãy sao lưu dữ liệu trước khi chạy V6.

## Phân ca

- **Admin** vào **Tài khoản** để tạo hoặc sửa nhân viên. Chọn ca hiện tại một lần. C1 và C2 tự đổi mỗi Thứ Hai, kể cả tuần nghỉ. HC1 và HC2 giữ nguyên. Lịch V5 được giữ đến khi đặt lại ca. Mẫu Excel mới dùng một cột Ca hiện tại, ngày bắt đầu tùy chọn. Tệp V5 có đủ bốn cột tuần vẫn giữ chu kỳ đã khai.
- Khi sửa, giữ nguyên mã nhân viên để liên kết lịch sử. Mật khẩu 6–128 ký tự. Để trống mật khẩu mới sẽ giữ mật khẩu cũ. Đổi nhóm chuyển cả lịch sử sang phạm vi mới. Xóa sẽ kết thúc phiên đăng nhập và ẩn tài khoản khỏi báo cáo, có thể khôi phục tại cuối trang Tài khoản. Khóa đăng nhập nếu vẫn cần người này trong báo cáo.
- **Supervisor** chỉ đổi ca tạm thời cho nhân viên cùng nhóm, cùng bộ phận. Trong **Phân ca**, chọn khoảng ngày và ca mới. Có thể chọn **Khôi phục lịch tự động**. Điều chỉnh tạm thời ưu tiên hơn chu kỳ. Admin cũng có thể điều chỉnh.
- Nếu thay đổi làm khác ca của ngày đã có đơn chờ hoặc đã duyệt, ứng dụng từ chối toàn bộ thay đổi và báo ngày xung đột. Có thể giữ nguyên ca ngày đó bằng điều chỉnh tạm thời trước khi đổi chu kỳ.
- **Nhân viên** chỉ khai ngày và giờ nghỉ phép theo ca. Nửa ca bằng một nửa thời lượng khung. Supervisor duyệt đơn nhân viên trong nhóm. Supervisor vào **Công của tôi** để gửi đơn của mình cho Head of cùng bộ phận. Mỗi đơn chỉ có một cấp duyệt.

## Xuất Excel theo nhóm

Vào **Bảng công**, chọn tháng và nhóm, bấm **Xuất Excel**. Supervisor chỉ có nhóm mình. Head of chọn từng nhóm trong bộ phận. Máy chủ xác thực quyền mỗi lần tải. Tệp chứa Tổng hợp, Giờ công, Lịch ca và Nghỉ phép. Thời gian hiển thị theo giờ thập phân. Bảng công là lịch dự kiến cả tháng, chưa xét ngày vào làm hoặc nghỉ việc. Khóa đăng nhập không xóa nhân viên khỏi báo cáo.

## Đơn xin nghỉ phép

Chọn loại AL/ANL, SL, ML/MAT, UL, PH, BL, EO hoặc L khi đăng ký. Các loại là nhãn phân loại, cùng trừ thời lượng đã duyệt khỏi giờ làm dự kiến. Không tự tính lương hay số dư phép. Dữ liệu trước V6 hiển thị Chưa phân loại.

Mở **Bảng công → Lọc bảng công và đơn phép**, chọn tháng, bộ phận, nhóm, nhân sự, ca, loại phép, trạng thái và khoảng ngày trong tháng. Lịch cá nhân làm mờ ngày ngoài bộ lọc. Xem danh sách đơn trước khi bấm **Xuất đơn theo bộ lọc**. Admin xem toàn công ty, Head of trong bộ phận, Supervisor trong nhóm được quản lý. Tệp gồm danh sách và mẫu in A4. Danh sách không tính đơn tạm ẩn do lịch nghỉ chung. Chọn Đặt lại để xuất toàn bộ tháng trong phạm vi được phép.

## Nâng cấp, lưu trữ và kiểm thử

Dừng bản cũ và sao lưu `chamcong.db` trước khi chuyển sang V6. Đơn phép V3 giữ nguyên số phút đã ghi. Xem [hướng dẫn](HuongDan.txt) để thiết lập mạng thử nghiệm. Chế độ LAN dùng HTTP, chỉ dùng dữ liệu mẫu trong mạng cô lập. Không đưa cơ sở dữ liệu hay báo cáo nhân sự lên GitHub.

Để kiểm thử, cài thêm `openpyxl` rồi chạy `python test_app.py`. Kiểm thử dùng cơ sở dữ liệu tạm.

## Bản EXE Windows 64-bit

Tải [ChamCong.exe](https://github.com/bnt1993/ChamCong/releases/latest/download/ChamCong.exe) về thư mục riêng có quyền ghi và mở trực tiếp. Bản EXE đã tích hợp Python, giao diện và XlsxWriter. Giữ cửa sổ ứng dụng mở khi sử dụng. Nhấn Ctrl+C để dừng. Dùng tham số `--lan` để thử nghiệm trong mạng cô lập.

Dữ liệu được lưu trong `chamcong.db` bên cạnh EXE. Để nâng cấp, dừng bản cũ, sao lưu cơ sở dữ liệu và đặt EXE cùng thư mục với tệp dữ liệu trước khi chạy. Tránh chạy nhiều bản cùng lúc. Bản phát hành chưa ký số.

## Giao diện và thành phần ngoại tuyến

Giao diện dùng bộ biểu tượng [Lucide](https://github.com/lucide-icons/lucide) và cách trình bày bảng điều khiển theo [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill). Mục Nghỉ công ty dùng [Python Holidays](https://github.com/vacanza/holidays) để gợi ý ngày lễ Việt Nam theo tháng. Chọn gợi ý để điền biểu mẫu, kiểm tra lịch thực tế của công ty rồi mới lưu. Lịch gợi ý không tự cập nhật công, không bao gồm toàn bộ ngày nghỉ bù.

Xem [thông báo giấy phép](THIRD_PARTY.txt). Biểu tượng và dữ liệu gợi ý được đóng gói cùng EXE.
