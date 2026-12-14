"""Command-line interface.

    python main.py index-sample                 # index bundled sample docs
    python main.py index-dir path/to/txt-files  # index your own .txt files
    python main.py crawl https://example.com --max-pages 20 --max-depth 2
    python main.py search "bm25 ranking"
    python main.py serve --port 8000

Indexing commands write ``index.json`` (override with ``--index``);
``search``/``serve`` read it. If no index file exists, ``search`` and
``serve`` fall back to the bundled sample corpus so the project works
out of the box, offline.
"""

import argparse
import os
import sys

from .corpus import SAMPLE_CORPUS_DIR, build_sample_index, load_directory
from .crawler import crawl
from .index import InvertedIndex
from .server import serve

DEFAULT_INDEX = "index.json"


def _load_or_sample(path: str) -> InvertedIndex:
    if os.path.exists(path):
        return InvertedIndex.load(path)
    print(f"(no {path} found — using bundled sample corpus)", file=sys.stderr)
    return build_sample_index()


def _save(index: InvertedIndex, path: str) -> None:
    index.save(path)
    print(f"Indexed {index.num_docs} document(s), "
          f"{len(index.postings)} unique term(s) -> {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="minisearch", description="A small search engine with BM25 ranking.")
    parser.add_argument("--index", default=DEFAULT_INDEX,
                        help=f"index file path (default: {DEFAULT_INDEX})")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("index-sample", help="index the bundled sample corpus")

    p_dir = sub.add_parser("index-dir", help="index .txt files in a directory")
    p_dir.add_argument("directory")

    p_crawl = sub.add_parser("crawl", help="crawl a website (same-domain, limited)")
    p_crawl.add_argument("url")
    p_crawl.add_argument("--max-pages", type=int, default=20)
    p_crawl.add_argument("--max-depth", type=int, default=2)
    p_crawl.add_argument("--delay", type=float, default=1.0,
                         help="seconds between requests (politeness)")

    p_search = sub.add_parser("search", help="search the index")
    p_search.add_argument("query")
    p_search.add_argument("--limit", type=int, default=10)

    p_serve = sub.add_parser("serve", help="serve the HTTP API / search page")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)

    args = parser.parse_args(argv)

    if args.command == "index-sample":
        index = InvertedIndex()
        load_directory(index, SAMPLE_CORPUS_DIR)
        _save(index, args.index)
    elif args.command == "index-dir":
        if not os.path.isdir(args.directory):
            print(f"error: not a directory: {args.directory}", file=sys.stderr)
            return 2
        index = InvertedIndex()
        load_directory(index, args.directory)
        _save(index, args.index)
    elif args.command == "crawl":
        try:
            pages = crawl(args.url, max_pages=args.max_pages,
                          max_depth=args.max_depth, delay=args.delay)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        index = InvertedIndex()
        for page in pages:
            index.add_document(url=page.url, title=page.title, text=page.text)
            print(f"  crawled {page.url}")
        _save(index, args.index)
    elif args.command == "search":
        index = _load_or_sample(args.index)
        results = index.search(args.query, limit=args.limit)
        if not results:
            print(f"No results for {args.query!r}.")
            return 0
        for rank, result in enumerate(results, 1):
            print(f"{rank}. {result.document.title}  "
                  f"(score {result.score:.3f})")
            print(f"   {result.document.url}")
            print(f"   {result.snippet}")
    elif args.command == "serve":
        serve(_load_or_sample(args.index), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
