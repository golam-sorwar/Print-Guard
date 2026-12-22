// Redraws docs/images from the real pages with invented data. No server or printer needed:
//   npm install --no-save playwright && npx playwright install chromium && node docs/make-images.js
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const images = path.join(__dirname, 'images');
const version = require('../desktop-app/package.json').version;
const NOTICE = /^notice = "(.*)"/m.exec(fs.readFileSync(path.join(root, 'server/config.example.toml'), 'utf8'))[1];
const NOW = new Date('2026-03-12T11:40:00Z');
const ago = minutes => new Date(NOW - minutes * 60000).toISOString();

// --- invented people, printers and documents --------------------------------------
const PRINTERS = {
  Teachers_1: { printer: 'Teachers_1', printer_group: 'Teachers', printer_ip: '192.168.1.51' },
  Teachers_2: { printer: 'Teachers_2', printer_group: 'Teachers', printer_ip: '192.168.1.52' },
  Academic: { printer: 'Academic', printer_group: 'Academic staff', printer_ip: '192.168.1.53' },
};
const COMPUTERS = [
  { computer: 'STAFF-PC-01', location: 'Staff room, 1st floor', origin_ip: '192.168.1.101', os: 'Windows 11', os_user: 'staffroom' },
  { computer: 'STAFF-PC-02', location: 'Staff room, 1st floor', origin_ip: '192.168.1.102', os: 'Windows 11', os_user: 'staffroom' },
  { computer: 'OFFICE-MAC-01', location: 'Academic office', origin_ip: '192.168.1.110', os: 'macOS 15.3', os_user: 'office' },
];
const PEOPLE = { mary: ['Mary Byrne', 'mary@example.com'], tom: ['Tom Walsh', 'tom@example.com'], aisha: ['Aisha Khan', 'aisha@example.com'] };
const row = (id, minutes, who, document, pages, copies, printer, computer, status = 'printed', more = {}) => ({
  id, document, pages, copies, total_pages: pages * copies, status, reason: '', on_hold: 0,
  erp_name: who ? PEOPLE[who][0] : '', erp_email: who ? PEOPLE[who][1] : '', verified_by: who ? 'password' : '',
  submitted_at: ago(minutes), finished_at: ago(minutes - 1), paper: 'A4', color: 'monochrome', sides: 'two-sided',
  ...PRINTERS[printer], ...COMPUTERS[computer], ...more });
const ROWS = [
  row(1048, 3, 'mary', 'Lesson plan week 11.pdf', 4, 1, 'Teachers_1', 0),
  row(1047, 9, 'aisha', 'Exam timetable.xlsx', 2, 30, 'Academic', 2, 'printed', { verified_by: 'session' }),
  row(1046, 14, 'aisha', 'Attendance March.pdf', 6, 1, 'Academic', 2, 'printed', { on_hold: 1 }),
  row(1045, 31, null, 'Untitled.docx', 1, 1, 'Teachers_2', 1, 'expired', { reason: 'Nobody signed in in time' }),
  row(1044, 52, 'tom', 'Grammar worksheet.pdf', 2, 24, 'Teachers_2', 1),
  row(1043, 75, null, 'Holiday photos.pdf', 12, 1, 'Teachers_1', 0, 'denied', { reason: "Declined on the computer" }),
];
const byPrinter = Object.values(PRINTERS).map(p => {
  const mine = ROWS.filter(r => r.printer === p.printer && r.status === 'printed');
  return { ...p, documents: mine.length, pages: mine.reduce((n, r) => n + r.total_pages, 0), people: new Set(mine.map(r => r.erp_email)).size };
}).sort((a, b) => b.pages - a.pages);
const REPLIES = {
  '/api/admin/me': { email: 'admin', admin: true, viewer: true },
  '/api/admin/jobs': { rows: ROWS, page_size: 50, count: ROWS.length, by_printer: byPrinter, printer_names: Object.keys(PRINTERS).sort(),
    printed: byPrinter.reduce((n, p) => n + p.documents, 0), pages: byPrinter.reduce((n, p) => n + p.pages, 0), blocked: 2 },
  '/api/admin/jobs/1046/documents': { documents: [{ id: 1, part: 1, kind: 'pdf', deleted_at: '' }] },
  '/api/admin/system': { spooler_ok: true, archive: { enabled: true, low_space: false, documents: 412, bytes: 731e6, free_mb: 187000, keep_days: 90 },
    computers: COMPUTERS.map((c, i) => ({ id: i, hostname: c.computer, os_user: c.os_user, os: c.os, location: c.location, last_ip: c.origin_ip, online: i !== 1, last_seen: NOW / 1000 - 1860 })),
    printers: Object.values(PRINTERS).map(p => ({ name: p.printer, group: p.printer_group, ip: p.printer_ip, protected: true })) },
  '/api/admin/settings': { verify: { url: 'https://erp.example.com/api/verify', email_field: 'email', password_field: 'password', success_field: 'success',
    success_value: 'true', name_field: 'user.name', success_by_status_only: false }, stay_minutes: 15, local_admin: true },
  '/api/admin/settings/test': { result: 'ok', status: 200, reply: '{\n  "success": true,\n  "user": {\n    "name": "text"\n  }\n}' },
  '/api/downloads': { files: [{ name: `PrintGuard-${version}.exe`, system: 'windows', mb: 90 }, { name: `PrintGuard-${version}.pkg`, system: 'mac', mb: 170 }] },
};

