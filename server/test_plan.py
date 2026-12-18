import unittest
from server import validate


class PlanTests(unittest.TestCase):
    def test_multi(self):
        self.assertEqual(
            len(
                validate(
                    {
                        "actions": [
                            {"tool": "set_temperature", "area": 1, "value": 23},
                            {"tool": "set_window", "area": 1, "value": 50},
                        ]
                    }
                )["actions"]
            ),
            2,
        )

    def test_clarify(self):
        self.assertEqual(validate({"clarification": "哪个车窗？"})["actions"], [])

    def test_invalid(self):
        for action in [
            {"tool": "delete", "area": 0, "value": 1},
            {"tool": "set_window", "area": 9, "value": 50},
            {"tool": "set_window", "area": 0, "value": 101},
            {"tool": "set_fan", "area": 0, "value": 1.5},
            {"tool": "set_temperature", "area": 0, "value": float("nan")},
        ]:
            with self.subTest(action=action), self.assertRaises(ValueError):
                validate({"actions": [action]})


if __name__ == "__main__":
    unittest.main()
