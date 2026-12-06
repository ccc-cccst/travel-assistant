import tempfile
import unittest
from unittest.mock import patch
from experiments.evaluation.run import Evaluator, resolved_config
from experiments.evaluation.test_features import plan, query, activity, reviewed

class GateTests(unittest.TestCase):
    def test_profile_requires_valid_evidence(self):
        for status in ("invalid", "unknown"):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as cache:
                evaluator = Evaluator(resolved_config({"profile":"tripscore_rules_v1"}), cache_dir=cache)
                with patch("experiments.evaluation.validation.validate_plan",
                           return_value={"status":status,"checks":[]}) as validator:
                    result = evaluator.score(plan([activity()]), {"query":query(),
                        "resource_sha256":"test","resources":{},"requirements":reviewed()})
                validator.assert_called_once()
                self.assertEqual(result["validation"]["status"], status)
                self.assertEqual(result["scores"], {})

    def test_valid_plan_gets_quality_score(self):
        with tempfile.TemporaryDirectory() as cache:
            evaluator = Evaluator(resolved_config({"profile":"tripscore_rules_v1"}), cache_dir=cache)
            with patch("experiments.evaluation.validation.validate_plan",
                       return_value={"status":"valid","checks":[]}):
                result = evaluator.score(plan([activity()]), {"query":query(),
                    "resource_sha256":"test","resources":{},"requirements":reviewed()})
            self.assertIsNotNone(result["scores"]["quality_score"])
