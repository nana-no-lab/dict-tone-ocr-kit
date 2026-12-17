import unittest

from dict_tone_ocr_kit.safety import complete_auto, safe_call, safe_predict


class SafetyTests(unittest.TestCase):
    def test_empty_collection_is_not_complete(self):
        self.assertFalse(complete_auto(0, []))
        self.assertFalse(complete_auto(2, []))
        self.assertFalse(complete_auto(2, [True]))
        self.assertFalse(complete_auto(2, [True, False]))
        self.assertTrue(complete_auto(2, [True, True]))

    def test_safe_predict_isolates_crop_failure(self):
        def bad_predictor(crop):
            raise ValueError("阈值后没有找到墨迹")

        self.assertEqual(safe_predict(bad_predictor, object(), default=0.0), 0.0)
        self.assertEqual(safe_predict(lambda x: 0.8, object(), default=0.0), 0.8)

    def test_safe_call_keeps_successful_result(self):
        self.assertEqual(safe_call(lambda a, b=1: a + b, 2, b=3), 5)
        self.assertIsNone(safe_call(lambda: 1 / 0))
        self.assertEqual(safe_call(lambda: 1 / 0, default=-1), -1)


if __name__ == "__main__":
    unittest.main()
