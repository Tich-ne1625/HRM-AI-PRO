import http from "k6/http";
import { Trend } from "k6/metrics";
import { check, group, sleep } from "k6";

const authTrend = new Trend("ep_auth_demo_switch", true);
const dashTrend = new Trend("ep_dashboard", true);
const partTrend = new Trend("ep_participants", true);
const riskTrend = new Trend("ep_risk", true);
const eventsTrend = new Trend("ep_ingestion_events", true);
const ragTrend = new Trend("ep_rag_query", true);

const BASE_URL = __ENV.API_BASE_URL || "http://127.0.0.1:8000";
const WEB_ORIGIN = __ENV.WEB_ORIGIN || "http://localhost:3000";

const DEMO_ACCOUNTS = [
  { email: "hr.demo@example.com", role: "HR" },
  { email: "manager.demo@example.com", role: "MANAGER" },
  { email: "an.demo@example.com", role: "EMPLOYEE" },
  { email: "binh.demo@example.com", role: "EMPLOYEE" },
];

export const options = {
  stages: [
    { duration: "10s", target: 10 },
    { duration: "20s", target: 20 },
    { duration: "20s", target: 30 },
    { duration: "10s", target: 0 },
  ],
  thresholds: {
    http_req_duration: ["p(95)<500"],
    http_req_failed: ["rate<0.01"],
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
  authTrend.add(res.timings.duration);
  const ok = check(res, {
    "demo switch status 200": (r) => r.status === 200,
  });
  if (ok) {
    vuAccessToken = extractCookieValue(res, "insighthr_access");
    vuCsrfToken = extractCookieValue(res, "insighthr_csrf");
  }
}

export default function () {
  ensureAuthenticated();

  const account = getAccount();
  const authCookie = `insighthr_access=${vuAccessToken}; insighthr_csrf=${vuCsrfToken}`;
  const getParams = (endpoint) => ({
    headers: { Cookie: authCookie },
    tags: { endpoint },
  });

  group("continuous-read-and-rag", () => {
    const step = (__VU + __ITER) % 5;

    if (step === 0) {
      const dashRes = http.get(`${BASE_URL}/api/v1/dashboard`, getParams("dashboard"));
      dashTrend.add(dashRes.timings.duration);
      check(dashRes, { "dashboard 200": (r) => r.status === 200 });
    } else if (step === 1) {
      const partRes = http.get(
        `${BASE_URL}/api/v1/work-management/participants`,
        getParams("work_participants")
      );
      partTrend.add(partRes.timings.duration);
      check(partRes, { "participants 200": (r) => r.status === 200 });
    } else if (step === 2) {
      const riskRes = http.get(
        `${BASE_URL}/api/v1/intelligence/risk`,
        getParams("intelligence_risk")
      );
      riskTrend.add(riskRes.timings.duration);
      check(riskRes, { "risk 200": (r) => r.status === 200 });
    } else if (step === 3 && (account.role === "HR" || account.role === "MANAGER")) {
      const eventsRes = http.get(
        `${BASE_URL}/api/v1/ingestion/events?page=1&page_size=20`,
        getParams("ingestion_events")
      );
      eventsTrend.add(eventsRes.timings.duration);
      check(eventsRes, { "ingestion events 200": (r) => r.status === 200 });
    } else {
      const ragRes = http.post(
        `${BASE_URL}/api/v1/intelligence/rag/query`,
        JSON.stringify({
          query: "Tiến độ KPI và công việc cần chú ý trong chu kỳ hiện tại là gì?",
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
      ragTrend.add(ragRes.timings.duration);
      check(ragRes, {
        "rag query 200": (r) => r.status === 200,
        "rag has answer": (r) => {
          try {
            return Boolean(r.json("answer"));
          } catch (_) {
            return false;
          }
        },
      });
    }
  });

  sleep(4);
}
