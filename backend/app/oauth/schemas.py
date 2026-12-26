from pydantic import BaseModel


class ConsentIn(BaseModel):
    pending_id: str
    approve: bool


class PendingOut(BaseModel):
    client_name: str
    scope: str
    already_connected: bool  # spending requests only: the household already has its one grant


class ConsentOut(BaseModel):
    redirect_url: str


class ConnectionOut(BaseModel):
    id: str
    name: str
    scope: str
    created_at: int
