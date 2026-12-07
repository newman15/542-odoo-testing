"""Demonstrate the Hospital appointment creation defect using Selenium.

The demonstration uses a disposable Odoo database to avoid modifying
the original database or existing application source code.
"""

import os
from pathlib import Path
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
TEST = ROOT / "selenium" / "test_hospital_appointment_bug.py"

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
            [sys.executable, str(TEST)], env={**env, "HOSPITAL_TEST_URL": url},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        print(result.stdout, end="", flush=True)
        return result
    except RuntimeError:
        subprocess.run(["docker", "logs", "--tail", "30", container], check=False)
        raise
    finally:
        subprocess.run(["docker", "stop", container], check=True, stdout=subprocess.DEVNULL)

def prepare_test_data(compose):
    script = """
Doctor = env['hospital.doctor']
Patient = env['hospital.patient']

assert not Doctor.browse(2).exists(), "Doctor ID 2 already exists."

doctor = Doctor.create({'doctor_name': 'Selenium Test Doctor', 'age': 35, 'gender': 'male'})

assert doctor.id != 2, "Test doctor must not have ID 2."

patient = Patient.create({'name': 'Selenium Test Patient', 'age': 30, 'gender': 'male'})

env.cr.commit()

print(f"Test doctor created: {doctor.doctor_name}, ID: {doctor.id}")
print(f"Test patient created: {patient.name}, ID: {patient.id}")
"""
    subprocess.run(
        [*compose, "run", "--rm", "-T", "odoo", "odoo", "shell", "-d", DATABASE, "--no-http"],
        input=script, text=True, check=True,
    )

def main():
    project = f"hospital-appointment-demo-{uuid4().hex[:8]}"
    env = {
        **os.environ,
        "HOSPITAL_TEST_DATABASE": DATABASE,
        "HOSPITAL_TEST_USERNAME": "admin",
        "HOSPITAL_TEST_PASSWORD": "admin",
        "HOSPITAL_TEST_HEADLESS": "1",
        "HOSPITAL_TEST_DEMO": "1",
    }
    with TemporaryDirectory(prefix="hospital-appointment-demo-") as directory:
        workspace = Path(directory)
        shutil.copy2(ROOT / "compose.yaml", workspace)
        shutil.copytree(ROOT / "addons", workspace / "addons", ignore=shutil.ignore_patterns("__pycache__"))
        compose = ["docker", "compose", "-p", project, "-f", str(workspace / "compose.yaml")]

        try:
            print("Initializing a disposable Odoo database with Hospital.", flush=True)
            subprocess.run(
                [*compose, "run", "--rm", "-T", "odoo", "odoo", "-d", DATABASE,
                 "-i", "om_hospital", "--stop-after-init", "--no-http"], check=True,
            )

            print("\nPreparing Hospital test data.", flush=True)
            prepare_test_data(compose)

            print("\nRunning the Selenium test against the Hospital appointment wizard.", flush=True)
            defective = run_browser_test(compose, env)
            if (defective.returncode != 1 or "AssertionError: Hospital appointment creation failed despite valid test data." not in defective.stdout):
                raise RuntimeError("The test did not report the expected Hospital appointment defect.")

        finally:
            subprocess.run([*compose, "down", "--volumes"], check=True)

    print("Demo verified: the Selenium test caught the Hospital appointment defect.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))