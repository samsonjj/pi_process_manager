# Raspberry Pi Process Manager - Architecture Plan

## Overview
A lightweight web-based process management tool for Raspberry Pi that allows remote monitoring and control of managed processes.

## Requirements Summary
1. Web UI accessible from local/public network
2. Display list of managed processes with status
3. Start/stop/restart process controls
4. Register new processes via .sh file upload

---

## Architecture

### Technology Stack

| Component | Technology | Rationale |
|-----------|------------|-----------|
| Backend | Python + Flask | Lightweight, native process control, excellent Pi support |
| Frontend | HTML + HTMX + Tailwind CSS | Minimal JS, reactive UI, no build step |
| Database | SQLite | Zero configuration, file-based, sufficient for this use case |
| Process Control | Python subprocess + psutil | Native process management with monitoring |

### System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Web Browser (MacBook)                   │
└─────────────────────────────────────────────────────────────┘
                              │
                              │ HTTP (port 5000)
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    Raspberry Pi                              │
│  ┌───────────────────────────────────────────────────────┐  │
│  │                   Flask Web Server                     │  │
│  │  ┌─────────────┐  ┌─────────────┐  ┌──────────────┐  │  │
│  │  │   Routes    │  │  Templates  │  │ Static Files │  │  │
│  │  │  (API/UI)   │  │   (HTMX)    │  │  (CSS/JS)    │  │  │
│  │  └─────────────┘  └─────────────┘  └──────────────┘  │  │
│  └───────────────────────────────────────────────────────┘  │
│                              │                               │
│  ┌───────────────────────────┴───────────────────────────┐  │
│  │                  Process Manager                       │  │
│  │  ┌─────────────┐  ┌─────────────┐  ┌──────────────┐  │  │
│  │  │  Spawner    │  │  Monitor    │  │  Registry    │  │  │
│  │  │ (subprocess)│  │  (psutil)   │  │  (SQLite)    │  │  │
│  │  └─────────────┘  └─────────────┘  └──────────────┘  │  │
│  └───────────────────────────────────────────────────────┘  │
│                              │                               │
│  ┌───────────────────────────┴───────────────────────────┐  │
│  │                    File System                         │  │
│  │  ┌─────────────┐  ┌─────────────────────────────────┐ │  │
│  │  │ processes.db│  │ scripts/  (uploaded .sh files)  │ │  │
│  │  └─────────────┘  └─────────────────────────────────┘ │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

## Directory Structure

```
pi_process_manager/
├── app.py                 # Flask application entry point
├── config.py              # Configuration settings
├── requirements.txt       # Python dependencies
│
├── process_manager/
│   ├── __init__.py
│   ├── manager.py         # Core process management logic
│   ├── models.py          # SQLite models (Process, ExecutionLog)
│   └── monitor.py         # Background process monitoring
│
├── routes/
│   ├── __init__.py
│   ├── api.py             # REST API endpoints
│   └── views.py           # HTML page routes
│
├── templates/
│   ├── base.html          # Base template with HTMX
│   ├── index.html         # Main dashboard
│   ├── process_list.html  # Process list partial (HTMX)
│   └── register.html      # Script upload form
│
├── static/
│   └── css/
│       └── styles.css     # Custom styles (Tailwind via CDN)
│
├── scripts/               # Uploaded .sh files stored here
│   └── .gitkeep
│
└── data/
    └── processes.db       # SQLite database
```

---

## Data Model

### Process Registry Table
```sql
CREATE TABLE processes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,           -- Display name
    script_path TEXT NOT NULL,           -- Path to .sh file
    description TEXT,                    -- Optional description
    auto_restart BOOLEAN DEFAULT FALSE,  -- Restart on crash
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Runtime State Table
```sql
CREATE TABLE process_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    process_id INTEGER NOT NULL,
    pid INTEGER,                         -- OS process ID (NULL if stopped)
    status TEXT DEFAULT 'stopped',       -- running, stopped, crashed
    started_at TIMESTAMP,
    stopped_at TIMESTAMP,
    FOREIGN KEY (process_id) REFERENCES processes(id)
);
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Main dashboard (HTML) |
| GET | `/api/processes` | List all registered processes with status |
| POST | `/api/processes` | Register new process (upload .sh file) |
| DELETE | `/api/processes/<id>` | Unregister a process |
| POST | `/api/processes/<id>/start` | Start a process |
| POST | `/api/processes/<id>/stop` | Stop a process |
| POST | `/api/processes/<id>/restart` | Restart a process |
| GET | `/api/processes/<id>/logs` | Get recent output logs |

---

## Core Components

### 1. Process Manager (`process_manager/manager.py`)
```python
class ProcessManager:
    def register(name, script_file) -> Process
    def unregister(process_id) -> bool
    def start(process_id) -> bool
    def stop(process_id) -> bool
    def restart(process_id) -> bool
    def get_status(process_id) -> dict
    def list_all() -> list[dict]
```

### 2. Background Monitor (`process_manager/monitor.py`)
- Runs in a separate thread
- Checks process health every 5 seconds via `psutil`
- Updates status in database
- Handles auto-restart for crashed processes

### 3. Script Storage
- Uploaded `.sh` files saved to `scripts/` directory
- Files validated (must be valid shell script)
- Files made executable (`chmod +x`)

---

## Security & Authentication

### Basic Password Protection
- Flask-Login for session management
- Single admin user with username/password
- Password stored as bcrypt hash in config
- Login page required before accessing dashboard
- Session-based authentication with configurable timeout

### Other Security Measures
1. **Script Validation**: Only accept `.sh` files, check for shell shebang
2. **Path Traversal**: Sanitize filenames, store in dedicated directory
3. **Network Access**:
   - Local: Bind to `0.0.0.0:5000`
   - Public: Use reverse proxy (nginx) with HTTPS
4. **Process Isolation**: Run scripts as non-root user if possible

---

## Implementation Phases

### Phase 1: Core Backend
1. Set up Flask application structure
2. Create SQLite database models
3. Implement ProcessManager class
4. Create basic API endpoints

### Phase 2: Web UI
1. Create base HTML template with HTMX
2. Build process list dashboard
3. Add start/stop/restart controls
4. Implement script upload form

### Phase 3: Monitoring
1. Add background monitoring thread
2. Implement process health checks
3. Add auto-restart capability
4. Add basic logging

### Phase 4: Polish
1. Error handling and user feedback
2. Styling improvements
3. Documentation
4. Systemd service file for auto-start

---

## Files to Create

1. `app.py` - Flask app entry point
2. `config.py` - Configuration (includes admin password hash)
3. `requirements.txt` - Dependencies (Flask, Flask-Login, psutil, bcrypt)
4. `process_manager/__init__.py`
5. `process_manager/manager.py` - Core logic
6. `process_manager/models.py` - Database models
7. `process_manager/monitor.py` - Background monitoring
8. `routes/__init__.py`
9. `routes/api.py` - API endpoints
10. `routes/views.py` - Page routes
11. `routes/auth.py` - Login/logout routes
12. `templates/base.html` - Base template
13. `templates/login.html` - Login page
14. `templates/index.html` - Dashboard
15. `templates/partials/process_list.html` - HTMX partial
16. `templates/partials/process_row.html` - Single process row
17. `static/css/styles.css` - Custom styles

---

## Verification Plan

1. **Unit Tests**: Test ProcessManager start/stop/restart logic
2. **Manual Testing**:
   - Start Flask server on Pi
   - Access from MacBook browser
   - Upload a test `.sh` script
   - Start/stop/restart the process
   - Verify process actually runs (`ps aux | grep`)
3. **Network Test**: Access from different network (if public access needed)
