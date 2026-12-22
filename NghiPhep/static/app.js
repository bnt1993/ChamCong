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
      (data.busy.length ? ' vượt ngưỡng nếu gửi đơn vào ' + data.busy.join(', ') : ' trong giới hạn') +
      (form.elements.kind.value === 'AL' ? ' · Có thể đăng ký ' + data.available + ' ngày AL năm ' + start.slice(0,4) : ''));
    area.classList.toggle('danger', Boolean(data.error || data.busy?.length));
  } catch {
    area.textContent = 'Chưa kiểm tra được. Hãy tải lại trang nếu phiên đăng nhập đã hết.';
  }
}
for (const form of document.querySelectorAll('.leave-form')) {
  const {start, end, kind} = form.elements;
  start.addEventListener('change', () => {
    if (start.value > end.value) end.value = start.value;
    estimate(form);
  });
  for (const field of [end, kind]) field.addEventListener('change', () => estimate(form));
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
