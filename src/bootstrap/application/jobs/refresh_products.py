"""Bring the store products up to date from Open Food Facts' JSON exports.

Without products yet, after a gap the daily changes no longer cover, or with --full, it reads the full export
(more than 13 GB, streamed); otherwise only the daily changes since the last import.
"""

import argparse
import asyncio
import sys

from bootstrap.configuration.settings import ProcessSettings
from bootstrap.container.kitchen_container import KitchenContainer

ROLE: str = "kitchen-atelier-refresh-products"


async def _run(full: bool) -> int:
    container = KitchenContainer(ProcessSettings.for_role(ROLE))
    await container.boot()
    try:
        saved = await container.refresh_product_catalog.handle(full=full)
        container.logging.info(f"Product catalog refresh complete: {saved} saved")
        return 0
    except Exception:
        container.logging.exception("Product catalog refresh failed")
        return 1
    finally:
        await container.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full", action="store_true", help="read the full export, not the daily changes"
    )
    sys.exit(asyncio.run(_run(parser.parse_args().full)))


if __name__ == "__main__":
    main()
