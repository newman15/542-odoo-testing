"""Show that the same Selenium test passes on normal Fleet and catches the defect."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
DATABASE = "odoo18"
TEST = ROOT / "selenium" / "test_vehicle_name_bug.py"
PATCH = ROOT / "demo" / "fleet-vehicle-name.patch"
EXPECTED_FAILURE = re.compile(
    r"Vehicle name should be 'Nissan/Micra/(?P<plate>SEL-[A-F0-9]{12})' "
    r"but was '(?P=plate)/Micra'\."
)


def wait_for_login(url):
    deadline = monotonic() + 90
    while monotonic() < deadline:
        try:
            with urlopen(f"{url}/web/login?db={DATABASE}", timeout=3) as page:
                if b'name="login"' in page.read():
                    return
        except (URLError, TimeoutError, ConnectionError):
            pass
        sleep(1)
    raise RuntimeError("The demo Odoo login page did not become ready.")


def run_browser_test(compose, env):
    container = subprocess.check_output(
        [*compose, "run", "--rm", "-d", "-p", "127.0.0.1::8069", "odoo",
         "odoo", "-d", DATABASE], text=True
    ).strip()
    try:
        address = subprocess.check_output(
            ["docker", "port", container, "8069/tcp"], text=True
        ).strip()
        url = f"http://{address}"
        wait_for_login(url)
        result = subprocess.run(
            [sys.executable, str(TEST)], env={**env, "FLEET_TEST_URL": url},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        print(result.stdout, end="", flush=True)
        return result
    except RuntimeError:
        subprocess.run(["docker", "logs", "--tail", "30", container], check=False)
        raise
    finally:
        subprocess.run(["docker", "stop", container], check=True, stdout=subprocess.DEVNULL)


def main():
    project = f"fleet-name-demo-{uuid4().hex[:8]}"
    env = {
        **os.environ,
        "FLEET_TEST_DATABASE": DATABASE,
        "FLEET_TEST_USERNAME": "admin",
        "FLEET_TEST_PASSWORD": "admin",
        "FLEET_TEST_HEADLESS": "1",
    }
    with TemporaryDirectory(prefix="fleet-name-demo-") as directory:
        workspace = Path(directory)
        shutil.copy2(ROOT / "compose.yaml", workspace)
        shutil.copytree(ROOT / "addons", workspace / "addons", ignore=shutil.ignore_patterns("__pycache__"))
        compose = ["docker", "compose", "-p", project, "-f", str(workspace / "compose.yaml")]

        try:
            print("Initializing a disposable Odoo database with Fleet demo data.", flush=True)
            subprocess.run(
                [*compose, "run", "--rm", "-T", "odoo", "odoo", "-d", DATABASE,
                 "-i", "fleet", "--stop-after-init", "--no-http"], check=True,
            )

            print("\nRunning the Selenium test against normal Fleet.", flush=True)
            baseline = run_browser_test(compose, env)
            if baseline.returncode:
                raise RuntimeError("The Selenium test must pass against normal Fleet first.")

            subprocess.run(["git", "apply", str(PATCH)], cwd=workspace, check=True)
            print("\nRunning the same test with the intentional naming defect.", flush=True)
            defective = run_browser_test(compose, env)
            if defective.returncode != 1 or not EXPECTED_FAILURE.search(defective.stdout):
                raise RuntimeError("The test did not report the expected Fleet naming defect.")
        finally:
            subprocess.run([*compose, "down", "--volumes"], check=True)

    print("Demo verified: the Selenium test passed on normal Fleet and caught the injected defect.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
