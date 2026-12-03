// 선택 화면과 접속한 사무실 화면이 앱 껍데기에 말을 거는 다리
const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('officeShell', {
  choose: v => ipcRenderer.invoke('office-choose', v),
  token: t => ipcRenderer.send('office-token', t),
  lost: () => ipcRenderer.send('office-lost'),
});
