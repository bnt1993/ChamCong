const $ = selector => document.querySelector(selector);
document.addEventListener('click', event => {
  const open = event.target.closest('[data-open]');
  if (open) {
    const dialog = document.getElementById(open.dataset.open);
    const form = dialog?.querySelector('.leave-form');
    if (form) {
      form.reset();
      if (open.dataset.date) {
        form.elements.start.value = form.elements.end.value = open.dataset.date;
      }
      estimate(form);
    }
    if (dialog) dialog.showModal();
  }
  if (event.target.closest('[data-close]')) event.target.closest('dialog').close();
  if (event.target.closest('[data-reject]')) {
    const field = event.target.closest('form').elements.note;
    if (!field.value.trim()) {
      event.preventDefault();
      field.setCustomValidity('Hãy ghi lý do từ chối.');
      field.reportValidity();
      field.oninput = () => field.setCustomValidity('');
      field.onblur = () => field.setCustomValidity('');
    }
  }
});
document.addEventListener('submit', event => {
  if (event.target.hasAttribute('data-cancel') && !confirm('Bạn muốn hủy đơn nghỉ phép này?')) {
    event.preventDefault();
  }
});
$('input[type=month]')?.addEventListener('change', e => {
  if (e.target.value && e.target.validity.valid) e.target.form.submit();
});
let seq = 0;
async function estimate(form) {
  const id = ++seq;
  const area = form.querySelector('.estimate');
  const {start: from, end: to, rid} = form.elements;
  const start = from.value, end = to.value;
  const duration = form.querySelector('.hours-output');
  duration.textContent = '—';
  area.textContent = '';
  if (!start || !end) return;
  try {
    const res = await fetch('/preview?' + new URLSearchParams({start,end,rid:rid?.value || 0}));
    const data = await res.json();
    if (seq !== id) return;
    if (!data.error) duration.textContent = data.duration;
    area.textContent = data.error || (data.count + ' ngày × ' + data.daily + ' · Ca ' + data.shift +
      (data.busy.length ? ' vượt ngưỡng nếu gửi đơn vào ' + data.busy.join(', ') : ' trong giới hạn'));
    if (data.projected) area.textContent += ' · Tạm tính theo lịch lễ dự kiến';
    area.classList.toggle('danger', Boolean(data.error || data.busy?.length));
  } catch {
    area.textContent = 'Chưa kiểm tra được. Hãy tải lại trang nếu phiên đăng nhập đã hết.';
  }
}
for (const form of document.querySelectorAll('.leave-form')) {
  const {start, end} = form.elements;
  start.addEventListener('change', () => {
    if (start.value > end.value) end.value = start.value;
    estimate(form);
  });
  end.addEventListener('change', () => estimate(form));
}
function filter() {
  let count = 0;
  const term = $('#filter').value.trim().toLowerCase();
  const state = $('#filter-state').value, shift = $('#filter-shift').value;
  for (const row of document.querySelectorAll('#results tr[data-state]')) {
    row.hidden = !row.dataset.search.toLowerCase().includes(term)
      || (state && row.dataset.state !== state) || (shift && row.dataset.shift !== shift);
    if (!row.hidden) count++;
  }
  $('#none').hidden = count > 0;
}
if ($('#filter')) {
  document.querySelectorAll('.filters > *').forEach(i => i.addEventListener('input', filter));
  filter();
}