(async () => {
  const browser = await chromium.launch();
  const save = (target, name) => target.screenshot({ path: path.join(images, name + '.png') });
  const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 2, colorScheme: 'light', locale: 'en-IE', timezoneId: 'Europe/Dublin' });
  await context.clock.setFixedTime(NOW);
  await context.route('https://demo.test/**', route => {
    const { pathname } = new URL(route.request().url());
    if (pathname in REPLIES) return route.fulfill({ json: REPLIES[pathname] });
    const file = { '/': 'index.html', '/install': 'install.html' }[pathname] || pathname.slice(1);
    return route.fulfill({ path: path.join(root, 'server/printguard/web', file) });
  });

  // --- web pages --------------------------------------------------------------------
  const page = await context.newPage();
  await page.goto('https://demo.test/');
  await page.waitForSelector('#docs .doc');
  await page.setViewportSize({ width: 1440, height: 860 });
  await save(page, 'history');
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.click('text=Attendance March.pdf');
  await page.waitForSelector('#record[open]');
  await page.fill('#open-form [name=reason]', 'Checking a complaint');
  await save(page.locator('#record'), 'record');
  await page.click('#close-record');
  await page.click('[data-tab=system]');
  await page.waitForSelector('#system tbody tr');
  await save(page, 'computers');
  await page.click('[data-tab=settings]');
  await page.waitForFunction(() => document.querySelector('[name=url]').value);
  await page.fill('[name=test_email]', 'mary@example.com');
  await page.fill('[name=test_password]', 'example');
  await page.click('#test-link');
  await page.waitForSelector('#test-result.good');
  await page.addStyleTag({ content: '#settings-form { padding: 24px }' });
  await save(page.locator('#settings-form'), 'settings');
  await page.goto('https://demo.test/install');
  await page.waitForSelector('.downloads a');
  await save(page.locator('main'), 'install');

  // --- app windows, drawn in a plain window frame --------------------------------------
  async function appWindow(name, file, title, width, height, start) {
    const inner = await context.newPage();
    await inner.setViewportSize({ width, height });
    await inner.addInitScript(() => {
      const on = {};
      window.demo = on;
      window.guard = { onJobs: f => { on.jobs = f; }, onToast: f => { on.toast = f; }, chooseSetup: async () => ({ server: 'https://192.168.1.10:8443' }) };
    });
    await inner.goto('file://' + path.join(root, 'desktop-app/src', file));
    await start(inner);
    const shot = (await inner.screenshot()).toString('base64');
    const bar = title ? `<div style="padding:8px 14px;background:#eceff1;border-bottom:1px solid #d5dadf">${title}</div>` : '';
    await inner.setViewportSize({ width: width + 80, height: height + 120 });
    await inner.goto('about:blank');
    await inner.setContent(`<body style="margin:0;font:13px system-ui"><div id="frame" style="display:inline-block;padding:28px;background:#dfe5e8">
      <div style="border-radius:8px;overflow:hidden;box-shadow:0 6px 22px #0004">${bar}<img style="display:block;width:${width}px" src="data:image/png;base64,${shot}"></div></div>`);
    await save(inner.locator('#frame'), name);
    await inner.close();
  }
  const waiting = [{ id: 1, document: 'Lesson plan week 11.pdf', pages: 4, copies: 1, printer: 'Teachers_1', seconds_left: 290 },
    { id: 2, document: 'Exam timetable.xlsx', pages: 2, copies: 30, printer: 'Academic', seconds_left: 294 }];
  await appWindow('popup', 'prompt.html', 'Sign in to print', 560, 540, async p => {
    await p.evaluate(([jobs, notice]) => window.demo.jobs(jobs, notice, 15), [waiting, NOTICE]);
    await p.fill('#email', 'mary@example.com');
    await p.fill('#password', 'example-pass');
  });
  await appWindow('notice', 'toast.html', '', 360, 140, p => p.evaluate(() => window.demo.toast({ name: 'Mary Byrne', documents: ['Exam timetable.xlsx'] })));
  await appWindow('app-setup', 'setup.html', 'Set up Print Guard', 440, 380, async p => {
    await p.click('#choose');
    await p.fill('#location', 'Staff room, 1st floor');
  });
  await browser.close();
})();
