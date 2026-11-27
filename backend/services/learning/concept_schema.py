# backend/services/learning/concept_schema.py
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class VisualRecommendation(BaseModel):
    recommended: List[Literal["diagram", "animation", "video"]] = Field(
        default_factory=lambda: ["diagram", "animation"]
    )
    video_worthwhile: bool = False
    reason: str = Field(min_length=3)
    estimated_video_seconds: int = 90
    generation_priority: str = "medium"

    @field_validator("recommended", mode="before")
    @classmethod
    def _normalize_recommended(cls, v):
        if not v or not isinstance(v, list):
            return ["diagram"]
        valid = {"diagram", "animation", "video"}
        cleaned = [str(x).strip().lower() for x in v if str(x).strip().lower() in valid]
        return cleaned or ["diagram"]


class ConceptSchema(BaseModel):
    concept_id: str = Field(min_length=1)
    title: str = Field(min_length=2)
    order: int = Field(ge=1, default=1)
    definition: str = Field(min_length=5)
    explanation: str = Field(min_length=10)
    key_points: List[str] = Field(default_factory=list)
    example: str = ""
    prerequisites: List[str] = Field(default_factory=list)
    learning_objective: str = Field(default="")
    difficulty: Literal["beginner", "intermediate", "advanced"] = "beginner"
    estimated_minutes: int = Field(ge=1, le=120, default=8)
    visual_recommendation: VisualRecommendation

    @field_validator("difficulty", mode="before")
    @classmethod
    def _normalize_difficulty(cls, v):
        val = str(v or "beginner").strip().lower()
        return val if val in {"beginner", "intermediate", "advanced"} else "beginner"


class LearningSessionSchema(BaseModel):
    topic: str = Field(min_length=1)
    subject: str = Field(default="Computer Science")
    concepts: List[ConceptSchema] = Field(min_length=1)


class VisualRequestOptions(BaseModel):
    duration_seconds: int = 90
    voiceover: bool = True
    captions: bool = True
    language: str = "en"
    diagram_type: Optional[str] = None  # e.g. "flowchart", "mindmap", "stateDiagram"
    animation_type: Optional[str] = None


class VisualRequest(BaseModel):
    format: Literal["diagram", "animation", "video"]
    force_generation: bool = False
    options: VisualRequestOptions = Field(default_factory=VisualRequestOptions)


class ConceptProgressUpdate(BaseModel):
    status: Literal["not_started", "in_progress", "completed"] = "completed"
    mastery_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
