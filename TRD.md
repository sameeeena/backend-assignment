# Technical Requirements Document (TRD): Leave Management & HCM Sync System

## 1. Project Overview
The **Leave Management System** is a backend service designed to handle employee time-off requests, manage leave balances, and synchronize data with an external Human Capital Management (HCM) system. It ensures that leave requests are validated against real-time balances and provides a workflow for approval/rejection.

## 2. System Architecture
- **Framework:** FastAPI (Python 3.13+)
- **Database:** SQLite (SQLAlchemy ORM)
- **Concurrency:** ASGI (Uvicorn)
- **Validation:** Pydantic Models

## 3. Data Models (Database Schema)

### 3.1 Employee
Stores basic information about the staff.
- `id`: Integer (Primary Key)
- `name`: String

### 3.2 LeaveBalance
Tracks available leave days per employee and their organizational location.
- `id`: Integer (Primary Key)
- `employee_id`: Integer (Foreign Key lookup)
- `balance`: Integer (Current available days)
- `location`: String (Office/Region)

### 3.3 LeaveRequest
Records individual time-off applications and their lifecycle state.
- `id`: Integer (Primary Key)
- `employee_id`: Integer
- `days`: Integer (Duration requested)
- `status`: String (Enum: `PENDING`, `APPROVED`, `REJECTED`)

## 4. Functional Requirements

### 4.1 Leave Request Workflow
1. **Submission:** Employees submit a request specifying `employee_id`, `days`, and `location`.
2. **Validation:** The system checks if a `LeaveBalance` record exists and if the balance is $\ge$ requested days.
3. **State Management:** Requests are created in a `PENDING` state.

### 4.2 Approval/Rejection Logic
- **Approval:** 
  - Re-validates balance at the time of approval.
  - If sufficient: Deducts days from `LeaveBalance` and sets status to `APPROVED`.
  - If insufficient: Automatically sets status to `REJECTED`.
- **Rejection:** Sets status to `REJECTED` without affecting the balance.

### 4.3 HCM Synchronization
- **Inbound Sync:** An endpoint to receive updates from an external HCM system.
- **Upsert Logic:** If the employee balance doesn't exist, it creates one; otherwise, it updates the existing balance.

## 5. API Specification

### 5.1 Time-Off Management
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/time-off/request` | Creates a new pending leave request. |
| `POST` | `/time-off/approve` | Approves a request and updates balance. |
| `POST` | `/time-off/reject` | Rejects a request without balance impact. |

### 5.2 Balance & Information
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/balance/{employee_id}` | Retrieves current leave balance and location. |

### 5.3 Integration & Mocks
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/sync/hcm-update` | Webhook for HCM data synchronization. |
| `GET` | `/mock-hcm/balance/{id}` | Simulated external HCM API for testing failure/success states. |

## 6. Business Rules & Constraints
- **Double-Check Validation:** Balance is checked both at the time of **Request** and **Approval** to prevent over-drawing due to concurrent requests.
- **Error Handling:** 
  - `400 Bad Request`: Insufficient balance.
  - `404 Not Found`: Employee or Request ID does not exist.
  - `500 Internal Server Error`: Simulates HCM system failures.

## 7. Technical Challenges & Considerations

### 7.1 Race Conditions in Balance Deduction
In high-concurrency scenarios, multiple leave requests could be approved simultaneously. If two processes check the balance at the same time and find it sufficient, they might both proceed to deduct days, potentially leading to a negative balance (over-draw).

### 7.2 Reliability of External HCM Synchronization
External HCM systems are prone to latency and intermittent failures. Relying on a real-time synchronous update can lead to performance bottlenecks or data inconsistency if the sync fails midway.

### 7.3 Data Consistency Across Services
Maintaining atomicity between updating the `LeaveRequest` status and the `LeaveBalance` is critical. A failure between these two operations could leave the system in an inconsistent state (e.g., request approved but balance not deducted).

### 7.4 SQLite Performance at Scale
While SQLite is excellent for development and low-to-medium traffic, its file-level locking mechanism can become a bottleneck as the number of concurrent write operations increases.

## 8. Suggested Solutions

### 8.1 Atomic Database Operations
To prevent race conditions, implement atomic updates at the SQL level. Instead of "Fetch -> Check -> Update", use a single query like:
`UPDATE leave_balances SET balance = balance - :days WHERE employee_id = :id AND balance >= :days`
This ensures the database engine handles the concurrency safely.

### 8.2 Idempotency and Retry Logic for HCM Sync
Implement idempotency keys for HCM updates to prevent duplicate processing. For outbound sync or critical inbound updates, utilize a background task queue (e.g., Celery or Arq) with exponential backoff retry strategies to handle external system downtime.

### 8.3 Transactional Integrity
Wrap the approval logic within a database transaction. This ensures that the status update and balance deduction are treated as a single unit of work—either both succeed or both fail.

### 8.4 Migration to PostgreSQL
For production environments, migrate from SQLite to PostgreSQL. PostgreSQL offers row-level locking and better support for high-concurrency workloads, which is essential for a system handling sensitive financial/leave data.

## 9. Analysis of Alternatives Considered

### 9.1 Polling vs. Webhooks for HCM Sync
- **Polling (Periodic Pull):** Easier to implement but results in stale data and unnecessary load on both systems.
- **Webhooks (Push - Chosen):** Provides near real-time synchronization. Although it requires an endpoint to be exposed, it is more efficient for event-driven updates like balance changes.

### 9.2 Optimistic vs. Pessimistic Locking
- **Optimistic Locking:** Uses a version column. Better for low-contention environments but requires more complex application-level handling of retry logic on conflict.
- **Pessimistic Locking (Chosen Strategy):** Locks the row during the transaction. It is simpler to implement for financial-like transactions (balances) where data integrity is paramount, even if it slightly reduces concurrency.

### 9.3 In-Memory Caching (Redis) for Balances
- **Consideration:** Storing balances in Redis for sub-millisecond lookups.
- **Decision:** Rejected for initial phase. While fast, it introduces complexity in maintaining cache-to-database consistency. Standard SQL indexing on `employee_id` is sufficient for current performance requirements.

## 10. Future Enhancements (Roadmap)
- [ ] **Authentication:** Implement JWT-based auth for employees and admins.
- [ ] **Concurrency Control:** Use pessimistic/optimistic locking for balance updates in high-traffic scenarios.
- [ ] **Audit Logs:** Track who approved/rejected requests.
- [ ] **Notifications:** Email/Slack integration for status updates.
