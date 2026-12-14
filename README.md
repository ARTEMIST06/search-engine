# MiniSearch — a small search engine

A working search engine built from scratch in pure Python (standard
library only, no dependencies): a polite, strictly-limited web crawler,
an inverted index, BM25 ranking, a CLI, and a small HTTP JSON API. It
also ships with a bundled sample corpus so the whole pipeline runs and
is tested **offline**, with no internet needed.

```
$ python main.py index-sample
Indexed 8 document(s), 312 unique term(s) -> index.json

$ python main.py search "bm25 ranking"
1. How Search Engines Rank Results  (score 3.995)
   sample://how-search-engines-rank.txt
   …At query time the ranking function scores only documents that
    contain a query term. BM25 is a classic ranking function…
```

## Quick start

Requires Python 3.10+.

```bash
# Offline mode: index the bundled sample documents, then search
python main.py index-sample
python main.py search "python programming"
python main.py search "ocean currents" --limit 3

# Index your own documents (every .txt file; first line = title)
python main.py index-dir path/to/text-files

# Crawl a real website (same-domain, capped, robots.txt respected)
python main.py crawl https://example.com --max-pages 20 --max-depth 2
python main.py search "your query"

# HTTP API + search page
python main.py serve --port 8000
#   http://127.0.0.1:8000/                 search form
#   http://127.0.0.1:8000/search?q=python  JSON results
#   http://127.0.0.1:8000/health           JSON status

# Tests (29 tests, standard-library unittest, no network)
python -m unittest discover -s tests -v
```

Indexing commands write `index.json` (override with `--index path`);
`search` and `serve` read it. If no index file exists they fall back to
the sample corpus, so search works out of the box.

## Architecture

```
seed URL ──▶ Crawler ──▶ pages ──┐
                                 ├──▶ Tokenizer ──▶ Inverted index ──▶ index.json
.txt files ─▶ Corpus loader ─────┘        │                    │
                                          │                    ▼
query ─────────────────────────────▶ Tokenizer ──▶ BM25 scoring ──▶ ranked results
                                                              (CLI / HTTP API)
```

| File | Role |
|---|---|
| `search_engine/crawler.py` | Breadth-first crawler with hard limits, robots.txt handling, HTML title/text/link extraction (`html.parser`, script/style skipped). Fetcher and robots check are injectable, so tests crawl a fake site offline. |
| `search_engine/tokenizer.py` | Lowercase → alphanumeric tokens → stopword removal. The *same* tokenizer runs on documents and queries, which is what makes terms match. |
| `search_engine/index.py` | The inverted index (term → {doc_id: term frequency}), document lengths, BM25 scoring, snippet generation, JSON save/load. |
| `search_engine/corpus.py` | Loads `.txt` documents (bundled sample corpus or any directory). |
| `search_engine/server.py` | HTTP API/search page on `http.server.ThreadingHTTPServer` — no web framework needed. |
| `search_engine/cli.py` | `index-sample` / `index-dir` / `crawl` / `search` / `serve` subcommands. |
| `sample_corpus/` | 8 short original documents (programming, ranking, crawling, ML, cooking, telescopes, cricket, ocean currents). |
| `tests/` | 29 `unittest` tests: tokenizer, indexing, BM25 ordering, crawler limits, HTTP API, CLI. |

### How it works

**Inverted index.** Instead of scanning every document per query, the
index maps each term to a *postings list* of the documents containing
it, with the term's frequency in each:

```
postings["python"] = {doc_3: 5, doc_7: 1}
postings["bm25"]   = {doc_1: 2}
```

A query only scores documents appearing in its terms' postings lists.
Document lengths (in tokens) and the corpus average length are stored
alongside, because BM25 needs them. Title terms are indexed twice — a
title match is a strong relevance signal.

**BM25 ranking.** Each query term contributes to a document's score:

```
score += idf(term) · (tf · (k1 + 1)) / (tf + k1 · (1 − b + b · dl/avgdl))
```

- `tf` — how often the term appears in the document. The fraction makes
  repeats help with *diminishing returns* (the 10th mention adds far
  less than the 2nd), controlled by `k1 = 1.5`.
- `idf` — inverse document frequency, `ln(1 + (N − df + 0.5)/(df + 0.5))`.
  Rare terms (high idf) outweigh common ones; a term in every document
  contributes almost nothing.
- `dl/avgdl` — length normalisation with `b = 0.75`: a long document
  mentioning a term once is weaker evidence than a short, focused
  document mentioning it once.

These are the standard default constants (the same defaults Lucene
uses). The tests verify each effect in isolation: higher tf wins,
shorter focused documents beat padded ones at equal tf, and a rare term
outweighs repeated common terms.

**Crawler.** Breadth-first from the seed URL (pages nearest the seed are
fetched first, so hitting the page cap still yields the most relevant
part of a site). URLs are normalised (fragments stripped, host
lowercased) and deduplicated in a visited set. Links are extracted with
`html.parser`; script/style content is excluded from the indexed text.

### Crawler politeness and limits (honest version)

- **Hard caps:** `--max-pages` (default 20) and `--max-depth` (default
  2). A crawl always terminates.
- **Same-domain only** by default — one seed cannot wander the web.
- **robots.txt is honoured** via `urllib.robotparser`, cached per
  domain. If robots.txt itself is unreachable it is treated as "no
  restrictions stated" (standard practice), but every other limit
  still applies.
- **Delay between requests** (default 1s), a 10s per-request timeout, a
  1 MB response-size cap, HTML content-type only, and an identifying
  `User-Agent: MiniSearchBot/1.0`.
- What it does **not** do: no JavaScript rendering (JS-built pages
  yield little text), no handling of `Crawl-delay` directives beyond
  the fixed delay, no per-host concurrency (it is single-threaded and
  sequential — slow, but gentle), and no retry/backoff on errors
  (failed pages are skipped).

## Tests

```bash
python -m unittest discover -s tests -v   # Ran 29 tests — OK
```

- `tests/test_tokenizer.py` — lowercasing, punctuation, stopwords,
  numbers, empty input.
- `tests/test_index_bm25.py` — postings/term frequencies (including the
  title double-count), document lengths, idf ordering, BM25 ranking
  order (relevance, tf saturation direction, length normalisation,
  rare-vs-common terms), no-match/empty queries, save/load round-trip,
  sample-corpus top hits.
- `tests/test_crawler.py` — offline crawl of a fake 5-page site:
  same-domain restriction, dedupe (including fragment duplicates),
  max-pages, max-depth, robots-disallowed skipping, cross-domain
  opt-in, script-content exclusion, URL normalisation.
- `tests/test_server_and_cli.py` — real HTTP requests against the API
  on an ephemeral port (`/health`, `/search`, 404) and an end-to-end
  CLI index-then-search run.

## Honest limitations

- **In-memory, single-machine index** persisted as one JSON file — fine
  for thousands of documents, not a distributed system like
  Elasticsearch. No incremental updates: re-indexing rebuilds from
  scratch, and there is no document deletion.
- **No stemming or synonyms** — `run` and `running` are different
  terms; no phrase queries, boolean operators, or fielded search
  (`title:python`). Queries are a bag of terms scored by BM25.
- **English-oriented tokenizer** — alphanumeric ASCII tokens and an
  English stopword list; accented/non-Latin text is not handled well.
- **No link analysis** (PageRank-style authority), freshness, or
  personalisation signals — ranking is text relevance only.
- **Demo HTTP server** — stdlib `http.server`, no TLS/auth/rate
  limiting. Fine locally; not production hosting.
- Crawler limits are listed above; in particular it cannot render
  JavaScript and crawls one page at a time.
