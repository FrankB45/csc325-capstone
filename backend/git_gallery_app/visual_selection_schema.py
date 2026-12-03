from pydantic import BaseModel, ConfigDict, Field


class VisualCommitSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_shas: list[str] = Field(min_length=10, max_length=10)
