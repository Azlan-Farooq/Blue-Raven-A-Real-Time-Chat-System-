"""Trusted DB operator only; explicit retry of terminal failed delivery with same logical ID."""

import argparse
from uuid import UUID, uuid4

from sqlalchemy import text

from app.db.session import engine


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("job_id", type=UUID)
    parser.add_argument("--accept-duplicate-risk", action="store_true", required=True)
    args = parser.parse_args()
    with engine().begin() as conn:
        job = conn.execute(
            text(
                "UPDATE notification_job SET state='pending',attempt_count=0,next_attempt=now() WHERE job_id=:id AND state='failed' RETURNING job_id"
            ),
            {"id": args.job_id},
        ).scalar_one_or_none()
        if not job:
            raise SystemExit("No matching failed job")
        conn.execute(
            text(
                "INSERT INTO notification_attempt(attempt_id,job_id,outcome) VALUES(:id,:job,'operator_retry')"
            ),
            {"id": uuid4(), "job": job},
        )
    print("Retry scheduled; eligibility will be rechecked.")


if __name__ == "__main__":
    main()
