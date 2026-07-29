import importlib.util
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "traffic_violation_dashboard.py"
SPEC = importlib.util.spec_from_file_location("traffic_violation_dashboard", MODULE_PATH)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def test_lookup_returns_registered_owner_details():
    owner = module.lookup_owner_info("CA-1TTF879")
    assert owner["phone"] == "+91-98765-43210"
    assert owner["address"] == "12 MG Road, Bengaluru"


def test_lookup_returns_empty_when_plate_not_found():
    owner = module.lookup_owner_info("NOT-A-PLATE")
    assert owner["phone"] == "Not available"
    assert owner["address"] == "Not available"
