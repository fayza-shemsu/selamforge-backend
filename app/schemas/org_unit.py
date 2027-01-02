from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class OrgUnitCreate(BaseModel):
    name: str
    unit_type: str = "department"
    parent_unit_id: Optional[UUID] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    allowed_radius_meters: Optional[int] = Field(default=None, gt=0, le=10000)

    @model_validator(mode="after")
    def _coordinates_come_as_a_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be set together")
        return self


class OrgUnitUpdate(BaseModel):
    name: Optional[str] = None
    unit_type: Optional[str] = None
    parent_unit_id: Optional[UUID] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    allowed_radius_meters: Optional[int] = Field(default=None, gt=0, le=10000)


class OrgUnitOut(BaseModel):
    id: UUID
    name: str
    unit_type: str
    parent_unit_id: Optional[UUID] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    allowed_radius_meters: int = 150

    class Config:
        from_attributes = True


class OrgUnitTreeNode(BaseModel):
    id: UUID
    name: str
    unit_type: str
    parent_unit_id: Optional[UUID] = None
    children: List["OrgUnitTreeNode"] = []


OrgUnitTreeNode.model_rebuild()
