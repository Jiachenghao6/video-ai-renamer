"""简单的滑动窗口速率限制器：限制每分钟请求数（RPM）。"""
from __future__ import annotations

import time
from collections import deque
from typing import Callable, Optional


class RateLimiter:
    """限制每分钟最多 rpm 次 acquire()。rpm<=0 表示不限制。"""

    def __init__(self, rpm: int):
        self.rpm = int(rpm)
        self._times: deque[float] = deque()

    def acquire(self, should_stop: Optional[Callable[[], bool]] = None) -> None:
        """必要时阻塞，确保 60 秒内的请求数不超过 rpm。可被 should_stop 打断。"""
        if self.rpm <= 0:
            return
        self._drop_old()
        if len(self._times) >= self.rpm:
            # 等到最早一次请求滑出 60 秒窗口
            wait_until = self._times[0] + 60.0 + 0.05
            while True:
                now = time.monotonic()
                if now >= wait_until:
                    break
                if should_stop and should_stop():
                    return
                time.sleep(min(0.2, wait_until - now))
            self._drop_old()
        self._times.append(time.monotonic())

    def _drop_old(self) -> None:
        now = time.monotonic()
        while self._times and now - self._times[0] >= 60.0:
            self._times.popleft()
