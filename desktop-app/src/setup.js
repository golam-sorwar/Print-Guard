const $ = id => document.getElementById(id);
const fail = text => { $('error').textContent = text || ''; $('error').hidden = !text; };
$('choose').onclick = async () => {
  const r = await window.guard.chooseSetup();
  if (!r) return;
  fail(r.error);
  $('server').textContent = r.server || '';
  $('connect').disabled = !r.server;
};
$('form').onsubmit = async e => {
  e.preventDefault();
  fail(); $('connect').disabled = true;
  const r = await window.guard.connect($('location').value.trim());
  if (r.ok) { $('form').hidden = true; $('done').hidden = false; }
  else { fail(r.error); $('connect').disabled = false; }
};
