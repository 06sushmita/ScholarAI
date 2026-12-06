"""Student profile validation. Every field except full_name is optional; missing = unknown."""
import re
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CATEGORIES = ("OPEN", "EWS", "SC", "ST", "OBC", "SBC", "SEBC", "VJ_A", "NT_B", "NT_C", "NT_D", "OTHER")
GENDERS = ("female", "male", "transgender", "prefer_not_to_say")
EDUCATION_LEVELS = ("pre_matric", "ssc", "hsc", "iti", "diploma", "undergraduate", "postgraduate", "doctorate", "other")
ADMISSION_TYPES = ("cap", "institute_level", "management", "other")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f<>]")

Str80 = Optional[str]


class ProfileFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    date_of_birth: Optional[date] = None
    gender: Optional[Literal[GENDERS]] = None
    state: Str80 = Field(None, max_length=80)
    district: Str80 = Field(None, max_length=80)
    taluka: Str80 = Field(None, max_length=80)
    category: Optional[Literal[CATEGORIES]] = None
    subcategory: Str80 = Field(None, max_length=80)
    religion: Str80 = Field(None, max_length=60)
    annual_family_income: Optional[int] = Field(None, ge=0, le=100_000_000)
    domicile_maharashtra: Optional[bool] = None
    education_level: Optional[Literal[EDUCATION_LEVELS]] = None
    course: Optional[str] = Field(None, max_length=150)
    institution: Optional[str] = Field(None, max_length=200)
    university: Optional[str] = Field(None, max_length=200)
    admission_year: Optional[int] = Field(None, ge=1980, le=2100)
    academic_year: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}$")
    current_year_of_study: Optional[int] = Field(None, ge=1, le=8)
    admission_type: Optional[Literal[ADMISSION_TYPES]] = None
    previous_exam_percentage: Optional[float] = Field(None, ge=0, le=100)
    gap_years: Optional[int] = Field(None, ge=0, le=30)
    disability: Optional[bool] = None
    disability_percentage: Optional[float] = Field(None, ge=0, le=100)
    hostel_resident: Optional[bool] = None

    @field_validator("state", "district", "taluka", "subcategory", "religion", "course", "institution", "university", mode="after")
    @classmethod
    def _clean_text(cls, v):
        if v is None:
            return None
        if _CONTROL_RE.search(v):
            raise ValueError("contains invalid characters")
        return v or None

    @field_validator("date_of_birth")
    @classmethod
    def _dob(cls, v):
        if v is None:
            return v
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if v > today or not 5 <= age <= 100:
            raise ValueError("must be a realistic past date (age 5–100)")
        return v

    @field_validator("academic_year")
    @classmethod
    def _academic_year(cls, v):
        if v and (int(v[:4]) + 1) % 100 != int(v[5:]):
            raise ValueError("must look like 2026-27")
        return v

    @model_validator(mode="after")
    def _disability_consistency(self):
        if self.disability is False and self.disability_percentage not in (None, 0):
            raise ValueError("disability_percentage requires disability = true")
        return self


class ProfileCreate(ProfileFields):
    full_name: str = Field(..., min_length=2, max_length=120)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v):
        if _CONTROL_RE.search(v):
            raise ValueError("contains invalid characters")
        return v


class ProfileUpdate(ProfileFields):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v):
        if v is None:
            raise ValueError("full_name cannot be empty")
        if _CONTROL_RE.search(v):
            raise ValueError("contains invalid characters")
        return v


def to_storage(model: BaseModel, only_set: bool = False) -> dict:
    data = model.model_dump(exclude_unset=only_set)
    if isinstance(data.get("date_of_birth"), date):
        data["date_of_birth"] = data["date_of_birth"].isoformat()
    return data
