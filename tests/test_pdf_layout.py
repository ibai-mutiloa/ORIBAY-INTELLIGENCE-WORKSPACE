import io
import unittest
from unittest.mock import patch

from pypdf import PdfReader

from app import app


class PdfLayoutTests(unittest.TestCase):
    def test_pdf_omits_request_section_but_keeps_analysis(self):
        with patch('app.storage.Client'), patch('app.save_library_item', return_value='test-document'):
            response = app.test_client().post('/api/pdf', json={
                'title': 'Informe comercial',
                'question': 'Solicitud privada de prueba sobre la pieza 191',
                'answer': '## Resultado\nLa pieza 191 registró 100 unidades.',
                'tables': ['| Var Importe Pct | Var Importe EUR |\n| --- | --- |\n| 19.9 | 154465.94 |'],
            })
        self.assertEqual(response.status_code, 200)
        text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(response.data)).pages)
        self.assertIn('La pieza 191 registró 100 unidades.', text)
        self.assertNotIn('SOLICITUD', text)
        self.assertNotIn('Solicitud privada de prueba', text)
        self.assertIn('19,90 %', text)
        self.assertIn('154.465,94', text)


if __name__ == '__main__':
    unittest.main()
