"""Launch the checked Windows demo on loopback only."""
import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from urllib.request import urlopen


def wait_for(process, url, check_mode=False):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError(f"Server exited before serving {url}")
        try:
            with urlopen(url, timeout=1) as response:
                if check_mode and not json.load(response)["demo_mode"]:
                    raise RuntimeError("Expected demo mode")
                return
        except OSError:
            time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url}")


if __name__ == "__main__":
    if os.getenv("MEDISCRIBE_DEMO_MODE") != "true":
        sys.exit("Run start-demo.cmd to select the isolated demo environment.")
    servers = []
    try:
        servers.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                                         "--host", "127.0.0.1", "--port", "8000", "--no-access-log", "--no-proxy-headers"]))
        wait_for(servers[0], "http://127.0.0.1:8000/health", True)
        servers.append(subprocess.Popen([shutil.which("node"), "node_modules/vite/bin/vite.js",
                                         "preview", "--host", "127.0.0.1", "--port", "5173", "--strictPort"]))
        url = "http://127.0.0.1:5173"
        wait_for(servers[1], url)
        print(f"Fictional demo at {url}. Press Ctrl+C to stop.")
        webbrowser.open(url)
        while all(process.poll() is None for process in servers):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for process in reversed(servers):
            if process.poll() is None:
                process.terminate()
            process.wait()
