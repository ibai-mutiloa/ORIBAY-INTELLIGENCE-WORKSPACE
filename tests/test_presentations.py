import unittest
import json
from unittest.mock import MagicMock, patch

from presentations import _chart_data, _chart_slide, _format_value, _outline
from app import app


class PresentationChartTests(unittest.TestCase):
    def test_new_presentations_are_paused(self):
        response = app.test_client().post("/api/ask", json={"question": "Prepara una presentación de ventas"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("pausada", response.json["error"])
        direct = app.test_client().post("/api/execute", json={
            "question": "Prepara una presentación de ventas", "plan": {"route": "presentacion"}})
        self.assertEqual(direct.status_code, 503)

    def test_outline_retries_malformed_model_json(self):
        section = {"title": "Pedidos", "summary": "Estado", "points": [
            {"title": "Dato", "body": "Dato verificado"} for _ in range(3)]}
        valid = {"title": "Expediciones", "subtitle": "Pendientes", "sections": [section] * 3,
                 "conclusion": "Revisar pedidos", "limitation": "Datos disponibles"}
        client = MagicMock()
        client.models.generate_content.side_effect = [
            MagicMock(text='{"title": bad}', parsed=None),
            MagicMock(text=json.dumps(valid), parsed=None),
        ]
        with patch("presentations.Client", return_value=client):
            result = _outline("Presentación de pedidos", [{"agent": "Expediciones", "tables": []}])
        self.assertEqual(result["title"], "Expediciones")
        self.assertEqual(client.models.generate_content.call_count, 2)

    def test_sales_table_generates_editable_bars_with_spanish_labels(self):
        evidence = [{"agent": "Ventas Oribay", "tables": [
            "| Mes | Unidades | Importe_EUR |\n"
            "| :--- | ---: | ---: |\n"
            "| 2026-08 | 1592320 | 2083849.69 |\n"
            "| 2026-09 | 2269855 | 2679652.73 |\n"
            "| 2026-10 | 2354577 | 2489674.80 |"]}]
        chart = _chart_data(evidence)
        self.assertEqual(chart[1], "€")
        self.assertEqual(chart[2][0], ("2026-08", 2083849.69))
        requests = _chart_slide("page_1", {"title": "Facturación mensual"}, evidence, 1)
        self.assertEqual(sum("createShape" in request and
                             request["createShape"]["objectId"].startswith("oribay_1_bar_")
                             for request in requests), 3)
        self.assertTrue(any(request.get("insertText", {}).get("text") == "2,08 M€" for request in requests))

    def test_missing_or_single_row_stays_as_cards(self):
        evidence = [{"agent": "Aplicación Adhesiva", "tables": [
            "| maquina | pct oee |\n| :--- | ---: |\n| RB4 | 54,51 |"]}]
        self.assertIsNone(_chart_data(evidence))
        self.assertEqual(_format_value(54.51, "%"), "54,51 %")


if __name__ == "__main__":
    unittest.main()
