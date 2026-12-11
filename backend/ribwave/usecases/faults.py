"""用例层的可预期失败。路由把它翻成 HTTP 状态，不在仓储里抛。"""

from __future__ import annotations


class DeskFault(Exception):
    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status
        self.text = text
