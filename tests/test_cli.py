import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from dict_tone_ocr_kit.cli import main


def write_sample_draft(path: Path):
    cols = ["序号", "页数", "首字音节", "词语音标", "词语中文", "整条状态", "备注", "entry_id"]
    rows = [
        [1, 8, "ta", "ta35 sek55", "打色", "中文✓ 音标✓", "", "p8_L_e03"],
        [2, 8, "", "? ?", "", "中文✗ 音标✗", "未切出", "p8_L_e04"],
        [3, 9, "la", "la35 ?", "刺", "中文✓ 音标✗", "基字拒识:t2", "p9_L_e02"],
    ]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(cols); w.writerows(rows)


class CliTests(unittest.TestCase):
    def test_export_and_verify(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            draft = d / "demo_draft.csv"
            write_sample_draft(draft)
            out = d / "out"
            with redirect_stdout(io.StringIO()):
                rc = main(["export", "--draft", str(draft), "--outdir", str(out)])
            self.assertEqual(rc, 0)
            for name in ("draft.xlsx", "clean_tone.xlsx", "review.xlsx"):
                self.assertTrue((out / name).exists(), name)
            from openpyxl import load_workbook
            wb = load_workbook(out / "clean_tone.xlsx", read_only=True)
            self.assertIn("纯净全表", wb.sheetnames)
            self.assertIn("首调_35", wb.sheetnames)
            self.assertIn("首调_待核", wb.sheetnames)
            self.assertIn("音节表", wb.sheetnames)
            wb.close()
            wb = load_workbook(out / "review.xlsx", read_only=True)
            self.assertEqual(wb["P3_可选抽查_全自动"].max_row - 1, 1)
            self.assertEqual(wb["P1_首字待核"].max_row - 1, 1)
            self.assertEqual(wb["P2_后续或中文待核"].max_row - 1, 1)
            wb.close()
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["verify", "--draft", str(draft)])
            self.assertEqual(rc, 0)
            info = json.loads(buf.getvalue())
            self.assertEqual(info["rows"], 3)

    def test_run_dry_run_builds_command(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            engine = d / "engine"; engine.mkdir()
            cfg = d / "project.json"
            cfg.write_text(json.dumps({"engine_dir": str(engine), "output_dir": str(d / "runs")}), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["run", "--config", str(cfg), "--pages", "16-17", "--name", "demo", "--dry-run"])
            self.assertEqual(rc, 0)
            text = buf.getvalue()
            self.assertIn("prose_batch_run.py", text)
            self.assertIn("--pages 16-17", text)
            self.assertIn("--out-dir", text)

    def test_doctor_fails_when_scripts_missing(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            engine = d / "engine"; engine.mkdir()
            cfg = d / "project.json"
            cfg.write_text(json.dumps({"engine_dir": str(engine)}), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                rc = main(["doctor", "--config", str(cfg)])
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
