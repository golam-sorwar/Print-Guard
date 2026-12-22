const $ = (s, el = document) => el.querySelector(s);
const STATUS = {
  printed: ['Printed', 'good'], pending: ['Waiting for sign-in', 'wait'], approved: ['Waiting for printer', 'wait'],
  printing: ['Printing', 'wait'], denied: ['Declined', 'bad'], expired: ['Timed out', 'bad'],
  cancelled: ['Cancelled', 'bad'], failed: ['Failed', 'bad'],
};
const WHY = { invalid: 'Wrong email or password', unavailable: 'ERP not reachable', blocked: 'Too many attempts' };
let page = 1, tab = 'history', me = {};

async function api(path, options = {}) {
  if (options.body) { options.body = JSON.stringify(options.body); options.headers = { 'Content-Type': 'application/json' }; }
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && options.method !== 'POST') show(false);
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Something went wrong. Try again.');
  return data;
}
// Cells are built with textContent only: document names are not trusted.
function cell(text, small, cls) {
  const td = document.createElement('td');
  if (cls) td.className = cls;
  td.append(text === null || text === undefined || text === '' ? '–' : text);
  if (small) { const s = document.createElement('small'); s.textContent = small; td.append(s); }
  return td;
}
function fill(table, rows, empty) {
  const body = $('tbody', table);
  body.replaceChildren(...rows.map(cells => { const tr = document.createElement('tr'); tr.append(...cells); return tr; }));
  if (!rows.length) {
    const td = cell(empty, '', 'empty'); td.colSpan = $('thead tr', table).children.length;
    const tr = document.createElement('tr'); tr.append(td); body.append(tr);
  }
}
const when = iso => new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
const plural = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? '' : 's'}`;

const load = {
  async history() {
    const params = new URLSearchParams([...new FormData($('#filters'))].filter(([, v]) => v));
    $('#export').href = '/api/admin/jobs.csv?' + params;
    params.set('page', page);
    const d = await api('/api/admin/jobs?' + params);
    $('#totals').textContent = `${plural(d.printed, 'document')} printed, ${plural(d.pages, 'page')}. ${plural(d.blocked, 'document')} stopped without a sign-in.`;
    const pick = $('[name=printer]'), chosen = pick.value;
    if (pick.options.length !== d.printer_names.length + 1) {
      pick.replaceChildren(new Option('All', ''), ...d.printer_names.map(n => new Option(n, n)));
      pick.value = chosen;
    }
    fill($('#by-printer table'), d.by_printer.map(p => [cell(p.printer), cell(p.printer_group), cell(p.printer_ip),
      cell(p.people, '', 'num'), cell(p.documents, '', 'num'), cell(p.pages, '', 'num')]), 'Nothing printed for this selection.');
    fill($('#docs table'), d.rows.map(r => {
      const [label, cls] = STATUS[r.status] || [r.status, ''];
      const status = document.createElement('span'); status.className = cls; status.textContent = label;
      return [cell(when(r.submitted_at), '', 'time'), cell(r.erp_name || r.erp_email, r.erp_name && r.erp_email),
        cell(recordLink(r), r.on_hold ? 'Kept for investigation' : '', 'doc'), cell(r.total_pages, r.copies > 1 && r.pages ? `${r.pages} × ${r.copies} copies` : '', 'num'),
        cell(r.printer, r.printer_group), cell(r.computer, r.location), cell(r.origin_ip), cell(status, r.reason)];
    }), 'No documents match.');
    const last = Math.max(1, Math.ceil(d.count / d.page_size));
    $('.pager span').textContent = `Page ${page} of ${last}`;
    $('[data-move="-1"]').disabled = page <= 1; $('[data-move="1"]').disabled = page >= last;
  },
  async system() {
    const d = await api('/api/admin/system'), a = d.archive;
    $('#spooler').hidden = d.spooler_ok;
    $('#space').hidden = !a.low_space;
    $('#storage').textContent = !a.enabled ? 'Document storage is switched off.' :
      `${plural(a.documents, 'document')}, ${(a.bytes / 1e6).toFixed(1)} MB. ${(a.free_mb / 1024).toFixed(0)} GB free on the server. ` +
      (a.keep_days ? `Copies are deleted after ${a.keep_days} days unless kept for an investigation.` : 'Copies are never deleted.');
    fill($('#system table'), d.computers.map(c => {
      const loc = document.createElement('input'); loc.value = c.location; loc.placeholder = 'Add a location';
      loc.setAttribute('aria-label', `Location of ${c.hostname}`);
      loc.onchange = () => api(`/api/admin/computers/${c.id}`, { method: 'PATCH', body: { location: loc.value } }).catch(e => alert(e.message));
      const state = document.createElement('span'); state.className = c.online ? 'good' : 'bad'; state.textContent = c.online ? 'Running' : 'Not running';
      const del = document.createElement('button'); del.textContent = 'Remove';
      del.onclick = async () => { if (confirm(`Remove ${c.hostname} (${c.os_user})? Staff can't print from it until it is set up again. Its history is kept.`)) { await api(`/api/admin/computers/${c.id}`, { method: 'DELETE' }); refresh(); } };
      return [cell(c.hostname), cell(c.os_user), cell(loc), cell(c.last_ip), cell(c.os), cell(state, c.online ? '' : 'Last seen ' + when(c.last_seen * 1000)), cell(del)];
    }), 'No computers are connected yet.');
    $('#printers').replaceChildren(...d.printers.map(p => {
      const li = document.createElement('li'), s = document.createElement('span');
      s.className = p.protected ? 'good' : 'bad'; s.textContent = p.protected ? 'Sign-in required' : 'Not protected: anyone can print';
      li.append(`${p.name}${p.group ? `, ${p.group}` : ''}${p.ip ? ` (${p.ip})` : ''}: `, s); return li;
    }));
  },
  async logins() {
    const d = await api('/api/admin/logins');
    fill($('#logins table'), d.rows.map(r => [cell(when(r.at), '', 'time'), cell(r.email), cell(WHY[r.result] || r.result),
      cell(r.source === 'admin' ? 'This page' : 'Print sign-in'), cell(r.computer), cell(r.ip)]), 'No refused sign-ins.');
  },
};
load.audit = async () => {
  const d = await api('/api/admin/audit');
  fill($('#audit table'), d.rows.map(r => [cell(when(r.at), '', 'time'), cell(r.actor), cell(r.action), cell(r.target), cell(r.detail, '', 'doc'), cell(r.ip)]), 'Nothing yet.');
};

