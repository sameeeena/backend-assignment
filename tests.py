import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from main import app, get_db, Base

# Setup the Test Database
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_temp.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Dependency override
def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield

def test_hcm_sync():
    response = client.post("/sync/hcm-update", json={
        "employee_id": 1,
        "balance": 15,
        "location": "New York"
    })
    assert response.status_code == 200
    assert response.json() == {"status": "synced"}

def test_get_balance():
    # First sync data
    client.post("/sync/hcm-update", json={"employee_id": 1, "balance": 10, "location": "London"})
    
    response = client.get("/balance/1")
    assert response.status_code == 200
    assert response.json()["balance"] == 10
    assert response.json()["location"] == "London"

def test_leave_request_workflow():
    # 1. Sync balance
    client.post("/sync/hcm-update", json={"employee_id": 1, "balance": 20, "location": "Tokyo"})

    # 2. Request 5 days leave
    req_resp = client.post("/time-off/request", json={
        "employee_id": 1,
        "days": 5,
        "location": "Tokyo"
    })
    assert req_resp.status_code == 200
    request_id = req_resp.json()["request_id"]

    # 3. Approve leave
    app_resp = client.post("/time-off/approve", json={"request_id": request_id})
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "APPROVED"
    assert app_resp.json()["remaining_balance"] == 15

def test_insufficient_balance():
    client.post("/sync/hcm-update", json={"employee_id": 1, "balance": 3, "location": "Berlin"})
    
    response = client.post("/time-off/request", json={
        "employee_id": 1,
        "days": 5,
        "location": "Berlin"
    })
    assert response.status_code == 400
    assert response.json()["detail"] == "Insufficient balance"

def test_reject_leave():
    client.post("/sync/hcm-update", json={"employee_id": 1, "balance": 10, "location": "Paris"})
    
    req_resp = client.post("/time-off/request", json={"employee_id": 1, "days": 2, "location": "Paris"})
    request_id = req_resp.json()["request_id"]

    rej_resp = client.post("/time-off/reject", json={"request_id": request_id})
    assert rej_resp.status_code == 200
    assert rej_resp.json()["status"] == "REJECTED"

    # Balance should still be 10
    bal_resp = client.get("/balance/1")
    assert bal_resp.json()["balance"] == 10
