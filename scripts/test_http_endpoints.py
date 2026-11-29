import sys
import os
import json
import urllib.request
import urllib.error

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from foundation.api import make_server
import threading
import time

PORT = 8898
BASE_URL = f"http://127.0.0.1:{PORT}"

def run_server():
    httpd = make_server("127.0.0.1", PORT)
    httpd.serve_forever()

server_thread = threading.Thread(target=run_server, daemon=True)
server_thread.start()
time.sleep(1.0)

# 1. Login to get session token
auth_data = json.dumps({"username": "owner", "password": "ShahGroup_Owner_Secured_2026!#"}).encode("utf-8")
req = urllib.request.Request(f"{BASE_URL}/api/auth/login", data=auth_data, headers={"Content-Type": "application/json"})
resp = urllib.request.urlopen(req)
login_res = json.loads(resp.read().decode("utf-8"))
token = login_res.get("token")
print("Login success, token:", token[:25] + "..." if token else "None")

def http_json(method, path, body=None):
    data = json.dumps(body).encode("utf-8") if body else None
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"} if token else {}
    req = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))

print("\n=== Testing HTTP API Endpoints ===")

# 1. Attendance
print("\n--- 1. HTTP Attendance Tests ---")
status, res = http_json("POST", "/api/attendance", {
    "employee_id": 1,
    "event": "check_in",
    "lat": 21.1458,
    "lng": 79.0882,
    "notes": "Survey team check-in test"
})
print("POST /api/attendance:", status, res)
assert status in (200, 201), f"POST /api/attendance failed: {res}"

status, res = http_json("GET", "/api/attendance")
print("GET /api/attendance:", status, f"Count: {res.get('count')}")
assert status == 200, f"GET /api/attendance failed: {res}"

# 2. Expenses
print("\n--- 2. HTTP Expense Tests ---")
status, res = http_json("POST", "/api/finance/expenses", {
    "employee_id": 1,
    "category": "Fuel & Logistics",
    "project_id": "SITE-SGR-01",
    "amount": 2800.0,
    "notes": "Vehicle fuel for DGPS survey trip"
})
print("POST /api/finance/expenses:", status, res)
assert status in (200, 201), f"POST /api/finance/expenses failed: {res}"

status, res = http_json("POST", "/api/expenses", {
    "employee_id": 1,
    "category": "Food & Daily Allowance",
    "project_id": "SITE-SGR-01",
    "amount": 1200.0,
    "notes": "Survey crew field lunch"
})
print("POST /api/expenses (aliased):", status, res)
assert status in (200, 201), f"POST /api/expenses failed: {res}"

status, res = http_json("GET", "/api/finance/expenses")
print("GET /api/finance/expenses:", status, f"Count: {len(res.get('expenses', []))}")
assert status == 200, f"GET /api/finance/expenses failed: {res}"

status, res = http_json("GET", "/api/expenses")
print("GET /api/expenses (aliased):", status, f"Count: {len(res.get('expenses', []))}")
assert status == 200, f"GET /api/expenses failed: {res}"

# 3. Client Payments
print("\n--- 3. HTTP Client Payment Tests ---")
status, res = http_json("POST", "/api/payments", {
    "invoice_id": 0,
    "amount": 45000.0,
    "payment_mode": "NEFT/RTGS",
    "reference_number": "UTR55443322",
    "notes": "Direct client advance payment test",
    "payment_date": "2026-11-30"
})
print("POST /api/payments (direct):", status, res)
assert status in (200, 201), f"POST /api/payments failed: {res}"

status, res = http_json("GET", "/api/payments")
print("GET /api/payments:", status, f"Count: {res.get('count')}")
assert status == 200, f"GET /api/payments failed: {res}"

# 4. Sites
print("\n--- 4. HTTP Site Tests ---")
status, res = http_json("POST", "/api/sites", {
    "name": "Bhopal Smart City Cadastral Survey",
    "client_name": "Bhopal Smart City Dev Corp",
    "project_location": "Bhopal MP",
    "complete_address": "TT Nagar Camp, Bhopal",
    "survey_type": "Cadastral & Boundary Demarcation",
    "coordinates": "23.2599 N, 77.4126 E",
    "start_date": "2026-12-01",
    "expected_completion_date": "2026-12-20",
    "team_leader": "Senior Surveyor",
    "assigned_team": ["Ramesh", "Suresh"],
    "equipment_assigned": ["CHCNav i90 DGPS"],
    "transport_details": "Bolero MP-04-1234",
    "estimated_expenses": 30000.0,
    "special_instructions": "Ensure GPS benchmark calibration",
    "project_value": 400000.0,
    "advance_received": 100000.0,
    "survey_status": "Site Scheduled"
})
print("POST /api/sites:", status, "Site Code:", res.get("site", {}).get("code"))
assert status in (200, 201), f"POST /api/sites failed: {res}"

status, res = http_json("GET", "/api/sites")
print("GET /api/sites:", status, f"Count: {res.get('count')}")
assert status == 200, f"GET /api/sites failed: {res}"

print("\n ALL 4 MODULE HTTP TESTS PASSED WITH 100% SUCCESS!")
