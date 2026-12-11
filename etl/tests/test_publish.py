# ==============================================================================
# tests/test_publish.py
# ------------------------------------------------------------------------------
# Tests of the publication of silver into gold (ADR 0002, ticket carga-dw 01):
# what gold holds after publishing the steps launched, and what the publication
# reports, against a real PostgreSQL 18 (see conftest.py).
#
# Copyright Oimbra Technology 2026
# ==============================================================================

# Standard libraries
from datetime import date

# Third-party libraries
import psycopg2
import pytest

# Application libraries
from library.business.publish import PublishError, clear_silver, publish
from tests.conftest import RESOURCE

# Columns of a resource_history row, in the order of the helpers below
HISTORY_COLUMNS = ('id', 'date', 'area', 'units', 'rooms', 'beds', 'data_type', 'resource', 'status')


# A resource_history row of the test resource with the given id and beds
def history_row(id_: str, beds: int = 4) -> tuple:
    return (id_, date(2026, 9, 1), 80, 1, 4, beds, 'Real', RESOURCE, 'COSHARING')


# Replace the rows of silver.resource_history
def fill_silver(con: psycopg2.extensions.connection, rows: list[tuple]) -> None:
    with con.cursor() as cur:
        cur.execute('TRUNCATE silver.resource_history')
        for row in rows:
            cur.execute(f'INSERT INTO silver.resource_history ({", ".join(HISTORY_COLUMNS)}) VALUES %s', (row,))


# Rows of gold.resource_history, ordered by id, with the columns of history_row
def gold_rows(con: psycopg2.extensions.connection) -> list[tuple]:
    with con.cursor() as cur:
        cur.execute(f'SELECT {", ".join(HISTORY_COLUMNS)} FROM gold.resource_history ORDER BY id')
        return cur.fetchall()


# The rows of silver appear in gold, and the publication counts them as inserted
def test_publish_inserts_the_rows_of_silver_into_empty_gold(dw):
    fill_silver(dw, [history_row('HIS1'), history_row('HIS2')])

    counts = publish(dw, ['history'])

    assert gold_rows(dw) == [history_row('HIS1'), history_row('HIS2')]
    assert counts == {'resource_history': {'insert': 2, 'update': 0, 'delete': 0}}


# A second publication updates what changed, inserts what is new and deletes what left silver; the rest keeps its ts
def test_publish_applies_changes_and_deletes_and_keeps_unchanged_rows(dw):
    fill_silver(dw, [history_row('HIS1'), history_row('HIS2'), history_row('HIS3')])
    publish(dw, ['history'])
    with dw.cursor() as cur:
        cur.execute('SELECT id, ts FROM gold.resource_history')
        before = dict(cur.fetchall())

    fill_silver(dw, [history_row('HIS1'), history_row('HIS2', beds=6), history_row('HIS4')])
    counts = publish(dw, ['history'])

    assert gold_rows(dw) == [history_row('HIS1'), history_row('HIS2', beds=6), history_row('HIS4')]
    assert counts == {'resource_history': {'insert': 1, 'update': 1, 'delete': 1}}
    with dw.cursor() as cur:
        cur.execute('SELECT id, ts FROM gold.resource_history')
        after = dict(cur.fetchall())
    assert after['HIS1'] == before['HIS1']
    assert after['HIS2'] > before['HIS2']


# Publishing a silver equal to gold writes no row of gold
def test_publish_without_changes_writes_nothing(dw):
    fill_silver(dw, [history_row('HIS1'), history_row('HIS2')])
    publish(dw, ['history'])
    with dw.cursor() as cur:
        cur.execute('SELECT xmin::text FROM gold.resource_history ORDER BY id')
        versions = cur.fetchall()

    counts = publish(dw, ['history'])

    assert counts == {'resource_history': {'insert': 0, 'update': 0, 'delete': 0}}
    with dw.cursor() as cur:
        cur.execute('SELECT xmin::text FROM gold.resource_history ORDER BY id')
        assert cur.fetchall() == versions


