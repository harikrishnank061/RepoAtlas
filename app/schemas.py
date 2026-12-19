"""Validated API input models."""

from pydantic import BaseModel, Field


class GithubInput(BaseModel):
    url: str = Field(min_length=1, max_length=240)
    branch: str = Field(default="", max_length=160)


class QuestionInput(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
