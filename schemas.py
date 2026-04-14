from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


# ---- Auth ----
class UserCreate(BaseModel):
    username: str
    email: str
    password: str

class UserOut(BaseModel):
    id: int
    username: str
    email: str
    class Config:
        from_attributes = True


# ---- Contacts ----
class ContactCreate(BaseModel):
    name: str
    email: Optional[str] = ""
    phone: Optional[str] = ""
    company: Optional[str] = ""
    tags: Optional[str] = ""

class ContactUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    tags: Optional[str] = None

class ContactOut(BaseModel):
    id: int
    name: str
    email: str
    phone: str
    company: str
    tags: str
    created_at: datetime
    class Config:
        from_attributes = True


# ---- Notes ----
class NoteCreate(BaseModel):
    content: str

class NoteOut(BaseModel):
    id: int
    content: str
    created_at: datetime
    class Config:
        from_attributes = True


# ---- Deals ----
class DealCreate(BaseModel):
    title: str
    value: Optional[float] = 0
    stage: Optional[str] = "lead"
    contact_id: Optional[int] = None
    description: Optional[str] = ""

class DealUpdate(BaseModel):
    title: Optional[str] = None
    value: Optional[float] = None
    stage: Optional[str] = None
    contact_id: Optional[int] = None
    description: Optional[str] = None

class DealOut(BaseModel):
    id: int
    title: str
    value: float
    stage: str
    description: str
    contact_id: Optional[int]
    contact_name: Optional[str] = None
    created_at: datetime
    class Config:
        from_attributes = True


# ---- Activities ----
class ActivityCreate(BaseModel):
    type: str  # call/email/meeting/note/task
    description: str
    date: datetime
    contact_id: Optional[int] = None
    deal_id: Optional[int] = None

class ActivityUpdate(BaseModel):
    type: Optional[str] = None
    description: Optional[str] = None
    date: Optional[datetime] = None
    contact_id: Optional[int] = None
    deal_id: Optional[int] = None

class ActivityOut(BaseModel):
    id: int
    type: str
    description: str
    date: datetime
    contact_id: Optional[int]
    contact_name: Optional[str] = None
    deal_id: Optional[int]
    deal_title: Optional[str] = None
    created_at: datetime
    class Config:
        from_attributes = True


# ---- Groups ----
class GroupCreate(BaseModel):
    name: str
    member_ids: Optional[List[int]] = []

class GroupOut(BaseModel):
    id: int
    name: str
    created_by: int
    created_at: datetime
    members: List[UserOut] = []
    class Config:
        from_attributes = True


# ---- Expenses ----
class SplitInput(BaseModel):
    user_id: int
    amount: Optional[float] = None      # for unequal
    percentage: Optional[float] = None  # for percentage

class ExpenseCreate(BaseModel):
    title: str
    amount: float
    paid_by: int
    split_type: str  # equal/unequal/percentage
    splits: Optional[List[SplitInput]] = []  # required for unequal/percentage

class ExpenseSplitOut(BaseModel):
    id: int
    user_id: int
    username: str
    amount: float
    is_settled: bool
    class Config:
        from_attributes = True

class ExpenseOut(BaseModel):
    id: int
    title: str
    amount: float
    split_type: str
    paid_by: int
    paid_by_username: str
    created_at: datetime
    splits: List[ExpenseSplitOut] = []
    class Config:
        from_attributes = True


# ---- Settlements ----
class SettlementItem(BaseModel):
    from_user_id: int
    from_username: str
    to_user_id: int
    to_username: str
    amount: float

class SettleRequest(BaseModel):
    group_id: int
    from_user_id: int
    to_user_id: int
