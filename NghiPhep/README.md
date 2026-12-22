# BNT Works · Nghỉ phép

Web app tiếng Việt cho một bộ phận có nhiều nhóm và bốn ca 1, 2, HC1, HC2. Ca chỉ dùng để tính giờ nghỉ và cảnh báo số người nghỉ cùng ca. Viết bằng Python, Flask, Waitress, SQLite và openpyxl. Quy trình tham khảo [Leave2Day](https://github.com/Nadio75/Leave2Day). Mã và giao diện được viết mới. Ứng dụng chạy độc lập với Chấm công V6 ở thư mục cha, không đọc hoặc thay đổi `chamcong.db`.

## Bản EXE trên Windows 64-bit

Tải [NghiPhep.exe](https://github.com/bnt1993/ChamCong/releases/download/nghiphep-v1.2.0/NghiPhep.exe) vào thư mục có quyền ghi. Bản độc lập chưa ký số, không yêu cầu cài Python hay Excel.

1. Mở NghiPhep.exe và giữ cửa sổ máy chủ mở. Trình duyệt sẽ mở [trang đăng nhập](http://127.0.0.1:8766).
2. Lần đầu dùng mã cạnh dòng **Setup code** để tạo tài khoản Head of Department. Nếu đang dùng bản Python, hãy dừng bản cũ, sao lưu thư mục `instance`, sau đó đặt EXE cạnh thư mục này để dùng tiếp dữ liệu.
3. Dữ liệu nằm trong `instance/leave.db` cạnh EXE. Không chạy hai bản cùng lúc trên cùng cơ sở dữ liệu. Đóng bằng Ctrl+C.
4. Để thử bằng dữ liệu mẫu, mở terminal trong thư mục chứa EXE và chạy `.\NghiPhep.exe --demo --port 8767`. Tùy chọn `--no-open` tắt tự mở trình duyệt.

## Chạy mã nguồn Python trên Windows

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

Để thử, đăng nhập NV01, chọn ngày chưa có đơn trên lịch và gửi đơn. Đăng xuất, dùng SUP mở **Phê duyệt** và chọn **Duyệt đơn**. Đơn NV01 hoàn tất ngay. HOD xem kết quả trong **Đơn nghỉ phép**. Để thử quyền duyệt của HOD, dùng SUP tạo đơn cá nhân rồi đăng nhập HOD và mở **Phê duyệt**. Đăng nhập NV01 để xem lịch sử và tổng số ngày phép năm đã sử dụng. Trên điện thoại, chạm ảnh đại diện góc phải để đổi mật khẩu hoặc đăng xuất.

## Chạy từ terminal

Từ thư mục NghiPhep, chạy các lệnh sau trong môi trường Python riêng.

```sh
python -m pip install -r requirements.txt
python app.py --demo --open --port 8767
```

Chạy `python app.py --open` để dùng dữ liệu riêng. Chạy `python -m unittest -v` để kiểm thử với cơ sở dữ liệu tạm.

## Thiết lập cho bộ phận

1. Head of Department mở **Nhân sự & ca**, thêm Supervisor trước, sau đó thêm Employee. Chọn đúng tên nhóm từ gợi ý. Tên nhóm phải khớp. Mọi Supervisor cùng nhóm đều có thể xử lý đơn của nhóm đó. Chỉ cần một Supervisor duyệt.
2. Gán ca 1, 2, HC1 hoặc HC2 cho từng người. Mỗi người có một ca cố định. Ca và nhóm được lưu theo thời điểm gửi đơn. Chuyển ca, chuyển nhóm hoặc khóa tài khoản được chặn khi còn đơn đang chờ hoặc nghỉ đã duyệt chưa kết thúc. Quyền xem đơn cũ của Supervisor dựa trên nhóm lúc nộp.
3. Đặt ngưỡng nghỉ mỗi ca cho cả bộ phận, mặc định 2 người/ngày. Chọn ngày công ty nghỉ trước khi nhân viên gửi đơn. Nhập lại ngày để bỏ ngày nghỉ. Không tính lại đơn cũ.
4. Đăng ký email khi tạo tài khoản nếu dùng thông báo. Người dùng có thể thay email khi đổi mật khẩu. Head of Department có thể đặt lại mật khẩu cho hai vai trò còn lại.

## Tạo và sửa đơn

Chọn **Tạo đơn**, kiểm tra **Ngày viết đơn** (mặc định hôm nay theo giờ Việt Nam), chọn **Từ ngày**, **Đến ngày**, mã phép và điền lý do. Có thể chọn ngày viết khác mà vẫn giữ nguyên thời điểm gửi thực tế. Các mã gồm AL (phép năm), SL (nghỉ ốm), UL (không lương), MAT (thai sản), BL (tang chế) và EO (việc riêng).

Trong **Đơn nghỉ phép**, bấm **Sửa đơn** để thay đổi đơn của chính mình trước khi được xử lý. Employee sửa khi đang chờ Supervisor. Supervisor sửa đơn cá nhân khi đang chờ Head. Sau khi có người duyệt, từ chối hoặc hủy đơn thì không thể sửa nữa. Ứng dụng lưu lịch sử chỉnh sửa, kiểm tra lại trùng ngày và cảnh báo theo ca. Nếu người duyệt đã mở bản cũ, họ cần mở lại để xem nội dung mới.

Hai cột **Xác nhận Sup** và **Xác nhận Head** hiển thị kết quả, người xử lý và thời điểm xác nhận. Đơn nhân viên có cột Head ghi “Chỉ xem”. Đơn do Supervisor lập có cột Sup ghi “Không áp dụng”. Lịch sử các quyết định đã có từ bản cũ vẫn được giữ lại.

## Tổng số giờ nghỉ

| Ca | Mã lưu trước đây | Giờ nghỉ trọn ngày | Hai ngày |
| --- | --- | --- | --- |
| 1 | A | 8 giờ 30 phút | 17 giờ |
| 2 | B | 8 giờ 30 phút | 17 giờ |
| HC1 | C | 8 giờ 30 phút | 17 giờ |
| HC2 | D | 9 giờ 30 phút | 19 giờ |

Tổng giờ nghỉ bằng số ngày nghỉ hợp lệ nhân thời lượng ca. Ứng dụng tự tính khi thay đổi ngày và lưu theo phút. Head of Department có thể điều chỉnh thời lượng tại **Nhân sự & ca** cho đơn mới. Các đơn đã gửi giữ thời lượng lúc tạo, kể cả khi sửa khoảng nghỉ. Thời lượng ca không được lấy từ V6.

Khi nâng cấp, dừng ứng dụng và sao lưu thư mục `instance` trước khi thay mã nguồn. Giữ nguyên thư mục này khi chạy lại. Cơ sở dữ liệu được nâng cấp tự động. Đơn cũ dùng ngày gửi làm ngày viết đơn, ngày nghỉ hợp lệ đầu tiên và cuối cùng làm khoảng nghỉ. Kiểm tra lại quy đổi ca theo bảng trên trước khi sử dụng.

Khi khởi động phiên bản duyệt một cấp, ứng dụng tự xử lý các đơn nhân viên đang chờ Head. Nếu thao tác cuối cùng là xác nhận bước 1 của Supervisor, đơn chuyển thành đã duyệt. Nếu thiếu xác nhận hợp lệ, đơn trở về chờ Supervisor. Đơn của Supervisor đang chờ Head và các đơn đã kết thúc giữ nguyên. Quá trình chuyển đổi không gửi thư.

## Quy tắc duyệt và tính phép

- Mỗi đơn chỉ cần một người duyệt. Supervisor duyệt hoặc từ chối đơn của Employee cùng nhóm. Head of Department chỉ xem các đơn nhân viên, chỉ duyệt hoặc từ chối đơn do Supervisor gửi. Head of Department không gửi đơn cho chính mình. Không có vai trò Admin hoặc HR.
- Người gửi có thể hủy khi đơn đang chờ. Từ chối phải có lý do. Đơn đã duyệt được khóa. Mục Phê duyệt hiển thị đơn đang chờ bạn ở mọi tháng.
- Tính theo ngày trọn vẹn từ thứ Hai tới thứ Bảy, bỏ Chủ nhật và ngày công ty nghỉ. Cho phép nhập bù ngày đã qua. Nghỉ qua năm cần tách đơn. Ứng dụng không đặt hạn mức phép năm cá nhân và không chặn đơn theo số ngày phép đã dùng.
- **Phép năm đã sử dụng** cộng số ngày AL đã duyệt từ đầu năm đang xem đến hết hôm nay theo giờ Việt Nam. Khi xem năm trước, ứng dụng tính trọn năm đó. Ngày nghỉ trong tương lai chưa tính, kể cả khi đơn đã duyệt. Đơn đang chờ, bị từ chối, đã hủy và các loại phép khác đều không tính. Ví dụ, nếu đã duyệt 3 ngày AL nhưng hôm nay mới là ngày nghỉ đầu tiên thì tổng tăng 1 ngày. Employee và Supervisor xem số cá nhân ở Tổng quan. Head xem số của từng người ở Nhân sự & ca.
- Tính số người đăng ký theo ca, ngày trong toàn bộ phận, gồm đơn đang chờ và đã duyệt. Vượt ngưỡng sẽ cảnh báo khi lập đơn và duyệt, vẫn cho phép tiếp tục. Nhấn ngày trên lịch để xem số lượng. Employee chỉ xem số tổng hợp của ca mình và chi tiết cá nhân. Supervisor chỉ xem thông tin nhân viên trong nhóm và đơn của mình.
- **Xuất Excel** theo tháng trên màn hình, gồm Tổng hợp, Đơn nghỉ và Theo ngày. Báo cáo lấy toàn bộ dữ liệu trong phạm vi quyền của tháng, không phụ thuộc ô tìm kiếm trên danh sách. Trang Đơn nghỉ hiển thị tổng số giờ nghỉ của cả đơn ngay sau cột Đến ngày. Cột Giờ nghỉ trong tháng, trang Tổng hợp và trang Theo ngày chỉ tính phần thuộc tháng xuất. Giờ trong Excel ở dạng số thập phân, ví dụ 8,5 tương ứng 8 giờ 30 phút. Báo cáo bỏ nội dung lý do và đường dẫn minh chứng.
- Minh chứng là liên kết HTTPS. Chỉ cấp quyền đọc tài liệu cho người cần xét duyệt.

## Vận hành

Dữ liệu riêng nằm ở `instance/leave.db`. Giữ thư mục trên ổ đĩa máy chủ, phân quyền thư mục và sao lưu khi đã dừng app. Không đưa tệp cơ sở dữ liệu, báo cáo và mật khẩu lên Git. Phiên đăng nhập hết hiệu lực sau khi khởi động lại máy chủ.

Mặc định ứng dụng chỉ nghe trên 127.0.0.1. Khi dùng chung, chạy một máy chủ duy nhất và cấu hình reverse proxy HTTPS nội bộ tới 127.0.0.1:8766. Đặt biến môi trường `LEAVE_HTTPS=1` khi phục vụ qua HTTPS. Đăng nhập bằng URL nội bộ từ điện thoại và máy tính. Không công khai máy chủ hay dùng HTTP để truyền dữ liệu nhân viên thật.

Email là tùy chọn. Đặt ba biến môi trường `LEAVE_SMTP_HOST`, `LEAVE_SMTP_USER` (địa chỉ gửi) và `LEAVE_SMTP_PASSWORD` trên máy chủ trước khi chạy. Ứng dụng dùng SMTP SSL cổng 465. Bản thử không gửi thư. Lỗi gửi thư được ghi ở cửa sổ máy chủ, không thay đổi trạng thái đơn và không tự gửi lại.
