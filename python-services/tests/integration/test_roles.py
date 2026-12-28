import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

pytestmark = pytest.mark.integration


def test_role_isolation(db):
    with db.connect() as conn:
        assert (
            conn.execute(text("SELECT has_schema_privilege(current_user,'public','CREATE')")).scalar_one()
            is False
        )
        assert (
            conn.execute(
                text("SELECT has_table_privilege(current_user,'webhook_config','UPDATE')")
            ).scalar_one()
            is False
        )
        assert (
            conn.execute(
                text("SELECT has_table_privilege(current_user,'alembic_version','UPDATE')")
            ).scalar_one()
            is False
        )
        assert (
            conn.execute(
                text("SELECT has_database_privilege(current_user,'br_core_isolation_fixture','CONNECT')")
            ).scalar_one()
            is False
        )
    url = os.environ["BR_TEST_DATABASE_URL"].rsplit("/", 1)[0] + "/br_core_isolation_fixture"
    forbidden = create_engine(url)
    try:
        with pytest.raises(DBAPIError):
            forbidden.connect()
    finally:
        forbidden.dispose()
