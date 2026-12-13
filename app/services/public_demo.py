"""Anonymous visitor capability and bounded admission for the public portfolio demo."""

import asyncio
import hashlib
from collections import deque
from contextvars import ContextVar
from time import monotonic
from uuid import UUID

from starlette.responses import JSONResponse

from app.config import settings
from app.services import database

visitor_id: ContextVar[str | None] = ContextVar("visitor_id", default=None)


class PublicDemoMiddleware:
    def __init__(self, app):
        self.app = app
        self.active = 0
        self.recent = deque()
        self.lock = asyncio.Lock()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/trips"):
            return await self.app(scope, receive, send)
        if scope["method"] == "OPTIONS":
            return await self.app(scope, receive, send)
        raw = dict(scope.get("headers", [])).get(b"x-visitor-id", b"").decode("ascii", "ignore")
        try:
            # Persist only an irreversible owner identifier, never the bearer token.
            identity = hashlib.sha256(str(UUID(raw)).encode()).hexdigest() if raw else None
        except ValueError:
            identity = None
        if settings.public_demo and identity is None:
            response = JSONResponse({"detail": "Thiếu mã phiên trình duyệt hợp lệ."}, 401)
            return await response(scope, receive, send)
        token = visitor_id.set(identity)
        admitted = False
        try:
            if settings.public_demo and scope["method"] == "POST":
                async with self.lock:
                    now = monotonic()
                    while self.recent and self.recent[0] < now - 60:
                        self.recent.popleft()
                    if self.active >= settings.demo_concurrent_actions or len(self.recent) >= 6:
                        response = JSONResponse(
                            {"detail": "Trợ lý đang bận. Bạn chờ một chút rồi thử lại nhé."},
                            429, headers={"Retry-After": "15"},
                        )
                        return await response(scope, receive, send)
                    if not database.enabled():
                        return await JSONResponse({"detail": "Máy chủ chưa sẵn sàng."}, 503)(
                            scope, receive, send
                        )
                    if not await database.reserve_public_action():
                        return await JSONResponse(
                            {"detail": (
                                "Bản demo hết lượt hôm nay. Bạn vẫn xem được kế hoạch đã lưu."
                            )},
                            429, headers={"Retry-After": "3600"},
                        )(scope, receive, send)
                    self.active += 1
                    self.recent.append(now)
                    admitted = True
            await self.app(scope, receive, send)
        finally:
            if admitted:
                self.active -= 1
            visitor_id.reset(token)
