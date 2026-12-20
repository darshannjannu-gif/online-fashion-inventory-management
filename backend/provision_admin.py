#!/usr/bin/env python3
"""
Team 9 Online Fashion Inventory & Warehouse Management System
Initial Administrator Provisioning Script (E4 Stage 1)

Usage:
    python provision_admin.py
    python provision_admin.py --username admin --password "StrongPass123!" --email "admin@atelier.ims"

Security Rules:
- If an active Admin already exists, exits safely without overwriting.
- If password is not provided, generates a high-entropy 16-character random token and displays it once.
- Hashes password using PBKDF2-SHA256 before storing in MongoDB.
"""

import sys
import argparse
from dotenv import load_dotenv

load_dotenv()

from db import get_database, check_database_health
from auth import provision_initial_admin, ensure_auth_indexes


def main():
    parser = argparse.ArgumentParser(description="Securely provision initial Team 9 administrator account.")
    parser.add_argument("--username", default="admin", help="Administrator username (default: admin)")
    parser.add_argument("--password", default=None, help="Plaintext password (if omitted, a secure random password is generated)")
    parser.add_argument("--fullname", default="Team 9 System Administrator", help="Full display name")
    parser.add_argument("--email", default="admin@atelier.ims", help="Contact email address")

    args = parser.parse_args()

    print("==================================================")
    print(" Team 9 AtelierIMS: Initial Admin Provisioning")
    print("==================================================")

    # Check database health
    health = check_database_health()
    if not health.get("connected"):
        print(f"[ERROR] Database connection failed: {health.get('message')}")
        sys.exit(1)

    db = get_database()
    ensure_auth_indexes(db)

    # Check if admin already exists
    existing_admin = db.users.find_one({"role": "Admin", "status": "Active"})
    if existing_admin:
        print("[INFO] An active administrator account is already provisioned:")
        print(f"  User ID : {existing_admin.get('user_id')}")
        print(f"  Username: {existing_admin.get('username')}")
        print(f"  Role    : {existing_admin.get('role')}")
        print(f"  Status  : {existing_admin.get('status')}")
        print("[ABORT] Exiting without modifying existing administrator credentials.")
        sys.exit(0)

    try:
        admin_doc, raw_pass = provision_initial_admin(
            db=db,
            username=args.username,
            password=args.password,
            full_name=args.fullname,
            email=args.email
        )
        print("\n[SUCCESS] Administrator account successfully provisioned:")
        print(f"  User ID : {admin_doc.get('user_id')}")
        print(f"  Username: {admin_doc.get('username')}")
        print(f"  Role    : {admin_doc.get('role')}")
        print(f"  Facility: {admin_doc.get('facility_id')}")
        if raw_pass:
            print("\n--------------------------------------------------")
            print(" TEMPORARY INITIAL PASSWORD (RECORD SECURELY):")
            print(f"  {raw_pass}")
            print("--------------------------------------------------")
            print("Please change this password after your initial login.")
    except Exception as e:
        print(f"[ERROR] Provisioning failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

