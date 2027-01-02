from typing import Literal

from pydantic import BaseModel, Field

from app.models.text import RequestText


class PasswordDecision(BaseModel):
    action: Literal["keep", "remove"]
    # To keep the password, the password.
    password: RequestText = Field(default="", max_length=1000, repr=False)
