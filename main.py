from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
import os

import models, schemas, auth
from database import engine, get_db

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="CRM + Splitwise")
app.mount("/static", StaticFiles(directory="static"), name="static")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/auth/login")


# ============================================================
# Auth helpers
# ============================================================

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> models.User:
    user_id = auth.verify_token(token)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def _settlement_list(expenses, user_map):
    """Simplify debts and return who owes whom."""
    balances: dict[int, float] = {}
    for expense in expenses:
        payer_id = expense.paid_by
        for split in expense.splits:
            if not split.is_settled and split.user_id != payer_id:
                balances[split.user_id] = balances.get(split.user_id, 0) - split.amount
                balances[payer_id] = balances.get(payer_id, 0) + split.amount

    debtors = [(uid, -bal) for uid, bal in balances.items() if bal < -0.001]
    creditors = [(uid, bal) for uid, bal in balances.items() if bal > 0.001]
    debtors = list(debtors)
    creditors = list(creditors)

    settlements = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        debtor_id, debt = debtors[i]
        creditor_id, credit = creditors[j]
        amount = round(min(debt, credit), 2)
        settlements.append(schemas.SettlementItem(
            from_user_id=debtor_id,
            from_username=user_map.get(debtor_id, str(debtor_id)),
            to_user_id=creditor_id,
            to_username=user_map.get(creditor_id, str(creditor_id)),
            amount=amount,
        ))
        debtors[i] = (debtor_id, debt - amount)
        creditors[j] = (creditor_id, credit - amount)
        if debtors[i][1] < 0.001:
            i += 1
        if creditors[j][1] < 0.001:
            j += 1

    return settlements


# ============================================================
# Frontend
# ============================================================

@app.get("/", response_class=HTMLResponse)
async def read_root():
    with open(os.path.join(os.path.dirname(__file__), "templates", "index.html"), "r") as f:
        return HTMLResponse(content=f.read())


# ============================================================
# Auth
# ============================================================

@app.post("/api/auth/register", response_model=schemas.UserOut)
def register(user: schemas.UserCreate, db: Session = Depends(get_db)):
    if db.query(models.User).filter(models.User.username == user.username).first():
        raise HTTPException(status_code=400, detail="Username already taken")
    if db.query(models.User).filter(models.User.email == user.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    db_user = models.User(
        username=user.username,
        email=user.email,
        password_hash=auth.hash_password(user.password),
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


@app.post("/api/auth/login")
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = db.query(models.User).filter(models.User.username == form_data.username).first()
    if not user or not auth.verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=400, detail="Incorrect username or password")
    token = auth.create_access_token({"sub": str(user.id)})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "username": user.username, "email": user.email},
    }


