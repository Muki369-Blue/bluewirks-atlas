import pathlib
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas import Atlas, AtlasConfig, NotFound, ValidationError  # noqa: E402


class DummyEmbedder:
    def embed(self, text: str) -> list[float]:
        vec = [0.0] * 768
        if "alpha" in text:
            vec[0] = 1.0
        else:
            vec[1] = 1.0
        return vec


def one_hot(index: int) -> list[float]:
    vec = [0.0] * 768
    vec[index] = 1.0
    return vec


def make_input(
    content_raw: str,
    content_norm: str,
    embedding_vector: list[float],
    tags: list[str] | None = None,
    confidence: float = 0.9,
    modality: str = "text",
    mem_type: str = "analysis",
    domain: str | None = "scribe",
) -> dict:
    payload = {
        "type": mem_type,
        "modality": modality,
        "content": {"raw": content_raw, "normalized": content_norm},
        "embedding": {
            "vector": embedding_vector,
            "model": "test-embedder",
            "dimension": 768,
        },
        "metadata": {
            "domain": domain,
            "tags": tags,
            "related_ids": [],
        },
        "provenance": {
            "source": "human",
            "actor_id": "tester",
            "confidence": confidence,
            "rationale": "unit test",
        },
        "temporal": {"updated_at": None, "valid_from": None, "valid_to": None},
        "tombstoned": False,
    }
    if tags is None:
        payload["metadata"]["tags"] = None
    return payload


class AtlasTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = str(pathlib.Path(self.tmpdir.name) / "atlas.db")
        self.atlas = Atlas(AtlasConfig(db_path=self.db_path), DummyEmbedder())

    def tearDown(self) -> None:
        self.atlas.close()
        self.tmpdir.cleanup()

    def test_write_and_get_memory(self) -> None:
        payload = make_input("raw", "alpha beta", one_hot(0))
        result = self.atlas.write_memory(payload)
        self.assertIn("id", result)
        self.assertEqual(result["version"], 1)
        memory = self.atlas.get_memory(result["id"])
        self.assertEqual(memory.id, result["id"])
        self.assertEqual(memory.version, 1)
        self.assertEqual(memory.content.raw, "raw")
        self.assertEqual(memory.content.normalized, "alpha beta")
        self.assertEqual(memory.embedding.dimension, 768)

    def test_versioning_updates_previous_updated_at(self) -> None:
        payload = make_input("raw1", "alpha beta", one_hot(0))
        result = self.atlas.write_memory(payload)
        time.sleep(1)
        payload_v2 = make_input("raw2", "alpha beta", one_hot(1))
        result_v2 = self.atlas.write_memory(payload_v2, for_id=result["id"])
        self.assertEqual(result_v2["version"], 2)
        v1 = self.atlas.get_memory(result["id"], version=1)
        self.assertIsNotNone(v1.temporal.updated_at)

    def test_reject_write_to_tombstoned(self) -> None:
        payload = make_input("raw", "alpha beta", one_hot(0))
        result = self.atlas.write_memory(payload)
        self.atlas.tombstone_memory(result["id"], "test")
        with self.assertRaises(ValidationError):
            self.atlas.write_memory(payload, for_id=result["id"])

    def test_tombstone_excludes_get_and_query(self) -> None:
        payload = make_input("raw", "alpha beta", one_hot(0))
        result = self.atlas.write_memory(payload)
        self.atlas.tombstone_memory(result["id"], "test")
        with self.assertRaises(NotFound):
            self.atlas.get_memory(result["id"])
        query = {
            "query_text": "alpha",
            "top_k": 10,
        }
        response = self.atlas.query_memory(query)
        self.assertEqual(len(response["results"]), 0)
        response_inc = self.atlas.query_memory({
            "query_text": "alpha",
            "top_k": 10,
            "include_tombstoned": True,
        })
        self.assertEqual(len(response_inc["results"]), 1)
        self.assertTrue(response_inc["results"][0].tombstoned)

    def test_query_filters_and_tags(self) -> None:
        payload_a = make_input(
            "raw", "alpha beta", one_hot(0), tags=["atlas", "bluewirks"], confidence=0.9
        )
        payload_b = make_input(
            "raw", "alpha beta", one_hot(1), tags=["atlas"], confidence=0.4
        )
        self.atlas.write_memory(payload_a)
        self.atlas.write_memory(payload_b)
        response = self.atlas.query_memory({
            "query_text": "alpha",
            "filters": {"tags_all": ["atlas", "bluewirks"], "min_confidence": 0.6},
        })
        self.assertEqual(len(response["results"]), 1)

    def test_query_fallback_when_fts_empty(self) -> None:
        payload = make_input("raw", "alpha beta", one_hot(0))
        self.atlas.write_memory(payload)
        response = self.atlas.query_memory({"query_text": "zzzz", "top_k": 1})
        self.assertEqual(len(response["results"]), 1)

    def test_query_latest_only(self) -> None:
        payload_v1 = make_input("raw1", "alpha beta", one_hot(0))
        result = self.atlas.write_memory(payload_v1)
        payload_v2 = make_input("raw2", "alpha beta", one_hot(1))
        self.atlas.write_memory(payload_v2, for_id=result["id"])
        response = self.atlas.query_memory({"query_text": "alpha", "top_k": 10})
        self.assertEqual(len(response["results"]), 1)
        self.assertEqual(response["results"][0].id, result["id"])
        self.assertEqual(response["results"][0].version, 2)

    def test_query_malformed_fts_fallback(self) -> None:
        payload = make_input("raw", "alpha beta", one_hot(0))
        self.atlas.write_memory(payload)
        response = self.atlas.query_memory({"query_text": "\"alpha", "top_k": 10})
        self.assertEqual(len(response["results"]), 1)

    def test_cursor_pagination_recency(self) -> None:
        payload1 = make_input("raw1", "alpha beta", one_hot(0))
        payload2 = make_input("raw2", "alpha beta", one_hot(1))
        self.atlas.write_memory(payload1)
        time.sleep(1)
        self.atlas.write_memory(payload2)
        first = self.atlas.query_memory({"query_text": "alpha", "top_k": 1, "order": "recency"})
        self.assertEqual(len(first["results"]), 1)
        self.assertIn("next_cursor", first)
        second = self.atlas.query_memory({
            "query_text": "alpha",
            "top_k": 1,
            "order": "recency",
            "cursor": first["next_cursor"],
        })
        self.assertEqual(len(second["results"]), 1)
        self.assertNotEqual(first["results"][0].id, second["results"][0].id)

    def test_query_result_page_has_no_duplicate_ids(self) -> None:
        # Create multiple versions for the same logical id plus a second record
        r1 = self.atlas.write_memory(make_input("raw1", "alpha beta", one_hot(0)))
        self.atlas.write_memory(make_input("raw1v2", "alpha beta", one_hot(0)), for_id=r1["id"])

        self.atlas.write_memory(make_input("raw2", "alpha beta", one_hot(0)))

        resp = self.atlas.query_memory({"query_text": "alpha", "top_k": 10})
        ids = [m.id for m in resp["results"]]
        self.assertEqual(len(ids), len(set(ids)), f"Duplicate ids returned in one page: {ids}")


if __name__ == "__main__":
    unittest.main()
