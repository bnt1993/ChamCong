# Quản lý nghỉ phép

Web app tiếng Việt cho nhiều bộ phận, khu vực, nhóm và bốn ca 1, 2, HC1, HC2. Ca chỉ dùng để tính giờ nghỉ và cảnh báo số người nghỉ cùng ca. Viết bằng Python, Flask, Waitress, SQLite và openpyxl. Quy trình tham khảo [Leave2Day](https://github.com/Nadio75/Leave2Day). Mã và giao diện được viết mới. Ứng dụng chạy độc lập với Chấm công V6 ở thư mục cha, không đọc hoặc thay đổi `chamcong.db`.

## Bản EXE trên Windows 64-bit

Tải [NghiPhep.exe](https://github.com/bnt1993/ChamCong/releases/download/nghiphep-v1.5.0/NghiPhep.exe) vào thư mục có quyền ghi. Bản độc lập chưa ký số, không yêu cầu cài Python hay Excel.

1. Mở NghiPhep.exe và giữ cửa sổ máy chủ mở. Trình duyệt sẽ mở [trang đăng nhập](http://127.0.0.1:8766).
2. Lần đầu dùng mã cạnh dòng **Setup code** để tạo tài khoản Admin. Nếu nâng cấp, dừng bản cũ và sao lưu thư mục `instance` trước khi thay EXE. Đặt EXE cạnh thư mục `instance` cũ. Chọn **Khởi tạo Admin bằng mã máy chủ** và dùng ID mới. Tài khoản Head hiện tại giữ nguyên. Khu vực và bộ phận cũ mặc định là **Chung**.
3. Dữ liệu nằm trong `instance/leave.db` cạnh EXE. Không chạy hai bản cùng lúc trên cùng cơ sở dữ liệu. Đóng bằng Ctrl+C.
4. Để thử bằng dữ liệu mẫu, mở terminal trong thư mục chứa EXE và chạy `.\NghiPhep.exe --demo --port 8767`. Tùy chọn `--no-open` tắt tự mở trình duyệt.

## Chạy mã nguồn Python trên Windows

Cài Python 3.11 trở lên. Giải nén cả repo rồi mở thư mục **NghiPhep**. Lần đầu cần Internet để cài thư viện. Giữ cửa sổ máy chủ mở khi dùng. Dừng bằng Ctrl+C.

- **ThuDemo.bat** mở [bản thử](http://127.0.0.1:8767) trên máy này. Dữ liệu giả được lưu trong `instance/demo.db`. Không nhập dữ liệu nhân sự thật vào demo.
- **MoApp.bat** mở [bản dùng riêng](http://127.0.0.1:8766). Lần đầu, lấy mã cạnh dòng **Setup code** ở cửa sổ máy chủ để tạo tài khoản Admin. Mật khẩu cần ít nhất 7 ký tự, gồm chữ in hoa, chữ số và ký tự đặc biệt. Nếu đóng cửa sổ trước khi tạo tài khoản, dùng mã mới khi mở lại.

Các tài khoản dưới đây chỉ có trong bản thử. Mật khẩu chung là `Demo@12345`.

| Mã | Vai trò | Phạm vi |
| --- | --- | --- |
| ADMIN | Admin | Nhân sự, phân quyền và lịch nghỉ chung |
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

## Nhân sự và phân quyền

1. Đăng nhập Admin, chọn **Nhân sự → Tải file mẫu** hoặc tải [NhanSu-Mau.xlsx](https://github.com/bnt1993/ChamCong/releases/download/nghiphep-v1.5.0/NhanSu-Mau.xlsx). Điền các cột **ID, Họ và Tên, Khu vực, Nhóm, Bộ phận, Chức vụ** trên trang đầu tiên, bắt đầu ở dòng 2. Giữ cột ID ở dạng văn bản để giữ số 0 đầu. Mẫu cũ 5 cột vẫn nhập được và để trống chức vụ. Mẫu mới cần điền đủ 6 cột.
2. Chọn **Nhập Excel**, chọn ca và nhập tối đa 200 người cùng ca mỗi lần. Nếu có ID trùng, dòng thiếu hoặc công thức, ứng dụng hủy toàn bộ lần nhập. Tệp mẫu dùng để thêm người mới. Để cập nhật người đã có, chọn **Phân quyền** ở dòng tương ứng.
3. Mỗi tài khoản nhập từ Excel có quyền Employee. Chức vụ là thông tin hồ sơ, không tự cấp quyền. Admin có thể tìm theo chức vụ và cập nhật ngay trong mục Phân quyền. Tệp **TaiKhoan-Moi.xlsx** tải xuống một lần chứa mật khẩu tạm 6 chữ số riêng cho từng người, kể cả số 0 ở đầu. Bảo quản tệp, gửi riêng từng mật khẩu và xóa tệp sau khi bàn giao. Khi cần, Admin đặt lại mật khẩu tạm trong **Phân quyền**. Người dùng phải đổi mật khẩu tạm trước khi sử dụng.
4. Chọn vai trò **Head of Department** cho người phụ trách bộ phận, **Supervisor** cho người duyệt của nhóm. Tên bộ phận, khu vực và nhóm phải khớp chính xác. Supervisor quản lý nhóm chính và có thể được giao thêm các nhóm khác cùng bộ phận. Một trong các Supervisor được phân công có thể xử lý đơn của nhóm. Head chỉ xem đơn nhân viên trong bộ phận và duyệt đơn của Supervisor.
5. Admin quản lý mọi tài khoản và lịch chung, không được duyệt đơn hoặc xem lý do nghỉ. Thay đổi tài khoản sẽ đăng xuất các phiên cũ. Không thể tự khóa hoặc hạ quyền Admin của chính mình. Không chuyển nhóm, ca, quyền hoặc khóa người đang chờ duyệt hoặc có phép đã duyệt chưa kết thúc. Khi đổi người duyệt, bố trí người thay thế trước nếu còn đơn chờ.
6. Trong **Cài đặt ca**, chọn thời lượng và ngưỡng cảnh báo cho từng ca. Mặc định cảnh báo khi quá 2 người mỗi ca trong cùng bộ phận mỗi ngày.

## Mật khẩu và đăng nhập

- Admin dùng đúng 6 chữ số khi tạo mật khẩu tạm hoặc cấp lại mật khẩu. Nhập sai mật khẩu tạm 5 lần trong 10 phút sẽ bị chặn đến hết khoảng thời gian đó. Mật khẩu đã cấp ở phiên bản cũ vẫn dùng được cho đến khi đổi.
- Lúc khởi tạo Admin, đổi mật khẩu tạm hoặc đổi mật khẩu trong hồ sơ, các dấu tích cho biết điều kiện đã đạt. Mật khẩu mới phải có 7–128 ký tự, ít nhất một chữ in hoa, một chữ số 0–9 và một ký tự đặc biệt như !, @ hoặc #. Khoảng trắng không tính là ký tự đặc biệt.
- Chỉ tích **Ghi nhớ tên đăng nhập và mật khẩu** trên trình duyệt cá nhân. Trong 30 ngày, bất cứ ai dùng hồ sơ trình duyệt đó cũng có thể chọn tài khoản đã lưu để đăng nhập. Mỗi tài khoản có mã ngẫu nhiên riêng trong cookie HttpOnly. Máy chủ lưu bản băm của mã. Ứng dụng không ghi mật khẩu vào cookie hay localStorage.
- **Đổi tài khoản** kết thúc phiên và giữ tài khoản trong danh sách. **Đăng xuất và quên** hoặc **Quên** xóa lượt ghi nhớ đó. Đổi mật khẩu, đặt lại mật khẩu hoặc cập nhật tài khoản qua Admin sẽ hủy các lượt ghi nhớ cũ. Khi dùng mật khẩu tạm, chỉ ghi nhớ sau khi đổi mật khẩu thành công.

## Lịch nghỉ chung

### Lịch lễ Việt Nam tự động

Ứng dụng tự tạo lịch từ năm 2026 khi khởi động, có thể dùng ngoại tuyến. Lịch chung mặc định dành cho nhân viên làm thứ Hai đến thứ Bảy và nghỉ Chủ nhật. Nếu ngày lễ rơi vào Chủ nhật, ứng dụng xếp nghỉ bù sau kỳ lễ theo lịch làm việc này. Không tự áp dụng hoán đổi lịch làm việc của khối hành chính. Không có quy tắc riêng theo quốc tịch hoặc ngày nghỉ tuần riêng cho từng ca.

| Năm | Tết Nguyên đán mặc định | Quốc khánh mặc định | Hướng dẫn |
| --- | --- | --- | --- |
| 2026 | 16–20/02 | 01–02/09 | [9441/TB-BNV](https://xaydungchinhsach.chinhphu.vn/lich-nghi-tet-am-lich-nghi-le-quoc-khanh-2026-cua-can-bo-cong-chuc-vien-chuc-nguoi-lao-dong-thanh-pho-ha-noi-119251024164121427.htm) |
| 2027 | 04–08/02, nghỉ bù 09/02 | 02–03/09 | [11483/TB-BNV](https://luutru.moha.gov.vn/tin-tong-hop/lich-nghi-tet-nguyen-dan-dinh-mui-va-le-quoc-khanh-nam-2027.htm) |

Admin mở **Lịch nghỉ → Chọn lịch Tết và Quốc khánh** ở năm cần điều chỉnh. Chọn 1, 2 hoặc 3 ngày trước mùng Một trong kỳ nghỉ 5 ngày và chọn ngày 01/09 hoặc 03/09 cùng với 02/09. **Về mặc định** khôi phục phương án gợi ý cho năm đó. Hãy kiểm tra lại phương án thực tế của công ty, đặc biệt với năm 2026. Khi nâng cấp, ứng dụng giữ nguyên lịch đã nhập riêng và nhận diện các kỳ nghỉ đã nhập nếu xác định được một phương án duy nhất.

Lịch gồm 01/01, Tết âm lịch, Giỗ Tổ Hùng Vương, 30/04, 01/05, Quốc khánh, 24/11 từ năm 2026 và 27/07 từ năm 2027. Căn cứ đối chiếu ngày 22/12/2026 gồm [Điều 111 và 112 Bộ luật Lao động](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/02/18-vbhn-vpqh.pdf), [Nghị quyết 28/2026/QH16](https://xaydungchinhsach.chinhphu.vn/toan-van-nghi-quyet-so-28-2026-qh16-ve-phat-trien-van-hoa-viet-nam-119260508142130402.htm) và [Luật 52/2026/QH16](https://vanban.chinhphu.vn/?classid=1&docid=220665&pageid=27160&typegroupid=3).

Từ 2028 đến 2100, các ngày lễ hiển thị **Dự kiến** và được dùng để tạm tính phép. Ngày âm được quy đổi theo lịch Việt Nam. Dữ liệu không tự tải văn bản pháp luật mới từ Internet. Đối chiếu thông báo từng năm để chọn lại phương án hoặc cập nhật phiên bản khi quy định thay đổi. Trước 2026 chỉ áp dụng ngày nghỉ đã nhập thủ công.

**Khi nâng cấp**, sao lưu thư mục instance trước khi mở bản mới. Ngày lễ tự động được loại khỏi phép của các đơn đang chờ và đã duyệt, bao gồm cả các đơn cũ. Lịch nhập riêng cũng được giữ lại nếu trùng lễ. Một ngày chỉ được tính một lần. Xóa lịch riêng không xóa ngày lễ tự động.

### Ngày nghỉ do công ty bố trí

Admin vào **Lịch nghỉ → Thêm ngày nghỉ**, chọn **Ngày lễ** hoặc **Nghỉ theo lịch công ty**, đặt tên và chọn khoảng ngày. Có thể đặt lịch qua năm mới, tối đa 366 ngày một lần. Lưu một khoảng trùng ngày cũ sẽ thay thế tên và loại của những ngày trùng. Dùng **Sửa** để đổi thông tin hoặc dấu × để xóa từng ngày.

Mọi tài khoản xem được lịch tháng và cả năm. Chạm tháng để xem chi tiết. Chủ nhật và các ngày nghỉ chung không trừ phép. Việc thêm hoặc xóa lịch chung áp dụng cả cho đơn đang chờ và đã duyệt, bao gồm ngày trong quá khứ. Tổng ngày, giờ và báo cáo được tính lại. Nếu đơn đang chờ trùng toàn bộ lịch nghỉ, người gửi cần sửa hoặc hủy đơn.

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

Tổng giờ nghỉ bằng số ngày nghỉ hợp lệ nhân thời lượng ca. Ứng dụng tự tính khi thay đổi ngày và lưu theo phút. Admin có thể điều chỉnh thời lượng tại **Nhân sự → Cài đặt ca** cho đơn mới. Các đơn đã gửi giữ thời lượng lúc tạo, kể cả khi sửa khoảng nghỉ. Thời lượng ca không được lấy từ V6.

Khi nâng cấp, dừng ứng dụng và sao lưu thư mục `instance` trước khi thay mã nguồn. Giữ nguyên thư mục này khi chạy lại. Cơ sở dữ liệu được nâng cấp tự động. Đơn cũ dùng ngày gửi làm ngày viết đơn, ngày nghỉ hợp lệ đầu tiên và cuối cùng làm khoảng nghỉ. Kiểm tra lại quy đổi ca theo bảng trên trước khi sử dụng.

Khi khởi động phiên bản duyệt một cấp, ứng dụng tự xử lý các đơn nhân viên đang chờ Head. Nếu thao tác cuối cùng là xác nhận bước 1 của Supervisor, đơn chuyển thành đã duyệt. Nếu thiếu xác nhận hợp lệ, đơn trở về chờ Supervisor. Đơn của Supervisor đang chờ Head và các đơn đã kết thúc giữ nguyên. Quá trình chuyển đổi không gửi thư.

## Quy tắc duyệt và tính phép

- Mỗi đơn chỉ cần một người duyệt. Supervisor duyệt hoặc từ chối đơn của Employee cùng nhóm. Head of Department chỉ xem các đơn nhân viên, chỉ duyệt hoặc từ chối đơn do Supervisor gửi. Head of Department không gửi đơn cho chính mình.
- Người gửi có thể hủy khi đơn đang chờ. Từ chối phải có lý do. Đơn đã duyệt được khóa. Mục Phê duyệt hiển thị đơn đang chờ bạn ở mọi tháng.
- Tính theo ngày trọn vẹn từ thứ Hai tới thứ Bảy, bỏ Chủ nhật và ngày công ty nghỉ. Cho phép nhập bù ngày đã qua. Nghỉ qua năm cần tách đơn. Ứng dụng không đặt hạn mức phép năm cá nhân và không chặn đơn theo số ngày phép đã dùng.
- **Phép năm đã sử dụng** cộng số ngày AL đã duyệt từ đầu năm đang xem đến hết hôm nay theo giờ Việt Nam. Khi xem năm trước, ứng dụng tính trọn năm đó. Ngày nghỉ trong tương lai chưa tính, kể cả khi đơn đã duyệt. Đơn đang chờ, bị từ chối, đã hủy và các loại phép khác đều không tính. Ví dụ, nếu đã duyệt 3 ngày AL nhưng hôm nay mới là ngày nghỉ đầu tiên thì tổng tăng 1 ngày. Employee và Supervisor xem số cá nhân ở Tổng quan. Admin xem số của từng người ở mục Nhân sự.
- Tính số người đăng ký theo ca, ngày trong toàn bộ phận, gồm đơn đang chờ và đã duyệt. Vượt ngưỡng sẽ cảnh báo khi lập đơn và duyệt, vẫn cho phép tiếp tục. Nhấn ngày trên lịch để xem số lượng. Employee chỉ xem số tổng hợp của ca mình và chi tiết cá nhân. Supervisor chỉ xem thông tin nhân viên trong nhóm và đơn của mình.
- **Xuất Excel** theo tháng trên màn hình, gồm Tổng hợp, Đơn nghỉ và Theo ngày. Báo cáo lấy toàn bộ dữ liệu trong phạm vi quyền của tháng, không phụ thuộc ô tìm kiếm trên danh sách. Trang Đơn nghỉ hiển thị tổng số giờ nghỉ của cả đơn ngay sau cột Đến ngày. Cột Giờ nghỉ trong tháng, trang Tổng hợp và trang Theo ngày chỉ tính phần thuộc tháng xuất. Giờ trong Excel ở dạng số thập phân, ví dụ 8,5 tương ứng 8 giờ 30 phút. Báo cáo bỏ nội dung lý do và đường dẫn minh chứng.
- Minh chứng là liên kết HTTPS. Chỉ cấp quyền đọc tài liệu cho người cần xét duyệt.

## Vận hành

Dữ liệu riêng nằm ở `instance/leave.db`. Giữ thư mục trên ổ đĩa máy chủ, phân quyền thư mục và sao lưu khi đã dừng app. Không đưa tệp cơ sở dữ liệu, báo cáo và mật khẩu lên Git. Phiên đăng nhập hết hiệu lực sau khi khởi động lại máy chủ.

Mặc định ứng dụng chỉ nghe trên 127.0.0.1. Khi dùng chung, chạy một máy chủ duy nhất và cấu hình reverse proxy HTTPS nội bộ tới 127.0.0.1:8766. Đặt biến môi trường `LEAVE_HTTPS=1` khi phục vụ qua HTTPS. Đăng nhập bằng URL nội bộ từ điện thoại và máy tính. Không công khai máy chủ hay dùng HTTP để truyền dữ liệu nhân viên thật.

Email là tùy chọn. Đặt ba biến môi trường `LEAVE_SMTP_HOST`, `LEAVE_SMTP_USER` (địa chỉ gửi) và `LEAVE_SMTP_PASSWORD` trên máy chủ trước khi chạy. Ứng dụng dùng SMTP SSL cổng 465. Bản thử không gửi thư. Lỗi gửi thư được ghi ở cửa sổ máy chủ, không thay đổi trạng thái đơn và không tự gửi lại.
