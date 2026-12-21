const $ = selector => document.querySelector(selector);
document.addEventListener('click', event => {
  const open = event.target.closest('[data-open]');
  if (open) {
    const dialog = document.getElementById(open.dataset.open);
    if (open.dataset.date) {
      $('#start').value = $('#end').value = open.dataset.date;
    }
    if (dialog) dialog.showModal();
    if (open.dataset.open === 'new') estimate();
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
async function estimate() {
  const id = ++seq;
  const area = $('#estimate');
  const start = $('#start').value, end = $('#end').value;
  if (!start || !end) return;
  try {
    const res = await fetch('/preview?' + new URLSearchParams({start,end}));
    const data = await res.json();
    if (seq !== id) return;
    area.textContent = data.error || (data.count + ' ngày nghỉ · Ca ' + data.shift +
      (data.busy.length ? ' vượt ngưỡng nếu gửi đơn vào ' + data.busy.join(', ') : ' trong giới hạn'));
    area.classList.toggle('danger', Boolean(data.error || data.busy?.length));
  } catch {
    area.textContent = 'Chưa kiểm tra được. Hãy tải lại trang nếu phiên đăng nhập đã hết.';
  }
}
$('#start')?.addEventListener('change', () => {
  if ($('#start').value > $('#end').value) $('#end').value = $('#start').value;
  estimate();
});
$('#end')?.addEventListener('change', estimate);
function filter() {
  let count = 0;
  const term = $('#filter').value.trim().toLowerCase();
  const state = $('#filter-state').value, shift = $('#filter-shift').value;
  for (const row of document.querySelectorAll('#results button')) {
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
