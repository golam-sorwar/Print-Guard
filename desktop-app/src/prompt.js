const $ = id => document.getElementById(id);
const unticked = new Set();
let jobs = [], sending = false;

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
function selected() { return jobs.filter(j => !unticked.has(j.id)).map(j => j.id); }
function update() {
  const n = selected().length;
  $('print').disabled = sending || !n;
  $('stay').disabled = $('print').disabled;
  $('print').textContent = sending ? 'Checking…' : 'Print and sign out';
  $('deny').disabled = sending;
}
window.guard.onJobs((next, notice, stay) => {
  $('stay').hidden = !stay;
  $('stay-note').textContent = stay ? `If you stay signed in, documents from this computer print in your name until you sign out, lock the screen, or don't print for ${stay} minutes.` : '';
  $('notice').textContent = notice;
  const changed = next.map(j => j.id).join() !== jobs.map(j => j.id).join();
  jobs = next;
  const secs = Math.min(...jobs.map(j => j.seconds_left));
  $('left').textContent = secs > 60 ? `Cancelled in ${Math.ceil(secs / 60)} minutes if nobody signs in.` : `Cancelled in ${secs} seconds if nobody signs in.`;
  if (changed) {
    $('list').replaceChildren(...jobs.map(j => {
      const li = document.createElement('li'), label = document.createElement('label'), text = document.createElement('span');
      const box = document.createElement('input');
      box.type = 'checkbox'; box.checked = !unticked.has(j.id); box.hidden = jobs.length === 1;
      box.onchange = () => { box.checked ? unticked.delete(j.id) : unticked.add(j.id); update(); };
      const name = document.createElement('b'), info = document.createElement('small');
      name.textContent = j.document;
      info.textContent = [j.pages && plural(j.pages, 'page'), j.copies > 1 && `${j.copies} copies`, j.printer].filter(Boolean).join(', ');
      text.append(name, info); label.append(box, text); li.append(label);
      return li;
    }));
  }
  update();
});
$('form').onsubmit = async e => {
  e.preventDefault();
  if (sending || !selected().length) return;
  sending = true; $('error').hidden = true; update();
  const password = $('password').value;
  $('password').value = '';
  const reply = await window.guard.approve({ email: $('email').value, password, ids: selected(), stay: e.submitter?.value === 'stay' });
  sending = false; update();
  if (reply.ok) {
    $('form').hidden = true; $('done').hidden = false;
    $('done').textContent = `Thanks, ${reply.name}. Sent to the printer.${reply.stayed ? ' You are still signed in.' : ' You are signed out.'}`;
  } else {
    $('error').textContent = reply.error; $('error').hidden = false; $('password').focus();
  }
};
$('deny').onclick = () => window.guard.deny();
