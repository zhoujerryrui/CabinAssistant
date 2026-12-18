import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from manual import Manual
import server
from agent import Request, run, validate, Snapshot


class TestAgent(unittest.TestCase):
    def setUp(self):
        # Even tests mocking the completion transport pass through config resolution.
        config = patch.dict(
            "os.environ", {"CABIN_ONLINE": "1", "DEEPSEEK_API_KEY": "test-only"}, clear=True
        )
        config.start()
        self.addCleanup(config.stop)
        self.c = TestClient(server.app)
        self.car = server.Demo()
        self.patch = patch.object(server, "demo", self.car)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def preview(self, message="主驾调到23度，风速调小一档，右前窗开到50%"):
        return self.c.post("/demo/preview", json={"message": message}).json()

    def confirm(self, plan, accept=True):
        return self.c.post("/demo/confirm", json={"ticket": plan["ticket"], "accept": accept})

    def test_confirm(self):
        p = self.preview()
        self.assertEqual(self.car.snapshot().fan, 2)
        r = self.confirm(p).json()
        self.assertEqual(r["confirmed"], [True] * 3)
        self.assertEqual(r["state"]["windows"], [0, 50, 0, 0])
        self.assertEqual(r["state"]["driver"], 23)
        self.assertEqual(r["state"]["fan"], 1)
        self.assertEqual(len(r["frames"]), 6)

    def test_cancel(self):
        p = self.preview()
        self.confirm(p, False)
        self.assertEqual(self.car.token, 0)
        self.assertEqual(self.confirm(p).status_code, 422)

    def test_replay_and_stale(self):
        a, b = self.preview(), self.preview()
        self.confirm(a)
        for p in (a, b):
            self.assertEqual(self.confirm(p).status_code, 422)
        self.assertEqual(self.car.token, 3)

    def test_expired(self):
        p = self.preview()
        with patch("server.time.monotonic", return_value=1e12):
            with self.assertRaises(ValueError):
                self.car.confirm(server.Confirm(ticket=p["ticket"], accept=True))

    def test_missing_feedback(self):
        self.car.bus.drop = True
        self.assertFalse(any(self.confirm(self.preview()).json()["confirmed"]))

    def test_incomplete_never_partial(self):
        for msg in ("副驾23度，解锁", "把窗开一点", "开门", "主驾调到21度，再取消", "不要开窗"):
            self.assertEqual(self.preview(msg)["actions"], [])

    def test_invalid(self):
        for msg in ("风速6档", "主驾31度", "主驾16度，主驾23度", "右前窗101%", "风速调小三档"):
            self.assertIn("error", self.preview(msg))

    def test_dynamic_limits(self):
        for payload in ({"hvac": False}, {"step": 1}, {"temp_min": 24}):
            r = self.c.post("/plan", json={"message": "副驾调到23.5度", "state": payload})
            self.assertEqual(r.status_code, 422)

    def test_relative(self):
        r = self.c.post(
            "/plan",
            json={"message": "主驾升高1度，风速调小一点", "state": {"driver": 23, "fan": 4}},
        )
        self.assertEqual([a["value"] for a in r.json()["actions"]], [24, 3])

    def test_retrieval(self):
        for q, answer in [
            ("车窗开度50%是什么意思", "半开"),
            ("风速有几档", "5 档"),
            ("如何模拟服务超时", "调试工具"),
        ]:
            result = self.c.post("/manual", json={"message": q}).json()
            self.assertIn(answer, result["answer"])
            self.assertTrue(result["sources"])
            self.assertNotIn("actions", result)

    def test_missing_document(self):
        self.assertFalse(run("manual", Request(message="电池预热"))["sources"])

    def test_user_manual(self):
        with tempfile.TemporaryDirectory() as temp:
            Path(temp, "demo.txt").write_text(
                "测试功能。" * 150 + "松鼠按钮用于演示。", encoding="utf-8"
            )
            self.assertIn("松鼠按钮", Manual(temp).search("松鼠按钮")[0]["text"])

    @patch("model_client.complete")
    def test_tools(self, model):
        model.return_value = [
            dict(
                name="propose",
                arguments=json.dumps(dict(tool="set_fan", area=0, value=-1, relative=True)),
            )
        ]
        result = run("plan", Request(message="小点", online=True, state=Snapshot(fan=3)))
        self.assertEqual(result["actions"][0]["value"], 2)
        self.assertEqual(model.call_args.args[2][0]["function"]["name"], "propose")

    @patch("model_client.complete")
    def test_unknown_and_malformed_tools(self, model):
        for name, args in [
            ("unlock", {}),
            ("propose", dict(tool="set_fan", area=True, value=2)),
            ("propose", dict(tool="set_fan", area=0, value=2, extra="x")),
        ]:
            model.return_value = [dict(name=name, arguments=json.dumps(args))]
            self.assertEqual(
                self.c.post("/plan", json={"message": "测试", "online": True}).status_code, 422
            )

    @patch("model_client.complete")
    def test_citations(self, model):
        model.return_value = {"answer": "有五档。", "refs": [1]}
        r = Request(message="风速有几档", online=True)
        self.assertEqual(run("manual", r)["mode"], "rag")
        model.return_value["refs"] = [9]
        with self.assertRaises(ValueError):
            run("manual", r)

    @patch("model_client.complete", side_effect=AssertionError("unexpected network"))
    def test_offline(self, model):
        self.preview()
        run("manual", Request(message="空调温度"))
        model.assert_not_called()

    def test_cross_origin(self):
        r = self.c.post(
            "/demo/preview", headers={"Origin": "https://example.org"}, json={"message": "主驾23度"}
        )
        self.assertEqual(r.status_code, 403)

    def test_client_cannot_change_plan(self):
        r = self.c.post(
            "/demo/confirm",
            json={"ticket": self.preview()["ticket"], "accept": True, "actions": []},
        )
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.car.token, 0)


if __name__ == "__main__":
    unittest.main()
