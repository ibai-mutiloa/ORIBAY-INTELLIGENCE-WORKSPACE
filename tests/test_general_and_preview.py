import unittest
from unittest.mock import MagicMock, patch

import app as app_module
from app import app, conversation_recent_general_turns
from router import _fallback, decide, restrict_to_allowed


class GeneralAndPreviewTests(unittest.TestCase):
    def test_scheduled_alert_is_not_routed_to_disabled_tool(self):
        plan = decide("Avísame cuando la facturación mensual supere 500000 euros; compruébalo cada día",
                      allowed_agents=["ventas"])
        self.assertEqual(plan["route"], "general")
        self.assertTrue(plan["alert_disabled"])
        result = app_module.execute_plan("Avísame cuando la facturación supere 500000 euros", plan)
        self.assertIn("avisos automáticos están pausados", result["answer"])

    def test_one_time_email_remains_available(self):
        from router import requested_intent
        self.assertEqual(requested_intent("Envíame un correo con la facturación de hoy"), "correo")

    def test_explicit_name_request_is_saved_to_account_memory(self):
        with patch("app.current_owner", return_value="ibai.mutiloa@oribay.com"), \
             patch("app.long_term_memory.remember_name") as remember:
            result = app_module.execute_plan(
                "Bueno soy ibai mutiloa guarda quien soy", {"route": "general"}
            )
        remember.assert_called_once_with("ibai.mutiloa@oribay.com", "Ibai Mutiloa")
        self.assertIn("He guardado tu nombre", result["answer"])

    def test_obvious_road_safety_question_never_routes_to_sales(self):
        plan = _fallback("¿Qué recomendaciones de seguridad vial debo seguir al venir al trabajo?")
        self.assertEqual(plan["route"], "general")
        self.assertEqual(restrict_to_allowed(plan, "seguridad vial al venir al trabajo", [])["data_agent"], "")
        self.assertEqual(_fallback("Muestra la facturación de la pieza 24")["route"], "ventas")

    def test_gemini_router_can_choose_general_without_data_access(self):
        class FakeClient:
            class models:
                @staticmethod
                def generate_content(**_kwargs):
                    return type("Response", (), {"text": '{"route":"general","data_agent":""}'})()
        with patch("router.Client", return_value=FakeClient()):
            plan = decide("¿Cómo puedo organizar mejor mi jornada?", allowed_agents=[])
        self.assertEqual((plan["route"], plan["data_agent"]), ("general", ""))

    def test_sales_question_cannot_be_downgraded_to_general(self):
        plan = restrict_to_allowed({"route": "general", "data_agent": ""},
                                   "Muestra la facturación de la pieza 24", ["ventas"])
        self.assertEqual((plan["route"], plan["data_agent"]), ("ventas", "ventas"))

    def test_general_mention_is_unavailable(self):
        with patch("app.query_agent") as query_agent, \
             patch("app.allowed_data_agents", return_value=[]):
            response = app.test_client().post("/api/ask", json={"question": "@general Consejos de seguridad vial", "agent_mode": "manual"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("No existe el agente", response.json["error"])
        query_agent.assert_not_called()

    def test_automatic_general_chat_never_queries_bigquery(self):
        with patch("app.query_agent") as query_agent, \
             patch("app.allowed_data_agents", return_value=["ventas"]), \
             patch("app.decide", return_value={"route": "general", "data_agent": "", "router_mode": "Gemini"}):
            response = app.test_client().post("/api/ask", json={"question": "Consejos de seguridad vial al venir al trabajo"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["route"], "general")
        self.assertIn("Puedo ayudarte con Ventas", response.json["answer"])
        query_agent.assert_not_called()

    def test_router_help_lists_only_accessible_agents(self):
        with patch("app.allowed_data_agents", return_value=["desarrollos"]), \
             patch("app.decide", return_value={"route": "general", "data_agent": "", "router_mode": "Gemini"}):
            response = app.test_client().post("/api/ask", json={"question": "Qué puedes hacer?"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Desarrollos", response.json["answer"])
        self.assertNotIn("Expediciones", response.json["answer"])

    def test_general_history_stops_at_agent_turn(self):
        ref = MagicMock()
        chronological = [
            MagicMock(to_dict=lambda: {"kind": "user", "turn_id": "1", "question": "Hola"}),
            MagicMock(to_dict=lambda: {"kind": "assistant", "turn_id": "1", "route": "general", "answer": "Hola"}),
            MagicMock(to_dict=lambda: {"kind": "user", "turn_id": "2", "question": "Ventas"}),
            MagicMock(to_dict=lambda: {"kind": "assistant", "turn_id": "2", "route": "ventas", "answer": "100"}),
            MagicMock(to_dict=lambda: {"kind": "user", "turn_id": "3", "question": "Seguridad vial"}),
            MagicMock(to_dict=lambda: {"kind": "assistant", "turn_id": "3", "route": "general", "answer": "Distancia"}),
        ]
        ref.collection.return_value.order_by.return_value.limit.return_value.stream.return_value = list(reversed(chronological))
        self.assertEqual(conversation_recent_general_turns(ref), [{"question": "Seguridad vial", "answer": "Distancia"}])

    def test_preview_requires_owned_conversation(self):
        with patch("app.owned_conversation", return_value=(None, None)):
            response = app.test_client().get("/api/conversations/other/attachments/file/preview")
        self.assertEqual(response.status_code, 404)

    def test_preview_returns_extracted_text_without_downloading_original(self):
        ref = MagicMock()
        snapshot = ref.collection.return_value.document.return_value.get.return_value
        snapshot.exists = True
        snapshot.to_dict.return_value = {"name": "informe.pdf", "text": "Página 1: datos", "size": 2345}
        with patch("app.owned_conversation", return_value=(ref, {})), patch("app.storage.Client") as storage_client:
            response = app.test_client().get("/api/conversations/chat/attachments/file/preview")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["pdf"])
        self.assertEqual(response.json["text"], "Página 1: datos")
        storage_client.assert_not_called()

    def test_pdf_preview_is_inline_but_download_remains_attachment(self):
        ref = MagicMock()
        snapshot = ref.collection.return_value.document.return_value.get.return_value
        snapshot.exists = True
        snapshot.to_dict.return_value = {"name": "informe.pdf", "path": "owner/file"}
        with patch("app.owned_conversation", return_value=(ref, {})), patch("app.storage.Client") as storage_client:
            storage_client.return_value.bucket.return_value.blob.return_value.download_as_bytes.return_value = b"%PDF-test"
            inline = app.test_client().get("/api/conversations/chat/attachments/file?preview=1")
            download = app.test_client().get("/api/conversations/chat/attachments/file")
        self.assertEqual(inline.status_code, 200)
        self.assertIn("inline", inline.headers["Content-Disposition"])
        self.assertIn("attachment", download.headers["Content-Disposition"])


if __name__ == "__main__":
    unittest.main()
