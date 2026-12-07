from pydantic import BaseModel, ConfigDict, field_validator

from app.extract import KINDS


class CapturePatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str | None = None
    kind: str | None = None
    collection: str | None = None

    @field_validator("title", "collection", mode="before")
    @classmethod
    def collapse(cls, value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Use words for that.")
        return " ".join(value.split())

    @field_validator("title")
    @classmethod
    def title_ok(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value:
            raise ValueError("Give the picture a title.")
        if len(value) > 80:
            raise ValueError("Keep the title under 80 characters.")
        return value

    @field_validator("collection")
    @classmethod
    def collection_ok(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if len(value) > 60:
            raise ValueError("Keep the group name under 60 characters.")
        return value

    @field_validator("kind")
    @classmethod
    def kind_ok(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in KINDS:
            raise ValueError("Pick a picture type Pictures knows.")
        return value
