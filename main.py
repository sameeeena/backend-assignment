from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List
from sqlalchemy import create_engine, Column, Integer, String
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import random

app = FastAPI()

# ---------------- DATABASE ----------------
engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

# ---------------- MODELS ----------------
class Employee(Base):
    __tablename__ = "employees"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)

class LeaveBalance(Base):
    __tablename__ = "leave_balances"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer)
    balance = Column(Integer)
    location = Column(String)

class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer)
    days = Column(Integer)
    status = Column(String)  # PENDING / APPROVED / REJECTED

Base.metadata.create_all(bind=engine)

# ---------------- SCHEMAS ----------------
class RequestLeave(BaseModel):
    employee_id: int
    days: int
    location: str

class ApproveLeave(BaseModel):
    request_id: int

class HCMUpdate(BaseModel):
    employee_id: int
    balance: int
    location: str

# ---------------- HELPER ----------------
def get_db():
    return SessionLocal()

# ---------------- APIs ----------------

# 1️⃣ Create Leave Request
@app.post("/time-off/request")
def create_request(data: RequestLeave):
    db = get_db()

    balance = db.query(LeaveBalance).filter_by(employee_id=data.employee_id).first()

    if not balance or balance.balance < data.days:
        raise HTTPException(status_code=400, detail="Insufficient balance")

    req = LeaveRequest(employee_id=data.employee_id, days=data.days, status="PENDING")
    db.add(req)
    db.commit()
    db.refresh(req)

    return {"request_id": req.id, "status": req.status}


# 2️⃣ Get Balance
@app.get("/balance/{employee_id}")
def get_balance(employee_id: int):
    db = get_db()
    balance = db.query(LeaveBalance).filter_by(employee_id=employee_id).first()

    if not balance:
        raise HTTPException(status_code=404, detail="Employee not found")

    return {
        "employee_id": employee_id,
        "balance": balance.balance,
        "location": balance.location
    }


# 3️⃣ Approve Request
@app.post("/time-off/approve")
def approve_leave(data: ApproveLeave):
    db = get_db()

    req = db.query(LeaveRequest).filter_by(id=data.request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")

    balance = db.query(LeaveBalance).filter_by(employee_id=req.employee_id).first()

    if balance.balance < req.days:
        req.status = "REJECTED"
        db.commit()
        return {"status": "REJECTED"}

    balance.balance -= req.days
    req.status = "APPROVED"

    db.commit()
    return {"status": "APPROVED", "remaining_balance": balance.balance}


# 4️⃣ Reject Request
@app.post("/time-off/reject")
def reject_leave(data: ApproveLeave):
    db = get_db()
    req = db.query(LeaveRequest).filter_by(id=data.request_id).first()

    if not req:
        raise HTTPException(status_code=404, detail="Request not found")

    req.status = "REJECTED"
    db.commit()

    return {"status": "REJECTED"}


# 5️⃣ HCM Sync (Mock)
@app.post("/sync/hcm-update")
def hcm_update(data: HCMUpdate):
    db = get_db()

    balance = db.query(LeaveBalance).filter_by(employee_id=data.employee_id).first()

    if not balance:
        balance = LeaveBalance(
            employee_id=data.employee_id,
            balance=data.balance,
            location=data.location
        )
        db.add(balance)
    else:
        balance.balance = data.balance

    db.commit()
    return {"status": "synced"}


# 6️⃣ Mock HCM API (random behavior)
@app.get("/mock-hcm/balance/{employee_id}")
def mock_hcm(employee_id: int):
    # simulate random balance or failure
    if random.choice([True, False]):
        return {"employee_id": employee_id, "balance": random.randint(5, 20)}
    else:
        raise HTTPException(status_code=500, detail="HCM failure")