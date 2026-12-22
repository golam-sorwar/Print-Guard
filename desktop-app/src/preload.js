const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('guard', {
  onJobs: fn => ipcRenderer.on('jobs', (_e, jobs, notice, stay) => fn(jobs, notice, stay)),
  approve: data => ipcRenderer.invoke('approve', data),
  onToast: fn => ipcRenderer.on('toast', (_e, info) => fn(info)),
  signOut: () => ipcRenderer.invoke('sign-out'),
  deny: () => ipcRenderer.invoke('deny'),
  chooseSetup: () => ipcRenderer.invoke('choose-setup'),
  connect: location => ipcRenderer.invoke('connect', location),
});
