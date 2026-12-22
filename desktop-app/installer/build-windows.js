// Packs dist/win-unpacked into one installer with NSIS (Linux: apt install nsis).
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const { version } = require('../package.json');
const root = path.join(__dirname, '..');
execFileSync('makensis', ['-V2', '-NOCD', `-DVERSION=${version}`, `-DSOURCE=${path.join(root, 'dist/win-unpacked')}`,
  `-DICON=${path.join(__dirname, 'icon.ico')}`, `-DOUTPUT=${path.join(root, `dist/PrintGuard-${version}.exe`)}`,
  path.join(__dirname, 'windows.nsi')], { stdio: 'inherit' });
