"""Read-only smoke checks for each data agent using an authorized user token.

Set ORIBAY_TEST_ACCESS_TOKEN to a short-lived user access token before running.
The script prints pass/fail and metric names, never the returned business figures.
"""
import os
import re
from decimal import Decimal, InvalidOperation
from unittest.mock import patch

from user_data_auth import query_data_agent_as_user


CASES = [
    ("ventas", "Resume la facturación de piezas de octubre de 2026, solo importe total y unidades.",
     (("total_importe_eur", "Importe EUR", "Facturación (€)"), ("total_unidades", "Unidades"))),
    ("adhesiva", "Muestra el OEE global de RB4 en la semana 22 de 2026, solo el agregado.",
     (("OEE %", "pct_oee_global"),)),
    ("expediciones", "¿Cuántos pedidos vencidos sin gestionar hay? Da solo el total y las unidades.",
     (("total_pedidos_vencidos", "total_pedidos"), ("total_unidades", "unidades_totales"))),
]


def number(value):
    text = str(value).strip().replace("€", "").replace("%", "").replace(" ", "")
    if not re.fullmatch(r"-?\d[\d.,]*", text):
        raise ValueError("Valor numérico no reconocido")
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    elif text.count(".") == 1 and len(text.rsplit(".", 1)[1]) == 3:
        text = text.replace(".", "")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    return Decimal(text)


def numeric_claims(answer):
    values = set()
    for token in re.findall(r"(?<![\w])(?:-?\d[\d.,]*\d|-?\d)(?![\w])", answer):
        try:
            values.add(number(token.rstrip(".,")))
        except (ValueError, InvalidOperation):
            pass
    return values


def check_result(result, required):
    if not result.get("answer") or not result.get("tables") or not result.get("sql"):
        return ["Faltan respuesta, tabla o SQL"]
    lines = [line.strip().strip("|") for line in str(result["tables"][0]).splitlines() if "|" in line]
    if len(lines) < 3:
        return ["La tabla no tiene una fila de datos"]
    headers = [item.strip().casefold() for item in lines[0].split("|")]
    values = [item.strip() for item in lines[2].split("|")]
    claims = numeric_claims(result["answer"])
    issues = []
    for metric in required:
        aliases = (metric,) if isinstance(metric, str) else metric
        label = aliases[0]
        index = next((headers.index(alias.casefold()) for alias in aliases if alias.casefold() in headers), None)
        if index is None:
            stem = ("pedido" if "pedidos" in label else "unidad" if "unidades" in label else
                    "importe|facturaci" if "importe" in label else "oee" if "oee" in label.casefold() else "")
            candidates = [position for position, header in enumerate(headers)
                          if stem and re.search(stem, header)]
            if len(candidates) == 1:
                index = candidates[0]
        if index is None:
            issues.append(f"Falta la columna {label}")
            continue
        try:
            expected = number(values[index])
        except (IndexError, ValueError, InvalidOperation):
            issues.append(f"Valor no válido en {label}")
            continue
        tolerance = Decimal("0.1") if "%" in label else Decimal("0.005")
        if not any(abs(actual - expected) <= tolerance for actual in claims):
            issues.append(f"La respuesta no coincide con la tabla en {label}")
    return issues


def classify_issues(issues):
    if not issues:
        return "PASS"
    if all(issue.startswith("Falta la columna ") for issue in issues):
        return "INCONCLUSIVE"
    return "FAIL"


def main():
    token = os.environ.get("ORIBAY_TEST_ACCESS_TOKEN", "").strip()
    if not token:
        raise SystemExit("Falta ORIBAY_TEST_ACCESS_TOKEN")
    counts = {"PASS": 0, "INCONCLUSIVE": 0, "FAIL": 0}
    with patch("user_data_auth.user_access_token", return_value=token):
        for agent, question, required in CASES:
            try:
                result = query_data_agent_as_user("authorized-user", question, agent=agent)
                issues = check_result(result, required)
            except Exception as exc:
                issues = [type(exc).__name__]
            status = classify_issues(issues)
            counts[status] += 1
            print(f"{status} {agent}: {', '.join(issues) if issues else 'respuesta, tabla y cifras coherentes'}", flush=True)
    print(f"{counts['PASS']} verificables, {counts['INCONCLUSIVE']} no concluyentes, {counts['FAIL']} fallidos")
    raise SystemExit(0 if counts['PASS'] == len(CASES) else 2 if not counts['FAIL'] else 1)


if __name__ == "__main__":
    main()
