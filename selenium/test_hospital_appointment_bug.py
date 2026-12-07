"""Detect the hardcoded doctor ID defect in the Hospital appointment wizard.

This test runs against a disposable Odoo database to avoid modifying 
existing application data.

Run using:
    python demo/run_hospital_appointment_demo.py
"""

import os
import unittest
from datetime import datetime
from urllib.parse import urlencode

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BASE_URL = os.environ.get("HOSPITAL_TEST_URL")
DATABASE = os.environ.get("HOSPITAL_TEST_DATABASE", "odoo18")
USERNAME = os.environ.get("HOSPITAL_TEST_USERNAME", "admin")
PASSWORD = os.environ.get("HOSPITAL_TEST_PASSWORD", "admin")
HEADLESS = os.environ.get("HOSPITAL_TEST_HEADLESS", "0") == "1"
WAIT_SECONDS = 20

@unittest.skipUnless(os.environ.get("HOSPITAL_TEST_DEMO") == "1" and BASE_URL, "Run through the Hospital demo script to use an isolated database.")
class TestHospitalAppointmentBug(unittest.TestCase):
    """Detect the hardcoded doctor ID defect through the Odoo interface."""

    def setUp(self):
        options = webdriver.ChromeOptions()

        if HEADLESS:
            options.add_argument("--headless=new")

        options.add_argument("--window-size=1920,1080")

        self.driver = webdriver.Chrome(options=options)
        self.addCleanup(self.driver.quit)
        self.driver.set_page_load_timeout(30)
        self.wait = WebDriverWait(self.driver, WAIT_SECONDS)

    def login(self):
        driver = self.driver

        login_url = f"{BASE_URL}/web/login?{urlencode({'db': DATABASE})}"
        driver.get(login_url)

        self.wait.until(EC.visibility_of_element_located((By.NAME, "login"))).send_keys(USERNAME)

        driver.find_element(By.NAME, "password").send_keys(PASSWORD)

        self.wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "form.oe_login_form button[type='submit']"))).click()

        self.wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".o_user_menu")))

    def open_appointment_wizard(self):
        self.wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".o_navbar_apps_menu button"))).click()
        self.wait.until(EC.element_to_be_clickable((By.XPATH, "//a[contains(., 'Hospital')]"))).click()
        self.wait.until(EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'Appointments')] | //a[contains(., 'Appointments')]"))).click()
        
        submenus = self.wait.until(EC.presence_of_all_elements_located((By.XPATH, "//a[contains(@class, 'dropdown-item') and contains(., 'Appointment')]")))

        self.assertGreaterEqual(len(submenus), 2, "Appointment wizard submenu not found.")

        submenus[1].click()

        self.wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "button[name='action_create_appointment']")))

    def select_patient(self):
        patient_field = self.wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "div[name='patient_id'] input")))

        patient_field.clear()
        patient_field.send_keys("Selenium Test Patient")

        self.wait.until(EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'dropdown-item') and contains(., 'Selenium Test Patient')]"))).click()

    def test_hospital_appointment_creation(self):
        self.login()
        self.open_appointment_wizard()
        self.select_patient()

        create_button = self.wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "button[name='action_create_appointment']")))
        create_button.click()

        self.wait.until(EC.any_of(EC.visibility_of_element_located((By.CSS_SELECTOR, ".o_error_dialog")), EC.visibility_of_element_located((By.CSS_SELECTOR, ".o_form_view div[name='doctor_id']"))))

        error_dialogs = self.driver.find_elements(By.CSS_SELECTOR, ".o_error_dialog")

        for dialog in error_dialogs:
            if dialog.is_displayed():
                error_message = dialog.text
                print(f"Odoo error: {error_message}")

                if "hospital_appointment_doctor_id_fkey" in error_message.lower():
                    self.fail("Hospital appointment creation failed despite valid test data.")

                self.fail(f"Unexpected Odoo error: {error_message}")

        doctor_field = self.wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "div[name='doctor_id'] input")))

        self.assertEqual(doctor_field.get_attribute("value"), "Selenium Test Doctor", "The appointment was not assigned to the valid test doctor.")

if __name__ == "__main__":
    unittest.main(verbosity=2)