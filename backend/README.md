# Fashion Inventory & Warehouse Management System — Backend
### College Mini Project • Team 9

Python Flask REST backend using **PyMongo** for **MongoDB Atlas** database connectivity.

---

## 🔒 Security Best Practices
- **Zero Credentials in Version Control**: `.env` is ignored by `.gitignore`.
- **Safe Health Endpoint**: `/api/health` reports connectivity status, uptime, and database status **without exposing connection strings, usernames, or passwords**.
- **Cross-Origin Security**: Configured via `flask-cors` to allow requests from the React frontend running on `http://localhost:5173`.

---

## 🛠️ Prerequisites
- **Python**: 3.10+ (Verify in PowerShell with `py --version` or `python --version`)
- **MongoDB Atlas Account**: A free MongoDB Atlas cluster and database user.

---

## 🚀 Setup & Installation (Windows PowerShell)

Open PowerShell and follow these steps:

### 1. Navigate to the backend directory
```powershell
cd "f:\final notes\FashionInventory\backend"
```

### 2. Create a Python Virtual Environment
```powershell
py -m venv venv
```
*(If `py` is not recognized, use `python -m venv venv`)*

### 3. Activate the Virtual Environment
```powershell
# Allow script execution for this PowerShell process if restricted:
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process

# Activate the virtual environment:
.\venv\Scripts\Activate.ps1
```
*(When activated, your prompt will show `(venv)` at the beginning)*

### 4. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 5. Configure Environment Variables
Copy the template to create your `.env` file:
```powershell
Copy-Item .env.example .env
```
Open `.env` in your editor and insert your MongoDB Atlas URI:
```env
MONGODB_URI=mongodb+srv://<username>:<password>@<cluster-address>.mongodb.net/?retryWrites=true&w=majority
MONGODB_DB=fashion_inventory
PORT=5000
```
> **Note**: If `MONGODB_URI` is left unconfigured, the backend will still run smoothly and the `/api/health` endpoint will safely inform you that the URI is not yet configured.

---

## 🏃 Running the Backend Server

With the virtual environment active:
```powershell
python app.py
```
*(Or `py app.py`)*

The server will start on **`http://127.0.0.1:5000`**.

---

## 🧪 Testing the Health Endpoint

### In your Web Browser:
Navigate to:
```
http://127.0.0.1:5000/api/health
```

### In PowerShell (New Terminal Tab):
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:5000/api/health" | ConvertTo-Json -Depth 4
```

### Or using `curl`:
```powershell
curl http://127.0.0.1:5000/api/health
```

### Expected Response Format (Safe — No Credentials Leaked):

#### 1. When MongoDB is Connected:
```json
{
  "database": {
    "connected": true,
    "connection_status": "connected",
    "message": "Successfully connected and pinged MongoDB Atlas cluster.",
    "target_database": "fashion_inventory"
  },
  "service": "fashion-inventory-backend",
  "status": "healthy",
  "team": "Team 9",
  "timestamp": "2026-10-29T00:30:00.000000+00:00",
  "uptime_seconds": 15
}
```

#### 2. When `.env` is unconfigured:
```json
{
  "database": {
    "connected": false,
    "connection_status": "unconfigured",
    "message": "MONGODB_URI environment variable is not configured in .env file.",
    "target_database": "fashion_inventory"
  },
  "service": "fashion-inventory-backend",
  "status": "degraded",
  "team": "Team 9",
  "timestamp": "2026-10-29T00:30:00.000000+00:00",
  "uptime_seconds": 12
}
```

---

## 📂 Backend File Structure

```
backend/
├── .env.example        # Environment variable template (committed)
├── .gitignore          # Excludes .env, venv, and cache files
├── requirements.txt    # Flask, PyMongo, python-dotenv, certifi, flask-cors
├── db.py               # MongoDB connection manager and safe health ping
├── app.py              # Flask server and /api/health endpoint
└── README.md           # Setup, installation, and testing guide
```
