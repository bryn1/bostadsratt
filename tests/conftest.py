"""Suite-wide collection posture for the app.main import-time guard condition (MC 12904.14).

app/main.py installs DemoWriteGuard at import time ONLY when SYRSAN_DOOR_TOKEN is unset
(public demo posture). The contract tests here mutate far past the demo bucket on purpose,
so they must import the app in the ARMED posture — door set at collection, cleared before
any test runs so the per-request DoorGate stays open (dev mode) exactly as before. The
guard's own two postures are proven with a real reload in test_demo_guard.py.
"""
import os

os.environ.setdefault("SYRSAN_DOOR_TOKEN", "collection-posture-door")


def pytest_collection_finish(session):
    os.environ.pop("SYRSAN_DOOR_TOKEN", None)
