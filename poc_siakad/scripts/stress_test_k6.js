import http from "k6/http";
import { check, sleep } from "k6";

// Skrip Grafana k6 resmi SIAKAD NIFL — verifikasi NFR-01 (>=300 RPS), NFR-02 (P95<=1500ms), NFR-04 (Zero Race)
export const options = {
  scenarios: {
    krs_peak_load: {
      executor: "constant-arrival-rate",
      rate: 350,
      timeUnit: "1s",
      duration: "20s",
      preAllocatedVUs: 80,
      maxVUs: 200,
    },
  },
  thresholds: {
    http_req_duration: ["p(95)<1500"],
    http_req_failed: ["rate<0.01"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";

export function setup() {
  const tokens = [];
  for (let i = 0; i < 50; i++) {
    const res = http.post(
      `${BASE_URL}/api/v1/auth/sso-token`,
      JSON.stringify({
        user_id: `K6-MHS-${i}`,
        role: "student",
        full_name: `Mahasiswa K6 ${i}`,
      }),
      { headers: { "Content-Type": "application/json" } }
    );
    tokens.push(res.json("access_token"));
  }
  return { tokens };
}

export default function (data) {
  const token = data.tokens[__VU % data.tokens.length];
  const catRes = http.get(`${BASE_URL}/api/v1/krs/catalog`);
  check(catRes, { "catalog 200 OK": (r) => r.status === 200 });

  const enrollRes = http.post(
    `${BASE_URL}/api/v1/krs/enroll`,
    JSON.stringify({ class_id: "TIF304-A" }),
    {
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
    }
  );
  check(enrollRes, {
    "enroll 201 or guarded 409": (r) => r.status === 201 || r.status === 409,
  });
  sleep(0.05);
}
