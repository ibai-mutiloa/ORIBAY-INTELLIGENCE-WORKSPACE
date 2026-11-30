"""Business-facing failure cases without storing private production rows."""
import unittest

from app import missing_report_evidence, parse_scalar_metric, reconcile_logistics_summary
from evaluate_agents_live import check_result, classify_issues


class ReliabilityCases(unittest.TestCase):
    def test_logistics_share_uses_spanish_decimal_format(self):
        answer = ("14 pedidos suman 58.248 unidades. "
                  "Documentado concentra más del 90 % de las unidades totales (51.962 unidades).")
        self.assertIn("el 89,2 %", reconcile_logistics_summary(answer, []))

    def test_valid_lower_bound_remains_untouched(self):
        answer = ("14 pedidos suman 58.248 unidades. "
                  "Documentado concentra más del 80 % de las unidades totales (51.962 unidades).")
        self.assertEqual(reconcile_logistics_summary(answer, []), answer)

    def test_impossible_subset_is_not_silently_rewritten(self):
        answer = ("14 pedidos suman 58.248 unidades. "
                  "Documentado concentra más del 90 % de las unidades totales (60.000 unidades).")
        self.assertEqual(reconcile_logistics_summary(answer, []), answer)

    def test_partial_listing_does_not_claim_completeness(self):
        answer = "Hay 1.112 referencias. A continuación se detalla el listado completo."
        table = "| Artículo | Unidades |\n| --- | ---: |\n| A | 5 |\n| B | 4 |"
        self.assertIn("una muestra de resultados disponibles", reconcile_logistics_summary(answer, [table]))

    def test_complete_listing_keeps_its_label(self):
        answer = "Hay 2 referencias. A continuación se detalla el listado completo."
        table = "| Artículo | Unidades |\n| --- | ---: |\n| A | 5 |\n| B | 4 |"
        self.assertEqual(reconcile_logistics_summary(answer, [table]), answer)

    def test_report_refusal_blocks_even_if_a_table_is_attached(self):
        self.assertTrue(missing_report_evidence({
            "answer": "No se dispone de la información necesaria para este informe.",
            "tables": ["| Mes | Valor |\n| --- | ---: |\n| 2026-10 | 1 |"],
        }))

    def test_empty_report_is_blocked(self):
        self.assertTrue(missing_report_evidence({"answer": "", "tables": [], "charts": []}))

    def test_report_with_evidence_is_allowed(self):
        self.assertFalse(missing_report_evidence({"answer": "Ventas de octubre: 100 €.", "tables": []}))

    def test_alert_rejects_series_instead_of_arbitrary_first_row(self):
        table = "| Mes | Facturación (€) |\n| --- | ---: |\n| 2026-09 | 100 |\n| 2026-10 | 200 |"
        self.assertEqual(parse_scalar_metric([table], "facturación mensual"), (None, ""))

    def test_live_contract_accepts_equivalent_spanish_numbers(self):
        result = {"answer": "Se registraron 2.217.179 unidades por 2.476.592,60 €.",
                  "tables": ["| total_unidades | total_importe_eur |\n| --- | --- |\n| 2217179 | 2476592.6 |"],
                  "sql": ["SELECT 1"]}
        self.assertEqual(check_result(result, ("total_unidades", "total_importe_eur")), [])

    def test_live_contract_rejects_inconsistent_amount(self):
        result = {"answer": "Se registraron 2.217.179 unidades por 2.000.000 €.",
                  "tables": ["| total_unidades | total_importe_eur |\n| --- | --- |\n| 2217179 | 2476592.6 |"],
                  "sql": ["SELECT 1"]}
        self.assertIn("La respuesta no coincide con la tabla en total_importe_eur",
                      check_result(result, ("total_unidades", "total_importe_eur")))

    def test_live_contract_accepts_agent_column_aliases(self):
        result = {"answer": "Hay 14 pedidos y 58.248 unidades.",
                  "tables": ["| total_pedidos | unidades_totales |\n| --- | --- |\n| 14 | 58248 |"],
                  "sql": ["SELECT 1"]}
        required = (("total_pedidos_vencidos", "total_pedidos"),
                    ("total_unidades", "unidades_totales"))
        self.assertEqual(check_result(result, required), [])

    def test_schema_change_is_inconclusive_not_a_numeric_failure(self):
        self.assertEqual(classify_issues(["Falta la columna importe"]), "INCONCLUSIVE")
        self.assertEqual(classify_issues(["La respuesta no coincide con la tabla en importe"]), "FAIL")

    def test_live_contract_uses_unique_semantic_column(self):
        result = {"answer": "15 pedidos y 58.249 unidades pendientes.",
                  "tables": ["| Nº pedidos retrasados | Unidades pendientes |\n| --- | --- |\n| 15 | 58249 |"],
                  "sql": ["SELECT 1"]}
        self.assertEqual(check_result(result, (("total_pedidos_vencidos",), ("total_unidades",))), [])


if __name__ == "__main__":
    unittest.main()
