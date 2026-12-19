"""引擎消息展示数据，保留语义分区与原有文本列表接口。"""

from __future__ import annotations

from typing import Any, Iterable, TypedDict


class MessageBlock(TypedDict):
    """一个语义分区及其按顺序排列的消息。"""

    kind: str
    lines: list[str]


class MessageResult(list[str]):
    """用于前端展示的有序分区，同时兼容后端原有的文本列表。

    跳过无内容分区，保留分区内的空行。默认在文本列表的分区之间插入空行，
    separate=False 可保留旧调用方原有的不分段格式。
    """

    __slots__ = ("blocks",)

    def __init__(
        self,
        sections: Iterable[tuple[str, Iterable[str]]],
        *,
        separate: bool = True,
    ) -> None:
        super().__init__()

        self.blocks: list[MessageBlock] = []

        for kind, lines in sections:
            block_lines = list(lines)
            if not any(line.strip() for line in block_lines):
                continue
            self.blocks.append({"kind": kind, "lines": block_lines})
            if separate and len(self.blocks) > 1:
                self.append("")
            self.extend(block_lines)

    def to_payload(self) -> dict[str, list[MessageBlock]]:
        """返回可序列化的分区数据。"""
        return {"blocks": self.blocks}


def serialize_presentation(value: Any) -> Any:
    """在 API 边界将消息分区转换为可序列化的数据，支持嵌套的结果。"""
    if isinstance(value, MessageResult):
        return value.to_payload()
    if isinstance(value, dict):
        return {key: serialize_presentation(item) for key, item in value.items()}
    if isinstance(value, list):
        return [serialize_presentation(item) for item in value]
    if isinstance(value, tuple):
        return tuple(serialize_presentation(item) for item in value)
    return value
