const { app, BrowserWindow, Tray, Menu, ipcMain, nativeImage, dialog, powerMonitor, screen } = require('electron');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { request } = require('./client');

const POLL_MS = 1500;
// IT can place the setup file here on every computer instead of opening it by hand.
const SHARED_SETUP = process.env.PRINTGUARD_SETUP || (process.platform === 'win32'
  ? path.join(process.env.ProgramData || 'C:\\ProgramData', 'PrintGuard', 'printguard-setup.json')
  : '/Library/Application Support/PrintGuard/printguard-setup.json');

if (process.env.PRINTGUARD_USER_DATA) app.setPath('userData', process.env.PRINTGUARD_USER_DATA);
if (!app.requestSingleInstanceLock()) app.quit();

const settingsFile = () => path.join(app.getPath('userData'), 'settings.json');
let settings = null, tray = null, promptWindow = null, setupWindow = null;
// Who chose to stay signed in: { token, name }. Kept in memory only, never on disk.
let person = null, toastWindow = null, stayMinutes = 0;
let notice = '', jobs = [], busy = false, dismissed = new Set(), online = null;

function windowFor(page, options) {
  const win = new BrowserWindow({
    show: false, resizable: false, minimizable: false, maximizable: false, fullscreenable: false,
    autoHideMenuBar: true, useContentSize: true, ...options,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true, nodeIntegration: false, spellcheck: false },
  });
  win.removeMenu?.();
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  win.webContents.on('will-navigate', e => e.preventDefault());
  win.loadFile(path.join(__dirname, page));
  return win;
}

// --- sign-in popup ---------------------------------------------------------------
function showPrompt() {
  if (promptWindow) return promptWindow.webContents.send('jobs', jobs, notice, stayMinutes);
  const win = promptWindow = windowFor('prompt.html', { width: 560, height: 540, title: 'Sign in to print', alwaysOnTop: true });
  win.setAlwaysOnTop(true, 'floating');
  win.webContents.once('did-finish-load', () => {
    win.webContents.send('jobs', jobs, notice, stayMinutes);
    win.show();
    app.focus({ steal: true });
    win.focus();
  });
  win.on('close', () => {
    // Closing the window without signing in means: do not print.
    if (win.finished || !jobs.length) return;
    const ids = jobs.map(j => j.id);
    ids.forEach(id => dismissed.add(id));
    request(settings, 'POST', '/api/agent/cancel', { job_ids: ids }).catch(() => {});
  });
  win.on('closed', () => { promptWindow = null; });
}

function finishPrompt() {
  if (!promptWindow) return;
  promptWindow.finished = true;
  promptWindow.close();
}

async function poll() {
  if (settings?.token && !busy) {
    try {
      const reply = await request(settings, 'GET', '/api/agent/jobs', undefined, person?.token);
      setOnline(true);
      if (person && !reply.signed_in) { person = null; updateTray(); }
      if (!busy) {
        notice = reply.notice || '';
        stayMinutes = reply.stay_minutes || 0;
        jobs = reply.jobs.filter(j => !dismissed.has(j.id));
        if (jobs.length && person && !promptWindow) await printAsSignedIn();
        else if (jobs.length) showPrompt();
        else if (promptWindow && !promptWindow.finished) finishPrompt();
      }
    } catch (e) {
      setOnline(false, e.message);
      if (e.status === 401) { settings = null; fs.rmSync(settingsFile(), { force: true }); await start(); }
    }
  }
  setTimeout(poll, POLL_MS);
}

// --- staying signed in --------------------------------------------------------------
async function printAsSignedIn() {
  const sent = jobs;
  try {
    await request(settings, 'POST', '/api/agent/approve-again', { session: person.token, job_ids: sent.map(j => j.id) });
    sent.forEach(j => dismissed.add(j.id));
    jobs = [];
    showToast(sent);
  } catch (e) {
    if (e.status === 409) return;             // already handled; the next check will tell
    signOut();
    showPrompt();
  }
}

function signOut() {
  if (person) request(settings, 'POST', '/api/agent/sign-out', { session: person.token }).catch(() => {});
  person = null;
  toastWindow?.close();
  updateTray();
}

// Shown every time something prints without a password, so the wrong person notices.
function showToast(sent) {
  toastWindow?.close();
  const area = screen.getPrimaryDisplay().workArea, width = 360, height = 140;
  const win = toastWindow = windowFor('toast.html', { width, height, x: area.x + area.width - width - 16, y: area.y + area.height - height - 16,
    frame: false, alwaysOnTop: true, skipTaskbar: true, focusable: false });
  win.webContents.once('did-finish-load', () => {
    win.webContents.send('toast', { name: person?.name, documents: sent.map(j => j.document) });
    win.showInactive();
  });
  const timer = setTimeout(() => win.close(), 8000);
  win.on('closed', () => { clearTimeout(timer); if (toastWindow === win) toastWindow = null; });
}
ipcMain.handle('sign-out', () => signOut());

