# ==============================================================================
# tests/test_load.py
# ------------------------------------------------------------------------------
# Tests of the load of a query into silver (ticket carga-dw 02): load() says
# whether it went well, so a failed step is not published. The query is a CSV
# in a temporary csv/ folder; silver is the test DW (see conftest.py).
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

# Application libraries
from library.business.load import load
from library.services.dbclient import DBClient
from tests.conftest import RESOURCE

# Header of a history CSV, as history() writes it
HEADER = 'id,data_type,resource,date,status,area,area_woc,units,rooms,beds,val_current,val_residential,val_cosharing'


# DBClient of the test DW, as the ETL uses it for the destination
@pytest.fixture
def destination(dw: psycopg2.extensions.connection) -> Iterator[DBClient]:
    params = psycopg2.extensions.parse_dsn(os.environ['COTOWN_TEST_DW'])
    client = DBClient(
        host=params.get('host', 'localhost'),
        port=params.get('port', 5432),
        dbname=params['dbname'],
        user=params['user'],
        password=params.get('password'),
    )
    client.connect()
    yield client
    client.disconnect()


# Write csv/<query>.csv in a temporary working folder with the given beds per row, of the given resources
def write_history_csv(folder: Path, query: str, beds: list[str], resources: list[str] | None = None) -> None:
    (folder / 'csv').mkdir(exist_ok=True)
    resources = resources or [RESOURCE] * len(beds)
    lines = [
        f'HIS{i},Real,{resource},2026-09-01,COSHARING,80,70,1,4,{b},0,0,0'
        for i, (b, resource) in enumerate(zip(beds, resources, strict=True))
    ]
    (folder / 'csv' / f'{query}.csv').write_text('\n'.join([HEADER, *lines]) + '\n', encoding='utf-8')


# Ids loaded into silver.resource_history
def silver_ids(con: psycopg2.extensions.connection) -> list[str]:
    with con.cursor() as cur:
        cur.execute('SELECT id FROM silver.resource_history ORDER BY id')
        return [row[0] for row in cur.fetchall()]


# A query whose rows all enter silver is a good load
def test_load_reports_success_when_every_row_enters_silver(dw, destination, tmp_path, monkeypatch):
    write_history_csv(tmp_path, 'history_real', ['4', '2'])
    monkeypatch.chdir(tmp_path)

    is_ok = load(None, destination, 'resource_history', 'history_real', 'silver')

    assert is_ok is True
    assert silver_ids(dw) == ['HIS0', 'HIS1']


# A query that cannot be read is a failed load
def test_load_reports_failure_when_the_query_cannot_be_read(dw, destination, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    is_ok = load(None, destination, 'resource_history', 'history_real', 'silver')

    assert is_ok is False


# A row that does not enter silver is logged and makes the load fail, though the good rows are loaded
def test_load_reports_failure_when_a_row_is_skipped(dw, destination, tmp_path, monkeypatch):
    write_history_csv(tmp_path, 'history_real', ['4', 'cuatro', '2'])
    monkeypatch.chdir(tmp_path)

    is_ok = load(None, destination, 'resource_history', 'history_real', 'silver')

    assert is_ok is False
    assert silver_ids(dw) == ['HIS0', 'HIS2']


# Loading only known resources drops, and logs, the rows of resources that are not in gold.resource
def test_load_of_known_resources_drops_rows_of_unknown_resources(dw, destination, tmp_path, monkeypatch, caplog):
    write_history_csv(tmp_path, 'history_real', ['4', '2', '1'], [RESOURCE, 'OLD.01', RESOURCE])
    monkeypatch.chdir(tmp_path)

    is_ok = load(None, destination, 'resource_history', 'history_real', 'silver', resources_schema='gold')

    assert is_ok is True
    assert silver_ids(dw) == ['HIS0', 'HIS2']
    assert 'OLD.01' in caplog.text
