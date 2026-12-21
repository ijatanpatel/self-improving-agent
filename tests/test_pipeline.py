from support_bot import pipeline
from support_bot.knowledge_base import Chunk
from support_bot.pipeline import ModelAnswer


def chunk(chunk_id="integrations#1"):
    return Chunk(chunk_id, "Integrations > Available integrations", "Orbitask connects to Slack.")


def test_answer_abstains_when_answered_reply_has_no_valid_citations(monkeypatch):
    retrieved = chunk()

    monkeypatch.setattr(pipeline, "rewrite_query", lambda question: question)
    monkeypatch.setattr(pipeline, "retrieve", lambda query: [(retrieved, 0.9)])
    monkeypatch.setattr(
        pipeline,
        "generate_answer",
        lambda question, hits: ModelAnswer(
            answer="Orbitask has a native Jira integration.",
            confidence="high",
            cited_chunk_ids=["not-retrieved#1"],
            answered=True,
        ),
    )

    reply = pipeline.answer("Does Orbitask integrate with Jira?")

    assert reply.text == "The help center does not contain that information."
    assert reply.confidence == "low"
    assert reply.citations == []
    assert not reply.answered


def test_answer_preserves_answer_with_valid_retrieved_citation(monkeypatch):
    retrieved = chunk()

    monkeypatch.setattr(pipeline, "rewrite_query", lambda question: question)
    monkeypatch.setattr(pipeline, "retrieve", lambda query: [(retrieved, 0.9)])
    monkeypatch.setattr(
        pipeline,
        "generate_answer",
        lambda question, hits: ModelAnswer(
            answer="Orbitask connects to Slack.",
            confidence="high",
            cited_chunk_ids=[retrieved.id],
            answered=True,
        ),
    )

    reply = pipeline.answer("Does Orbitask integrate with Slack?")

    assert reply.text == "Orbitask connects to Slack."
    assert reply.confidence == "high"
    assert reply.citations == [retrieved.id]
    assert reply.answered


def test_system_prompt_requires_grounded_answers_and_abstention():
    assert "fill the gaps" not in pipeline.SYSTEM_PROMPT
    assert "general knowledge" in pipeline.SYSTEM_PROMPT
    assert "Do not use general knowledge" in pipeline.SYSTEM_PROMPT
    assert "directly supported by the help-center excerpts" in pipeline.SYSTEM_PROMPT
    assert "set answered=false" in pipeline.SYSTEM_PROMPT
    assert "cited_chunk_ids contains at least one id" in pipeline.SYSTEM_PROMPT
