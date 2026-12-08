"""Load simulated depot inventory and field officers."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from services.resource_service.app.models import FieldOfficer, InventoryItem

logger = logging.getLogger(__name__)


def seed_resources(session: Session, seed_file: str) -> int:
    path = Path(seed_file)
    if not path.is_file():
        logger.warning("Seed file %s not found; skipping seed.", seed_file)
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    inserted = 0
    for item in data.get("inventory", []):
        if session.get(InventoryItem, item["resource_id"]) is None:
            treats = item.pop("treats", [])
            session.add(InventoryItem(treats_json=json.dumps(treats), is_simulated=True, **item))
            inserted += 1
    for officer in data.get("officers", []):
        if session.get(FieldOfficer, officer["officer_id"]) is None:
            session.add(FieldOfficer(is_simulated=True, **officer))
            inserted += 1
    session.commit()
    if inserted:
        logger.info("Seeded %d simulated resource record(s) from %s", inserted, seed_file)
    return inserted