// --- settings ---------------------------------------------------------------------
const RESULT = { ok: ['Correct sign-in. This link works.', 'good'], invalid: ['The ERP refused this sign-in, or the success field does not match.', 'bad'],
  unavailable: ['No usable answer from this link. Check the address.', 'bad'] };
function verifyValues(f) {
  const text = Object.fromEntries(['url', 'email_field', 'password_field', 'success_field', 'success_value', 'name_field'].map(k => [k, f[k].value.trim()]));
  return { ...text, success_by_status_only: f.success_by_status_only.checked };
}
load.settings = async () => {
  const d = await api('/api/admin/settings'), f = $('#settings-form');
  for (const [k, v] of Object.entries(d.verify)) { if (f[k].type === 'checkbox') f[k].checked = v; else f[k].value = v; }
  f.stay_minutes.value = d.stay_minutes;
  $('#password-form').hidden = !d.local_admin;
};
$('#test-link').onclick = async () => {
  const f = $('#settings-form'), out = $('#test-result'), reply = $('#test-reply');
  out.textContent = 'Testing…'; out.className = ''; reply.hidden = true;
  try {
    const d = await api('/api/admin/settings/test', { method: 'POST', body: { verify: verifyValues(f), email: f.test_email.value, password: f.test_password.value } });
    [out.textContent, out.className] = RESULT[d.result];
    reply.textContent = `Status ${d.status ?? 'none'}\n${d.reply}`; reply.hidden = false;
  } catch (e) { out.textContent = e.message; out.className = 'bad'; }
  f.test_password.value = '';
};
async function submitForm(e, path, body, done) {
  e.preventDefault();
  const f = e.target;
  $('.error', f).textContent = ''; $('.good', f).textContent = '';
  try { await api(path, { method: 'POST', body }); $('.good', f).textContent = done; }
  catch (err) { $('.error', f).textContent = err.message; }
  for (const p of f.querySelectorAll('[type=password]')) p.value = '';
}
$('#settings-form').onsubmit = e => submitForm(e, '/api/admin/settings', { verify: verifyValues(e.target),
  stay_minutes: +e.target.stay_minutes.value, password: e.target.password.value }, 'Saved. It is used from now on.');
$('#password-form').onsubmit = e => submitForm(e, '/api/admin/password', { current: e.target.current.value, new: e.target.new.value }, 'Password changed.');

