import unittest
from unittest.mock import MagicMock, patch

from app import app


class ConversationTitleTests(unittest.TestCase):
    def test_existing_summary_is_returned_without_regeneration(self):
        ref = MagicMock()
        with patch("app.owned_conversation", return_value=(ref, {"summary": "Título estable"})), \
             patch("app.summarize_conversation") as summarize:
            response = app.test_client().post("/api/conversations/chat/summary")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["summary"], "Título estable")
        summarize.assert_not_called()
        ref.collection.assert_not_called()

    def test_first_summary_is_saved_once_even_if_another_request_won(self):
        ref = MagicMock()
        ref.collection.return_value.order_by.return_value.stream.return_value = [
            MagicMock(to_dict=lambda: {"kind": "user", "question": "Ventas de ayer"}),
            MagicMock(to_dict=lambda: {"kind": "assistant", "route": "ventas", "answer": "100 €"}),
        ]
        snapshot = MagicMock(exists=True)
        snapshot.to_dict.return_value = {"owner": "local-user", "summary": "Título anterior"}
        ref.get.return_value = snapshot
        tx = MagicMock()
        with patch("app.owned_conversation", return_value=(ref, {"summary": ""})), \
             patch("app.summarize_conversation", return_value="Nuevo título"), \
             patch("app.firestore.Client") as client, \
             patch("app.firestore.transactional", side_effect=lambda fn: fn):
            client.return_value.transaction.return_value = tx
            response = app.test_client().post("/api/conversations/chat/summary")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["summary"], "Título anterior")
        tx.update.assert_not_called()

    def test_first_summary_sets_title(self):
        ref = MagicMock()
        ref.collection.return_value.order_by.return_value.stream.return_value = [
            MagicMock(to_dict=lambda: {"kind": "user", "question": "Ventas de ayer"}),
            MagicMock(to_dict=lambda: {"kind": "assistant", "route": "ventas", "answer": "100 €"}),
        ]
        snapshot = MagicMock(exists=True)
        snapshot.to_dict.return_value = {"owner": "local-user"}
        ref.get.return_value = snapshot
        tx = MagicMock()
        with patch("app.owned_conversation", return_value=(ref, {"summary": ""})), \
             patch("app.summarize_conversation", return_value="Ventas recientes"), \
             patch("app.firestore.Client") as client, \
             patch("app.firestore.transactional", side_effect=lambda fn: fn):
            client.return_value.transaction.return_value = tx
            response = app.test_client().post("/api/conversations/chat/summary")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["summary"], "Ventas recientes")
        tx.update.assert_called_once_with(ref, {"summary": "Ventas recientes", "title": "Ventas recientes"})


if __name__ == "__main__":
    unittest.main()
