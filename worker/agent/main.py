# Worker entry point
import argparse
import asyncio
import logging
import signal

from agent.connection import WorkerConnection


def main() -> None:
    parser = argparse.ArgumentParser(description="Fast DDF Worker Agent")
    parser.add_argument(
        "--master",
        default="ws://localhost:8000",
        help="Master server base URL, e.g. ws://localhost:8000 (default: ws://localhost:8000)",
    )
    parser.add_argument(
        "--name",
        default=None,
        help="Worker name/ID (default: auto-generated UUID)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Log level (default: INFO)",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    worker = WorkerConnection(master_url=args.master, worker_id=args.name)

    async def run() -> None:
        loop = asyncio.get_event_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, lambda: asyncio.create_task(worker.stop()))
            except NotImplementedError:
                # Windows doesn't support add_signal_handler
                pass

        await worker.run()

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        # On Windows, Ctrl+C raises KeyboardInterrupt instead of SIGINT.
        # Ensure graceful shutdown by running stop in a fresh loop.
        logging.info("Worker shutting down (KeyboardInterrupt)")
        try:
            asyncio.run(worker.stop())
        except Exception:
            pass


if __name__ == "__main__":
    main()