const person = $('#person-form');
if (person) {
  const controls = person.elements;
  const groups = person.querySelectorAll('[data-dept]');
  function assignment() {
    $('#assignment').hidden = controls.role.value !== 'Supervisor';
    for (const label of groups) {
      const g = label.dataset;
      const hidden = g.dept !== controls.department.value.trim() ||
        (g.area === controls.area.value.trim() && g.team === controls.team.value.trim());
      label.hidden = hidden;
      label.querySelector('input').disabled = hidden;
    }
  }
  person.addEventListener('input', assignment);
  document.querySelectorAll('[data-open="person"]').forEach(btn => btn.onclick = () => {
    person.reset();
    const p = JSON.parse(btn.dataset.person || 'null');
    person.action = p ? person.dataset.edit : person.dataset.new;
    $('#person h2').textContent = p ? 'Phân quyền · ' + p.code : 'Thêm nhân sự';
    controls.code.readOnly = !!p;
    controls.password.required = !p;
    controls.password.placeholder = p ? 'Để trống để giữ nguyên' : 'Nhập đúng 6 chữ số';
    controls.active.closest('label').hidden = !p;
    if (p) {
      for (const k of ['code','name','position','department','area','team','shift','role','email']) {
        controls.namedItem(k).value = p[k];
      }
      controls.uid.value = p.id;
      controls.active.checked = Boolean(p.active);
      for (const el of groups) {
        el.querySelector('input').checked = p.groups.some(([a,t]) =>
          a === el.dataset.area && t === el.dataset.team);
      }
    }
    assignment();
  });
  document.querySelectorAll('[data-role-filter]').forEach(btn => btn.onclick = () => {
    const role = $('#filter-state');
    role.value = role.value === btn.dataset.roleFilter ? '' : btn.dataset.roleFilter;
    filter();
  });
  $('#upload').onsubmit = async event => {
    event.preventDefault();
    const form = event.target, button = form.querySelector('button');
    button.disabled = true;
    button.textContent = 'Đang tạo tài khoản…';
    try {
      const res = await fetch(form.action, {method:'POST',body:new FormData(form),redirect:'manual'});
      if (res.type === 'opaqueredirect') return location.assign('/?page=team');
      if (!res.ok || !res.headers.get('Content-Disposition')) {
        alert(res.status === 413 ? 'Tệp vượt quá 5 MB.' : 'Chưa nhập được tệp. Kiểm tra phiên đăng nhập.');
        return;
      }
      const link = document.createElement('a');
      link.href = URL.createObjectURL(await res.blob());
      link.download = 'TaiKhoan-Moi.xlsx';
      link.click();
      setTimeout(() => location.assign('/?page=team'), 1200);
    } catch {
      alert('Kiểm tra danh sách nhân sự trước khi nhập lại. Nếu thiếu tệp, hãy đặt lại mật khẩu tạm.');
    } finally {
      button.textContent = 'Nhập và tải tài khoản';
      button.disabled = false;
    }
  };
}
const schedule = $('#schedule');
if (schedule) {
  const f = schedule.elements;
  document.querySelectorAll('[data-open="holiday"]').forEach(btn => btn.onclick = () => {
    schedule.reset();
    const day = JSON.parse(btn.dataset.holiday || 'null');
    $('#holiday h2').textContent = day ? 'Sửa ngày nghỉ' : 'Thêm ngày nghỉ';
    if (day) {
      f.day.value = f.until.value = day.day;
      f.namedItem('name').value = day.name;
      f.kind.value = day.kind;
    }
    f.day.readOnly = f.until.readOnly = !!day;
    f.until.min = f.day.value;
  });
  f.day.onchange = () => { f.until.min = f.until.value = f.day.value; };
  document.querySelectorAll('[data-remove]').forEach(form => form.onsubmit = () =>
    confirm('Xóa ngày nghỉ này và tính lại phép cho các đơn liên quan?'));
}

// Match Python's Unicode categories, including Vietnamese uppercase letters.
for (const field of document.querySelectorAll('.new-pass')) {
  const input = field.querySelector('input');
  const rules = {
    length: value => Array.from(value).length >= 7,
    upper: value => /\p{Lu}/u.test(value),
    digit: value => /[0-9]/.test(value),
    special: value => /[\p{P}\p{S}]/u.test(value)
  };
  function validate() {
    let valid = true;
    for (const item of field.querySelectorAll('[data-rule]')) {
      const passed = rules[item.dataset.rule](input.value);
      item.classList.toggle('passed', passed);
      item.querySelector('i').textContent = passed ? '✓' : '○';
      valid = valid && passed;
    }
    input.setCustomValidity(input.value && !valid ? 'Mật khẩu chưa đáp ứng đủ 4 yêu cầu.' : '');
  }
  input.addEventListener('input', validate);
  input.addEventListener('change', validate);
  window.addEventListener('pageshow', validate);
  validate();
}
