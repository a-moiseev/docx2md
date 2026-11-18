from pydantic import BaseModel


class ImageInfo(BaseModel):
    index: int
    src: str
    description: str | None = None
    skipped: str | None = None
    duplicate_of: int | None = None


class UsageInfo(BaseModel):
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    described: int
    failed: int


class ConvertResponse(BaseModel):
    markdown: str
    warnings: list[str] = []
    images: list[ImageInfo] = []
    usage: UsageInfo | None = None
    prompt_version: str | None = None