# If gold does not end identical to silver, nothing is published and gold keeps the previous load
def test_publish_rolls_back_when_gold_differs_from_silver(dw):
    fill_silver(dw, [history_row('HIS1')])
    publish(dw, ['history'])

    # A test trigger that alters the beds of the rows the merge inserts, so gold cannot match silver
    with dw.cursor() as cur:
        cur.execute(
            '''CREATE FUNCTION gold.spoil() RETURNS trigger LANGUAGE plpgsql AS
            $$ BEGIN NEW.beds = NEW.beds + 1; RETURN NEW; END $$'''
        )
        cur.execute(
            '''CREATE TRIGGER spoil BEFORE INSERT ON gold.resource_history
            FOR EACH ROW EXECUTE FUNCTION gold.spoil()'''
        )
    fill_silver(dw, [history_row('HIS2')])

    with pytest.raises(PublishError):
        publish(dw, ['history'])

    assert gold_rows(dw) == [history_row('HIS1')]
    assert dw.autocommit


# Clearing a step empties its silver tables, so a new load does not add to the previous one; gold is untouched
def test_clear_silver_empties_the_silver_tables_of_the_step(dw):
    fill_silver(dw, [history_row('HIS1')])
    publish(dw, ['history'])

    clear_silver(dw, 'history')

    with dw.cursor() as cur:
        cur.execute('SELECT count(*) FROM silver.resource_history')
        assert cur.fetchone()[0] == 0
    assert gold_rows(dw) == [history_row('HIS1')]


# An empty silver table means a failed extraction: nothing is published and gold keeps the previous load
def test_publish_aborts_when_a_silver_table_is_empty(dw):
    fill_silver(dw, [history_row('HIS1')])
    publish(dw, ['history'])
    fill_silver(dw, [])

    with pytest.raises(PublishError, match='vacía'):
        publish(dw, ['history'])

    assert gold_rows(dw) == [history_row('HIS1')]


# Silver losing more rows than the threshold allows is a partial extraction: nothing is published
def test_publish_aborts_when_silver_drops_more_than_the_threshold(dw):
    fill_silver(dw, [history_row(f'HIS{i}') for i in range(10)])
    publish(dw, ['history'])
    fill_silver(dw, [history_row(f'HIS{i}') for i in range(8)])

    with pytest.raises(PublishError, match='8 filas frente a 10'):
        publish(dw, ['history'], max_drop=0.1, min_drop_rows=0)

    assert len(gold_rows(dw)) == 10


# A drop within the threshold is a legitimate change and is published
def test_publish_accepts_a_drop_within_the_threshold(dw):
    fill_silver(dw, [history_row(f'HIS{i}') for i in range(10)])
    publish(dw, ['history'])
    fill_silver(dw, [history_row(f'HIS{i}') for i in range(9)])

    counts = publish(dw, ['history'], max_drop=0.1)

    assert counts == {'resource_history': {'insert': 0, 'update': 0, 'delete': 1}}


# A key repeated in silver is reported with the key, and nothing is published
def test_publish_aborts_when_a_key_is_repeated_in_silver(dw):
    fill_silver(dw, [history_row('HIS1')])
    publish(dw, ['history'])
    fill_silver(dw, [history_row('HIS1'), history_row('HIS2'), history_row('HIS2', beds=6)])

    with pytest.raises(PublishError, match='1 id repetidos.*HIS2'):
        publish(dw, ['history'])

    assert gold_rows(dw) == [history_row('HIS1')]


# A row without key in silver cannot be matched with gold: nothing is published
def test_publish_aborts_when_a_key_is_null_in_silver(dw):
    fill_silver(dw, [history_row('HIS1')])
    publish(dw, ['history'])
    fill_silver(dw, [history_row('HIS1'), history_row(None)])

    with pytest.raises(PublishError, match='1 id nulos'):
        publish(dw, ['history'])

    assert gold_rows(dw) == [history_row('HIS1')]


# A threshold outside [0, 1) is a configuration error (5 meaning 5 % would disable the check), not a publication
@pytest.mark.parametrize('max_drop', [5, 1, -0.1])
def test_publish_rejects_a_threshold_outside_zero_to_one(dw, max_drop):
    fill_silver(dw, [history_row('HIS1')])

    with pytest.raises(ValueError, match='PUBLISH_MAX_DROP'):
        publish(dw, ['history'], max_drop=max_drop)

    assert gold_rows(dw) == []


