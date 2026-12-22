"""Minimal command-line entry point."""

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="ai-broker")
    parser.add_argument("command", nargs="?", choices=["status"], default="status")
    args = parser.parse_args()
    if args.command == "status":
        print("AI Broker scaffold installed; trading workflows are not implemented.")
        print("Mode: research only; live trading disabled.")


if __name__ == "__main__":
    main()
