// Talks to the Print Guard server. Uses the certificate from the setup file, so the
// connection is encrypted and verified without buying a public certificate.
const https = require('node:https');
const http = require('node:http');

class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

const OFFLINE = "Can't reach the Print Guard server, so printing is blocked. Check the network or tell IT.";

function request(settings, method, path, body, session) {
  return new Promise((resolve, reject) => {
    const url = new URL(path, settings.server);
    const local = ['127.0.0.1', 'localhost'].includes(url.hostname);
    if (url.protocol !== 'https:' && !local) return reject(new ApiError('The server address must start with https://', 0));
    const data = body ? JSON.stringify(body) : '';
    const req = (url.protocol === 'https:' ? https : http).request(url, {
      method,
      ca: settings.ca || undefined,
      timeout: 20000,
      headers: {
        ...(body && { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(data) }),
        ...(session && { 'X-Print-Session': session }),
        ...(settings.token && { Authorization: `Bearer ${settings.token}` }),
      },
    }, res => {
      let text = '';
      res.setEncoding('utf8');
      res.on('data', d => { text += d; });
      res.on('error', () => reject(new ApiError(OFFLINE, 0)));
      res.on('end', () => {
        let json = {};
        try { json = JSON.parse(text); } catch { /* handled by the status check */ }
        if (res.statusCode === 200) return resolve(json);
        reject(new ApiError(typeof json.detail === 'string' ? json.detail : 'Something went wrong. Try again.', res.statusCode));
      });
    });
    req.on('timeout', () => req.destroy(new Error('timeout')));
    req.on('error', () => reject(new ApiError(OFFLINE, 0)));
    req.end(data);
  });
}

module.exports = { request, ApiError };
