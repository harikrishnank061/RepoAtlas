"""Launch an isolated offline server and execute browser acceptance checks."""

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent


def main():
    (ROOT / "artifacts").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="repoatlas-uat-") as data:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "OPENAI_API_KEY": "", "REPOATLAS_DATA_DIR": data, "REPOATLAS_URL": base}
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with (ROOT / "artifacts" / "uat-server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=log,
                creationflags=flags,
            )
            try:
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError("UAT server exited; inspect artifacts/uat-server.log")
                    try:
                        if httpx.get(base + "/api/health", timeout=1).status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.1)
                else:
                    raise RuntimeError("UAT server did not become ready")
                subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "smoke_ui.py")], cwd=ROOT, env=env, check=True
                )
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
    print("UAT finished; temporary database removed and test server stopped.")


if __name__ == "__main__":
    main()
