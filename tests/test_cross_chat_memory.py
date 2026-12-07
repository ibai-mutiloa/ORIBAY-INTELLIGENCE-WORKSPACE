import unittest
from datetime import date
from unittest.mock import MagicMock, patch

from cross_chat_memory import choose_source, wants_previous_chat
from app import app


class CrossChatMemoryTests(unittest.TestCase):
    def test_explicit_reference_selects_only_accessible_agent(self):
        chats = [
            {"id": "ventas-chat", "title": "Pieza 191", "updated_at": "2026-12-01",
             "turns": [{"route": "ventas", "question": "Ventas de la pieza 191 en 2025", "answer": "2.816 unidades"}]},
            {"id": "other-chat", "title": "Pieza 191", "updated_at": "2026-12-02",
             "turns": [{"route": "adhesiva", "question": "Producción de la pieza 191", "answer": "Producción"}]},
        ]
        source, ambiguous = choose_source("Haz un PDF del análisis de la pieza 191 del otro chat",
                                          chats, ["ventas"], "current")
        self.assertFalse(ambiguous)
        self.assertEqual(source["conversation_id"], "ventas-chat")
        self.assertEqual(source["route"], "ventas")

    def test_ambiguous_request_requires_clarification(self):
        chats = [{"id": str(i), "title": "Ventas", "updated_at": str(i), "turns": [
            {"route": "ventas", "question": "Análisis de ventas", "answer": "Datos"}]} for i in range(2)]
        source, ambiguous = choose_source("Recupera el análisis del otro chat", chats, ["ventas"])
        self.assertIsNone(source)
        self.assertTrue(ambiguous)
        self.assertTrue(wants_previous_chat("Recupera el análisis del otro chat"))

    def test_no_access_returns_no_source(self):
        chats = [{"id": "sales", "title": "Pieza 191", "turns": [
            {"route": "ventas", "question": "Pieza 191", "answer": "Datos"}]}]
        self.assertEqual(choose_source("Pieza 191 del otro chat", chats, ["adhesiva"]), (None, False))

    def test_yesterday_does_not_select_an_older_analysis(self):
        chats = [{"id": "old", "title": "Pieza 191", "turns": [
            {"route": "ventas", "question": "Pieza 191", "answer": "Datos",
             "created_at": "2026-12-01T10:00:00+00:00"}]}]
        self.assertEqual(choose_source("Análisis de ayer de la pieza 191", chats,
                                       ["ventas"], today=date(2026, 12, 7)), (None, False))

    def test_cross_chat_followup_passes_source_to_authorized_agent(self):
        source = {"conversation_id": "old", "title": "Ventas pieza 191", "route": "ventas",
                  "question": "Ventas de la pieza 191 en 2025", "answer": "191EVR: 2600 unidades"}
        ref = MagicMock()
        with patch("app.owned_conversation", return_value=(ref, {"title": "Chat"})), \
             patch("app.allowed_data_agents", return_value=["ventas"]), \
             patch("app.previous_chat_source", return_value=(source, False)), \
             patch("app.decide", return_value={"route": "ventas", "data_agent": "ventas", "router_mode": "Gemini"}), \
             patch("app.execute_and_store", return_value={"route": "ventas", "data_agent": "ventas", "answer": "Resultado", "steps": []}) as execute, \
             patch("app.long_term_memory.generate"):
            response = app.test_client().post("/api/ask", json={
                "question": "¿Y en 2024 la pieza 191 del otro chat?", "conversation_id": "new"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Ventas de la pieza 191 en 2025", execute.call_args.args[1]["data_question"])
        self.assertEqual(execute.call_args.args[1]["source_conversation_id"], "old")
        self.assertEqual(response.json["steps"][0]["name"], "Memoria")


if __name__ == "__main__":
    unittest.main()