@app.get("/api/users", response_model=List[schemas.UserOut])
def list_users(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    return db.query(models.User).all()


# ============================================================
# Contacts
# ============================================================

@app.get("/api/contacts", response_model=List[schemas.ContactOut])
def list_contacts(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    return db.query(models.Contact).filter(models.Contact.user_id == current_user.id).all()


@app.post("/api/contacts", response_model=schemas.ContactOut)
def create_contact(
    contact: schemas.ContactCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    db_contact = models.Contact(**contact.dict(), user_id=current_user.id)
    db.add(db_contact)
    db.commit()
    db.refresh(db_contact)
    return db_contact


@app.get("/api/contacts/{contact_id}", response_model=schemas.ContactOut)
def get_contact(
    contact_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    contact = db.query(models.Contact).filter(
        models.Contact.id == contact_id,
        models.Contact.user_id == current_user.id,
    ).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    return contact


@app.put("/api/contacts/{contact_id}", response_model=schemas.ContactOut)
def update_contact(
    contact_id: int,
    data: schemas.ContactUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    contact = db.query(models.Contact).filter(
        models.Contact.id == contact_id,
        models.Contact.user_id == current_user.id,
    ).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    for field, value in data.dict(exclude_unset=True).items():
        setattr(contact, field, value)
    db.commit()
    db.refresh(contact)
    return contact


@app.delete("/api/contacts/{contact_id}")
def delete_contact(
    contact_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    contact = db.query(models.Contact).filter(
        models.Contact.id == contact_id,
        models.Contact.user_id == current_user.id,
    ).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    db.delete(contact)
    db.commit()
    return {"ok": True}


@app.get("/api/contacts/{contact_id}/notes", response_model=List[schemas.NoteOut])
def get_notes(
    contact_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    contact = db.query(models.Contact).filter(
        models.Contact.id == contact_id,
        models.Contact.user_id == current_user.id,
    ).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    return contact.notes


@app.post("/api/contacts/{contact_id}/notes", response_model=schemas.NoteOut)
def create_note(
    contact_id: int,
    note: schemas.NoteCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    contact = db.query(models.Contact).filter(
        models.Contact.id == contact_id,
        models.Contact.user_id == current_user.id,
    ).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    db_note = models.Note(content=note.content, contact_id=contact_id, user_id=current_user.id)
    db.add(db_note)
    db.commit()
    db.refresh(db_note)
    return db_note


@app.delete("/api/notes/{note_id}")
def delete_note(
    note_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    note = db.query(models.Note).filter(
        models.Note.id == note_id,
        models.Note.user_id == current_user.id,
    ).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    db.delete(note)
    db.commit()
    return {"ok": True}


# ============================================================
# Deals
# ============================================================

@app.get("/api/deals", response_model=List[schemas.DealOut])
def list_deals(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    deals = db.query(models.Deal).filter(models.Deal.user_id == current_user.id).all()
    result = []
    for d in deals:
        out = schemas.DealOut(
            id=d.id, title=d.title, value=d.value, stage=d.stage,
            description=d.description or "", contact_id=d.contact_id,
            contact_name=d.contact.name if d.contact else None,
            created_at=d.created_at,
        )
        result.append(out)
    return result


@app.post("/api/deals", response_model=schemas.DealOut)
def create_deal(
    deal: schemas.DealCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    db_deal = models.Deal(**deal.dict(), user_id=current_user.id)
    db.add(db_deal)
    db.commit()
    db.refresh(db_deal)
    return schemas.DealOut(
        id=db_deal.id, title=db_deal.title, value=db_deal.value,
        stage=db_deal.stage, description=db_deal.description or "",
        contact_id=db_deal.contact_id,
        contact_name=db_deal.contact.name if db_deal.contact else None,
        created_at=db_deal.created_at,
    )


@app.put("/api/deals/{deal_id}", response_model=schemas.DealOut)
def update_deal(
    deal_id: int,
    data: schemas.DealUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    deal = db.query(models.Deal).filter(
        models.Deal.id == deal_id,
        models.Deal.user_id == current_user.id,
    ).first()
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    for field, value in data.dict(exclude_unset=True).items():
        setattr(deal, field, value)
    db.commit()
    db.refresh(deal)
    return schemas.DealOut(
        id=deal.id, title=deal.title, value=deal.value,
        stage=deal.stage, description=deal.description or "",
        contact_id=deal.contact_id,
        contact_name=deal.contact.name if deal.contact else None,
        created_at=deal.created_at,
    )


@app.delete("/api/deals/{deal_id}")
def delete_deal(
    deal_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    deal = db.query(models.Deal).filter(
        models.Deal.id == deal_id,
        models.Deal.user_id == current_user.id,
    ).first()
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    db.delete(deal)
    db.commit()
    return {"ok": True}


# ============================================================
# Activities
# ============================================================

@app.get("/api/activities", response_model=List[schemas.ActivityOut])
def list_activities(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    acts = db.query(models.Activity).filter(
        models.Activity.user_id == current_user.id
    ).order_by(models.Activity.date.desc()).all()
    return [
        schemas.ActivityOut(
            id=a.id, type=a.type, description=a.description, date=a.date,
            contact_id=a.contact_id,
            contact_name=a.contact.name if a.contact else None,
            deal_id=a.deal_id,
            deal_title=a.deal.title if a.deal else None,
            created_at=a.created_at,
        )
        for a in acts
    ]


@app.post("/api/activities", response_model=schemas.ActivityOut)
def create_activity(
    activity: schemas.ActivityCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    db_act = models.Activity(**activity.dict(), user_id=current_user.id)
    db.add(db_act)
    db.commit()
    db.refresh(db_act)
    return schemas.ActivityOut(
        id=db_act.id, type=db_act.type, description=db_act.description,
        date=db_act.date, contact_id=db_act.contact_id,
        contact_name=db_act.contact.name if db_act.contact else None,
        deal_id=db_act.deal_id,
        deal_title=db_act.deal.title if db_act.deal else None,
        created_at=db_act.created_at,
    )


@app.put("/api/activities/{activity_id}", response_model=schemas.ActivityOut)
def update_activity(
    activity_id: int,
    data: schemas.ActivityUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    act = db.query(models.Activity).filter(
        models.Activity.id == activity_id,
        models.Activity.user_id == current_user.id,
    ).first()
    if not act:
        raise HTTPException(status_code=404, detail="Activity not found")
    for field, value in data.dict(exclude_unset=True).items():
        setattr(act, field, value)
    db.commit()
    db.refresh(act)
    return schemas.ActivityOut(
        id=act.id, type=act.type, description=act.description,
        date=act.date, contact_id=act.contact_id,
        contact_name=act.contact.name if act.contact else None,
        deal_id=act.deal_id,
        deal_title=act.deal.title if act.deal else None,
        created_at=act.created_at,
    )


@app.delete("/api/activities/{activity_id}")
def delete_activity(
    activity_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    act = db.query(models.Activity).filter(
        models.Activity.id == activity_id,
        models.Activity.user_id == current_user.id,
    ).first()
    if not act:
        raise HTTPException(status_code=404, detail="Activity not found")
    db.delete(act)
    db.commit()
    return {"ok": True}


# ============================================================
# Groups
# ============================================================

@app.get("/api/groups", response_model=List[schemas.GroupOut])
def list_groups(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    memberships = db.query(models.GroupMember).filter(
        models.GroupMember.user_id == current_user.id
    ).all()
    group_ids = [m.group_id for m in memberships]
    groups = db.query(models.Group).filter(models.Group.id.in_(group_ids)).all()
    result = []
    for g in groups:
        members = [schemas.UserOut(id=m.user.id, username=m.user.username, email=m.user.email) for m in g.members]
        result.append(schemas.GroupOut(
            id=g.id, name=g.name, created_by=g.created_by,
            created_at=g.created_at, members=members,
        ))
    return result


@app.post("/api/groups", response_model=schemas.GroupOut)
def create_group(
    group: schemas.GroupCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    db_group = models.Group(name=group.name, created_by=current_user.id)
    db.add(db_group)
    db.flush()

    # Add creator + specified members
    member_ids = set(group.member_ids or [])
    member_ids.add(current_user.id)
    for uid in member_ids:
        user = db.query(models.User).filter(models.User.id == uid).first()
        if user:
            db.add(models.GroupMember(group_id=db_group.id, user_id=uid))

    db.commit()
    db.refresh(db_group)
    members = [schemas.UserOut(id=m.user.id, username=m.user.username, email=m.user.email) for m in db_group.members]
    return schemas.GroupOut(
        id=db_group.id, name=db_group.name, created_by=db_group.created_by,
        created_at=db_group.created_at, members=members,
    )


@app.get("/api/groups/{group_id}", response_model=schemas.GroupOut)
def get_group(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    membership = db.query(models.GroupMember).filter(
        models.GroupMember.group_id == group_id,
        models.GroupMember.user_id == current_user.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="Not a member of this group")
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    members = [schemas.UserOut(id=m.user.id, username=m.user.username, email=m.user.email) for m in group.members]
    return schemas.GroupOut(
        id=group.id, name=group.name, created_by=group.created_by,
        created_at=group.created_at, members=members,
    )


@app.post("/api/groups/{group_id}/members")
def add_member(
    group_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only group creator can add members")
    existing = db.query(models.GroupMember).filter(
        models.GroupMember.group_id == group_id,
        models.GroupMember.user_id == user_id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="User already in group")
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    db.add(models.GroupMember(group_id=group_id, user_id=user_id))
    db.commit()
    return {"ok": True}


@app.delete("/api/groups/{group_id}/members/{user_id}")
def remove_member(
    group_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only group creator can remove members")
    member = db.query(models.GroupMember).filter(
        models.GroupMember.group_id == group_id,
        models.GroupMember.user_id == user_id,
    ).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    db.delete(member)
    db.commit()
    return {"ok": True}


@app.delete("/api/groups/{group_id}")
def delete_group(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only group creator can delete this group")
    db.delete(group)
    db.commit()
    return {"ok": True}


# ============================================================
# Expenses
# ============================================================

@app.get("/api/groups/{group_id}/expenses", response_model=List[schemas.ExpenseOut])
def list_expenses(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    membership = db.query(models.GroupMember).filter(
        models.GroupMember.group_id == group_id,
        models.GroupMember.user_id == current_user.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="Not a member of this group")
    expenses = db.query(models.Expense).filter(models.Expense.group_id == group_id).all()
    result = []
    for e in expenses:
        splits = [
            schemas.ExpenseSplitOut(
                id=s.id, user_id=s.user_id,
                username=s.user.username, amount=s.amount, is_settled=s.is_settled,
            )
            for s in e.splits
        ]
        result.append(schemas.ExpenseOut(
            id=e.id, title=e.title, amount=e.amount, split_type=e.split_type,
            paid_by=e.paid_by, paid_by_username=e.paid_by_user.username,
            created_at=e.created_at, splits=splits,
        ))
    return result


@app.post("/api/groups/{group_id}/expenses", response_model=schemas.ExpenseOut)
def create_expense(
    group_id: int,
    expense: schemas.ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    membership = db.query(models.GroupMember).filter(
        models.GroupMember.group_id == group_id,
        models.GroupMember.user_id == current_user.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="Not a member of this group")

    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    member_ids = [m.user_id for m in group.members]
    n = len(member_ids)

    db_expense = models.Expense(
        group_id=group_id,
        paid_by=expense.paid_by,
        title=expense.title,
        amount=expense.amount,
        split_type=expense.split_type,
    )
    db.add(db_expense)
    db.flush()

    if expense.split_type == "equal":
        per_person = round(expense.amount / n, 2)
        for uid in member_ids:
            db.add(models.ExpenseSplit(expense_id=db_expense.id, user_id=uid, amount=per_person))

    elif expense.split_type == "unequal":
        if not expense.splits:
            raise HTTPException(status_code=400, detail="Splits required for unequal split")
        total = sum(s.amount for s in expense.splits if s.amount is not None)
        if abs(total - expense.amount) > 0.01:
            raise HTTPException(status_code=400, detail=f"Split amounts must sum to {expense.amount}")
        for s in expense.splits:
            db.add(models.ExpenseSplit(expense_id=db_expense.id, user_id=s.user_id, amount=s.amount))

    elif expense.split_type == "percentage":
        if not expense.splits:
            raise HTTPException(status_code=400, detail="Splits required for percentage split")
        total_pct = sum(s.percentage for s in expense.splits if s.percentage is not None)
        if abs(total_pct - 100) > 0.01:
            raise HTTPException(status_code=400, detail="Percentages must sum to 100")
        for s in expense.splits:
            amount = round(expense.amount * s.percentage / 100, 2)
            db.add(models.ExpenseSplit(expense_id=db_expense.id, user_id=s.user_id, amount=amount))

    else:
        raise HTTPException(status_code=400, detail="Invalid split_type")

    db.commit()
    db.refresh(db_expense)
    splits = [
        schemas.ExpenseSplitOut(
            id=s.id, user_id=s.user_id,
            username=s.user.username, amount=s.amount, is_settled=s.is_settled,
        )
        for s in db_expense.splits
    ]
    return schemas.ExpenseOut(
        id=db_expense.id, title=db_expense.title, amount=db_expense.amount,
        split_type=db_expense.split_type, paid_by=db_expense.paid_by,
        paid_by_username=db_expense.paid_by_user.username,
        created_at=db_expense.created_at, splits=splits,
    )


@app.delete("/api/expenses/{expense_id}")
def delete_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    expense = db.query(models.Expense).filter(models.Expense.id == expense_id).first()
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    membership = db.query(models.GroupMember).filter(
        models.GroupMember.group_id == expense.group_id,
        models.GroupMember.user_id == current_user.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="Not a member of this group")
    db.delete(expense)
    db.commit()
    return {"ok": True}


# ============================================================
# Settlements
# ============================================================

@app.get("/api/groups/{group_id}/settlements", response_model=List[schemas.SettlementItem])
def get_settlements(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    membership = db.query(models.GroupMember).filter(
        models.GroupMember.group_id == group_id,
        models.GroupMember.user_id == current_user.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="Not a member of this group")

    group = db.query(models.Group).filter(models.Group.id == group_id).first()
    user_map = {m.user_id: m.user.username for m in group.members}
    expenses = db.query(models.Expense).filter(models.Expense.group_id == group_id).all()
    return _settlement_list(expenses, user_map)


@app.post("/api/settlements/settle")
def settle_debt(
    req: schemas.SettleRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Mark all unsettled splits from from_user to to_user in a group as settled."""
    membership = db.query(models.GroupMember).filter(
        models.GroupMember.group_id == req.group_id,
        models.GroupMember.user_id == current_user.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="Not a member of this group")

    expenses = db.query(models.Expense).filter(
        models.Expense.group_id == req.group_id,
        models.Expense.paid_by == req.to_user_id,
    ).all()

    count = 0
    for expense in expenses:
        for split in expense.splits:
            if split.user_id == req.from_user_id and not split.is_settled:
                split.is_settled = True
                count += 1

    db.commit()
    return {"settled_splits": count}
