import json
import subprocess
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
SETTINGS_FILE = PROJECT_DIR / "settings.json"
PYTHON_EXE = PROJECT_DIR / "venv" / "Scripts" / "python.exe"
AIR_KEYBOARD = PROJECT_DIR / "air_keyboard.py"

keyboard_process = None


DEFAULT_SETTINGS = {
    "camera": 0,
    "key_size": 60,
    "key_gap": 40,
    "key_color": "#ff00ff",
    "hover_color": "#00ff00",
    "text_color": "#ffffff",
    "pointer_color": "#00ffff",
    "click_distance": 40,
    "click_delay": 0.5,
    "show_landmarks": False,
}


def clamp_number(value, default, minimum, maximum, value_type):
    try:
        number = value_type(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def normalize_color(value, default):
    if not isinstance(value, str):
        return default
    value = value.strip()
    if len(value) != 7 or not value.startswith("#"):
        return default
    allowed = "0123456789abcdefABCDEF"
    if any(character not in allowed for character in value[1:]):
        return default
    return value.lower()


def normalize_settings(settings):
    source = DEFAULT_SETTINGS.copy()
    if isinstance(settings, dict):
        source.update(settings)

    return {
        "camera": clamp_number(source.get("camera"), DEFAULT_SETTINGS["camera"], 0, 5, int),
        "key_size": clamp_number(source.get("key_size"), DEFAULT_SETTINGS["key_size"], 40, 95, int),
        "key_gap": clamp_number(source.get("key_gap"), DEFAULT_SETTINGS["key_gap"], 10, 70, int),
        "key_color": normalize_color(source.get("key_color"), DEFAULT_SETTINGS["key_color"]),
        "hover_color": normalize_color(source.get("hover_color"), DEFAULT_SETTINGS["hover_color"]),
        "text_color": normalize_color(source.get("text_color"), DEFAULT_SETTINGS["text_color"]),
        "pointer_color": normalize_color(source.get("pointer_color"), DEFAULT_SETTINGS["pointer_color"]),
        "click_distance": clamp_number(source.get("click_distance"), DEFAULT_SETTINGS["click_distance"], 20, 80, int),
        "click_delay": clamp_number(source.get("click_delay"), DEFAULT_SETTINGS["click_delay"], 0.1, 2.0, float),
        "show_landmarks": bool(source.get("show_landmarks")),
    }


def read_settings():
    if not SETTINGS_FILE.exists():
        write_settings(DEFAULT_SETTINGS)
    with SETTINGS_FILE.open("r", encoding="utf-8") as file:
        return normalize_settings(json.load(file))


def write_settings(settings):
    clean_settings = normalize_settings(settings)
    with SETTINGS_FILE.open("w", encoding="utf-8") as file:
        json.dump(clean_settings, file, indent=2)
    return clean_settings


def is_running():
    return keyboard_process is not None and keyboard_process.poll() is None


def stop_keyboard():
    global keyboard_process

    if is_running():
        keyboard_process.terminate()
        try:
            keyboard_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            keyboard_process.kill()
            keyboard_process.wait(timeout=5)
    keyboard_process = None


def start_keyboard():
    global keyboard_process

    if is_running():
        return

    python_exe = PYTHON_EXE if PYTHON_EXE.exists() else Path(sys.executable)
    keyboard_process = subprocess.Popen(
        [str(python_exe), str(AIR_KEYBOARD), "--settings", str(SETTINGS_FILE)],
        cwd=str(PROJECT_DIR),
    )


def restart_keyboard():
    stop_keyboard()
    start_keyboard()


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PROJECT_DIR), **kwargs)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            self.path = "/dashboard.html"
        if path == "/api/status":
            self.handle_request(lambda: {"running": is_running(), "settings": read_settings()})
            return
        super().do_GET()

    def do_POST(self):
        path = self.path.split("?", 1)[0]

        if path == "/api/settings":
            self.handle_request(self.save_settings)
            return

        if path == "/api/start":
            self.handle_request(self.start)
            return

        if path == "/api/stop":
            self.handle_request(self.stop)
            return

        self.send_error(404, "Not found")

    def read_json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            return json.loads(raw_body or "{}")
        except json.JSONDecodeError as error:
            raise ValueError("Invalid JSON request body") from error

    def save_settings(self):
        body = self.read_json_body()
        was_running = is_running()
        settings = write_settings(body)
        if was_running:
            restart_keyboard()
        return {"running": is_running(), "settings": settings, "saved": True}

    def start(self):
        body = self.read_json_body()
        settings = write_settings(body)
        start_keyboard()
        return {"running": is_running(), "settings": settings}

    def stop(self):
        stop_keyboard()
        return {"running": False, "settings": read_settings()}

    def handle_request(self, handler):
        try:
            self.send_json(handler())
        except Exception as error:
            self.send_json({"error": str(error), "running": is_running()}, status=500)

    def send_json(self, payload, status=200):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    read_settings()
    server = ThreadingHTTPServer(("localhost", 8000), DashboardHandler)
    print("Dashboard running at http://localhost:8000")
    server.serve_forever()
