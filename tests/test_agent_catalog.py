import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_catalog import CATALOG, load_catalog
from router import AgentAccessDenied, _fallback, decide, restrict_to_allowed, semantic_clarification
from app import app, query_agent


class AgentCatalogTests(unittest.TestCase):
    def test_catalog_contains_valid_current_agents(self):
        self.assertEqual(set(CATALOG), {"ventas", "adhesiva", "expediciones", "desarrollos"})
        self.assertEqual(len({item["resource"] for item in CATALOG.values()}), 4)

    def test_development_questions_use_new_agent(self):
        for question in ("Qué referencias comerciales hay para la geometría 184?",
                         "Qué piezas desarrolladas tienen mayor retorno tras el coste del molde?",
                         "Muestra el embudo de desarrollos por grupo vidriero"):
            self.assertEqual(_fallback(question)["route"], "desarrollos")
        with self.assertRaises(AgentAccessDenied):
            restrict_to_allowed({"route": "desarrollos", "data_agent": "desarrollos"},
                                "Compatibilidades de la geometría 184", ["ventas"], strict=True)

    def test_logistics_routes_without_crossing_sales_context(self):
        history = [{"route": "ventas", "question": "Facturación AC032", "answer": "Datos comerciales"}]
        self.assertEqual(_fallback("Expediciones pendientes de AC032", history)["data_agent"], "expediciones")
        self.assertEqual(_fallback("Desglosa esas expediciones", history)["route"], "expediciones")

    def test_overdue_orders_use_logistics_even_when_gemini_selects_sales(self):
        question = "Qué pedidos del último mes se encuentran como retrasado?"
        self.assertEqual(_fallback(question)["route"], "expediciones")
        history = [{"route": "ventas", "question": "Pedidos en cartera", "answer": "Datos comerciales"}]
        self.assertEqual(_fallback(question, history)["data_agent"], "expediciones")
        class FakeClient:
            class models:
                @staticmethod
                def generate_content(**kwargs):
                    return type("Response", (), {"text": '{"route":"ventas","data_agent":"ventas"}'})()
        with patch("router.Client", return_value=FakeClient()):
            plan = decide(question, history, allowed_agents=["ventas", "expediciones"])
        self.assertEqual((plan["route"], plan["data_agent"]), ("expediciones", "expediciones"))

    def test_unknown_gemini_route_uses_explicit_domain(self):
        class FakeClient:
            class models:
                @staticmethod
                def generate_content(**kwargs):
                    return type("Response", (), {"text": '{"route":"consulta_logistica"}'})()
        with patch("router.Client", return_value=FakeClient()):
            plan = decide("Qué material está en cuarentena?", allowed_agents=["ventas", "expediciones"])
        self.assertEqual((plan["route"], plan["data_agent"], plan["router_mode"]),
                         ("expediciones", "expediciones", "Gemini + reglas"))

    def test_commercial_order_question_stays_with_sales(self):
        self.assertEqual(_fallback("Qué pedidos hemos facturado en noviembre?")["route"], "ventas")

    def test_logistics_access_is_not_substituted(self):
        with self.assertRaises(AgentAccessDenied):
            restrict_to_allowed({"route": "expediciones", "data_agent": "expediciones"},
                                "Muestra las expediciones pendientes", ["ventas"], strict=True)

    def test_manual_logistics_can_use_customer_filter(self):
        class FakeClient:
            class models:
                @staticmethod
                def generate_content(**kwargs):
                    return type("Response", (), {"text": '{"route":"ventas","data_agent":"ventas"}'})()
        with patch("router.Client", return_value=FakeClient()):
            plan = decide("Envíos del cliente AC032", allowed_agents=["expediciones"], forced_agent="expediciones")
        self.assertEqual((plan["route"], plan["data_agent"]), ("expediciones", "expediciones"))

    def test_available_agents_only_advertises_authorized_logistics(self):
        with patch("app.allowed_data_agents", return_value=["expediciones"]):
            response = app.test_client().get("/api/agents/available")
        self.assertEqual(response.json["agents"], ["expediciones"])
        self.assertEqual([item["id"] for item in response.json["catalog"]], ["expediciones"])

    def test_manual_logistics_endpoint_rejects_missing_access(self):
        with patch("app.allowed_data_agents", return_value=["ventas"]), patch("app.execute_and_store") as execute:
            response = app.test_client().post("/api/ask", json={
                "question": "@expediciones Envíos pendientes", "agent_mode": "manual"})
        self.assertEqual(response.status_code, 403)
        execute.assert_not_called()

    def test_duplicate_catalog_id_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "agents.json"
            path.write_text(json.dumps([CATALOG["ventas"], CATALOG["ventas"]]), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_catalog(path)

    def test_inaccessible_explicit_agent_is_not_substituted(self):
        plan = {"route": "adhesiva", "data_agent": "adhesiva"}
        with self.assertRaises(AgentAccessDenied):
            restrict_to_allowed(plan, "Muestra el OEE de RB4", ["ventas"])

    def test_forged_execution_plan_is_rejected(self):
        plan = {"route": "adhesiva", "data_agent": "adhesiva"}
        with self.assertRaises(AgentAccessDenied):
            restrict_to_allowed(plan, "Muestra el resultado", ["ventas"], strict=True)
        self.assertEqual(plan["data_agent"], "adhesiva")

    def test_query_does_not_call_agent_without_discovered_access(self):
        with app.test_request_context("/api/ask"), patch("app.allowed_data_agents", return_value=["ventas"]), \
                patch("app.query_data_agent_as_user") as query:
            with self.assertRaises(AgentAccessDenied):
                query_agent("OEE de RB4", user="tester@oribay.com", agent="adhesiva")
            query.assert_not_called()

    def test_execute_endpoint_rejects_forged_agent_before_query(self):
        payload = {"question": "Muestra el resultado", "plan": {"route": "adhesiva", "data_agent": "adhesiva"}}
        with patch("app.allowed_data_agents", return_value=["ventas"]), \
                patch("app.query_data_agent_as_user") as query:
            response = app.test_client().post("/api/execute", json=payload)
        self.assertEqual(response.status_code, 403)
        query.assert_not_called()

    def test_unrelated_sales_and_machine_oee_asks_for_scope(self):
        question = "Compara la facturación y el OEE de RB4"
        self.assertIn("relación verificada", semantic_clarification(question))
        self.assertIsNone(semantic_clarification("Muestra la facturación de la pieza 24"))
        self.assertIsNone(semantic_clarification("Muestra el OEE de RB4"))
        with patch("app.decide") as route, patch("app.query_data_agent_as_user") as query:
            response = app.test_client().post("/api/ask", json={"question": question})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["route"], "clarificacion")
        self.assertEqual(response.json["data_agent"], "")
        route.assert_not_called()
        query.assert_not_called()

    def test_router_receives_only_accessible_catalog_entries(self):
        class FakeClient:
            class models:
                @staticmethod
                def generate_content(**kwargs):
                    payload = json.loads(kwargs["contents"])
                    assert [item["id"] for item in payload["available_agents"]] == ["ventas"]
                    return type("Response", (), {"text": '{"route":"ventas","data_agent":"ventas"}'})()
        with patch("router.Client", return_value=FakeClient()):
            plan = decide("Facturación de la pieza 24", allowed_agents=["ventas"])
        self.assertEqual(plan["data_agent"], "ventas")


if __name__ == "__main__":
    unittest.main()
