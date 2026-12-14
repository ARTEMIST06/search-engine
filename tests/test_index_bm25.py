import os
import tempfile
import unittest

from search_engine.corpus import build_sample_index
from search_engine.index import InvertedIndex


def small_index():
    index = InvertedIndex()
    index.add_document("a", "Cats", "cats are small furry animals cats sleep")
    index.add_document("b", "Dogs", "dogs are loyal animals dogs bark loudly")
    index.add_document("c", "Birds", "birds fly over mountains and rivers")
    return index


class TestIndexing(unittest.TestCase):
    def test_postings_and_term_frequency(self):
        index = small_index()
        # "cats": title counted twice + twice in body = tf 4 in doc 0 only.
        self.assertEqual(index.postings["cats"], {0: 4})
        self.assertEqual(index.document_frequency("animals"), 2)
        self.assertEqual(index.document_frequency("nonexistent"), 0)

    def test_doc_lengths_and_average(self):
        index = small_index()
        self.assertEqual(index.num_docs, 3)
        self.assertGreater(index.avg_doc_length, 0)
        self.assertEqual(
            index.avg_doc_length,
            sum(index.doc_lengths.values()) / 3)

    def test_idf_rare_term_scores_higher(self):
        index = small_index()
        # "birds" (1 doc) is rarer than "animals" (2 docs).
        self.assertGreater(index.idf("birds"), index.idf("animals"))
        self.assertGreater(index.idf("animals"), 0)


class TestBM25Ranking(unittest.TestCase):
    def test_relevant_document_ranks_first(self):
        index = small_index()
        results = index.search("cats sleep")
        self.assertEqual(results[0].document.url, "a")

    def test_higher_term_frequency_wins(self):
        index = InvertedIndex()
        index.add_document("once", "Doc", "python is a language with many words here")
        index.add_document("thrice", "Doc", "python python python language words")
        results = index.search("python")
        self.assertEqual(results[0].document.url, "thrice")
        self.assertGreater(results[0].score, results[1].score)

    def test_length_normalisation(self):
        # Same single mention of "python", but one doc is padded with
        # unrelated words: the focused short doc must rank higher.
        index = InvertedIndex()
        index.add_document("short", "Doc", "python programming language")
        index.add_document("long", "Doc",
                           "python " + " ".join(f"filler{i}" for i in range(60)))
        results = index.search("python")
        self.assertEqual(results[0].document.url, "short")

    def test_rare_term_outweighs_common_term(self):
        index = InvertedIndex()
        index.add_document("common", "Doc", "the shared shared shared topic")
        index.add_document("rare", "Doc", "shared zebra topic")
        index.add_document("filler", "Doc", "shared shared other words entirely")
        results = index.search("shared zebra")
        self.assertEqual(results[0].document.url, "rare")

    def test_no_match_and_empty_query(self):
        index = small_index()
        self.assertEqual(index.search("quantum"), [])
        self.assertEqual(index.search(""), [])
        self.assertEqual(index.search("the and of"), [])  # all stopwords

    def test_limit_respected(self):
        index = small_index()
        self.assertLessEqual(len(index.search("animals", limit=1)), 1)

    def test_snippet_contains_query_term(self):
        index = small_index()
        result = index.search("furry")[0]
        self.assertIn("furry", result.snippet)


class TestPersistenceAndSampleCorpus(unittest.TestCase):
    def test_save_load_round_trip(self):
        index = small_index()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "index.json")
            index.save(path)
            loaded = InvertedIndex.load(path)
        self.assertEqual(loaded.num_docs, 3)
        self.assertEqual(loaded.postings, index.postings)
        self.assertEqual(loaded.search("cats")[0].document.url, "a")

    def test_sample_corpus_search(self):
        index = build_sample_index()
        self.assertEqual(index.num_docs, 8)
        top = index.search("bm25 ranking inverted index")[0]
        self.assertIn("search-engines-rank", top.document.url)
        top = index.search("pasta sauce cooking water")[0]
        self.assertIn("cooking-pasta", top.document.url)
        top = index.search("python programming language")[0]
        self.assertIn("python-programming", top.document.url)


if __name__ == "__main__":
    unittest.main()
