# Pi Process Manager

A lightweight web-based process management tool for Raspberry Pi that allows remote monitoring and control of managed packages and their running processes.

## Features

- Web UI accessible from local network
- Register packages by uploading .sh scripts
- Start/stop/restart processes
- Auto-restart on crash (optional)
- Password-protected admin access

## Quick Start

### 1. Install Dependencies

```bash
cd pi_process_manager
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Run the Server

```bash
python app.py
```

The server will start on `http://0.0.0.0:5001`

### 3. Access the Web UI

Open your browser and navigate to:
- Local: `http://localhost:5001`
- From another device: `http://<raspberry-pi-ip>:5001`

### 4. Login

Default credentials:
- Username: `admin`
- Password: `admin`

**Important:** Change these in production by setting environment variables:
```bash
export ADMIN_USERNAME=your_username
export ADMIN_PASSWORD_HASH=$(python -c "import bcrypt; print(bcrypt.hashpw(b'your_password', bcrypt.gensalt()).decode())")
```

## Usage

### Registering a Package

1. Click "Register New Package" on the dashboard
2. Enter a name for your package
3. Upload a `.sh` script file (must start with `#!/bin/bash` or similar shebang)
4. Optionally enable auto-restart
5. Click "Register Package"

### Managing Processes

- **Start**: Click the green "Start" button to run the package's script
- **Stop**: Click the yellow "Stop" button to terminate the running process
- **Restart**: Click the blue "Restart" button to stop and start the process
- **Delete**: Click the red "Delete" button to remove the package (stops process first)

## Example Scripts

Sample scripts are provided in the `examples/` directory:
- `counter.sh` - A simple counter that runs indefinitely
- `hello.sh` - A script that runs for a limited time

## Configuration

Configuration can be customized via environment variables or by editing `config.py`:

| Variable | Default | Description |
|----------|---------|-------------|
| `SECRET_KEY` | auto-generated | Flask session secret key |
| `ADMIN_USERNAME` | `admin` | Admin login username |
| `ADMIN_PASSWORD_HASH` | bcrypt hash of `admin` | Admin password hash |

## Running in Production

For production use on a Raspberry Pi:

1. Set proper credentials via environment variables
2. Use a production WSGI server like gunicorn:
   ```bash
   pip install gunicorn
   gunicorn -w 4 -b 0.0.0.0:5001 'app:create_app()'
   ```
3. Consider setting up a systemd service for auto-start

### Systemd Service Example

Create `/etc/systemd/system/pi-process-manager.service`:

```ini
[Unit]
Description=Pi Process Manager
After=network.target

[Service]
User=pi
WorkingDirectory=/home/pi/pi_process_manager
Environment="PATH=/home/pi/pi_process_manager/venv/bin"
ExecStart=/home/pi/pi_process_manager/venv/bin/gunicorn -w 2 -b 0.0.0.0:5001 'app:create_app()'
Restart=always

[Install]
WantedBy=multi-user.target
```

Then:
```bash
sudo systemctl daemon-reload
sudo systemctl enable pi-process-manager
sudo systemctl start pi-process-manager
```

## Running Tests

```bash
source venv/bin/activate
pytest tests/ -v
```

## Architecture

See [architecture.md](architecture.md) for detailed system design.

## License

MIT License
