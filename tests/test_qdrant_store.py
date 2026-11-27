from unittest.mock import MagicMock, patch

from ai_wb.memory.qdrant_store import search_similar


def test_search_similar_uses_query_points_when_search_missing():
    client = MagicMock(spec=["query_points", "get_collections"])
    client.get_collections.return_value = MagicMock(collections=[])
    point = MagicMock(score=0.9, payload={"source_type": "incident", "source_id": 1, "snippet": "x"})
    client.query_points.return_value = MagicMock(points=[point])

    with patch("ai_wb.memory.qdrant_store._get_client", return_value=client), patch(
        "ai_wb.memory.qdrant_store.ensure_collection", return_value=True
    ), patch("ai_wb.memory.qdrant_store.get_policy") as gp, patch(
        "ai_wb.memory.qdrant_store.embed_texts", return_value=[[0.1, 0.2]]
    ), patch("ai_wb.memory.qdrant_store.get_settings") as gs:
        gp.return_value.memory.enabled = True
        gs.return_value.qdrant_collection = "test"
        hits = search_similar("query", limit=3, min_score=0.5)

    client.query_points.assert_called_once()
    assert hits[0]["source_id"] == 1
