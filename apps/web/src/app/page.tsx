import Link from "next/link";
import { getApiStatus } from "../features/system-status/api";
import { SystemStatus } from "../features/system-status/system-status";

export default async function HomePage() {
  const apiStatus = await getApiStatus();

  return (
    <main className="min-h-screen bg-gradient-to-b from-slate-50 via-white to-blue-50/40 px-6 py-10 text-slate-950 sm:px-10 lg:px-16">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-12">
        <header className="flex items-center justify-between border-b border-slate-200/80 pb-5">
          <div className="flex items-center gap-3">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-blue-600 text-sm font-extrabold text-white shadow-sm">
              IH
            </span>
            <div>
              <p className="text-base font-bold tracking-tight text-slate-900">
                Insight<span className="text-blue-600">HR</span>
              </p>
              <p className="text-xs text-slate-500">Quản trị hiệu suất liên tục & Cố vấn AI</p>
            </div>
          </div>
          <Link
            href="/login"
            className="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700"
          >
            Đăng nhập / Trải nghiệm Demo →
          </Link>
        </header>

        <section className="grid items-center gap-10 lg:grid-cols-[1.45fr_0.85fr]">
          <div className="max-w-3xl">
            <span className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
              Quy trình khép kín · Số liệu có nguồn · AI có kiểm chứng
            </span>
            <h1 className="mt-4 text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
              Quản lý mục tiêu, bằng chứng công việc và đánh giá 360° minh bạch.
            </h1>
            <p className="mt-5 max-w-2xl text-lg leading-8 text-slate-600">
              Thống nhất kế hoạch KPI đầu kỳ, theo dõi đầu việc và số đo xác minh theo thời gian thực,
              kết hợp Cố vấn AI trích dẫn đúng nguồn trước khi chốt kết quả cuối kỳ.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Link
                href="/login"
                className="rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800"
              >
                Vào không gian Demo 1 chạm
              </Link>
              <a
                href="#pillars"
                className="rounded-xl border border-slate-300 bg-white px-5 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
              >
                Xem 4 trụ cột hệ thống
              </a>
            </div>
          </div>

          <SystemStatus status={apiStatus} />
        </section>

        <section id="pillars" aria-labelledby="foundation-heading" className="border-t border-slate-200 pt-8">
          <h2 id="foundation-heading" className="text-sm font-semibold uppercase tracking-wider text-slate-500">
            4 Trụ cột vận hành của InsightHR
          </h2>
          <dl className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              [
                "01 · Kế hoạch & KPI",
                "Thống nhất mục tiêu hai chiều với 4 cách đo (SUM, RATIO, LAST, MILESTONE) và điều chỉnh có đồng thuận.",
              ],
              [
                "02 · Công việc & Bằng chứng",
                "Giao việc, báo vướng mắc, xin gia hạn có phê duyệt và nghiệm thu bằng chứng minh bạch.",
              ],
              [
                "03 · Sổ đo & Phản hồi 360°",
                "Số liệu KPI chỉ cộng sau khi quản lý xác minh; phản hồi đa chiều bảo vệ ẩn danh nhóm < 3 người.",
              ],
              [
                "04 · Cố vấn AI & Chốt kỳ",
                "AI phân tích dựa trên nguồn được phép xem, hỗ trợ check-in và đối soát chốt kết quả công bằng.",
              ],
            ].map(([term, description]) => (
              <div
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-blue-200"
                key={term}
              >
                <dt className="text-sm font-bold text-blue-700">{term}</dt>
                <dd className="mt-2 text-sm leading-6 text-slate-600">{description}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
    </main>
  );
}
