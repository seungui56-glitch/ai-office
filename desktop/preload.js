// 연결 선택 화면에서만 쓰는 다리
const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('officeShell', { choose: v => ipcRenderer.invoke('office-choose', v), info: () => ipcRenderer.invoke('office-info') });
