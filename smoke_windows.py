"""Launch the packaged release twice in a disposable, writable folder."""
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

URL = 'http://127.0.0.1:8765/'

@contextmanager
def running(exe):
    proc = subprocess.Popen([str(exe), '--no-browser'], cwd=exe.parent.parent)
    try:
        for _ in range(80):
            if proc.poll() is not None:
                raise RuntimeError('Executable stopped before the test')
            try:
                with urllib.request.urlopen(URL,timeout=2) as r:
                    assert b'BNT Works' in r.read()
                break
            except OSError:
                time.sleep(.5)
        else:
            raise RuntimeError('Startup timeout')
        yield
    finally:
        subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],check=False)
        proc.wait(timeout=15)

def verify(src):
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        appdir=Path(tmp)/'BNT Works'
        appdir.mkdir()
        exe=Path(shutil.copy2(src,appdir))
        password=secrets.token_urlsafe(18)
        chrome=pw.chromium.launch(channel='msedge',headless=True)
        errors=[]
        with running(exe):
            page=chrome.new_page(viewport={'width':1440,'height':1000})
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(URL)
            page.fill('[name=pw]',password)
            page.fill('[name=confirm]',password)
            page.click('form[data-action=setup] button')
            page.fill('[name=id]','ADMIN')
            page.fill('[name=pw]',password)
            page.click('form[data-action=login] button')
            page.click('#dash [data-nav=users]')
            for uid,role in [('NV01','employee'),('GS01','supervisor')]:
                for k,v in dict(id=uid,name=uid,dept='Kho',team='A',pw=password).items():
                    page.fill('form [name='+k+']',v)
                page.select_option('select[name=role]',role)
                page.click('form[data-action=create] button')
                page.locator('tbody').get_by_text(uid,exact=False).first.wait_for()
            page.close()
            assert (appdir/'chamcong.db').stat().st_size>0
            print('PASS setup and account creation')
        with running(exe):
            page=chrome.new_page(viewport={'width':1440,'height':1000})
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(URL)
            page.fill('[name=id]','GS01')
            page.fill('[name=pw]',password)
            page.click('form[data-action=login] button')
            page.click('#dash [data-nav=matrix]')
            with page.expect_download() as d:
                page.click('[data-do=excel]')
            sample=Path(tmp)/'test.xlsx'
            d.value.save_as(sample)
            book=load_workbook(sample,data_only=True)
            assert len(book.sheetnames)==4 and book.worksheets[0]['A6'].value=='NV01'
            book.close()
            assert not errors, errors
            print('PASS restart, supervisor login, Excel download and contents')
            chrome.close()

if __name__=='__main__':
    verify(sys.argv[1])
