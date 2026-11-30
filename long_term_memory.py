"""User-scoped memory calls to Agent Platform Memory Bank."""
import os
import re

import google.auth
from google.auth.transport.requests import AuthorizedSession


PROJECT = "aad-analitica-oee"


def _session():
    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    return AuthorizedSession(credentials)


def _url(action):
    parent = os.environ.get("ORIBAY_MEMORY_BANK", "").strip()
    if not re.fullmatch(r"projects/\d+/locations/europe-west1/reasoningEngines/\d+", parent):
        raise RuntimeError("La memoria personal no está configurada.")
    return f"https://europe-west1-aiplatform.googleapis.com/v1beta1/{parent}/memories:{action}"


def retrieve(owner, query):
    response = _session().post(_url("retrieve"), json={
        "scope": {"user_id": owner.lower()},
    }, timeout=20)
    if not response.ok:
        raise RuntimeError(f"Memory Bank retrieve {response.status_code}: {response.text[:1000]}")
    page = response.json().get("retrievedMemories", [])
    facts = [item.get("memory", {}).get("fact", "") for item in page]
    return [fact[:500] for fact in facts if fact][:8]


def generate(owner, question, answer):
    question, answer = str(question)[:1200], str(answer)[:2400]
    if not question or not answer:
        return
    response = _session().post(_url("generate"), json={
        "scope": {"user_id": owner.lower()},
        "source": {"directContentsSource": {"events": [
            {"content": {"role": "user", "parts": [{"text": question}]}},
            {"content": {"role": "model", "parts": [{"text": answer}]}}
        ]}},
    }, timeout=30)
    if not response.ok:
        raise RuntimeError(f"Memory Bank generate {response.status_code}: {response.text[:1000]}")
