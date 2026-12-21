# BNT Works – Chấm công V3

Chấm công nhân viên theo lịch 6 ngày mỗi tuần. Nhân viên khai ngày và giờ nghỉ phép. Supervisor duyệt theo nhóm, Head of duyệt cuối theo bộ phận. Admin quản lý tài khoản và ngày nghỉ chung.

## Chạy thử trên Windows

1. Cài Python 3.11 trở lên. Ứng dụng chỉ dùng thư viện chuẩn.
2. Tải và giải nén mã nguồn, sau đó mở `MoApp.bat`.
3. Vào [ứng dụng trên máy này](http://127.0.0.1:8765), đặt mật khẩu cho `ADMIN` và đăng nhập để tạo tài khoản.

Xem [hướng dẫn sử dụng và nâng cấp](HuongDan.txt) để thiết lập nhóm, thử nghiệm trên mạng nội bộ và chuyển dữ liệu từ V2.

## Dữ liệu và kiểm thử

Dữ liệu nằm trong `chamcong.db`. Dừng ứng dụng trước khi sao lưu. Không đưa cơ sở dữ liệu hoặc thông tin nhân viên lên GitHub. Chế độ LAN dùng HTTP, chỉ dùng dữ liệu mẫu trong mạng thử nghiệm cô lập.

Chạy `python test_app.py` để kiểm thử trên cơ sở dữ liệu tạm.