# A minimal silver row of each table of the fact steps, with the columns gold requires
FACT_ROWS = {
    'booking': {'id': 1},
    'marketplace': {'id': '1-1', 'booking': 'C1', 'count': 1},
    'income': {
        'id': 'ICRX1',
        'date': date(2026, 9, 1),
        'amount': 500,
        'data_type': 'Real',
        'doc_id': '1',
        'doc_type': 'factura',
        'product': 'Rent',
        'resource': RESOURCE,
        'rate': 500,
    },
    'beds': {
        'id': 'BDR1',
        'date': date(2026, 9, 1),
        'available': 1,
        'convertible': 0,
        'beds': 1,
        'beds_cnv': 0,
        'beds_pot': 0,
        'beds_cap': 0,
        'beds_pre': 0,
        'data_type': 'Real',
        'resource': RESOURCE,
    },
    'occupancy': {
        'id': 'ORE1',
        'date': date(2026, 9, 1),
        'data_type': 'Real',
        'occupied': 30,
        'occupied_t': 30,
        'resource': RESOURCE,
        'sold': 30,
        'sold_t': 30,
    },
}


# Fact steps and their tables
FACT_STEPS = [
    ('booking', ['booking', 'marketplace']),
    ('income', ['income']),
    ('beds', ['beds']),
    ('occupancy', ['occupancy']),
]


# Each fact step publishes its silver tables into gold
@pytest.mark.parametrize(('step', 'tables'), FACT_STEPS)
def test_publish_publishes_the_tables_of_each_fact_step(dw, step, tables):
    with dw.cursor() as cur:
        for table in tables:
            row = FACT_ROWS[table]
            cur.execute(f'INSERT INTO silver.{table} ({", ".join(row)}) VALUES %s', (tuple(row.values()),))

    counts = publish(dw, [step])

    assert counts == {table: {'insert': 1, 'update': 0, 'delete': 0} for table in tables}
    with dw.cursor() as cur:
        for table in tables:
            cur.execute(f'SELECT id FROM gold.{table}')
            assert cur.fetchall() == [(FACT_ROWS[table]['id'],)]


# Publishing a step leaves the gold tables of the other steps as they are, though their silver is empty
@pytest.mark.parametrize(('step', 'tables'), FACT_STEPS)
def test_publish_leaves_the_tables_of_other_steps_untouched(dw, step, tables):
    with dw.cursor() as cur:
        for table, row in FACT_ROWS.items():
            cur.execute(f'INSERT INTO gold.{table} ({", ".join(row)}) VALUES %s', (tuple(row.values()),))
        for table in tables:
            cur.execute(f'TRUNCATE gold.{table}')
            row = {**FACT_ROWS[table], 'id': FACT_ROWS[table]['id'] * 2}
            cur.execute(f'INSERT INTO silver.{table} ({", ".join(row)}) VALUES %s', (tuple(row.values()),))

    counts = publish(dw, [step])

    assert list(counts) == tables
    with dw.cursor() as cur:
        for table, row in FACT_ROWS.items():
            if table not in tables:
                cur.execute(f'SELECT id FROM gold.{table}')
                assert cur.fetchall() == [(row['id'],)]


# Resource added in the tests of the general step
NEW_RESOURCE = 'BLM001.01.02'


# Fill silver with the dimensions of the general step: one row of each, plus the given resources
def fill_silver_dimensions(con: psycopg2.extensions.connection, resources: list[str]) -> None:
    rows = {
        'owner': [{'id': 'O1', 'type': 'Owner', 'name': 'Vandor', 'order': 1}],
        'location': [{'id': 'Madrid', 'province': 'Madrid', 'country': 'ES'}],
        'flat_type': [{'id': 'F1', 'name': 'Piso'}],
        'place_type': [{'id': 'P1', 'group': 'Cosharing', 'name': 'Plaza', 'order': 1}],
        'product': [{'id': 'Rent', 'type': 'Renta'}],
        'building': [{'id': 'BLM001', 'city': 'Madrid', 'name': 'Bravo Murillo'}],
        'building_value': [
            {'id': 'V1', 'building_id': 'BLM001', 'valuation_date': date(2026, 1, 1), 'valuation_type': 'RICS'},
        ],
        'resource': [
            {'id': r, 'type': 'piso', 'owner': 'O1', 'location': 'Madrid', 'building': 'BLM001', 'segment': 'Cotown'}
            for r in resources
        ],
    }
    with con.cursor() as cur:
        for table, table_rows in rows.items():
            cur.execute(f'TRUNCATE silver.{table}')
            for row in table_rows:
                columns = ', '.join(f'"{column}"' for column in row)
                cur.execute(f'INSERT INTO silver.{table} ({columns}) VALUES %s', (tuple(row.values()),))


