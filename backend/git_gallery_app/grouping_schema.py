from pydantic import BaseModel, ConfigDict, Field


class CommitGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=100)
    explanation: str = Field(min_length=1, max_length=300)
    commit_shas: list[str] = Field(min_length=1)
    likely_ui_milestone: bool
    visual_significance: str = Field(max_length=240)


class CommitGrouping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    groups: list[CommitGroup] = Field(min_length=1)
