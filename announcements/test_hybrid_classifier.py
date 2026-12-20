from unittest import TestCase
from unittest.mock import patch, Mock
from pathlib import Path
import os
import tempfile
import numpy as np
from scipy.sparse import csr_matrix
from src import classifier as c


class HybridTests(TestCase):
    def setUp(self):
        c.load_classifier.cache_clear()
        self.addCleanup(c.load_classifier.cache_clear)
        env = patch.dict(os.environ, {"CAMPUSMIND_CLASSIFIER": "auto"})
        env.start()
        self.addCleanup(env.stop)

    def test_auto_selects_installed_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "hybrid.joblib"
            with patch.object(c, "HYBRID_PATH", p):
                self.assertEqual(c.classifier_mode(), "baseline")
                p.touch()
                self.assertEqual(c.classifier_mode(), "hybrid")

    def test_baseline_override(self):
        os.environ["CAMPUSMIND_CLASSIFIER"] = "baseline"
        self.assertEqual(c.classifier_mode(), "baseline")

    def test_explicit_missing_hybrid(self):
        os.environ["CAMPUSMIND_CLASSIFIER"] = "hybrid"
        with tempfile.TemporaryDirectory() as d, patch.object(c, "HYBRID_PATH", Path(d)/"missing"):
            with self.assertRaises(FileNotFoundError):
                c.load_classifier()

    def test_empty_text(self):
        with self.assertRaises(ValueError):
            c.predict_category(" ", "<br>")

    def test_combined_input(self):
        with patch.object(c, "load_classifier") as load:
            load.return_value.predict.return_value = ["Internship"]
            self.assertEqual(c.predict_category("Python", "Remote INTERNSHIP"), "Internship")
            load.return_value.predict.assert_called_once_with(["python remote internship"])

    def test_feature_order_and_scaling(self):
        model = {name: Mock() for name in ("word", "char", "svm")}
        model["word"].transform.return_value = csr_matrix([[1.0, 0.]])
        model["char"].transform.return_value = csr_matrix([[1.0]])
        with patch("src.semantic_detector.generate_embeddings", return_value=np.array([[0., 1.]])):
            c.HybridClassifier(model).predict(["sample"])
        x = model["svm"].predict.call_args.args[0]
        np.testing.assert_allclose(x.toarray(), [[.5, 0., .5, 0., 2**-.5]], atol=1e-7)
