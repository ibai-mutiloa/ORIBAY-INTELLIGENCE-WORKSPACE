"""User-scoped memory calls to Agent Platform Memory Bank."""
import os


PROJECT = "aad-analitica-oee"


def _client():
    import agentplatform
    parent = os.environ.get("ORIBAY_MEMORY_BANK", "").strip()
    if not parent.startswith("projects/") or "/reasoningEngines/" not in parent:
        raise RuntimeError("La memoria personal no está configurada.")
    return agentplatform.Client(project=PROJECT, location="europe-west1"), parent


def retrieve(owner, query):
    client, parent = _client()
    user_id = owner.strip().lower()
    # Scope matching is exact and case-sensitive; normalize the login email.
    results = client.memory_banks.memories.retrieve(
        name=parent, scope={"user_id": user_id}
    ).page
    facts = []
    for item in results:
        memory = getattr(item, "memory", None)
        scope = getattr(memory, "scope", None)
        if scope is not None and dict(scope).get("user_id") != user_id:
            continue
        facts.append(getattr(memory, "fact", ""))
    return [str(fact)[:500] for fact in facts if fact][:20]


def generate(owner, question, answer):
    question, answer = str(question)[:1200], str(answer)[:2400]
    if not question or not answer:
        return
    client, parent = _client()
    client.memory_banks.memories.generate(
        name=parent,
        scope={"user_id": owner.strip().lower()},
        direct_contents_source={"events": [
            {"content": {"role": "user", "parts": [{"text": question}]}},
            {"content": {"role": "model", "parts": [{"text": answer}]}}
        ]},
    )


def remember_name(owner, name):
    """Store an explicitly confirmed display name as a durable user fact."""
    client, parent = _client()
    fact = f"El usuario se llama {name.strip()} y prefiere que le llamen {name.strip().split()[0]}."
    # This is an explicit memory request, so create the fact directly instead of
    # relying on probabilistic extraction from a conversation transcript.
    client.memory_banks.memories.create(
        name=parent, fact=fact, scope={"user_id": owner.strip().lower()}
    )
