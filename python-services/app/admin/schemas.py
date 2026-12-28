from pydantic import BaseModel, ConfigDict, StrictBool


class UpdateUser(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: StrictBool
