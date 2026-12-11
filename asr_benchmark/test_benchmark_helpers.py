"""Unit tests for 480p OCR helper, phonetic corrector, S/D/I metrics, and 60-min estimator."""
import unittest
from pathlib import Path
import sys

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from asr_benchmark.asr_pipeline import (
    PhoneticOCRCorrector,
    WordItem,
    compute_asr_metrics,
    estimate_60min_runtime,
    normalize_asr_text,
)
from asr_benchmark.ocr_helper import (
    extract_slide_hotwords,
    formula_search_text,
    latex_to_search_text,
    plan_ocr_reuse,
    resize_max_480p,
    split_math_markdown,
)


class TestBenchmarkHelpers(unittest.TestCase):
    def test_resize_max_480p_downscales_1080p_and_keeps_smaller(self):
        img_1080 = np.zeros((1080, 1920, 3), dtype=np.uint8)
        resized, orig_wh, new_wh = resize_max_480p(img_1080)
        self.assertEqual(orig_wh, (1920, 1080))
        self.assertLessEqual(new_wh[0], 854)
        self.assertLessEqual(new_wh[1], 480)
        self.assertEqual(resized.shape[:2], (new_wh[1], new_wh[0]))

        img_360 = np.zeros((360, 640, 3), dtype=np.uint8)
        _, _, small_wh = resize_max_480p(img_360)
        self.assertEqual(small_wh, (640, 360))

    def test_callmelucian_math_and_latex_extraction(self):
        md = "### VGGNet\nAccuracy formula: $$\\hat{\\beta}_{1} = \\frac{S_{xy}}{S_{xx}}$$\nUses ReLU."
        plain, formulas = split_math_markdown(md)
        self.assertIn("VGGNet", plain)
        self.assertIn("Uses ReLU.", plain)
        self.assertEqual(len(formulas), 1)
        words = formula_search_text(formulas)
        self.assertIn("hat", words)
        self.assertIn("beta", words)
        self.assertIn("frac", words)

    def test_extract_slide_hotwords_prioritizes_domain_terms(self):
        ocr = "The architecture uses VGG-19 and ReLU activation with Dropout in AlexNet."
        hw = extract_slide_hotwords(ocr, max_terms=5)
        self.assertIn("VGG-19", hw)
        self.assertIn("ReLU", hw)
        self.assertIn("AlexNet", hw)

    def test_plan_ocr_reuse(self):
        plan = plan_ocr_reuse(["ffff0000ffff0000", "ffff0000ffff0001", "0000ffff0000ffff"], max_bits=4)
        self.assertEqual(plan, [None, 0, None])

    def test_phonetic_ocr_corrector_patches_split_and_misheard_terms(self):
        words = [
            WordItem("we", 0.0, 0.2, 0.99),
            WordItem("use", 0.2, 0.4, 0.98),
            WordItem("ray", 0.4, 0.6, 0.65),
            WordItem("loo", 0.6, 0.9, 0.62),
            WordItem("inside", 0.9, 1.2, 0.99),
            WordItem("my", 1.2, 1.3, 0.95),
            WordItem("Samsung", 1.3, 1.5, 0.95),
            WordItem("and", 1.5, 1.6, 0.95),
            WordItem("alex", 1.6, 1.8, 0.70),
            WordItem("net.", 1.8, 2.0, 0.72),
        ]
        corrector = PhoneticOCRCorrector()
        patched, patches = corrector.correct_words(words, ["ReLU", "AlexNet", "Samsung", "Dropout"])
        self.assertIn("ReLU", patched)
        self.assertIn("my Samsung and", patched)
        self.assertIn("AlexNet.", patched)
        self.assertEqual(len(patches), 2)

    def test_compute_asr_metrics_sdi_and_entity_recall(self):
        ref = "The Samsung Galaxy S twenty three uses Hall effect joysticks."
        hyp = "The Samsung Galaxy S twenty tree uses all effect joysticks."
        m = compute_asr_metrics(ref, hyp, entities=["Samsung Galaxy", "Hall effect joysticks", "Missing"])
        self.assertGreater(m.wer_pct, 0.0)
        self.assertGreater(m.sub_pct, 0.0)
        self.assertEqual(m.entities_total, 2)  # "Missing" isn't in ref
        self.assertEqual(m.entities_matched, 1)
        self.assertEqual(m.entity_recall_pct, 50.0)

    def test_normalize_handles_tedlium_contractions(self):
        self.assertEqual(normalize_asr_text("it 's a test"), normalize_asr_text("it's a test"))

    def test_estimate_60min_runtime_decomposed(self):
        est = estimate_60min_runtime(
            audio_dur_s=240.0,
            load_s=5.0,
            asr_s=24.0,
            post_s=0.1,
            seg_s=4.0,
            ocr_s=20.0,
            unique_slides=10,
            slides_per_60min=40,
        )
        self.assertEqual(est["rtf_asr"], 0.1)
        self.assertEqual(est["t_per_slide_s"], 2.0)
        # 5 + 3600*(4/240 + 24/240 + 0.1/240) + 40*2 = 5 + 60 + 360 + 1.5 + 80 = 506.5s
        self.assertAlmostEqual(est["est_60m_total_s"], 506.5, places=1)


if __name__ == "__main__":
    unittest.main()
