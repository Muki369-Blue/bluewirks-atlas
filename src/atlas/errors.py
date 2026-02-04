from __future__ import annotations

from typing import Any


class AtlasError(Exception):
    code: str
    message: str

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message}


class ValidationError(AtlasError):
    field_path: str | None

    def __init__(self, message: str, field_path: str | None = None) -> None:
        super().__init__("ValidationError", message)
        self.field_path = field_path

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        if self.field_path is not None:
            data["field_path"] = self.field_path
        return data


class PermissionError(AtlasError):
    def __init__(self, message: str) -> None:
        super().__init__("PermissionError", message)


class NotFound(AtlasError):
    id: str

    def __init__(self, message: str, id: str) -> None:
        super().__init__("NotFound", message)
        self.id = id

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["id"] = self.id
        return data


class InternalError(AtlasError):
    cause: str | None

    def __init__(self, message: str, cause: str | None = None) -> None:
        super().__init__("InternalError", message)
        self.cause = cause

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        if self.cause is not None:
            data["cause"] = self.cause
        return data
