// Astor preload: exposes a tiny, safe bridge to the UI.
// The UI itself stays a normal web page; it only learns that it is
// running inside the Astor app (so it can behave slightly differently,
// e.g. no "install as app" hints).
const { contextBridge } = require('electron');

contextBridge.exposeInMainWorld('astorDesktop', {
  isDesktop: true,
  platform: process.platform,
  version: '0.1.0',
});
