# ==============================================================================
# tests/conftest.py
# ------------------------------------------------------------------------------
# Test DW: a PostgreSQL 18 database named by COTOWN_TEST_DW (a libpq connection
# string). Each test gets it rebuilt with sql/_init.sql (gold and silver) and a
# resource in gold.resource. Without COTOWN_TEST_DW the DW tests are skipped.
#
# Copyright Oimbra Technology 2026
# ==============================================================================

# Standard libraries
import os
from collections.abc import Iterator
from pathlib import Path

# Third-party libraries
import psycopg2
import pytest

# Init script of the DW
INIT_SQL = Path(__file__).resolve().parents[1] / 'sql' / '_init.sql'

# Resource every fact of the tests points to
RESOURCE = 'BLM001.01.01'


# Connection to the test DW, rebuilt from the init script
@pytest.fixture
def dw() -> Iterator[psycopg2.extensions.connection]:
    dsn = os.environ.get('COTOWN_TEST_DW')
    if not dsn:
        pytest.skip('COTOWN_TEST_DW no está definida')
    con = psycopg2.connect(dsn)
    con.autocommit = True

    # Empty DW with gold and silver as the init script creates them
    with con.cursor() as cur:
        cur.execute('DROP SCHEMA IF EXISTS gold CASCADE')
        cur.execute('DROP SCHEMA IF EXISTS silver CASCADE')
        cur.execute('CREATE SCHEMA gold')
        cur.execute(INIT_SQL.read_text(encoding='utf-8'))

        # The resource the facts point to, still loaded into gold directly
        cur.execute('''INSERT INTO gold.owner (id, type, name, "order") VALUES ('O1', 'Owner', 'Vandor', 1)''')
        cur.execute('''INSERT INTO gold.location (id, province, country) VALUES ('Madrid', 'Madrid', 'ES')''')
        cur.execute(
            '''INSERT INTO gold.resource (id, type, owner, location, building, segment)
            VALUES (%s, 'piso', 'O1', 'Madrid', 'BLM001', 'Cotown')''',
            (RESOURCE,),
        )
    yield con
    con.close()
