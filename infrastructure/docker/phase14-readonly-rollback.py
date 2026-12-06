"""Temporary read-only fallback for Phase 13 application code on schema 0014.

Built only into the rollback image. Keeps authentication and existing reads,
while protecting Phase 14 evidence from older write rules.
"""

from starlette.responses import JSONResponse

from app.main import app as previous_application

AUTH = frozenset({"/api/v1/auth/login", "/api/v1/auth/refresh", "/api/v1/auth/logout"})


class ReadOnlyFallback:
    async def __call__(self, scope, receive, send):
        if (
            scope["type"] == "http"
            and scope["method"] not in {"GET", "HEAD", "OPTIONS"}
            and scope["path"].startswith("/api/")
            and scope["path"] not in AUTH
        ):
            response = JSONResponse(
                status_code=503,
                content={
                    "error": {
                        "code": "maintenance_read_only",
                        "message": "Hệ thống đang bảo trì ở chế độ chỉ đọc. Vui lòng thử lại sau.",
                        "details": [],
                    }
                },
                headers={
                    "Cache-Control": "no-store",
                    "X-InsightHR-Maintenance": "read-only",
                },
            )
            await response(scope, receive, send)
            return
        await previous_application(scope, receive, send)


app = ReadOnlyFallback()
