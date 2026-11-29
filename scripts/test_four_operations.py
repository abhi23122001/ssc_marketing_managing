import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import sqlite3
import json
import traceback
from foundation.store import Store
from foundation.domains import business_ops, lifecycle_enhancements

def test_db(path):
    print(f"\n==========================================")
    print(f"Testing DB: {path}")
    print(f"==========================================")
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    store = Store(path)
    
    # 1. Test Attendance
    print("\n--- 1. Attendance Test ---")
    try:
        log = store.log_attendance("SSC", 1, "check_in", 21.1458, 79.0882, "Testing attendance logging")
        print(" Attendance Success:", dict(log))
    except Exception as e:
        print(" Attendance FAILED:")
        traceback.print_exc()

    # 2. Test Expense Claim
    print("\n--- 2. Expense Claim Test ---")
    try:
        claim = store.create_expense_claim("SSC", 1, "SITE-SGR-01", "Travel & Fuel", 1500.0, "Survey vehicle petrol")
        print(" Expense Claim Success:", dict(claim))
    except Exception as e:
        print(" Expense Claim FAILED:")
        traceback.print_exc()

    # 3. Test Client Payment
    print("\n--- 3. Client Payment Test ---")
    try:
        inv = conn.execute("SELECT id FROM business_invoices WHERE workspace_id='SSC' LIMIT 1").fetchone()
        inv_id = inv[0] if inv else 1
        p_res = business_ops.record_payment(conn, "SSC", inv_id, {
            "amount": 25000.0,
            "payment_mode": "NEFT/RTGS",
            "reference_number": "UTR99887766",
            "notes": "Client milestone payment test"
        })
        print(" Client Payment Success:", p_res)
    except Exception as e:
        print(" Client Payment FAILED:")
        traceback.print_exc()

    # 4. Test Site Creation
    print("\n--- 4. Site Creation Test ---")
    try:
        site_data = {
            "name": "Nagpur Metro Corridor Topographic Survey",
            "client_name": "MahaMetro Rail Corp",
            "project_location": "Nagpur Wardha Road",
            "complete_address": "Sitabuldi Metro Station Camp, Nagpur",
            "survey_type": "DGPS RTK Geodetic Survey",
            "coordinates": "21.1458 N, 79.0882 E",
            "start_date": "2026-11-30",
            "expected_completion_date": "2026-12-15",
            "team_leader": "Senior Surveyor",
            "assigned_team": ["Vikram", "Rahul"],
            "equipment_assigned": ["CHCNav i90 DGPS", "Total Station"],
            "transport_details": "Bolero MH-31-4040",
            "estimated_expenses": 25000.0,
            "special_instructions": "High accuracy benchmark tying required",
            "project_value": 350000.0,
            "advance_received": 75000.0,
            "survey_status": "Site Scheduled"
        }
        site = lifecycle_enhancements.create_lifecycle_site(conn, "SSC", site_data, "Abhijeet Shah")
        print(" Site Creation Success:", site.get("code"), site.get("name"))
    except Exception as e:
        print(" Site Creation FAILED:")
        traceback.print_exc()

test_db("data/business_os.db")
test_db("data/sgcc_foundation.sqlite")
