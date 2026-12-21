"""
Online Fashion Inventory & Warehouse Management System API (AtelierIMS).

Application entry point: configures Flask, CORS, blueprints, and error handlers.
Domain routes live under ``backend/routes/``, shared business logic under
``backend/services/``, and common helpers under ``backend/utils/``.
"""

import datetime
import os

import pymongo
from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS

from db import check_database_health, get_database
from routes.auth_routes import bp as auth_bp
from routes.catalog_routes import bp as catalog_bp
from routes.consistency_routes import bp as consistency_bp
from routes.finance_routes import bp as finance_bp
from routes.goods_receipt_routes import bp as goods_receipt_bp
from routes.inventory_routes import bp as inventory_bp
from routes.purchase_order_routes import bp as purchase_order_bp
from routes.supplier_return_routes import bp as supplier_return_bp
from routes.supplier_routes import bp as supplier_bp
from routes.transfer_routes import bp as transfer_bp

# Re-export symbols imported directly by automated test suites
from services.consistency_service import run_consistency_audit, validate_inventory_invariants
from services.finance_service import compute_invoice_payment_status
from utils.helpers import generate_next_id, sanitize_doc, sanitize_docs

# Load environment configuration
_env_path = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_env_path):
    load_dotenv(_env_path)
else:
    load_dotenv()

# Initialize Flask application
app = Flask(__name__)

# Enable Cross-Origin Resource Sharing for the React frontend
CORS(app, resources={r"/api/*": {"origins": "*"}})

# Register domain blueprints (preserves all exact /api/* URL paths)
app.register_blueprint(auth_bp)
app.register_blueprint(supplier_bp)
app.register_blueprint(purchase_order_bp)
app.register_blueprint(goods_receipt_bp)
app.register_blueprint(finance_bp)
app.register_blueprint(supplier_return_bp)
app.register_blueprint(catalog_bp)
app.register_blueprint(inventory_bp)
app.register_blueprint(transfer_bp)
app.register_blueprint(consistency_bp)

# Track server startup timestamp
SERVER_START_TIME = datetime.datetime.now(datetime.timezone.utc)


@app.route("/", methods=["GET"])
def index():
    """Root endpoint providing service metadata."""
    return jsonify({
        "service": "Online Fashion Inventory & Warehouse Management System API",
        "team": "Team 9",
        "version": "1.0.0",
        "status": "operational",
        "endpoints": {
            "health": "/api/health",
            "dashboard_summary": "/api/dashboard/summary",
            "locations": "/api/locations",
            "products": "/api/products",
            "inventory_matrix": "/api/inventory/matrix",
            "stock_requests": "/api/stock-requests",
            "transfers": "/api/transfers",
            "reservations": "/api/reservations",
            "transactions": "/api/transactions",
            "low_stock": "/api/low-stock",
            "suppliers": "/api/suppliers",
            "purchase_orders": "/api/purchase-orders",
            "goods_receipts": "/api/goods-receipts",
            "supplier_invoices": "/api/supplier-invoices",
            "supplier_payments": "/api/supplier-payments",
            "consistency_audit": "/api/consistency/audit",
            "consistency_repair": "/api/consistency/repair",
            "excess_stock": "/api/inventory/excess-stock"
        }
    }), 200


@app.route("/api/health", methods=["GET"])
def health_check():
    """Health check endpoint safely verifying server uptime and MongoDB Atlas connectivity."""
    db_health = check_database_health()
    now = datetime.datetime.now(datetime.timezone.utc)
    uptime_seconds = int((now - SERVER_START_TIME).total_seconds())

    is_db_connected = db_health.get("connected", False)

    response_payload = {
        "status": "healthy" if is_db_connected else "degraded",
        "service": "fashion-inventory-backend",
        "team": "Team 9",
        "timestamp": now.isoformat(),
        "uptime_seconds": uptime_seconds,
        "database": {
            "connected": is_db_connected,
            "target_database": db_health.get("database_name"),
            "connection_status": db_health.get("status"),
            "message": db_health.get("message")
        }
    }
    return jsonify(response_payload), 200


@app.errorhandler(pymongo.errors.PyMongoError)
def handle_mongo_error(error):
    return jsonify({
        "error": "Database Unavailable",
        "message": "Connection to MongoDB Atlas timed out or failed. Please check network connectivity and verify your current IP is whitelisted in MongoDB Atlas Network Access."
    }), 503


@app.errorhandler(404)
def not_found_error(error):
    return jsonify({
        "error": "Not Found",
        "message": "The requested API endpoint does not exist."
    }), 404


@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        "error": "Internal Server Error",
        "message": "An internal server error occurred."
    }), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "True").lower() in ("true", "1", "yes")
    host = os.getenv("HOST", "127.0.0.1")

    print(f"\n==================================================")
    print(f" Team 9 Fashion Inventory Backend (Flask)")
    print(f" Serving on http://{host}:{port}")
    print(f" Health Endpoint: http://{host}:{port}/api/health")
    print(f" Dashboard Summary: http://{host}:{port}/api/dashboard/summary")
    print(f"==================================================\n")

    app.run(host=host, port=port, debug=debug)
