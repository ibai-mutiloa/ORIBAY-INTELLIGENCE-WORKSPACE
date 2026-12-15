import json
import unittest
from unittest.mock import patch

from app import app, decode_charts, encode_charts, execute_and_store


class ChartPersistenceTests(unittest.TestCase):
    def test_nested_vega_values_are_encoded_and_restored(self):
        chart = {"data": {"values": [["OEM", 150], ["OES", 200]]}}
        stored = encode_charts([chart])
        self.assertEqual(stored, [json.dumps(chart, ensure_ascii=False)])
        self.assertEqual(decode_charts(stored), [chart])
        self.assertEqual(decode_charts([chart]), [chart])

    def test_development_answer_saves_charts_without_nested_firestore_arrays(self):
        chart = {"data": {"values": [["OEM", 150], ["OES", 200]]}}
        result = {"route": "desarrollos", "data_agent": "desarrollos",
                  "answer": "Consultas del cliente 150", "charts": [chart], "tables": []}
        with app.test_request_context(), patch("app.firestore.Client") as client:
            response = execute_and_store("Consultas del cliente 150", {}, coordinated=result)
        self.assertEqual(response["charts"], [chart])
        stored = client.return_value.collection.return_value.document.return_value.set.call_args.args[0]
        self.assertEqual(stored["payload"]["charts"], encode_charts([chart]))

    def test_analysis_still_returns_if_optional_library_write_fails(self):
        result = {"route": "desarrollos", "data_agent": "desarrollos",
                  "answer": "Consultas del cliente 150", "charts": [], "tables": []}
        with app.test_request_context(), patch("app.save_library_item", side_effect=RuntimeError("Firestore")), \
             patch("app.app.logger.exception"):
            response = execute_and_store("Consultas del cliente 150", {}, coordinated=result)
        self.assertEqual(response["answer"], "Consultas del cliente 150")
        self.assertNotIn("library_id", response)


if __name__ == "__main__":
    unittest.main()
