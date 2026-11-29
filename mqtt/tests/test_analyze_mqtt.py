"""Tests analyzer with clearly synthetic fixtures; not experiment evidence."""
import csv
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "analyze_mqtt.py"
spec = importlib.util.spec_from_file_location("mqtt_analyzer", PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def emit(path, names, rows):
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(names)
        writer.writerows(rows)

class TestMQTTAnalysis(unittest.TestCase):
    def test_match_loss_duplicate_and_p95(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d/"summary.json").write_text(json.dumps({"scenario":"K1","qos":1,"repeat":1}))
            emit(d/"sensor_h1.csv", ["sensor_id","seq","send_epoch_ns"],
                 [[1,1,1000000000],[1,2,2000000000],[1,3,3000000000]])
            emit(d/"server.csv", ["sensor_id","seq","recv_epoch_ns"],
                 [[1,1,1020000000],[1,1,1030000000],[1,2,2040000000]])
            r=m.analyze_run(d)
            self.assertEqual(r["sent_unique"],3)
            self.assertEqual(r["matched_unique"],2)
            self.assertEqual(r["missing_count"],1)
            self.assertEqual(r["duplicate_rows"],1)
            self.assertAlmostEqual(r["delivery_ratio"],2/3)
            self.assertEqual(r["p95_delay_ms"],40.0)
            self.assertFalse(r["pcap_exists"])

    def test_rejects_fake_completed_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"FAILED.txt").write_text("incomplete")
            (d/"summary.json").write_text("{}")
            with self.assertRaises(ValueError):
                m.analyze_run(d)

    def test_requires_actual_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"summary.json").write_text("{}")
            with self.assertRaises(FileNotFoundError):
                m.analyze_run(d)

if __name__ == "__main__":
    unittest.main()
