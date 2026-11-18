from pydantic import BaseModel


class ConvertResponse(BaseModel):
    markdown: str
    warnings: list[str] = []
