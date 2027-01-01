#!/usr/bin/env python3
"""Accessibility, keyboard and language tests in headless Chrome.

  npm ci                              once, installs axe-core (test-only)
  python3 tools/browser_check.py

Builds the site into a temporary folder, serves it at http://127.0.0.1:<port>/nagrik_guide/ like
GitHub Pages, starts headless Chrome and runs tools/browser_tests.mjs. Exits with 1 on any failure.
Set CHROME to the browser's path if it is not found. Needs Node 20+, Chrome and Python 3.9+.
"""
import functools, http.server, os, platform, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402

ROOT = build.ROOT
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def find_chrome():
    for c in (os.environ.get("CHROME"), "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", MAC_CHROME):
        if c and (shutil.which(c) or Path(c).exists()):
            return shutil.which(c) or c
    sys.exit("Chrome not found. Set CHROME to its path.")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


def main():
    if not (ROOT / "node_modules/axe-core/axe.min.js").exists():
        sys.exit("axe-core is missing. Run: npm ci")
    tmp = Path(tempfile.mkdtemp())
    try:
        build.build(ROOT, tmp / "nagrik_guide")
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(tmp)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        profile = tmp / "chrome-profile"
        flags = ["--headless=new", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0", f"--user-data-dir={profile}"]
        if platform.system() == "Linux":
            flags.append("--no-sandbox")          # GitHub's Linux runner does not allow Chrome's sandbox
        chrome = subprocess.Popen([find_chrome(), *flags, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = profile / "DevToolsActivePort"
        for _ in range(100):
            if port_file.exists() and port_file.read_text().strip(): break
            time.sleep(0.1)
        port = port_file.read_text().split()[0]
        node = ["node"] + (["--experimental-websocket"] if int(subprocess.check_output(["node", "-p", "process.versions.node.split('.')[0]"])) < 22 else [])
        base = f"http://127.0.0.1:{server.server_port}/nagrik_guide/"
        result = subprocess.run([*node, str(ROOT / "tools/browser_tests.mjs"), port, base], cwd=ROOT)
        chrome.terminate(); chrome.wait(10); server.shutdown()
        return result.returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
