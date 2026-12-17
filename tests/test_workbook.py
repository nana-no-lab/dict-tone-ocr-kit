import io
import unittest

try:
    import openpyxl  # noqa: F401
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False


@unittest.skipUnless(HAS_OPENPYXL, "openpyxl is required for workbook tests")
class WorkbookTests(unittest.TestCase):
    def test_write_table_and_notes(self):
        from openpyxl import Workbook, load_workbook
        from dict_tone_ocr_kit.workbook import write_notes, write_table

        wb = Workbook()
        ws = wb.active
        ws.title = "clean"
        write_table(
            ws,
            ["序号", "页数", "首字音节", "词语音标", "词语中文", "整条状态"],
            [[1, 8, "ta", "ta35 ?", "打的", "中文✓ 音标✗"]],
            widths={"词语音标": 30},
        )
        notes = wb.create_sheet("notes")
        write_notes(notes, [("怎么读", "✓ 表示自动门通过，不等于人工确认。")])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        wb2 = load_workbook(buf)
        self.assertEqual(wb2["clean"]["A1"].value, "序号")
        self.assertEqual(wb2["clean"]["F2"].value, "中文✓ 音标✗")
        self.assertEqual(wb2["clean"].freeze_panes, "A2")
        self.assertEqual(wb2["clean"].auto_filter.ref, "A1:F2")
        self.assertEqual(wb2["notes"]["A2"].value, "怎么读")
        wb2.close()


if __name__ == "__main__":
    unittest.main()
