from pydantic import BaseModel


class JoinIn(BaseModel):
    code: str


class ResetIn(BaseModel):
    confirm: str


class HouseholdOut(BaseModel):
    members: int


class InviteOut(BaseModel):
    code: str


class JoinOut(BaseModel):
    household: str


class DeletedOut(BaseModel):
    deleted: int
