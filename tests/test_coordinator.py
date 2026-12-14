import unittest
from unittest.mock import patch

from coordinator import coordinate, _next_step


class CoordinatorTests(unittest.TestCase):
    def test_decides_next_agent_from_previous_evidence(self):
        decisions = [("desarrollos", "Referencias de geometría 184", "Identificar referencias"),
                     ("ventas", "Ventas de AC032AB0D06", "Consultar la referencia verificada"),
                     ("", "", "Suficiente")]
        called = []

        def query(question, display_question, agent):
            called.append((agent, question))
            return {"answer": "AC032AB0D06" if agent == "desarrollos" else "100 €",
                    "tables": ["| Referencia |\n|---|\n| AC032AB0D06 |"] if agent == "desarrollos" else []}

        with patch("coordinator.Client"), patch("coordinator._next_step", side_effect=decisions) as planner:
            result = coordinate("Geometría 184 y ventas", ["desarrollos", "ventas"], query, "desarrollos")
        self.assertEqual(called, [("desarrollos", "Referencias de geometría 184"),
                                  ("ventas", "Ventas de AC032AB0D06")])
        self.assertIn("AC032AB0D06", planner.call_args_list[1].args[3][0]["data"]["answer"])
        self.assertEqual(result["plan"]["agents_consulted"], ["desarrollos", "ventas"])

    def test_rejects_agent_outside_allowed_set(self):
        class FakeClient:
            class models:
                @staticmethod
                def generate_content(**kwargs):
                    return type("Response", (), {"text": '{"agent":"ventas","question":"Datos"}'})()
        with self.assertRaises(ValueError):
            _next_step(FakeClient(), "Ventas", ["desarrollos"], [])