ipcMain.handle('approve', async (_e, { email, password, ids, stay }) => {
  busy = true;
  try {
    const reply = await request(settings, 'POST', '/api/agent/approve', { email, password, job_ids: ids, stay });
    if (reply.session) { person = { token: reply.session, name: reply.name }; updateTray(); }
    ids.forEach(id => dismissed.add(id));
    const rest = jobs.filter(j => !ids.includes(j.id));     // unticked documents are not printed
    if (rest.length) await request(settings, 'POST', '/api/agent/cancel', { job_ids: rest.map(j => j.id) }).catch(() => {});
    if (promptWindow) promptWindow.finished = true;
    jobs = [];
    setTimeout(() => { finishPrompt(); busy = false; }, 1400);
    return { ok: true, name: reply.name, stayed: Boolean(reply.session) };
  } catch (e) {
    busy = false;
    return { ok: false, error: e.message };
  }
});
ipcMain.handle('deny', () => { promptWindow?.close(); });

// --- first-time setup ------------------------------------------------------------
async function enroll(setup, location) {
  const info = { key: setup.key, hostname: os.hostname(), os_user: os.userInfo().username, location,
    os: `${{ win32: 'Windows', darwin: 'macOS' }[process.platform] || process.platform} ${process.getSystemVersion()}`, version: app.getVersion() };
  const { token } = await request({ server: setup.server, ca: setup.ca }, 'POST', '/api/agent/enroll', info);
  settings = { server: setup.server, ca: setup.ca, token };
  fs.mkdirSync(path.dirname(settingsFile()), { recursive: true });
  fs.writeFileSync(settingsFile(), JSON.stringify(settings), { mode: 0o600 });
}

function readSetup(file) {
  const setup = JSON.parse(fs.readFileSync(file, 'utf8'));
  if (!setup.server || !setup.key) throw new Error('not a setup file');
  return setup;
}

let chosenSetup = null;
ipcMain.handle('choose-setup', async () => {
  const picked = await dialog.showOpenDialog(setupWindow, { properties: ['openFile'], filters: [{ name: 'Print Guard setup', extensions: ['json'] }] });
  if (picked.canceled) return null;
  try {
    chosenSetup = readSetup(picked.filePaths[0]);
    return { server: chosenSetup.server };
  } catch {
    chosenSetup = null;
    return { error: "This isn't a Print Guard setup file. Download it again from the print history page." };
  }
});
ipcMain.handle('connect', async (_e, location) => {
  try {
    await enroll(chosenSetup, location);
    setTimeout(() => setupWindow?.close(), 1400);
    return { ok: true };
  } catch (e) { return { ok: false, error: e.message }; }
});

async function start() {
  if (fs.existsSync(settingsFile())) {
    try { settings = JSON.parse(fs.readFileSync(settingsFile(), 'utf8')); return; } catch { /* damaged: set up again */ }
  }
  if (fs.existsSync(SHARED_SETUP)) {
    try {
      const setup = readSetup(SHARED_SETUP);
      await enroll(setup, setup.location || '');
      return;
    } catch (e) {
      // Usually the network is not up yet after login: keep trying quietly.
      setOnline(false, e.message);
      setTimeout(start, 15000);
      return;
    }
  }
  if (setupWindow) return;
  setupWindow = windowFor('setup.html', { width: 440, height: 380, title: 'Set up Print Guard' });
  setupWindow.webContents.once('did-finish-load', () => setupWindow?.show());
  setupWindow.on('closed', () => { setupWindow = null; });
}

function setOnline(value, message = '') {
  if (online === value) return;
  online = value;
  updateTray(message);
}

function updateTray(message = '') {
  if (!tray) return;
  tray.setToolTip((!online ? `Print Guard: ${message || 'not connected'}` : person ? `Print Guard: signed in as ${person.name}` : 'Print Guard: ready').slice(0, 120));
  tray.setContextMenu(Menu.buildFromTemplate([
    ...(person ? [{ label: `Signed in as ${person.name}`, enabled: false }, { label: 'Sign out', click: signOut }, { type: 'separator' }] : []),
    { label: !online ? 'Not connected. Printing is blocked.' : person ? 'Documents print without asking.' : 'Ready. You will be asked to sign in when you print.', enabled: false },
    { label: `Version ${app.getVersion()}`, enabled: false },
  ]));
}

app.whenReady().then(async () => {
  app.dock?.hide();
  const icon = nativeImage.createFromPath(path.join(__dirname, 'tray.png'));
  tray = new Tray(icon);
  tray.setToolTip('Print Guard');
  // On Windows the installer starts the app for every user of the computer.
  if (app.isPackaged && process.platform === 'darwin') app.setLoginItemSettings({ openAtLogin: true });
  // Leaving the computer ends the sign-in.
  for (const event of ['lock-screen', 'suspend', 'user-did-resign-active']) powerMonitor.on(event, () => { if (person) signOut(); });
  await start();
  poll();
});
app.on('second-instance', () => { if (!settings) start(); });
app.on('window-all-closed', () => { /* keep running in the tray */ });
