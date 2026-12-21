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
                    assert 'Chấm công'.encode() in r.read()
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
        appdir=Path(tmp)/'Cham Cong'
        appdir.mkdir()
        exe=Path(shutil.copy2(src,appdir))
        password=secrets.token_urlsafe(18)
        chrome=pw.chromium.launch(channel='msedge',headless=True)
        errors=[]
        with running(exe):
            page=chrome.new_page(viewport={'width':1440,'height':1000})
            page.on('pageerror',lambda e:(print('JS error',e),errors.append(str(e))))
            page.goto(URL)
            page.fill('[name=pw]',password)
            page.fill('[name=confirm]',password)
            page.click('form[data-action=setup] button')
            page.fill('[name=id]','ADMIN')
            page.fill('[name=pw]',password)
            page.click('form[data-action=login] button')
            page.click('aside [data-nav=holiday]')
            page.wait_for_selector('#suggestions')
            page.locator('#month').evaluate("(el)=>{el.value='2026-01';el.dispatchEvent(new Event('change',{bubbles:true}))}")
            page.wait_for_selector('[data-do=hint][data-date="2026-01-01"]')
            page.click('aside [data-nav=users]')
            for uid,role in [('NV01','employee'),('GS01','supervisor')]:
                for k,v in dict(id=uid,name=uid,dept='Kho',team='A',pw=password).items():
                    page.fill('form[data-action=create] [name='+k+']',v)
                page.select_option('select[name=role]',role)
                page.click('form[data-action=create] button')
                page.locator('tbody').get_by_text(uid,exact=False).first.wait_for()
            with page.expect_download() as template:
                page.click('[data-do=template]')
            staff=Path(tmp)/'staff.xlsx'
            template.value.save_as(staff)
            workbook=load_workbook(staff)
            workbook.active.append(['NV02','Test','Kho','A','Nhân viên',password,'2025-01-06','C1'])
            workbook.save(staff)
            page.set_input_files('#staff',staff)
            page.click('[data-do=upload]')
            page.locator('tbody').get_by_text('NV02',exact=False).first.wait_for()
            page.click('[data-do=editUser][data-id=NV02]')
            page.fill('#editing [name=name]','Test updated')
            page.select_option('#editing [name=current]','C2')
            page.fill('#editing [name=pw]','Abc123')
            assert page.locator('#editing .pwcheck .met').count()>=2
            page.click('#editing form button')
            page.get_by_text('Test updated',exact=False).first.wait_for()
            page.once('dialog',lambda dlg:dlg.accept())
            page.click('[data-do=delete_user][data-id=NV02]')
            page.click('[data-do=restore_user][data-id=NV02]')
            page.wait_for_selector('[data-do=editUser][data-id=NV02]')
            print('PASS account edit, password checklist, deletion and restore')
            page.click('aside [data-nav=schedule]')
            page.wait_for_selector('input[value=override]',state='attached')
            assert not page.locator('input[value=cycle]').count()
            print('PASS template, Excel import and shift override screen')
            page.close()
            assert (appdir/'chamcong.db').stat().st_size>0
            print('PASS setup and account creation')
        with running(exe):
            page=chrome.new_page(viewport={'width':1440,'height':1000})
            page.on('pageerror',lambda e:(print('JS error',e),errors.append(str(e))))
            page.goto(URL)
            page.fill('[name=id]','GS01')
            page.fill('[name=pw]',password)
            page.click('form[data-action=login] button')
            page.click('aside [data-nav=matrix]')
            page.wait_for_selector('.monthly')
            assert not page.locator('[data-nav=calendar]').count()
            assert page.locator('.days button.workday').count()>20
            assert page.locator('.days button.rest').count()>=4
            page.click('aside [data-nav=mine]')
            page.wait_for_selector('#period')
            page.select_option('#shift select[name=kind]','AL')
            page.fill('#shift input[name=date]','2026-12-21')
            page.click('#shift [data-do=full]')
            page.click('#shift button:not([type])')
            page.locator('#report tbody').get_by_text('Chờ Head of',exact=True).wait_for()
            page.click('aside [data-nav=matrix]')
            page.wait_for_selector('.days button.permit')
            assert page.locator('#personPick').input_value()=='GS01'
            print('PASS supervisor leave submission and calendar colors')
            with page.expect_download() as d:
                page.click('[data-do=excel]')
            sample=Path(tmp)/'test.xlsx'
            d.value.save_as(sample)
            book=load_workbook(sample,data_only=True)
            assert len(book.sheetnames)==4 and {book.worksheets[0][f'A{i}'].value for i in range(6,9)}=={'GS01','NV01','NV02'}
            book.close()
            page.select_option('[data-filter=kind]','AL')
            with page.expect_download() as forms:
                page.click('[data-do=forms]')
            path=Path(tmp)/'forms.xlsx'
            forms.value.save_as(path)
            report=load_workbook(path)
            assert report.worksheets[0]['B5'].value=='GS01'
            assert 'Nghỉ phép năm' in report.worksheets[0]['J5'].value
            report.close()
            print('PASS filtered leave register and forms')
            for width,height in [(375,812),(430,932),(768,1024),(1024,768),(1440,1000)]:
                page.set_viewport_size(dict(width=width,height=height))
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'), width
                assert page.locator('.days button').first.bounding_box()['height']>=44
                print('PASS responsive calendar',width,height)
            assert not errors, errors
            print('PASS restart, supervisor login, Excel download and contents')
            chrome.close()

if __name__=='__main__':
    verify(sys.argv[1])
