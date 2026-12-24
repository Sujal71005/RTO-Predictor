"""Seller-scoped, dry-run-first customer phone lookup-hash backfill."""
import argparse
from collections import Counter
from typing import Any
from urllib.parse import urlparse

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.customer import Customer
from app.services.phone_lookup import phone_lookup_hash


def validate_database_target(url: str) -> None:
    parsed = urlparse(url.replace("postgresql+psycopg2://", "postgresql://", 1))
    if (parsed.hostname, parsed.port or 5432, parsed.path.lstrip("/")) != ("127.0.0.1", 5432, "rto_predictor"):
        raise RuntimeError("Refusing to run: DATABASE_URL is not the approved local rto_predictor target.")


def inspect_seller(db: Any, seller_id: int) -> dict[str, int]:
    rows = db.query(Customer).filter(Customer.seller_id == seller_id).all()
    existing = sum(row.phone_lookup_hash is not None for row in rows)
    digests = [digest for row in rows if (digest := phone_lookup_hash(row.phone_masked))]
    invalid = len(rows) - len(digests)
    counts = Counter(digests)
    return {
        "total_customers": len(rows),
        "existing_hashes": existing,
        "invalid_or_missing_phones": invalid,
        "valid_unique_phone_hashes": sum(count == 1 for count in counts.values()),
        "duplicate_hashes": sum(count > 1 for count in counts.values()),
        "eligible_for_update": sum(1 for row in rows if row.phone_lookup_hash is None and (digest := phone_lookup_hash(row.phone_masked)) and counts[digest] == 1),
    }


def run_backfill(seller_id: int, apply: bool = False) -> dict[str, int]:
    settings = get_settings()
    validate_database_target(settings.DATABASE_URL)
    db = SessionLocal()
    try:
        stats = inspect_seller(db, seller_id)
        if apply:
            rows = db.query(Customer).filter(Customer.seller_id == seller_id, Customer.phone_lookup_hash.is_(None)).all()
            digests = Counter(phone_lookup_hash(row.phone_masked) for row in rows)
            for row in rows:
                digest = phone_lookup_hash(row.phone_masked)
                if digest and digests[digest] == 1:
                    row.phone_lookup_hash = digest
            db.commit()
        else:
            db.rollback()
        return stats
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Backfill seller customer phone lookup hashes safely.")
    parser.add_argument("--seller-id", type=int, required=True)
    parser.add_argument("--apply", action="store_true", help="Commit eligible hash updates; default is read-only dry-run.")
    args = parser.parse_args(argv)
    stats = run_backfill(args.seller_id, apply=args.apply)
    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"mode={mode} seller_id={args.seller_id} " + " ".join(f"{key}={value}" for key, value in stats.items()))


if __name__ == "__main__":
    main()
