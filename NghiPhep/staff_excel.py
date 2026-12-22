"""The six-column staff register and one-time credential workbook."""
import io
import re
from pathlib import Path
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

HEADERS = ['ID', 'Họ và Tên', 'Khu vực', 'Nhóm', 'Bộ phận', 'Chức vụ']
LIMIT = 200


def workbook(accounts=None):
    book = Workbook()
    sheet = book.active
    template = accounts is None
    sheet.title = 'Nhân sự' if template else 'Tài khoản mới'
    sheet.append(HEADERS if template else ['ID', 'Họ và Tên', 'Mật khẩu tạm'])
    sheet.freeze_panes = 'B2'
    sheet.row_dimensions[1].height = 28
    for cell, width in zip(sheet[1], (22, 36, 32, 26, 32, 32)):
        sheet.column_dimensions[cell.column_letter].width = width
        cell.font = Font(bold=True, color='FFFFFF', size=12)
        cell.fill = PatternFill('solid', fgColor='264BA8')
    if template:
        sheet.column_dimensions["A"].number_format = "@"

        check = DataValidation(type='textLength', operator='between', formula1='1',
                               formula2='32', showErrorMessage=True, allow_blank=True)
        check.error = 'ID cần từ 1 đến 32 ký tự.'
        sheet.add_data_validation(check)
        check.add(f'A2:A{LIMIT+1}')
        info = book.create_sheet('Hướng dẫn')
        info.column_dimensions['A'].width = 108
        for line in ['Quản lý nghỉ phép  •  Nhập nhân sự',
                     f'Điền đủ 6 cột trên trang Nhân sự từ dòng 2. Tối đa {LIMIT} người mỗi lần nhập.',
                     'Giữ định dạng văn bản ở cột ID để giữ số 0 đầu. Mỗi ID chỉ xuất hiện một lần.',
                     'ID gồm chữ A–Z, số, dấu chấm, gạch dưới hoặc gạch ngang. Không dùng công thức.',
                     'Ví dụ     00125     |     Nguyễn Văn An     |     Kho A     |     Nhập hàng     |     Vận hành     |     Thủ kho',
                     'Chức vụ dùng cho hồ sơ. Admin chọn ca khi nhập và phân quyền sau khi tạo tài khoản.']:
            info.append([line])
            info.row_dimensions[info.max_row].height = 25
        info['A1'].font = Font(size=15, bold=True, color='264BA8')
    else:
        sheet.column_dimensions["C"].number_format = "@"
        for account in accounts:
            sheet.append(account)
            for cell in sheet[sheet.max_row]:
                cell.data_type = 's'
    out = io.BytesIO()
    book.save(out)
    out.seek(0)
    return out


class ImportProblem(ValueError):
    pass


def read_staff(upload):
    if not upload or not upload.filename.lower().endswith('.xlsx'):
        raise ImportProblem('Chọn tệp .xlsx theo mẫu.')
    try:
        with ZipFile(upload.stream) as archive:
            if len(archive.infolist()) > 200 or sum(z.file_size for z in archive.infolist()) > 16*1024**2:
                raise ImportProblem('Tệp quá lớn. Hãy sao chép dữ liệu vào tệp mẫu mới.')
        book = load_workbook(upload.stream, read_only=True, keep_links=False)
        try:
            sheet = book.worksheets[0]
            sheet.reset_dimensions()
            rows = sheet.iter_rows()
            headers = [c.value for c in next(rows)]
            if headers not in (HEADERS, HEADERS[:-1]):
                raise ImportProblem('Sai tiêu đề. Hãy dùng tệp mẫu và giữ nguyên 6 cột.')
            result, seen = [], set()
            for i, row in enumerate(rows, 2):
                if i > LIMIT+1:
                    raise ImportProblem(f'Chỉ nhập từ dòng 2 đến dòng {LIMIT+1}.')
                if all(c.value is None for c in row):
                    continue
                if len(row) != len(headers) or any(c.data_type in ('f', 'e') for c in row):
                    raise ImportProblem(f'Dòng {i} cần đủ {len(headers)} cột và không dùng công thức.')
                values = [str(c.value).strip() if c.value is not None else '' for c in row]
                code = values[0]
                if isinstance(row[0].value, int) and re.fullmatch('0{2,32}', row[0].number_format):
                    code = code.zfill(len(row[0].number_format))
                if not re.fullmatch('[A-Za-z0-9_.-]{1,32}', code):
                    raise ImportProblem(f'Dòng {i} có ID không hợp lệ.')
                values[0] = code.upper()
                for name, value, size in zip(headers, values, [32, 80, 60, 60, 60, 80]):
                    if not value or len(value) > size:
                        raise ImportProblem(f'Dòng {i} cần điền {name} từ 1 đến {size} ký tự.')
                if values[0] in seen:
                    raise ImportProblem(f'Dòng {i} trùng ID {values[0]}.')
                seen.add(values[0])
                if len(headers) < len(HEADERS):  # Original v1.3 template
                    values.append('')
                result.append(values)
            if not result:
                raise ImportProblem('Tệp chưa có nhân sự.')
            return result
        finally:
            book.close()
    except ImportProblem:
        raise
    except Exception as exc:
        raise ImportProblem('Không đọc được tệp .xlsx. Hãy dùng tệp mẫu mới.') from exc


if __name__ == '__main__':
    Path('dist').mkdir(exist_ok=True)
    Path('dist/NhanSu-Mau.xlsx').write_bytes(workbook().read())
