import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = 'http://127.0.0.1:8000';

export const options = {
  stages: [
    { duration: '10s', target: 25 }, // sube a 25 usuarios simultáneos
    { duration: '15s', target: 50 }, // escala a 50 usuarios simultáneos
    { duration: '15s', target: 50 }, // sostiene 50 usuarios simultáneos
    { duration: '10s', target: 0 },  // baja a 0
  ],
  thresholds: {
    http_req_failed: ['rate<0.01'],    // menos del 1% de errores
    http_req_duration: ['p(95)<1500'], // 95% de respuestas bajo 1500ms en dev server
  },
};

export default function () {
  const r1 = http.get(`${BASE}/`);
  check(r1, { 'home HTTP 200': (r) => r.status === 200 });

  const match = r1.body.match(/\/tienda\/producto\/[0-9a-f-]+\//i);
  const rutaDetalle = match ? match[0] : '/login/';

  const r2 = http.get(`${BASE}/?disponible=1&precio_min=10000`);
  check(r2, { 'filtros HTTP 200': (r) => r.status === 200 });

  const r3 = http.get(`${BASE}${rutaDetalle}`);
  check(r3, { 'ficha producto HTTP 200': (r) => r.status === 200 });

  sleep(1);
}
