import unittest
from unittest.mock import patch

from coordinator import coordinate, _next_step
from agent_catalog import routing_catalog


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

        with patch("coordinator.Client"), patch("coordinator._next_step", side_effect=decisions) as planner, \
             patch("coordinator._synthesize", return_value="## Síntesis\n\nLa referencia AC032AB0D06 registra 100 €."):
            result = coordinate("Geometría 184 y ventas", ["desarrollos", "ventas"], query, "desarrollos")
        self.assertEqual(called, [("desarrollos", "Referencias de geometría 184"),
                                  ("ventas", "Ventas de AC032AB0D06")])
        self.assertIn("AC032AB0D06", planner.call_args_list[1].args[3][0]["data"]["answer"])
        self.assertEqual(result["plan"]["agents_consulted"], ["desarrollos", "ventas"])
        self.assertIn("## Síntesis", result["answer"])
        self.assertIn("## Fuentes consultadas", result["answer"])
        self.assertEqual(result["steps"][-1]["name"], "Coordinador")

    def test_synthesis_failure_keeps_original_agent_answers(self):
        decisions = [("desarrollos", "Referencia", "Identificar"),
                     ("ventas", "Facturación", "Consultar"), ("", "", "")]
        def query(question, display_question, agent):
            return {"answer": "Origen " + agent}
        with patch("coordinator.Client"), patch("coordinator._next_step", side_effect=decisions), \
             patch("coordinator._synthesize", side_effect=RuntimeError("falló")):
            result = coordinate("Comparar", ["desarrollos", "ventas"], query, "desarrollos")
        self.assertIn("Origen desarrollos", result["answer"])
        self.assertIn("Origen ventas", result["answer"])

    def test_rejects_agent_outside_allowed_set(self):
        class FakeClient:
            class models:
                @staticmethod
                def generate_content(**kwargs):
                    return type("Response", (), {"text": '{"agent":"ventas","question":"Datos"}'})()
        with self.assertRaises(ValueError):
            _next_step(FakeClient(), "Ventas", ["desarrollos"], [])

    def test_planner_receives_published_agent_hints(self):
        class FakeClient:
            class models:
                @staticmethod
                def generate_content(**kwargs):
                    FakeClient.payload = kwargs["contents"]
                    return type("Response", (), {"text": '{"agent":"","question":""}'})()
        catalog = routing_catalog({"desarrollos": {
            "description": "Compatibilidades publicadas", "examples": ["Geometría 184"]}})
        _next_step(FakeClient(), "Compatibilidad", ["desarrollos"], [], catalog=catalog)
        self.assertIn("Compatibilidades publicadas", FakeClient.payload)
        self.assertIn("Geometría 184", FakeClient.payload)
