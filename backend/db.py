import os
import logging
from typing import Dict, Any, Optional
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError, ServerSelectionTimeoutError, ConfigurationError

try:
    import certifi
    CA_FILE = certifi.where()
except ImportError:
    CA_FILE = None

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fashion_inventory_db")

# Load environment variables from .env file
_env_path = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_env_path):
    load_dotenv(_env_path)
else:
    load_dotenv()

# Global MongoDB Client reference
_client: Optional[MongoClient] = None


def get_db_config() -> Dict[str, str]:
    """Retrieve database configuration from environment."""
    return {
        "uri": os.getenv("MONGODB_URI", "").strip(),
        "database": os.getenv("MONGODB_DB", "fashion_inventory").strip()
    }


def get_mongo_client() -> Optional[MongoClient]:
    """
    Get or initialize a MongoClient instance.
    Uses MONGODB_TIMEOUT_MS (default 15000 ms / 15 seconds) to avoid hanging on unreachable clusters.
    """
    global _client
    config = get_db_config()
    uri = config["uri"]

    if not uri:
        return None

    if _client is None:
        try:
            timeout_ms = int(os.getenv("MONGODB_TIMEOUT_MS", 15000))
            client_options = {
                "serverSelectionTimeoutMS": timeout_ms,
                "connectTimeoutMS": timeout_ms,
                "socketTimeoutMS": timeout_ms,
            }
            if CA_FILE:
                client_options["tlsCAFile"] = CA_FILE

            _client = MongoClient(uri, **client_options)
        except Exception as e:
            logger.error("Failed to initialize MongoClient instance: %s", str(e).split("@")[-1])
            return None

    return _client


def get_database():
    """Get the active database object."""
    client = get_mongo_client()
    if client is None:
        return None
    config = get_db_config()
    return client[config["database"]]


def ensure_supplier_indexes(db):
    """
    Ensure unique indexes on the suppliers collection:
    - supplier_id: unique
    - supplier_name: unique
    - gst_number: unique (partial filter for non-empty string to allow optional GST)
    """
    if db is None:
        return
    try:
        db.suppliers.create_index("supplier_id", unique=True)
        db.suppliers.create_index("supplier_name", unique=True)
        db.suppliers.create_index(
            "gst_number",
            unique=True,
            partialFilterExpression={"gst_number": {"$type": "string", "$gt": ""}}
        )
    except Exception as e:
        logger.warning("Could not create supplier indexes: %s", e)


def ensure_po_indexes(db):
    """
    Ensure indexes on the purchase_orders collection:
    - purchase_order_id: unique
    - supplier_id: 1
    - destination_location_id: 1
    - status: 1
    - created_at: -1
    """
    if db is None:
        return
    try:
        db.purchase_orders.create_index("purchase_order_id", unique=True)
        db.purchase_orders.create_index("supplier_id")
        db.purchase_orders.create_index("destination_location_id")
        db.purchase_orders.create_index("status")
        db.purchase_orders.create_index([("created_at", -1)])
    except Exception as e:
        logger.warning("Could not create purchase order indexes: %s", e)


def ensure_gr_indexes(db):
    """
    Ensure indexes on the goods_receipts collection:
    - goods_receipt_id: unique
    - purchase_order_id: 1
    - warehouse_id: 1
    - receipt_date: -1
    - created_at: -1
    """
    if db is None:
        return
    try:
        db.goods_receipts.create_index("goods_receipt_id", unique=True)
        db.goods_receipts.create_index("purchase_order_id")
        db.goods_receipts.create_index("warehouse_id")
        db.goods_receipts.create_index([("receipt_date", -1)])
        db.goods_receipts.create_index([("created_at", -1)])
    except Exception as e:
        logger.warning("Could not create goods receipt indexes: %s", e)


def ensure_invoice_indexes(db):
    """
    Ensure indexes on the supplier_invoices collection:
    - invoice_id: unique
    - (supplier_id, supplier_invoice_number): compound unique
    - supplier_id: 1
    - purchase_order_id: 1
    - invoice_date: -1
    - due_date: 1
    - payment_status: 1
    - created_at: -1
    """
    if db is None:
        return
    try:
        db.supplier_invoices.create_index("invoice_id", unique=True)
        db.supplier_invoices.create_index([("supplier_id", 1), ("supplier_invoice_number", 1)], unique=True)
        db.supplier_invoices.create_index("supplier_id")
        db.supplier_invoices.create_index("purchase_order_id")
        db.supplier_invoices.create_index([("invoice_date", -1)])
        db.supplier_invoices.create_index([("due_date", 1)])
        db.supplier_invoices.create_index("payment_status")
        db.supplier_invoices.create_index([("created_at", -1)])
    except Exception as e:
        logger.warning("Could not create supplier invoice indexes: %s", e)


def ensure_payment_indexes(db):
    """
    Ensure indexes on the supplier_payments collection:
    - payment_id: unique
    - invoice_id: 1
    - supplier_id: 1
    - payment_date: -1
    - created_at: -1
    """
    if db is None:
        return
    try:
        db.supplier_payments.create_index("payment_id", unique=True)
        db.supplier_payments.create_index("invoice_id")
        db.supplier_payments.create_index("supplier_id")
        db.supplier_payments.create_index([("payment_date", -1)])
        db.supplier_payments.create_index([("created_at", -1)])
    except Exception as e:
        logger.warning("Could not create supplier payment indexes: %s", e)


