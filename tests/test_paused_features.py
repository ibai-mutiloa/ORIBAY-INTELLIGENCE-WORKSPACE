"""Paused features must have no writable API path through the portal."""
import unittest
from unittest.mock import patch

from app import app
from router import decide, requested_intent


class PausedFeaturesTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_alert_api_rejects_every_operation(self):
        cases = [
            ("post", "/api/alerts", {"alert_metric": "facturacion"}),
            ("get", "/api/alerts", None),
            ("get", "/api/alerts/config", None),
            ("get", "/api/alerts/test-id", None),
            ("patch", "/api/alerts/test-id", {"alert_threshold": 1}),
            ("post", "/api/alerts/test-id/activate", {"confirmed": True}),
            ("post", "/api/alerts/test-id/pause", {}),
            ("post", "/api/alerts/test-id/check", {}),
            ("delete", "/api/alerts/test-id", None),
        ]
        with patch("app.evaluate_alert") as evaluate, patch("app.send_alert_notification") as send:
            for method, path, body in cases:
                with self.subTest(path=path, method=method):
                    response = getattr(self.client, method)(path, json=body) if body is not None else getattr(self.client, method)(path)
                    self.assertEqual(response.status_code, 503)
            evaluate.assert_not_called()
            send.assert_not_called()

    def test_drive_api_rejects_read_and_write_without_calling_google(self):
        cases = [
            ("get", "/api/drive/files", None),
            ("get", "/api/drive/files/test-id/content", None),
            ("post", "/api/drive/folders", {"name": "Prueba", "confirmed": True}),
            ("patch", "/api/drive/files/test-id", {"name": "Nuevo", "confirmed": True}),
            ("post", "/api/library/test-id/drive", {"confirmed": True}),
        ]
        with patch("app.drive_tools.files") as files, patch("app.drive_tools.create_folder") as create:
            for method, path, body in cases:
                with self.subTest(path=path, method=method):
                    response = getattr(self.client, method)(path, json=body) if body is not None else getattr(self.client, method)(path)
                    self.assertEqual(response.status_code, 503)
            files.assert_not_called()
            create.assert_not_called()

    def test_chat_and_explicit_execution_reject_paused_actions(self):
        for question in ("Busca mis archivos en Drive", "Crea una presentación de ventas"):
            with self.subTest(question=question):
                self.assertIn(self.client.post("/api/ask", json={"question": question}).status_code, (400, 503))
                self.assertEqual(self.client.post("/api/route", json={"question": question}).status_code, 503)
        for route in ("alerta", "drive", "presentacion"):
            with self.subTest(route=route), patch("app.execute_and_store") as execute:
                response = self.client.post("/api/execute", json={"question": "Prueba", "plan": {"route": route}})
                self.assertEqual(response.status_code, 503)
                execute.assert_not_called()

    def test_scheduled_alert_routes_to_pause_message_but_one_time_mail_remains(self):
        plan = decide("Avísame cuando la facturación supere 500000 euros", allowed_agents=["ventas"])
        self.assertEqual((plan["route"], plan["alert_disabled"]), ("general", True))
        with patch("app.allowed_data_agents", return_value=["ventas"]), patch("app.query_agent") as query:
            response = self.client.post("/api/ask", json={"question": "Avísame si la facturación supera 500000 euros cada día"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["route"], "general")
        self.assertIn("pausados", response.json["answer"])
        query.assert_not_called()
        self.assertEqual(requested_intent("Envíame un correo con la facturación de hoy"), "correo")


if __name__ == "__main__":
    unittest.main()
