"""Run with python -m market_memory."""
import argparse
from pathlib import Path

from .app import Snapshot, server
from .edgar import DEMO, decode, fetch, verify_demo


def main():
    parser = argparse.ArgumentParser(description="Audit SEC facts in a local browser.")
    parser.add_argument("--port", type=int, default=8765)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--fetch", nargs=2, metavar=("CIK", "TAG"),
                        help="Request one US-GAAP concept from EDGAR.")
    source.add_argument("--input", type=Path, help="Load SEC Company Concept JSON or an array of responses.")
    source.add_argument("--verify-demo", action="store_true", help="Recheck the fixture against EDGAR and exit.")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535.")
    try:
        if args.verify_demo:
            return verify_demo()
        if args.fetch:
            docs = [fetch(*args.fetch)]
        else:
            docs = decode((args.input or DEMO).read_bytes())
            if not isinstance(docs, list):
                docs = [docs]
        snapshot = Snapshot(docs, demo=not (args.input or args.fetch))
        with server(snapshot, args.port) as httpd:
            print(f"Market Memory  http://127.0.0.1:{httpd.server_port}/  ·  Ctrl+C to stop", flush=True)
            httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.error(f"Cannot open the snapshot or server. {exc}")


if __name__ == "__main__":
    main()