// --- one print record -------------------------------------------------------------
let record = null, copies = [];
function recordLink(r) {
  const b = document.createElement('button');
  b.className = 'link'; b.textContent = r.document; b.onclick = () => showRecord(r);
  return b;
}
async function showRecord(r) {
  record = r;
  const dialog = $('#record'), form = $('#open-form');
  $('h2', dialog).textContent = r.document;
  const facts = { Record: r.id, Result: [STATUS[r.status]?.[0] || r.status, r.reason].filter(Boolean).join('. '), Person: [r.erp_name, r.erp_email].filter(Boolean).join(', '),
    Sent: when(r.submitted_at), Finished: r.finished_at && when(r.finished_at), Pages: r.pages && `${r.pages}, ${r.copies === 1 ? '1 copy' : r.copies + ' copies'}`,
    Verified: { password: 'ERP password entered', session: 'Had stayed signed in on this computer' }[r.verified_by],
    Printer: [r.printer, r.printer_group, r.printer_ip].filter(Boolean).join(', '), Computer: [r.computer, r.location, r.origin_ip].filter(Boolean).join(', '),
    'Computer user': r.os_user, System: r.os, Settings: [r.paper, r.color, r.sides].filter(Boolean).join(', ') };
  $('dl', dialog).replaceChildren(...Object.entries(facts).filter(([, v]) => v).flatMap(([k, v]) => {
    const dt = document.createElement('dt'), dd = document.createElement('dd'); dt.textContent = k; dd.textContent = v; return [dt, dd];
  }));
  form.hidden = !me.viewer; form.reset(); $('.error', form).textContent = '';
  if (me.viewer) {
    copies = (await api(`/api/admin/jobs/${r.id}/documents`)).documents;
    const left = copies.filter(c => !c.deleted_at);
    $('#copy-state').textContent = left.length ? 'An encrypted copy is stored.' : copies.length ? `The stored copy was deleted on ${when(copies[0].deleted_at)}.` : 'No copy was stored, because the document was not printed.';
    $('#open').hidden = !left.length;
    $('#hold').textContent = r.on_hold ? 'Stop keeping' : 'Keep for investigation';
  }
  dialog.showModal();
}
$('#close-record').onclick = () => $('#record').close();
$('#open-form').onsubmit = async e => {
  e.preventDefault();
  const form = e.target, reason = form.reason.value;
  $('.error', form).textContent = '';
  try {
    if (e.submitter.value === 'hold') {
      await api(`/api/admin/jobs/${record.id}/hold`, { method: 'POST', body: { reason, on_hold: !record.on_hold } });
      $('#record').close(); refresh();
      return;
    }
    for (const c of copies.filter(x => !x.deleted_at)) {
      const res = await fetch(`/api/admin/documents/${c.id}/open`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ reason }) });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || 'The document could not be opened.');
      const a = document.createElement('a');
      a.href = URL.createObjectURL(await res.blob());
      a.download = /filename="(.+)"/.exec(res.headers.get('content-disposition'))[1];
      a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    }
  } catch (err) { $('.error', form).textContent = err.message; }
};

const refresh = () => load[tab]().then(() => { $('#main').hidden = false; $('#login').hidden = true; }).catch(() => {});
function show(signedIn) { $('#main').hidden = !signedIn; $('#login').hidden = signedIn; }
async function open(name) {
  try { me = await api('/api/admin/me'); } catch { return show(false); }
  for (const b of document.querySelectorAll('[data-role]')) b.hidden = !me[b.dataset.role];
  tab = name;
  for (const s of document.querySelectorAll('main > section')) s.hidden = s.id !== name;
  for (const b of document.querySelectorAll('nav button')) b.toggleAttribute('aria-current', b.dataset.tab === name);
  refresh();
}
$('nav').onclick = e => e.target.dataset.tab && open(e.target.dataset.tab);
$('#filters').oninput = () => { page = 1; clearTimeout(load.t); load.t = setTimeout(refresh, 250); };
$('#filters').onsubmit = e => e.preventDefault();
$('.pager').onclick = e => { if (e.target.dataset.move) { page += +e.target.dataset.move; refresh(); } };
$('#logout').onclick = async () => { await api('/api/admin/logout', { method: 'POST' }); show(false); };
$('#login').onsubmit = async e => {
  e.preventDefault();
  const f = e.target;
  $('.error', f).textContent = '';
  try { await api('/api/admin/login', { method: 'POST', body: { email: f.email.value, password: f.password.value } }); open('history'); }
  catch (err) { $('.error', f).textContent = err.message; }
  f.password.value = '';
};
setInterval(() => { if (!$('#main').hidden && tab === 'history' && !document.hidden && !$('#record').open) refresh(); }, 5000);
open('history');
