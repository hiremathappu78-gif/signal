import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "traffic_violation_dashboard.py"
SPEC = importlib.util.spec_from_file_location("traffic_violation_dashboard", MODULE_PATH)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class NoticeFeatureTests(unittest.TestCase):
    def test_authenticate_admin_accepts_whitespace_and_case_variants(self):
        self.assertTrue(module.authenticate_admin(" ADMIN ", " traffic@123 "))
        self.assertTrue(module.authenticate_admin("AdMiN", "traffic@123"))

    def test_resolve_plate_owner_details_returns_registry_info(self):
        owner_details = module.resolve_plate_owner_details("CA-1TTF879")
        self.assertTrue(owner_details["found"])
        self.assertEqual(owner_details["phone"], "+91-98765-43210")
        self.assertEqual(owner_details["address"], "12 MG Road, Bengaluru")

    def test_save_notice_to_db(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_notices.db"
            notice_id = module.save_notice_to_db(
                plate="CA-1TTF879",
                phone="+91-98765-43210",
                address="12 MG Road, Bengaluru",
                violation="RED_LIGHT_RUNNING",
                fine_amount=4500,
                notice_text="Test notice",
                db_path=db_path,
            )
            self.assertIsInstance(notice_id, int)
            rows = module.get_saved_notices(db_path=db_path)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["plate"], "CA-1TTF879")

    def test_generate_notice_pdf(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "notice.pdf"
            module.generate_notice_pdf("Test notice", output_path)
            self.assertTrue(output_path.exists())
            self.assertGreater(output_path.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