# Insert a beds row of a resource into a schema, with the given id
def insert_beds(con: psycopg2.extensions.connection, schema: str, id_: str, resource: str) -> None:
    row = {**FACT_ROWS['beds'], 'id': id_, 'resource': resource}
    with con.cursor() as cur:
        cur.execute(f'INSERT INTO {schema}.beds ({", ".join(row)}) VALUES %s', (tuple(row.values()),))


# Ids of a gold table, ordered
def gold_ids(con: psycopg2.extensions.connection, table: str) -> list[str]:
    with con.cursor() as cur:
        cur.execute(f'SELECT id FROM gold.{table} ORDER BY id')
        return [row[0] for row in cur.fetchall()]


# A resource new in Core and its facts are published in the same run
def test_publish_adds_a_new_resource_and_its_facts_in_one_run(dw):
    fill_silver_dimensions(dw, [RESOURCE, NEW_RESOURCE])
    insert_beds(dw, 'silver', 'BDR2', NEW_RESOURCE)

    counts = publish(dw, ['general', 'beds'])

    assert gold_ids(dw, 'resource') == [RESOURCE, NEW_RESOURCE]
    assert gold_ids(dw, 'beds') == ['BDR2']
    assert counts['resource'] == {'insert': 1, 'update': 1, 'delete': 0}


# A resource removed from Core leaves gold after its facts, in the same run
def test_publish_deletes_a_removed_resource_after_its_facts(dw):
    fill_silver_dimensions(dw, [RESOURCE, NEW_RESOURCE])
    insert_beds(dw, 'silver', 'BDR1', RESOURCE)
    insert_beds(dw, 'silver', 'BDR2', NEW_RESOURCE)
    publish(dw, ['general', 'beds'])

    fill_silver_dimensions(dw, [RESOURCE])
    with dw.cursor() as cur:
        cur.execute("DELETE FROM silver.beds WHERE id = 'BDR2'")
    counts = publish(dw, ['general', 'beds'], max_drop=0.5)

    assert gold_ids(dw, 'resource') == [RESOURCE]
    assert gold_ids(dw, 'beds') == ['BDR1']
    assert counts['resource']['delete'] == 1
    assert counts['beds']['delete'] == 1


# A fact pointing to a resource that is not in the published resources is an orphan: nothing is published
def test_publish_aborts_when_a_fact_points_to_a_resource_not_in_silver(dw):
    fill_silver_dimensions(dw, [RESOURCE])
    insert_beds(dw, 'silver', 'BDR1', 'GHOST.01')

    with pytest.raises(PublishError, match='GHOST.01'):
        publish(dw, ['general', 'beds'])

    assert gold_ids(dw, 'beds') == []


# Without the general step, the facts are checked against the resources of gold
def test_publish_aborts_when_a_fact_points_to_a_resource_not_in_gold(dw):
    insert_beds(dw, 'silver', 'BDR1', 'GHOST.01')

    with pytest.raises(PublishError, match='GHOST.01'):
        publish(dw, ['beds'])

    assert gold_ids(dw, 'beds') == []


# The general step alone cannot remove a resource that still has facts in gold: they would be orphans
def test_publish_aborts_when_general_alone_removes_a_resource_with_facts(dw):
    fill_silver_dimensions(dw, [RESOURCE, NEW_RESOURCE])
    insert_beds(dw, 'silver', 'BDR2', NEW_RESOURCE)
    publish(dw, ['general', 'beds'])

    fill_silver_dimensions(dw, [RESOURCE])
    with pytest.raises(PublishError, match=f'{NEW_RESOURCE}.*lanza también el paso beds'):
        publish(dw, ['general'], max_drop=0.5)

    assert gold_ids(dw, 'resource') == [RESOURCE, NEW_RESOURCE]
    assert gold_ids(dw, 'beds') == ['BDR2']


# Losing a few rows is not a partial extraction, however small the table: the drop counts beyond a minimum of rows
def test_publish_accepts_a_drop_of_few_rows_beyond_the_threshold(dw):
    fill_silver(dw, [history_row(f'HIS{i}') for i in range(10)])
    publish(dw, ['history'])
    fill_silver(dw, [history_row(f'HIS{i}') for i in range(8)])

    counts = publish(dw, ['history'], max_drop=0.1, min_drop_rows=2)

    assert counts == {'resource_history': {'insert': 0, 'update': 0, 'delete': 2}}
