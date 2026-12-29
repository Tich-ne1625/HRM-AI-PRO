import http from "k6/http";
import { check, group, sleep } from "k6";

const BASE_URL = __ENV.API_BASE_URL || "http://127.0.0.1:8000";
const WEB_ORIGIN = __ENV.WEB_ORIGIN || "http://localhost:3000";

const DEMO_ACCOUNTS = [
  { email: "hr.demo@example.com", role: "HR" },
  { email: "manager.demo@example.com", role: "MANAGER" },
  { email: "an.demo@example.com", role: "EMPLOYEE" },
  { email: "binh.demo@example.com", role: "EMPLOYEE" },
  { email: "chi.demo@example.com", role: "EMPLOYEE" },
  { email: "dung.demo@example.com", role: "EMPLOYEE" },
];

export const options = {
  stages: [
    { duration: "10s", target: 20 },
    { duration: "20s", target: 45 },
    { duration: "20s", target: 60 },
    { duration: "10s", target: 0 },
  ],
  thresholds: {
    http_req_duration: ["p(95)<1500"],
    http_req_failed: ["rate<0.02"],
  },
};

let vuAccessToken = "";
let vuCsrfToken = "";

function extractCookieValue(res, name) {
  const cookies = res.cookies && res.cookies[name];
  if (cookies && cookies.length > 0 && cookies[0].value) {
    return cookies[0].value;
  }
  return "";
}

function getAccount() {
  return DEMO_ACCOUNTS[(__VU - 1) % DEMO_ACCOUNTS.length];
}

function ensureAuthenticated() {
  if (vuAccessToken && vuCsrfToken) {
    return;
  }
  const account = getAccount();
  const res = http.post(
    `${BASE_URL}/api/v1/demo/switch`,
    JSON.stringify({ email: account.email }),
    {
      headers: {
        "Content-Type": "application/json",
        Origin: WEB_ORIGIN,
      },
      tags: { endpoint: "auth_demo_switch" },
    }
  );
  if (res.status === 200) {
    vuAccessToken = extractCookieValue(res, "insighthr_access");
    vuCsrfToken = extractCookieValue(res, "insighthr_csrf");
  }
}

export default function () {
  ensureAuthenticated();

  const account = getAccount();
  const authCookie = `insighthr_access=${vuAccessToken}; insighthr_csrf=${vuCsrfToken}`;

  group("stress-continuous-workflow", () => {
    const step = (__VU + __ITER) % 6;
    if (step === 0) {
      const r = http.get(`${BASE_URL}/api/v1/dashboard`, {
        headers: { Cookie: authCookie },
        tags: { endpoint: "dashboard" },
      });
      check(r, { "dashboard 200": (res) => res.status === 200 });
    } else if (step === 1) {
      const r = http.get(`${BASE_URL}/api/v1/work-management/participants`, {
        headers: { Cookie: authCookie },
        tags: { endpoint: "work_participants" },
      });
      check(r, { "participants 200": (res) => res.status === 200 });
    } else if (step === 2) {
      const r = http.get(`${BASE_URL}/api/v1/intelligence/risk`, {
        headers: { Cookie: authCookie },
        tags: { endpoint: "intelligence_risk" },
      });
      check(r, { "risk 200": (res) => res.status === 200 });
    } else if (step === 3) {
      const r = http.get(`${BASE_URL}/api/v1/intelligence/ml/metrics`, {
        headers: { Cookie: authCookie },
        tags: { endpoint: "intelligence_ml_metrics" },
      });
      check(r, { "ml metrics 200": (res) => res.status === 200 });
    } else if (step === 4 && (account.role === "HR" || account.role === "MANAGER")) {
      const r = http.get(`${BASE_URL}/api/v1/ingestion/events?page=1&page_size=20`, {
        headers: { Cookie: authCookie },
        tags: { endpoint: "ingestion_events" },
      });
      check(r, { "ingestion events 200": (res) => res.status === 200 });
    } else {
      const ragRes = http.post(
        `${BASE_URL}/api/v1/intelligence/rag/query`,
        JSON.stringify({
          query: "Tóm tắt rủi ro KPI và phản hồi check-in gần nhất",
          limit: 5,
        }),
        {
          headers: {
            "Content-Type": "application/json",
            Origin: WEB_ORIGIN,
            Cookie: authCookie,
            "X-CSRF-Token": vuCsrfToken,
          },
          tags: { endpoint: "intelligence_rag_query" },
        }
      );
      check(ragRes, { "stress rag query 200": (r) => r.status === 200 });
    }
  });

  sleep(1.0);
}
