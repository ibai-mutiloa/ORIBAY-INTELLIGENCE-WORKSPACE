import unittest
from unittest.mock import MagicMock, patch

from app import app


class SheetsExportTests(unittest.TestCase):
    def test_escaped_pipes_in_development_cells_are_not_extra_columns(self):
        sheets = MagicMock()
        sheets.spreadsheets.return_value.create.return_value.execute.return_value = {
            "spreadsheetId": "sheet-pipes", "spreadsheetUrl": "https://example.test/sheet-pipes"}
        variants = " \\| ".join(f"OEM{number}" for number in range(40))
        table = f"| Pieza | OEM |\n|---|---|\n| 184 | {variants} |"
        with patch("app.drive_is_connected", return_value=True), \
             patch("app.drive_tools.user_access_token", return_value="user-token"), \
             patch("app.build", return_value=sheets):
            response = app.test_client().post("/api/tables/export-sheets", json={"table": table})
        self.assertEqual(response.status_code, 200)
        values = sheets.spreadsheets.return_value.values.return_value.update.call_args.kwargs["body"]["values"]
        self.assertEqual(len(values[1]), 2)
        self.assertIn("OEM0 | OEM1", values[1][1])

    def test_creates_sheet_and_writes_markdown_table_as_raw_values(self):
        sheets = MagicMock()
        sheets.spreadsheets.return_value.create.return_value.execute.return_value = {
            "spreadsheetId": "sheet-123",
            "spreadsheetUrl": "https://docs.google.com/spreadsheets/d/sheet-123/edit",
            "properties": {"title": "Exportación Oribay"},
        }
        with patch("app.drive_is_connected", return_value=True), \
             patch("app.drive_tools.user_access_token", return_value="user-token"), \
             patch("app.build", return_value=sheets) as build:
            response = app.test_client().post("/api/tables/export-sheets", json={
                "table": "| **Pedido** | Estado |\n| :--- | :---: |\n| PEV-1 | Retrasado |"
            })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["id"], "sheet-123")
        build.assert_called_once()
        sheets.spreadsheets.return_value.create.assert_called_once()
        update = sheets.spreadsheets.return_value.values.return_value.update
        self.assertEqual(update.call_args.kwargs["valueInputOption"], "RAW")
        self.assertEqual(update.call_args.kwargs["body"]["values"], [
            ["Pedido", "Estado"], ["PEV-1", "Retrasado"]
        ])

    def test_large_table_allocates_grid_before_chunked_writes(self):
        sheets = MagicMock()
        sheets.spreadsheets.return_value.create.return_value.execute.return_value = {
            "spreadsheetId": "sheet-large", "spreadsheetUrl": "https://example.test/sheet-large"}
        table = "| Pedido | Estado |\n|---|---|\n" + "\n".join(
            f"| PEV-{number} | Retrasado |" for number in range(2409))
        with patch("app.drive_is_connected", return_value=True), \
             patch("app.drive_tools.user_access_token", return_value="user-token"), \
             patch("app.build", return_value=sheets):
            response = app.test_client().post("/api/tables/export-sheets", json={"table": table})
        self.assertEqual(response.status_code, 200)
        create_body = sheets.spreadsheets.return_value.create.call_args.kwargs["body"]
        self.assertEqual(create_body["sheets"][0]["properties"]["gridProperties"]["rowCount"], 2410)
        updates = sheets.spreadsheets.return_value.values.return_value.update.call_args_list
        self.assertEqual([call.kwargs["range"] for call in updates],
                         ["A1", "A501", "A1001", "A1501", "A2001"])

    def test_requires_drive_authorization(self):
        with patch("app.drive_is_connected", return_value=False), patch("app.build") as build:
            response = app.test_client().post("/api/tables/export-sheets", json={
                "table": "| Pedido | Estado |\n|---|---|\n| PEV-1 | Retrasado |"
            })
        self.assertEqual(response.status_code, 401)
        build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
