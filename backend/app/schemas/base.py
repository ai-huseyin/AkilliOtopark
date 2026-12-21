"""Shared base Pydantic schema with strict input/output validation."""

from pydantic import BaseModel, ConfigDict


class StrictSchema(BaseModel):
    """Base schema forbidding unknown fields and enabling ORM attribute mapping."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)
