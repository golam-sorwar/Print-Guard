const LABEL = { windows: 'Download for Windows', mac: 'Download for Mac' };
const mine = /Mac/.test(navigator.userAgent) ? 'mac' : 'windows';
fetch('/api/downloads').then(r => r.json()).then(({ files }) => {
  document.getElementById('none').hidden = files.length > 0;
  files.sort((a, b) => (b.system === mine) - (a.system === mine));
  document.getElementById('files').append(...files.map(f => {
    const a = document.createElement('a'), size = document.createElement('small');
    a.className = 'button' + (f.system === mine ? ' primary' : '');
    a.href = '/downloads/' + encodeURIComponent(f.name);
    size.textContent = `${f.name}, ${f.mb} MB`;
    a.append(LABEL[f.system], size);
    return a;
  }));
});