def ensure_return_indexes(db):
    """
    Ensure indexes on the supplier_returns collection (E5.5.1):
    - return_id: unique
    - supplier_id: 1
    - purchase_order_id: 1
    - goods_receipt_id: 1
    - warehouse_id: 1
    - status: 1
    - created_at: -1
    """
    if db is None:
        return
    try:
        db.supplier_returns.create_index("return_id", unique=True)
        db.supplier_returns.create_index("supplier_id")
        db.supplier_returns.create_index("purchase_order_id")
        db.supplier_returns.create_index("goods_receipt_id")
        db.supplier_returns.create_index("warehouse_id")
        db.supplier_returns.create_index("status")
        db.supplier_returns.create_index([("created_at", -1)])
    except Exception as e:
        logger.warning("Could not create supplier return indexes: %s", e)


def ensure_return_audit_indexes(db):
    """
    Ensure indexes on the supplier_return_audits collection (E5.5.3):
    - audit_id: unique
    - return_id: 1
    - event_type: 1
    - supplier_id: 1
    - warehouse_id: 1
    - user_id: 1
    - timestamp: -1
    - Compound: [("return_id", 1), ("timestamp", -1)]
    - Compound: [("warehouse_id", 1), ("timestamp", -1)]
    """
    if db is None:
        return
    try:
        db.supplier_return_audits.create_index("audit_id", unique=True)
        db.supplier_return_audits.create_index("return_id")
        db.supplier_return_audits.create_index("event_type")
        db.supplier_return_audits.create_index("supplier_id")
        db.supplier_return_audits.create_index("warehouse_id")
        db.supplier_return_audits.create_index("user_id")
        db.supplier_return_audits.create_index([("timestamp", -1)])
        db.supplier_return_audits.create_index([("return_id", 1), ("timestamp", -1)])
        db.supplier_return_audits.create_index([("warehouse_id", 1), ("timestamp", -1)])
    except Exception as e:
        logger.warning("Could not create supplier return audit indexes: %s", e)


def ensure_credit_indexes(db):
    """
    Ensure indexes on the supplier_credits collection (E5.5 Return Financial Integration):
    - credit_id: unique
    - return_id: unique (prevents duplicate credit creation)
    - supplier_id: 1
    - invoice_id: 1
    - purchase_order_id: 1
    - status: 1
    - created_at: -1
    """
    if db is None:
        return
    try:
        db.supplier_credits.create_index("credit_id", unique=True)
        db.supplier_credits.create_index("return_id", unique=True)
        db.supplier_credits.create_index("supplier_id")
        db.supplier_credits.create_index("invoice_id")
        db.supplier_credits.create_index("purchase_order_id")
        db.supplier_credits.create_index("status")
        db.supplier_credits.create_index([("created_at", -1)])
    except Exception as e:
        logger.warning("Could not create supplier credit indexes: %s", e)




def check_database_health() -> Dict[str, Any]:
    """
    Safely ping the database and return health information.
    Ensures that no passwords, URIs, or secret tokens are ever returned.
    """
    config = get_db_config()
    raw_uri = config["uri"]
    db_name = config["database"]

    # Check if URI is configured
    if not raw_uri:
        return {
            "connected": False,
            "database_name": db_name,
            "status": "unconfigured",
            "message": "MONGODB_URI environment variable is not configured in .env file."
        }

    # Verify connection via admin ping command
    try:
        client = get_mongo_client()
        if client is None:
            return {
                "connected": False,
                "database_name": db_name,
                "status": "initialization_failed",
                "message": "Could not initialize MongoDB client with provided configuration."
            }

        # Issue ping command
        client.admin.command("ping")

        return {
            "connected": True,
            "database_name": db_name,
            "status": "connected",
            "message": "Successfully connected and pinged MongoDB Atlas cluster."
        }

    except ServerSelectionTimeoutError:
        logger.warning("MongoDB ping timed out. Check IP access list or network connectivity.")
        return {
            "connected": False,
            "database_name": db_name,
            "status": "timeout",
            "message": "Connection to MongoDB Atlas timed out (verify IP Whitelist & network)."
        }
    except ConfigurationError as ce:
        logger.warning("MongoDB configuration error.")
        return {
            "connected": False,
            "database_name": db_name,
            "status": "configuration_error",
            "message": "Invalid MongoDB connection string scheme or format."
        }
    except PyMongoError as pe:
        logger.warning("MongoDB error during health check: %s", type(pe).__name__)
        return {
            "connected": False,
            "database_name": db_name,
            "status": "error",
            "message": "Authentication failed or database cluster rejected connection."
        }
    except Exception as ex:
        logger.error("Unexpected error during database check: %s", type(ex).__name__)
        return {
            "connected": False,
            "database_name": db_name,
            "status": "error",
            "message": "Unexpected error while attempting to reach database."
        }
