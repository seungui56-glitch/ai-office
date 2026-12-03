// 설치 가능(PWA) 조건용 최소 서비스워커 — 항상 네트워크 우선
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
