# BNT Works · Nghỉ phép

Web app tiếng Việt cho một bộ phận có nhiều nhóm và bốn ca A, B, C, D. Viết bằng Python, Flask, Waitress, SQLite và openpyxl. Quy trình tham khảo [Leave2Day](https://github.com/Nadio75/Leave2Day). Mã và giao diện được viết mới. Ứng dụng chạy độc lập với Chấm công V6 ở thư mục cha, không đọc hoặc thay đổi `chamcong.db`.

## Chạy trên Windows

Cài Python 3.11 trở lên. Giải nén cả repo rồi mở thư mục **NghiPhep**. Lần đầu cần Internet để cài thư viện. Giữ cửa sổ máy chủ mở khi dùng. Dừng bằng Ctrl+C.

- **ThuDemo.bat** mở [bản thử](http://127.0.0.1:8767) trên máy này. Dữ liệu giả được lưu trong `instance/demo.db`. Không nhập dữ liệu nhân sự thật vào demo.
- **MoApp.bat** mở [bản dùng riêng](http://127.0.0.1:8766). Lần đầu, lấy mã cạnh dòng **Setup code** ở cửa sổ máy chủ để tạo tài khoản Head of Department. Mật khẩu tối thiểu 10 ký tự. Nếu đóng cửa sổ trước khi tạo tài khoản, dùng mã mới khi mở lại.

Các tài khoản dưới đây chỉ có trong bản thử. Mật khẩu chung là `Demo@12345`.

| Mã | Vai trò | Phạm vi |
| --- | --- | --- |
| NV01 | Employee | Đơn cá nhân, nhóm Kho nhập |
| SUP | Supervisor | Kho nhập |
| SUP2 | Supervisor | Kho xuất |
| HOD | Head of Department | Cả hai nhóm |

Để thử, đăng nhập NV01, chọn ngày chưa có đơn trên lịch và gửi đơn. Đăng xuất, dùng SUP mở **Phê duyệt** và chọn **Duyệt và chuyển tiếp**. Dùng HOD để **Duyệt cuối**. Đăng nhập NV01 để xem lịch sử và số dư. Trên điện thoại, chạm ảnh đại diện góc phải để đổi mật khẩu hoặc đăng xuất.

## Chạy từ terminal

Từ thư mục NghiPhep, chạy các lệnh sau trong môi trường Python riêng.

```sh
python -m pip install -r requirements.txt
python app.py --demo --open --port 8767
```

Chạy `python app.py --open` để dùng dữ liệu riêng. Chạy `python -m unittest -v` để kiểm thử với cơ sở dữ liệu tạm.

## Thiết lập cho bộ phận

1. Head of Department mở **Nhân sự & ca**, thêm Supervisor trước, sau đó thêm Employee. Chọn đúng tên nhóm từ gợi ý. Tên nhóm phải khớp. Mọi Supervisor cùng nhóm đều có thể xử lý đơn của nhóm đó. Chỉ cần một Supervisor duyệt.
2. Gán ca A/B/C/D và hạn mức phép năm theo người. Mẫu nhập gợi ý 12 ngày, có thể đổi. Mỗi người có một ca cố định. Ca và nhóm được lưu theo thời điểm gửi đơn. Chuyển ca, chuyển nhóm hoặc khóa tài khoản được chặn khi còn đơn đang chờ hoặc nghỉ đã duyệt chưa kết thúc. Quyền xem đơn cũ của Supervisor dựa trên nhóm lúc nộp.
3. Đặt ngưỡng nghỉ mỗi ca cho cả bộ phận, mặc định 2 người/ngày. Chọn ngày công ty nghỉ trước khi nhân viên gửi đơn. Nhập lại ngày để bỏ ngày nghỉ. Không tính lại đơn cũ.
4. Đăng ký email khi tạo tài khoản nếu dùng thông báo. Người dùng có thể thay email khi đổi mật khẩu. Head of Department có thể đặt lại mật khẩu cho hai vai trò còn lại.

## Quy tắc duyệt và tính phép

- Employee gửi đơn cho Supervisor cùng nhóm, sau đó Head of Department duyệt cuối. Supervisor xin nghỉ trực tiếp với Head of Department. Head of Department không gửi đơn cho chính mình. Không có vai trò Admin hoặc HR.
- Người gửi có thể hủy trước khi duyệt cuối. Từ chối phải có lý do. Đơn đã duyệt cuối được khóa. Mục Phê duyệt hiển thị đơn đang chờ bạn ở mọi tháng.
- Tính theo ngày trọn vẹn từ thứ Hai tới thứ Bảy, bỏ Chủ nhật và ngày công ty nghỉ. Cho phép nhập bù ngày đã qua. Nghỉ qua năm cần tách đơn. Hạn mức được áp dụng cho từng năm, không chuyển phép tồn. Chỉ phép năm (AL) trừ số dư sau khi duyệt cuối. Đơn AL đang chờ giữ chỗ để tránh đăng ký vượt hạn mức. Các loại khác chỉ được ghi nhận.
- Tính số người đăng ký theo ca, ngày trong toàn bộ phận, gồm đơn đang chờ và đã duyệt. Vượt ngưỡng sẽ cảnh báo khi lập đơn và duyệt, vẫn cho phép tiếp tục. Nhấn ngày trên lịch để xem số lượng. Employee chỉ xem số tổng hợp của ca mình và chi tiết cá nhân. Supervisor chỉ xem thông tin nhân viên trong nhóm và đơn của mình.
- **Xuất Excel** theo tháng trên màn hình, gồm Tổng hợp, Đơn nghỉ và Theo ngày. Báo cáo lấy toàn bộ dữ liệu trong phạm vi quyền của tháng, không phụ thuộc ô tìm kiếm trên danh sách. Đơn qua tháng chỉ tính ngày thuộc tháng xuất. Báo cáo bỏ nội dung lý do và đường dẫn minh chứng.
- Minh chứng là liên kết HTTPS. Chỉ cấp quyền đọc tài liệu cho người cần xét duyệt.

## Vận hành

Dữ liệu riêng nằm ở `instance/leave.db`. Giữ thư mục trên ổ đĩa máy chủ, phân quyền thư mục và sao lưu khi đã dừng app. Không đưa tệp cơ sở dữ liệu, báo cáo và mật khẩu lên Git. Phiên đăng nhập hết hiệu lực sau khi khởi động lại máy chủ.

Mặc định ứng dụng chỉ nghe trên 127.0.0.1. Khi dùng chung, chạy một máy chủ duy nhất và cấu hình reverse proxy HTTPS nội bộ tới 127.0.0.1:8766. Đặt biến môi trường `LEAVE_HTTPS=1` khi phục vụ qua HTTPS. Đăng nhập bằng URL nội bộ từ điện thoại và máy tính. Không công khai máy chủ hay dùng HTTP để truyền dữ liệu nhân viên thật.

Email là tùy chọn. Đặt ba biến môi trường `LEAVE_SMTP_HOST`, `LEAVE_SMTP_USER` (địa chỉ gửi) và `LEAVE_SMTP_PASSWORD` trên máy chủ trước khi chạy. Ứng dụng dùng SMTP SSL cổng 465. Bản thử không gửi thư. Lỗi gửi thư được ghi ở cửa sổ máy chủ, không thay đổi trạng thái đơn và không tự gửi lại.
