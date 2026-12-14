import unittest

from search_engine.tokenizer import tokenize


class TestTokenizer(unittest.TestCase):
    def test_lowercase_and_punctuation(self):
        self.assertEqual(tokenize("The Quick, brown FOX!"),
                         ["quick", "brown", "fox"])

    def test_stopwords_removed(self):
        self.assertEqual(tokenize("the cat and the hat"), ["cat", "hat"])

    def test_stopwords_kept_when_asked(self):
        self.assertEqual(tokenize("the cat", remove_stopwords=False),
                         ["the", "cat"])

    def test_numbers_kept(self):
        self.assertEqual(tokenize("python 3 released in 2008"),
                         ["python", "3", "released", "2008"])

    def test_empty_and_symbol_only(self):
        self.assertEqual(tokenize(""), [])
        self.assertEqual(tokenize("!!! ???"), [])


if __name__ == "__main__":
    unittest.main()
