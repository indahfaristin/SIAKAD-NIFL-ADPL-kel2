import http from 'k6/http';
import { check } from 'k6';

export const options = {
  scenarios: {
    krs_peak_load: {
      executor: 'constant-arrival-rate',
      rate: 350,            // Target NFR-01: >= 300 RPS
      timeUnit: '1s',
      duration: '20s',
      preAllocatedVUs: 100,
      maxVUs: 500,
    },
  },
  thresholds: {
    // Target NFR-02: Latency <= 1.5 detik (1500 ms)
    http_req_duration: ['p(95)<=1500'],
    http_req_failed: ['rate<0.01'],
  },
};

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';

export function setup() {
  const res = http.post(
    `${BASE_URL}/api/v1/auth/sso-token`,
    JSON.stringify({ user_id: 'K6-SETUP', role: 'student', full_name: 'Load Tester' }),
    { headers: { 'Content-Type': 'application/json' } }
  );
  return { token: res.json('access_token') };
}

export default function (data) {
  // 80% read catalog (cached), 20% write enroll contention check
  const catalogRes = http.get(`${BASE_URL}/api/v1/krs/catalog`);
  check(catalogRes, {
    'catalog status 200': (r) => r.status === 200,
  });

  if (__ITER % 5 === 0) {
    const enrollRes = http.post(
      `${BASE_URL}/api/v1/krs/enroll`,
      JSON.stringify({ class_id: 'TIF304-A' }),
      {
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${data.token}`,
        },
      }
    );
    check(enrollRes, {
      'enroll valid (201 or 409 conflict)': (r) => r.status === 201 || r.status === 409,
    });
  }
}
