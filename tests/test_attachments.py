import io
import unittest
from unittest.mock import MagicMock, patch

from docx import Document
from openpyxl import Workbook

from app import app
from attachment_tools import extract_text


class AttachmentTests(unittest.TestCase):
    def test_extracts_csv_with_spanish_delimiter(self):
        text = extract_text("ventas.csv", "Referencia;Importe\nAC032;1.234,50".encode())
        self.assertIn("AC032 | 1.234,50", text)

    def test_extracts_docx_and_xlsx(self):
        doc = Document()
        doc.add_paragraph("Pedido PEV-022357")
        data = io.BytesIO()
        doc.save(data)
        self.assertIn("PEV-022357", extract_text("pedido.docx", data.getvalue()))
        book = Workbook()
        book.active.append(["Pieza", "Unidades"])
        book.active.append(["AC032", 42])
        data = io.BytesIO()
        book.save(data)
        self.assertIn("AC032 | 42", extract_text("piezas.xlsx", data.getvalue()))

    def test_rejects_unsupported_and_empty_files(self):
        with self.assertRaises(ValueError):
            extract_text("script.py", b"print(1)")
        with self.assertRaises(ValueError):
            extract_text("vacio.txt", b"")

    def test_upload_requires_owned_conversation(self):
        with patch("app.owned_conversation", return_value=(None, None)):
            response = app.test_client().post("/api/conversations/other/attachments",
                                              data={"file": (io.BytesIO(b"privado"), "nota.txt")})
        self.assertEqual(response.status_code, 404)

    def test_download_requires_owned_conversation(self):
        with patch("app.owned_conversation", return_value=(None, None)), \
             patch("app.storage.Client") as storage_client:
            response = app.test_client().get("/api/conversations/other/attachments/file")
        self.assertEqual(response.status_code, 404)
        storage_client.assert_not_called()

    def test_upload_persists_bounded_text_for_owner(self):
        ref = MagicMock()
        with patch("app.owned_conversation", return_value=(ref, {})), \
             patch("app.storage.Client") as storage_client:
            response = app.test_client().post("/api/conversations/chat/attachments",
                                              data={"file": (io.BytesIO(b"Facturacion: 100 EUR"), "nota.txt")})
        self.assertEqual(response.status_code, 201)
        saved = ref.collection.return_value.document.return_value.set.call_args.args[0]
        self.assertEqual(saved["name"], "nota.txt")
        self.assertEqual(saved["text"], "Facturacion: 100 EUR")
        storage_client.return_value.bucket.return_value.blob.return_value.upload_from_string.assert_called_once()

    def test_ask_rejects_attachment_from_other_conversation(self):
        ref = MagicMock()
        ref.collection.return_value.document.return_value.get.return_value.exists = False
        with patch("app.owned_conversation", return_value=(ref, {"title": "Chat"})):
            response = app.test_client().post("/api/ask", json={
                "question": "Resume el archivo", "conversation_id": "chat", "attachment_id": "foreign"})
        self.assertEqual(response.status_code, 404)
        ref.update.assert_not_called()

    def test_file_question_uses_file_evidence_without_querying_bigquery(self):
        ref = MagicMock()
        ref.collection.return_value.document.return_value.get.return_value.exists = True
        ref.collection.return_value.document.return_value.get.return_value.to_dict.return_value = {
            "name": "nota.txt", "text": "El pedido PEV-1 está pendiente."}
        with patch("app.owned_conversation", return_value=(ref, {"title": "Chat"})), \
             patch("app.answer_from_attachment", return_value="PEV-1 pendiente [Archivo: nota.txt]"), \
             patch("app.query_agent") as query_agent:
            response = app.test_client().post("/api/ask", json={
                "question": "Resume este archivo", "conversation_id": "chat", "attachment_id": "file"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["route"], "archivo")
        query_agent.assert_not_called()

    def test_explicit_agent_uses_file_and_authorized_bigquery_evidence(self):
        ref = MagicMock()
        ref.collection.return_value.document.return_value.get.return_value.exists = True
        ref.collection.return_value.document.return_value.get.return_value.to_dict.return_value = {
            "name": "nota.txt", "text": "Pieza AC032"}
        with patch("app.owned_conversation", return_value=(ref, {"title": "Chat"})), \
             patch("app.allowed_data_agents", return_value=["ventas"]), \
             patch("app.query_agent", return_value={"answer": "AC032: 100 unidades", "tables": []}) as query_agent, \
             patch("app.answer_from_attachment", return_value="Comparación [Archivo: nota.txt] [BigQuery: Ventas Oribay]") as answer:
            response = app.test_client().post("/api/ask", json={
                "question": "@ventas Compara AC032 con este archivo", "conversation_id": "chat",
                "attachment_id": "file", "agent_mode": "manual"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["route"], "archivo")
        query_agent.assert_called_once()
        self.assertIn("AC032: 100 unidades", answer.call_args.args[4])


if __name__ == "__main__":
    unittest.main()
