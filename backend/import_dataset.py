import os
import io
import sys
import zipfile
import csv
from datetime import datetime
from typing import Dict, Any, List

from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne, ASCENDING
from pymongo.errors import PyMongoError, BulkWriteError

try:
    import certifi
    CA_FILE = certifi.where()
except ImportError:
    CA_FILE = None

# Ensure .env is loaded from the backend directory
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BACKEND_DIR, ".env"))

ZIP_PATH = r"F:\final notes\mini\online_fashion_inventory_warehouse_dataset_all_files.zip"

EXPECTED_FILES = [
    "locations_fashion_inventory.csv",
    "products_variants_fashion_inventory.csv",
    "inventory_fashion_inventory.csv",
    "stock_requests_fashion_inventory.csv",
    "reservations_fashion_inventory.csv",
    "transfers_fashion_inventory.csv",
    "transactions_fashion_inventory.csv",
    "low_stock_fashion_inventory.csv"
]


def parse_int(val: Any, default: int = 0) -> int:
    """Safely parse integer string."""
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def parse_float(val: Any, default: float = 0.0) -> float:
    """Safely parse float string."""
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return default


def parse_date(val: Any) -> Any:
    """Safely parse date strings into ISO format or None."""
    if not val:
        return None
    s = str(val).strip()
    if not s or s.lower() in ("none", "null", "nan", ""):
        return None
    # Common formats in dataset: YYYY-MM-DD or YYYY-MM-DD HH:MM:SS
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).isoformat()
        except ValueError:
            pass
    return s


