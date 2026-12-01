import unittest
from unittest.mock import MagicMock, patch

from app import app


class SheetsExportTests(unittest.TestCase):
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

    def test_requires_drive_authorization(self):
        with patch("app.drive_is_connected", return_value=False), patch("app.build") as build:
            response = app.test_client().post("/api/tables/export-sheets", json={
                "table": "| Pedido | Estado |\n|---|---|\n| PEV-1 | Retrasado |"
            })
        self.assertEqual(response.status_code, 401)
        build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
