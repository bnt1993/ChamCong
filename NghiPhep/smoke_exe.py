"""Test a packaged EXE from an isolated folder without accessing real user data."""
import http.cookiejar
import io
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def server(exe, work, *args):
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    browser = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def fetch(path, fields=None):
        data = urllib.parse.urlencode(fields).encode() if fields else None
        with browser.open(url + path, data=data, timeout=10) as res:
            return res.read()

    log = work / 'console.txt'
    command = [str(exe)]
    if exe.suffix == '.py':
        command = [sys.executable, str(exe)]
    with log.open('wb') as stream:
        proc = subprocess.Popen([*command, '--no-open', '--port', str(port), *args],
                                stdout=stream, stderr=subprocess.STDOUT, cwd=work)
    try:
        for _ in range(150):
            if proc.poll() is not None:
                raise RuntimeError(log.read_text(encoding='utf-8', errors='replace'))
            try:
                login = fetch('/login').decode()
                break
            except OSError:
                time.sleep(0.3)
        else:
            raise RuntimeError('App did not start: ' + log.read_text(encoding='utf-8', errors='replace'))
        assert 'Quản lý nghỉ phép' in login
        assert 'name="remember"' in login or 'data-rule="special"' in login
        assert b'.primary' in fetch('/static/style.css')
        assert b'estimate' in fetch('/static/app.js')
        csrf = re.search(r'name="csrf" value="([^"]+)"', login)[1]
        yield fetch, csrf, log.read_text(encoding='utf-8', errors='replace'), login
    finally:
        if proc.poll() is None:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], check=True)
            else:
                proc.terminate()
            proc.wait(timeout=15)


@contextmanager
def scratch_directory():
    # Windows may briefly keep a handle on the test executable after taskkill.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        try:
            yield tmp
        finally:
            for _ in range(40):
                try:
                    shutil.rmtree(tmp)
                    break
                except PermissionError:
                    time.sleep(0.25)
            else:
                print('Temporary test files still in use. Leaving cleanup to the runner.')


def smoke(binary):
    if binary.suffix == '.exe':
        icon = Path('build/NghiPhep.ico').read_bytes()
        executable = binary.read_bytes()
        for i in range(10):
            entry = icon[6+16*i:22+16*i]
            size = int.from_bytes(entry[8:12], 'little')
            start = int.from_bytes(entry[12:16], 'little')
            assert icon[start:start+size] in executable, 'Missing Windows icon'
        print('Verified 10 embedded icon sizes')
    with scratch_directory() as tmp:
        work = Path(tmp)
        folder = work / 'Nghỉ phép'
        folder.mkdir()
        exe = folder / binary.name
        if binary.suffix == '.py':
            for name in ('app.py', 'vn_calendar.py', 'staff_excel.py', 'demo.py', 'schema.sql'):
                shutil.copy2(binary.parent / name, folder / name)
            for name in ('static', 'templates'):
                shutil.copytree(binary.parent / name, folder / name)
        else:
            shutil.copy2(binary, exe)
        password = 'Aa5!' + secrets.token_hex(14)
        for first in (True, False):
            with server(exe, work) as (fetch, csrf, console, login):
                if binary.suffix == '.exe':
                    assert 'Nghỉ phép' in console
                assert ('name="setup"' in login) == first
                fields = dict(csrf=csrf, code='TEST_ADMIN', password=password)
                if first:
                    fields.update(setup=re.search(r'Setup code: ([a-f0-9]+)', console)[1], name='Quản trị viên')
                assert 'Quản trị viên' in fetch('/login', fields).decode()
                assert (folder / 'instance' / 'leave.db').is_file()
                assert 'Danh sách nhân sự' in fetch('/?page=team').decode()
                assert fetch('/staff/template.xlsx').startswith(b'PK')
                assert b'<svg' in fetch('/static/nghiphep.svg')
        print('First run and restart passed')
        with server(exe, work, '--demo') as (fetch, csrf, _, login):
            home = fetch('/login', dict(csrf=csrf, code='NV01', password='Demo@12345')).decode()
            assert 'Phép năm đã sử dụng' in home
            assert 'Sửa đơn' in fetch('/?page=list').decode()
            calendar = fetch('/?page=calendar&month=2027-02&view=year').decode()
            for term in ['Giỗ Tổ Hùng Vương', 'Tổ quốc tri ân', 'Ngày Văn hóa Việt Nam', 'Nghỉ bù · Tết']:
                assert term in calendar
            with zipfile.ZipFile(io.BytesIO(fetch('/report.xlsx'))) as workbook:
                assert workbook.testzip() is None
                assert 'xl/worksheets/sheet3.xml' in workbook.namelist()
            assert (folder / 'instance' / 'demo.db').is_file()
        print('Demo and Excel export passed')


if __name__ == '__main__':
    smoke(Path(sys.argv[1]).resolve())