def run_import():
    print("=" * 65)
    print(" Team 9: Safe Idempotent Fashion Inventory Dataset Import")
    print("=" * 65)

    # 1. Verify Dataset ZIP exists
    print(f"\n[1/5] Verifying ZIP archive at: {ZIP_PATH}")
    if not os.path.exists(ZIP_PATH):
        print(f"ERROR: Dataset ZIP file not found at '{ZIP_PATH}'")
        sys.exit(1)
    print("  -> Archive located successfully.")

    # 2. Verify all CSV files inside archive
    print("\n[2/5] Inspecting expected CSV files inside archive...")
    with zipfile.ZipFile(ZIP_PATH, "r") as z:
        archived_files = set(z.namelist())
        missing = [f for f in EXPECTED_FILES if f not in archived_files]
        if missing:
            print(f"ERROR: Missing expected CSV files inside ZIP: {missing}")
            sys.exit(1)
        for f in EXPECTED_FILES:
            info = z.getinfo(f)
            print(f"  - Verified: {f} ({info.file_size:,} bytes)")

    # 3. Connect to MongoDB Atlas
    print("\n[3/5] Connecting to MongoDB Atlas using backend .env...")
    uri = os.getenv("MONGODB_URI", "").strip()
    db_name = os.getenv("MONGODB_DB", "fashion_inventory").strip()

    if not uri:
        print("ERROR: MONGODB_URI is not set in backend/.env file.")
        sys.exit(1)

    try:
        client_options = {
            "serverSelectionTimeoutMS": 5000,
            "connectTimeoutMS": 5000,
        }
        if CA_FILE:
            client_options["tlsCAFile"] = CA_FILE

        client = MongoClient(uri, **client_options)
        # Test connection ping
        client.admin.command("ping")
        db = client[db_name]
        print(f"  -> MongoDB Atlas connection established successfully.")
        print(f"  -> Target Database: '{db_name}'")
    except Exception as e:
        print(f"ERROR: Failed to connect to MongoDB Atlas cluster: {type(e).__name__}")
        sys.exit(1)

    # 4. Create Unique Indexes (Guarantees no duplicate records)
    print("\n[4/5] Establishing Unique Indexes on Collections...")
    index_specs = {
        "locations": [
            ([("location_id", ASCENDING)], {"unique": True, "name": "uniq_location_id"})
        ],
        "products": [
            ([("sku", ASCENDING)], {"unique": True, "name": "uniq_sku"}),
            ([("variant_id", ASCENDING)], {"unique": True, "name": "uniq_variant_id"})
        ],
        "inventory": [
            ([("inventory_id", ASCENDING)], {"unique": True, "name": "uniq_inventory_id"}),
            ([("variant_id", ASCENDING), ("location_id", ASCENDING)], {"unique": True, "name": "uniq_variant_location"})
        ],
        "stock_requests": [
            ([("request_id", ASCENDING)], {"unique": True, "name": "uniq_request_id"})
        ],
        "reservations": [
            ([("reservation_id", ASCENDING)], {"unique": True, "name": "uniq_reservation_id"})
        ],
        "transfers": [
            ([("transfer_id", ASCENDING)], {"unique": True, "name": "uniq_transfer_id"})
        ],
        "transactions": [
            ([("transaction_id", ASCENDING)], {"unique": True, "name": "uniq_transaction_id"})
        ],
        "low_stock": [
            ([("sku", ASCENDING), ("location_id", ASCENDING)], {"unique": True, "name": "uniq_sku_location"})
        ]
    }

    for coll_name, indexes in index_specs.items():
        coll = db[coll_name]
        for keys, opts in indexes:
            try:
                coll.create_index(keys, **opts)
                print(f"  - Created/Verified index '{opts['name']}' on '{coll_name}'")
            except PyMongoError as pe:
                print(f"ERROR: Failed to create index on '{coll_name}': {pe}")
                sys.exit(1)

    # 5. Process & Idempotently Upsert Dataset
    print("\n[5/5] Processing files and executing idempotent upserts...")
    results_summary = {}

    with zipfile.ZipFile(ZIP_PATH, "r") as z:
        # A. Locations
        with z.open("locations_fashion_inventory.csv") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            ops = []
            for r in reader:
                doc = {
                    "location_id": r["location_id"].strip(),
                    "location_name": r["location_name"].strip(),
                    "location_type": r["location_type"].strip(),
                    "city": r["city"].strip()
                }
                ops.append(UpdateOne({"location_id": doc["location_id"]}, {"$set": doc}, upsert=True))
            res = db.locations.bulk_write(ops, ordered=True)
            results_summary["locations"] = {"upserted": len(res.upserted_ids), "matched": res.matched_count}

        # B. Products
        with z.open("products_variants_fashion_inventory.csv") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            ops = []
            for r in reader:
                doc = {
                    "variant_id": r["variant_id"].strip(),
                    "product_id": r["product_id"].strip(),
                    "product_name": r["product_name"].strip(),
                    "category": r["category"].strip(),
                    "brand": r["brand"].strip(),
                    "sku": r["sku"].strip(),
                    "style_code": r["style_code"].strip(),
                    "size": r["size"].strip(),
                    "colour": r["colour"].strip(),
                    "price_inr": parse_float(r["price_inr"])
                }
                ops.append(UpdateOne({"sku": doc["sku"]}, {"$set": doc}, upsert=True))
            res = db.products.bulk_write(ops, ordered=True)
            results_summary["products"] = {"upserted": len(res.upserted_ids), "matched": res.matched_count}

        # C. Inventory
        with z.open("inventory_fashion_inventory.csv") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            ops = []
            for r in reader:
                doc = {
                    "inventory_id": r["inventory_id"].strip(),
                    "variant_id": r["variant_id"].strip(),
                    "sku": r["sku"].strip(),
                    "location_id": r["location_id"].strip(),
                    "location_name": r["location_name"].strip(),
                    "location_type": r["location_type"].strip(),
                    "city": r["city"].strip(),
                    "quantity_on_hand": parse_int(r["quantity_on_hand"]),
                    "reserved_quantity": parse_int(r["reserved_quantity"]),
                    "reorder_level": parse_int(r["reorder_level"]),
                    "last_updated": parse_date(r["last_updated"])
                }
                ops.append(UpdateOne({"inventory_id": doc["inventory_id"]}, {"$set": doc}, upsert=True))
            res = db.inventory.bulk_write(ops, ordered=True)
            results_summary["inventory"] = {"upserted": len(res.upserted_ids), "matched": res.matched_count}

        # D. Stock Requests
        with z.open("stock_requests_fashion_inventory.csv") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            ops = []
            for r in reader:
                doc = {
                    "request_id": r["request_id"].strip(),
                    "sku": r["sku"].strip(),
                    "from_location_id": r["from_location_id"].strip(),
                    "from_location": r["from_location"].strip(),
                    "to_location_id": r["to_location_id"].strip(),
                    "to_location": r["to_location"].strip(),
                    "requested_quantity": parse_int(r["requested_quantity"]),
                    "available_at_request": parse_int(r["available_at_request"]),
                    "priority": r["priority"].strip(),
                    "status": r["status"].strip(),
                    "requested_by": r["requested_by"].strip(),
                    "request_date": parse_date(r["request_date"])
                }
                ops.append(UpdateOne({"request_id": doc["request_id"]}, {"$set": doc}, upsert=True))
            res = db.stock_requests.bulk_write(ops, ordered=True)
            results_summary["stock_requests"] = {"upserted": len(res.upserted_ids), "matched": res.matched_count}

        # E. Reservations
        with z.open("reservations_fashion_inventory.csv") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            ops = []
            for r in reader:
                doc = {
                    "reservation_id": r["reservation_id"].strip(),
                    "request_id": r["request_id"].strip(),
                    "sku": r["sku"].strip(),
                    "warehouse_id": r["warehouse_id"].strip(),
                    "reserved_quantity": parse_int(r["reserved_quantity"]),
                    "status": r["status"].strip(),
                    "reserved_date": parse_date(r["reserved_date"])
                }
                ops.append(UpdateOne({"reservation_id": doc["reservation_id"]}, {"$set": doc}, upsert=True))
            res = db.reservations.bulk_write(ops, ordered=True)
            results_summary["reservations"] = {"upserted": len(res.upserted_ids), "matched": res.matched_count}

        # F. Transfers
        with z.open("transfers_fashion_inventory.csv") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            ops = []
            for r in reader:
                doc = {
                    "transfer_id": r["transfer_id"].strip(),
                    "request_id": r["request_id"].strip(),
                    "sku": r["sku"].strip(),
                    "from_location_id": r["from_location_id"].strip(),
                    "to_location_id": r["to_location_id"].strip(),
                    "quantity": parse_int(r["quantity"]),
                    "status": r["status"].strip(),
                    "dispatch_date": parse_date(r.get("dispatch_date")),
                    "receive_date": parse_date(r.get("receive_date"))
                }
                ops.append(UpdateOne({"transfer_id": doc["transfer_id"]}, {"$set": doc}, upsert=True))
            res = db.transfers.bulk_write(ops, ordered=True)
            results_summary["transfers"] = {"upserted": len(res.upserted_ids), "matched": res.matched_count}

        # G. Transactions
        with z.open("transactions_fashion_inventory.csv") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            ops = []
            for r in reader:
                doc = {
                    "transaction_id": r["transaction_id"].strip(),
                    "timestamp": parse_date(r["timestamp"]),
                    "sku": r["sku"].strip(),
                    "variant_id": r["variant_id"].strip(),
                    "location_id": r["location_id"].strip(),
                    "location_name": r["location_name"].strip(),
                    "transaction_type": r["transaction_type"].strip(),
                    "quantity_change": parse_int(r["quantity_change"]),
                    "reference_id": r.get("reference_id", "").strip(),
                    "performed_by": r.get("performed_by", "").strip()
                }
                ops.append(UpdateOne({"transaction_id": doc["transaction_id"]}, {"$set": doc}, upsert=True))
            res = db.transactions.bulk_write(ops, ordered=True)
            results_summary["transactions"] = {"upserted": len(res.upserted_ids), "matched": res.matched_count}

        # H. Low Stock
        with z.open("low_stock_fashion_inventory.csv") as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            ops = []
            for r in reader:
                doc = {
                    "sku": r["sku"].strip(),
                    "variant_id": r["variant_id"].strip(),
                    "location_id": r["location_id"].strip(),
                    "location_name": r["location_name"].strip(),
                    "quantity_on_hand": parse_int(r["quantity_on_hand"]),
                    "reserved_quantity": parse_int(r["reserved_quantity"]),
                    "reorder_level": parse_int(r["reorder_level"]),
                    "stock_status": r["stock_status"].strip(),
                    "last_updated": parse_date(r["last_updated"])
                }
                ops.append(UpdateOne(
                    {"sku": doc["sku"], "location_id": doc["location_id"]},
                    {"$set": doc},
                    upsert=True
                ))
            res = db.low_stock.bulk_write(ops, ordered=True)
            results_summary["low_stock"] = {"upserted": len(res.upserted_ids), "matched": res.matched_count}

    # 6. Verification of Collection Counts and Indexes
    print("\n" + "=" * 65)
    print(" POST-IMPORT VERIFICATION: MongoDB Atlas Collection Counts")
    print("=" * 65)

    collections_to_verify = [
        "locations",
        "products",
        "inventory",
        "stock_requests",
        "reservations",
        "transfers",
        "transactions",
        "low_stock"
    ]

    for cname in collections_to_verify:
        coll = db[cname]
        count = coll.count_documents({})
        stats = results_summary.get(cname, {})
        print(f" Collection: '{cname}'")
        print(f"   -> Total Documents in Atlas: {count:,}")
        print(f"   -> Batch Upserted: {stats.get('upserted', 0):,}, In-Place Matched: {stats.get('matched', 0):,}")
        indexes = coll.list_indexes()
        index_names = [idx["name"] for idx in indexes]
        print(f"   -> Verified Indexes: {', '.join(index_names)}")
        print("-" * 65)

    # 7. Final Connectivity & Ping Test
    ping_result = client.admin.command("ping")
    print(f"\nMongoDB Atlas Final Ping Status: {ping_result}")
    print("Safe Idempotent Import Completed Successfully!")
    print("=" * 65)


if __name__ == "__main__":
    try:
        run_import()
    except Exception as e:
        print(f"\nCRITICAL IMPORT ERROR: {type(e).__name__}: {e}")
        sys.exit(1)
