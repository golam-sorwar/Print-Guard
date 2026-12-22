// Full test against real CUPS and the real app, as root on a disposable machine prepared with
// tests/e2e/setup.sh:  xvfb-run -a node tests/e2e/run.js [screenshot-folder]
const { _electron, chromium } = require('playwright');
const { execFileSync, spawn } = require('node:child_process');
const fs = require('node:fs'), net = require('node:net'), http = require('node:http'), os = require('node:os'), path = require('node:path');
const assert = require('node:assert');
const root = path.join(__dirname, '../..'), shots = process.argv[2];
const ip = Object.values(os.networkInterfaces()).flat().find(i => !i.internal && i.family === 'IPv4').address;
// The server is on this machine: never go through an internet proxy to reach it.
process.env.NO_PROXY = process.env.no_proxy = ip;
const sh = (cmd, ...args) => execFileSync(cmd, args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function until(what, fn, ms = 15000) {
  const end = Date.now() + ms;
  for (;;) { const v = await fn(); if (v) return v; if (Date.now() > end) throw new Error('Timed out: ' + what); await sleep(150); }
}
const received = { 9100: 0, 9101: 0, 9102: 0 };
const printer = port => net.createServer(s => { let n = 0; s.on('data', d => { n += d.length; }); s.on('close', () => { if (n) received[port]++; }); s.on('error', () => {}); }).listen(port);
let erpUp = true, lastLink = '';
const erp = http.createServer((req, res) => { let b = ''; req.on('data', d => { b += d; }); req.on('end', () => {
  if (!erpUp) { res.statusCode = 503; return res.end(); }
  const { password } = JSON.parse(b); lastLink = req.url;
  res.end(JSON.stringify(password === 'right' ? { success: true, user: { name: 'Mary Byrne' } } : { success: false }));
}); });
const pdf = n => { const f = path.join(os.tmpdir(), `pg-${n}.pdf`); sh('gs', '-q', '-sDEVICE=pdfwrite', '-o', f, '-c', `${n} {showpage} repeat`); return f; };
const print = (queue, title, file, ...extra) => sh('lp', '-h', `${ip}:631`, '-d', queue, '-t', title, ...extra, file).match(/(\d+) \(/)[1];

(async () => {
  const servers = [printer(9100), printer(9101), printer(9102), erp.listen(9900)];
  const gate = path.join(root, 'server/add-printer.sh');
  sh('bash', gate, 'Office', 'socket://127.0.0.1:9100', 'Teachers', 'drv:///sample.drv/generic.ppd');
  sh('bash', gate, 'Academic', 'socket://127.0.0.1:9102', 'Academic staff', 'drv:///sample.drv/generic.ppd');
  sh('lpadmin', '-p', 'Personal', '-E', '-v', 'socket://127.0.0.1:9101', '-m', 'drv:///sample.drv/generic.ppd');
  const server = spawn('runuser', ['-u', 'printguard', '--', process.env.PYTHON || '/usr/bin/python3', '-m', 'printguard', 'serve'], { cwd: '/opt/printguard', env: { PATH: process.env.PATH }, stdio: ['ignore', 'inherit', 'inherit'] });
  const data = fs.mkdtempSync(path.join(os.tmpdir(), 'pg-'));
  const web = await chromium.launch();
  let app;
  const step = (name) => console.log('ok  ' + name);
  try {
    const page = await web.newPage({ ignoreHTTPSErrors: true, viewport: { width: 1360, height: 760 }, deviceScaleFactor: 2 }); page.setDefaultTimeout(8000);
    await until('server', () => page.goto(`https://${ip}:8443/`).then(() => true, () => false));
    const admin = /password (\S+)/.exec(sh('/usr/local/sbin/printguard', 'reset-admin-password'))[1];
    await page.fill('#login [name=email]', 'mary@example.test'); await page.fill('#login [name=password]', 'right'); await page.click('#login button');
    await until('staff refused', async () => /not allowed/.test(await page.textContent('#login .error')));
    await page.fill('#login [name=email]', 'admin'); await page.fill('#login [name=password]', admin); await page.click('#login button'); await page.waitForSelector('#history table');
    const setup = await page.evaluate(() => fetch('/api/admin/setup-file').then(r => r.json()));
    const file = path.join(data, 'printguard-setup.json');
    fs.writeFileSync(file, JSON.stringify({ ...setup, location: 'Dublin office, 2nd floor' }));
    app = await _electron.launch({ executablePath: path.join(root, 'desktop-app/node_modules/electron/dist/electron'), args: ['--no-sandbox', path.join(root, 'desktop-app')],
      env: { ...process.env, PRINTGUARD_USER_DATA: path.join(data, 'user'), PRINTGUARD_SETUP: file } });
    const row = async title => (await page.evaluate(q => fetch('/api/admin/jobs?q=' + encodeURIComponent(q)).then(r => r.json()), title)).rows[0];
    const is = (title, status) => until(`${title} to be ${status}`, async () => { const r = await row(title); return r?.status === status && r; });
    const popup = () => until('popup', () => app.windows().find(w => w.url().endsWith('prompt.html')));
    const gone = () => until('popup to close', () => !app.windows().some(w => w.url().endsWith('prompt.html')));
    const signIn = async (w, pw) => { await w.fill('#email', 'mary@example.test'); await w.fill('#password', pw); await w.click('#print'); };
    await until('app connected', () => fs.existsSync(path.join(data, 'user/settings.json')));
    step('app connects over verified HTTPS; only the admin can open the web page');

    await page.click('[data-tab=settings]'); await until('settings loaded', async () => (await page.inputValue('[name=url]')).includes('9900'));
    await page.fill('[name=test_email]', 'mary@example.test'); await page.fill('[name=test_password]', 'right'); await page.click('#test-link');
    await until('link test', async () => /This link works/.test(await page.textContent('#test-result')));
    if (shots) await page.screenshot({ path: path.join(shots, 'settings.png'), fullPage: true });
    await page.fill('[name=url]', 'http://127.0.0.1:9900/v2/verify'); await page.fill('#settings-form [name=password]', admin); await page.click('#settings-form .primary');
    await until('saved', async () => /Saved/.test(await page.textContent('#settings-form .good[role=status]')));
    await page.click('[data-tab=history]');
    step('admin tests and changes the verify link');

    print('Personal', 'Private letter', pdf(1));
    await until('personal print', () => received[9101] === 1); await sleep(2500);
    assert.equal(app.windows().length, 0); assert.equal(await row('Private letter'), undefined);
    step('personal printer: prints at once, no popup, not logged');

    print('Office', 'Invoice March.pdf', pdf(3), '-n', '2');
    let w = await popup(); await w.waitForSelector('#list li');
    assert.match(await w.textContent('#list'), /Invoice March\.pdf3 pages, 2 copies, Office/);
    assert.match(await w.textContent('#notice'), /copy of this document is stored/);
    if (shots) await w.screenshot({ path: path.join(shots, 'popup.png') });
    await signIn(w, 'wrong'); await w.waitForSelector('#error:not([hidden])');
    assert.match(await w.textContent('#error'), /not correct/); assert.equal(received[9100], 0);
    step('wrong password: refused, nothing printed');
    erpUp = false; await signIn(w, 'right');
    await until('ERP message', async () => /blocked/.test(await w.textContent('#error'))); assert.equal(received[9100], 0); erpUp = true;
    step('ERP down: blocked, nothing printed');
    await signIn(w, 'right');
    let r = await is('Invoice March.pdf', 'printed'); await until('printer data', () => received[9100] === 1); await gone();
    assert.deepEqual([r.total_pages, r.origin_ip, r.location, r.erp_name, r.computer], [6, ip, 'Dublin office, 2nd floor', 'Mary Byrne', os.hostname()]);
    assert.equal(lastLink, '/v2/verify');
    step('right password: printed and logged with pages, computer, location, IP and person');

    const stored = async id => (await page.evaluate(i => fetch(`/api/admin/jobs/${i}/documents`).then(x => x.json()), id)).documents;
    await page.fill('[name=q]', 'Invoice'); await page.click('button.link >> text=Invoice March.pdf'); await page.waitForSelector('#record[open]');
    await page.fill('#open-form [name=reason]', 'Checking a complaint');
    if (shots) await page.screenshot({ path: path.join(shots, 'record.png') });
    const [download] = await Promise.all([page.waitForEvent('download'), page.click('#open')]);
    assert.deepEqual(fs.readFileSync(await download.path()), fs.readFileSync(path.join(os.tmpdir(), 'pg-3.pdf')));
    const sealed = sh('find', '/var/lib/printguard/archive', '-name', '*.pga').trim().split('\n');
    assert.equal(sealed.length, 1); assert.ok(!fs.readFileSync(sealed[0]).includes('%PDF'));
    assert.match((await page.evaluate(() => fetch('/api/admin/audit').then(x => x.json()))).rows[0].detail, /Invoice March\.pdf\. Reason: Checking a complaint/);
    await page.click('#close-record'); await page.fill('[name=q]', '');
    step('printed document: stored encrypted, opened again identical, and the opening was logged');

    const raster = path.join(os.tmpdir(), 'pg.pwg'); sh('gs', '-q', '-sDEVICE=pwgraster', '-r150', '-o', raster, pdf(2));
    print('Office', 'Page images', raster, '-o', 'document-format=image/pwg-raster');
    w = await popup(); await w.waitForSelector('#list li'); assert.match(await w.textContent('#list'), /2 pages/);
    await signIn(w, 'right'); r = await is('Page images', 'printed'); await gone();
    const [copy] = await stored(r.id);
    const opened = await page.evaluate(id => fetch(`/api/admin/documents/${id}/open`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"reason":"testing"}' }).then(x => x.text()), copy.id);
    assert.equal(copy.kind, 'pwg'); assert.ok(opened.startsWith('%PDF'));
    step('document sent as page images: pages counted, opens as a PDF');

    print('Office', 'Sneaky.pdf', pdf(1), '-H', 'immediate');
    w = await popup(); r = await is('Sneaky.pdf', 'pending');
    sh('lp', '-i', `Office-${r.cups_id}`, '-H', 'resume'); await sleep(2500);
    assert.equal(received[9100], 2); assert.equal((await row('Sneaky.pdf')).status, 'pending');
    step('skipping the hold or releasing by hand: still nothing printed');
    await w.click('#deny').catch(() => {});   // the click closes the window
     r = await is('Sneaky.pdf', 'denied'); assert.deepEqual(await stored(r.id), []); await gone();
    step("Don't print: cancelled and logged");

    print('Office', 'Keep.pdf', pdf(2)); print('Office', 'Drop.pdf', pdf(1));
    w = await popup(); await until('both listed', async () => await w.locator('#list li').count() === 2);
    if (shots) await w.screenshot({ path: path.join(shots, 'popup-two.png') });
    await w.locator('#list li', { hasText: 'Drop.pdf' }).locator('input').uncheck(); await signIn(w, 'right');
    await is('Keep.pdf', 'printed'); await is('Drop.pdf', 'denied'); await until('printer', () => received[9100] === 3); await gone();
    step('several documents: one sign-in, only the ticked one printed');

    print('Office', 'Lesson plan.pdf', pdf(1)); print('Academic', 'Exam results.pdf', pdf(3)); print('Personal', 'My letter', pdf(1));
    w = await popup(); await until('both printers listed', async () => /Office[^]*Academic/.test(await w.textContent('#list')));
    if (shots) await w.screenshot({ path: path.join(shots, 'popup-two.png') });
    await signIn(w, 'right'); await is('Lesson plan.pdf', 'printed'); r = await is('Exam results.pdf', 'printed'); await gone();
    await until('each printer', () => received[9100] === 4 && received[9102] === 1 && received[9101] === 2);
    assert.deepEqual([r.printer, r.printer_group, r.printer_ip], ['Academic', 'Academic staff', '127.0.0.1']);
    step('one computer, two controlled printers and a personal one: each document at its own printer');

    print('Office', 'First.pdf', pdf(1)); w = await popup(); await w.waitForSelector('#list li');
    await w.fill('#email', 'mary@example.test'); await w.fill('#password', 'right'); await w.click('#stay'); await is('First.pdf', 'printed'); await gone();
    print('Academic', 'Second.pdf', pdf(1)); r = await is('Second.pdf', 'printed');
    assert.deepEqual([r.erp_email, r.verified_by], ['mary@example.test', 'session']);
    const toast = await until('notice', () => app.windows().find(x => x.url().endsWith('toast.html'))); await until('name', async () => /Mary Byrne/.test(await toast.textContent('#who')));
    if (shots) await toast.screenshot({ path: path.join(shots, 'toast.png') });
    await toast.click('#out').catch(() => {});   // the click closes the window
    await until('sign-out', () => !app.windows().some(x => x.url().endsWith('toast.html')));
    print('Office', 'Third.pdf', pdf(1)); w = await popup(); assert.equal((await row('Third.pdf')).status, 'pending');
    await w.click('#deny').catch(() => {}); await is('Third.pdf', 'denied'); await gone();
    step('stay signed in: next document prints without asking and shows a notice; signing out asks again');

    await app.close(); app = null;
    print('Office', 'No app.pdf', pdf(1)); await is('No app.pdf', 'pending'); await sleep(2500);
    assert.equal(received[9100], 5);
    print('Office', '<img src=x onerror=alert(1)>', pdf(1));
    step('app closed: still nothing printed');
    const expired = await until('timeout', async () => { const x = await row('No app.pdf'); return x.status === 'expired' && x; }, 60000);
    assert.match(expired.reason, /not running/); assert.equal(received[9100], 5);
    step('no sign-in in time: cancelled and logged');
    await page.reload(); await page.waitForSelector('tbody tr td.doc');
    assert.equal(await page.locator('td img').count(), 0);
    if (shots) { await page.screenshot({ path: path.join(shots, 'history.png') }); for (const t of ['system', 'audit']) { await page.click(`[data-tab=${t}]`); await page.waitForSelector(`#${t} tbody tr`); await sleep(400); await page.screenshot({ path: path.join(shots, t + '.png') }); }
      await page.goto(`https://${ip}:8443/install`); await sleep(400); await page.screenshot({ path: path.join(shots, 'install.png') }); }
    console.log('ALL PASSED');
  } finally {
    await app?.close(); await web.close(); server.kill(); servers.forEach(s => s.close());
  }
  process.exit(0);
})().catch(e => { console.error('FAILED', e); process.exit(1); });
