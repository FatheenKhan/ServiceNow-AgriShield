"""Load simulated demonstration drones into an empty database.

Only drones that are not yet registered are inserted, so runtime state
(battery, availability) is never overwritten on restart.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from services.drone_service.app.models import Drone

logger = logging.getLogger(__name__)


def seed_drones(session: Session, seed_file: str) -> int:
    path = Path(seed_file)
    if not path.is_file():
        logger.warning("Seed file %s not found; skipping seed.", seed_file)
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    inserted = 0
    for item in data.get("drones", []):
        if session.get(Drone, item["drone_id"]) is None:
            session.add(Drone(is_simulated=True, **item))
            inserted += 1
    session.commit()
    if inserted:
        logger.info("Seeded %d simulated drone(s) from %s", inserted, seed_file)
    return inserted
