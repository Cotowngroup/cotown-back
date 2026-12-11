# ==============================================================================
# library/business/publish.py
# ------------------------------------------------------------------------------
# Publication of silver into gold (ADR 0002). The ETL loads silver whole; at the
# end of a run, publish() merges the silver tables of the steps launched into
# gold in one transaction: inserts, updates (only rows whose hash changed, which
# then take a new ts) and deletes (rows no longer in silver). Before touching
# gold it checks every silver table (not empty, not a drop beyond the threshold
# against gold, ids present and unique) and every foreign key of gold the run
# touches; before committing it checks that each gold table is identical to its
# silver table. A failed check publishes nothing. It goes in three phases so the
# foreign keys hold: dimension inserts and updates, facts whole, dimension
# deletes. The MERGE of each table is built from the catalog of its gold table:
# every column but ts and hash, matched by id.
#
# Copyright Oimbra Technology 2026
# ==============================================================================

# Standard libraries
import logging
from dataclasses import dataclass

# Third-party libraries
from psycopg2 import sql
from psycopg2.extensions import connection, cursor

# Logger
logger = logging.getLogger('COTOWN')

# Columns of gold that are not business columns: they are not in silver
TECHNICAL_COLUMNS = ('ts', 'hash')

# Rows or keys shown in the log when a check fails
SAMPLE_ROWS = 10

# Largest share of its gold rows a silver table may lose before the publication is aborted, by default
MAX_DROP = 0.05

# Rows a silver table may always lose, so a few legitimate deletes in a small dimension do not abort, by default
MIN_DROP_ROWS = 50


# A gold table loaded through silver by a step of the ETL; its gold table has a hash column, so init creates its silver
@dataclass(frozen=True)
class PublishedTable:
    step: str
    name: str
    is_dimension: bool


# Published tables, in the order of publication: dimensions before the tables that reference them
TABLES = (
    PublishedTable(step='general', name='owner', is_dimension=True),
    PublishedTable(step='general', name='location', is_dimension=True),
    PublishedTable(step='general', name='flat_type', is_dimension=True),
    PublishedTable(step='general', name='place_type', is_dimension=True),
    PublishedTable(step='general', name='product', is_dimension=True),
    PublishedTable(step='general', name='building', is_dimension=True),
    PublishedTable(step='general', name='building_value', is_dimension=True),
    PublishedTable(step='general', name='resource', is_dimension=True),
    PublishedTable(step='booking', name='booking', is_dimension=False),
    PublishedTable(step='booking', name='marketplace', is_dimension=False),
    PublishedTable(step='income', name='income', is_dimension=False),
    PublishedTable(step='beds', name='beds', is_dimension=False),
    PublishedTable(step='occupancy', name='occupancy', is_dimension=False),
    PublishedTable(step='history', name='resource_history', is_dimension=False),
)


# A check failed before or after the merge: nothing has been published
class PublishError(Exception):
    pass


# Silver tables of the steps launched, in the order of publication
def silver_tables(steps: list[str]) -> list[str]:
    return [table.name for table in TABLES if table.step in steps]


# Empty the silver tables of a step before loading it
def clear_silver(con: connection, step: str) -> None:
    with con.cursor() as cur:
        for table in silver_tables([step]):
            cur.execute(sql.SQL('TRUNCATE silver.{}').format(sql.Identifier(table)))
    if not con.autocommit:
        con.commit()


# Business columns of a gold table, in catalog order
def business_columns(cur: cursor, table: str) -> list[sql.Identifier]:
    cur.execute(
        '''SELECT column_name FROM information_schema.columns
        WHERE table_schema = 'gold' AND table_name = %s AND column_name <> ALL(%s)
        ORDER BY ordinal_position''',
        (table, list(TECHNICAL_COLUMNS)),
    )
    return [sql.Identifier(row[0]) for row in cur.fetchall()]


# Merge a silver table into gold, also deleting the gold rows not in silver if asked; return the actions on its rows
def merge(cur: cursor, table: str, should_delete: bool) -> dict[str, int]:
    columns = business_columns(cur, table)
    column_list = sql.SQL(', ').join(columns)
    source_list = sql.SQL(', ').join(sql.SQL('s.{}').format(column) for column in columns)
    updates = sql.SQL(', ').join(sql.SQL('{} = s.{}').format(column, column) for column in columns)
    delete = sql.SQL('WHEN NOT MATCHED BY SOURCE THEN DELETE') if should_delete else sql.SQL('')

    # Merge, counting the action on each row; rows with the same hash are not rewritten
    cur.execute(
        sql.SQL(
            '''WITH merged AS (
                MERGE INTO gold.{table} AS d
                USING (SELECT {columns}, md5(ROW({columns})::text) AS hash FROM silver.{table}) AS s
                ON d.id = s.id
                WHEN MATCHED AND d.hash IS DISTINCT FROM s.hash THEN
                    UPDATE SET {updates}, hash = s.hash, ts = now()
                WHEN NOT MATCHED BY TARGET THEN
                    INSERT ({columns}, hash) VALUES ({source}, s.hash)
                {delete}
                RETURNING merge_action() AS action
            )
            SELECT lower(action), count(*) FROM merged GROUP BY action'''
        ).format(
            table=sql.Identifier(table),
            columns=column_list,
            updates=updates,
            source=source_list,
            delete=delete,
        )
    )
    return {'insert': 0, 'update': 0, 'delete': 0} | dict(cur.fetchall())


# Merge the silver tables of the steps into gold in one transaction; return the inserts, updates and deletes per table
def publish(
    con: connection,
    steps: list[str],
    max_drop: float = MAX_DROP,
    min_drop_rows: int = MIN_DROP_ROWS,
) -> dict[str, dict[str, int]]:
    if not 0 <= max_drop < 1:
        raise ValueError(f'PUBLISH_MAX_DROP tiene que estar entre 0 y 1 (0,05 es un 5 %), no {max_drop}')
    if min_drop_rows < 0:
        raise ValueError(f'PUBLISH_MIN_DROP_ROWS no puede ser negativo: {min_drop_rows}')
    tables = silver_tables(steps)
    dimensions = [table.name for table in TABLES if table.is_dimension and table.name in tables]
    facts = [table for table in tables if table not in dimensions]
    counts = {}
    if not tables:
        return counts

    # One transaction for every table, so readers see the old gold or the new one, never a mix
    autocommit = con.autocommit
    con.autocommit = False
    try:
        with con.cursor() as cur:

            # Checks before touching gold: a failed or partial extraction must not reach it
            for table in tables:
                cur.execute(sql.SQL('SELECT count(*) FROM silver.{}').format(sql.Identifier(table)))
                silver_count = cur.fetchone()[0]
                if not silver_count:
                    raise PublishError(f'silver.{table} está vacía: no se publica nada')

                # Drop against gold, beyond the rows that may always go; an empty gold (first load) accepts any silver
                cur.execute(sql.SQL('SELECT count(*) FROM gold.{}').format(sql.Identifier(table)))
                gold_count = cur.fetchone()[0]
                if gold_count - silver_count > min_drop_rows and silver_count < (1 - max_drop) * gold_count:
                    raise PublishError(
                        f'silver.{table} tiene {silver_count} filas frente a {gold_count} en gold, '
                        f'más de un {max_drop:.0%} y de {min_drop_rows} filas menos: no se publica nada'
                    )

                # Keys: the merge needs every silver row with an id, and each id once
                cur.execute(sql.SQL('SELECT count(*) FROM silver.{} WHERE id IS NULL').format(sql.Identifier(table)))
                nulls = cur.fetchone()[0]
                if nulls:
                    raise PublishError(f'silver.{table} tiene {nulls} id nulos: no se publica nada')
                cur.execute(
                    sql.SQL(
                        '''SELECT id, count(*) OVER () FROM silver.{} WHERE id IS NOT NULL
                        GROUP BY id HAVING count(*) > 1 ORDER BY id LIMIT {}'''
                    ).format(sql.Identifier(table), sql.Literal(SAMPLE_ROWS))
                )
                repeated = cur.fetchall()
                if repeated:
                    raise PublishError(
                        f'silver.{table} tiene {repeated[0][1]} id repetidos, '
                        f'por ejemplo {[row[0] for row in repeated]}: no se publica nada'
                    )

            # Integrity: each foreign key of gold touched by the publication, read from the catalog, holds afterwards
            cur.execute(
                '''SELECT child.relname, child_column.attname, parent.relname, parent_column.attname,
                    array_length(c.conkey, 1)
                FROM pg_constraint c
                JOIN pg_class child ON child.oid = c.conrelid
                JOIN pg_namespace n ON n.oid = child.relnamespace
                JOIN pg_class parent ON parent.oid = c.confrelid
                JOIN pg_attribute child_column ON child_column.attrelid = c.conrelid
                    AND child_column.attnum = c.conkey[1]
                JOIN pg_attribute parent_column ON parent_column.attrelid = c.confrelid
                    AND parent_column.attnum = c.confkey[1]
                WHERE c.contype = 'f' AND n.nspname = 'gold'
                ORDER BY 1, 2'''
            )
            for child, column, parent, parent_column, key_columns in cur.fetchall():
                if child not in tables and parent not in tables:
                    continue
                if key_columns > 1:
                    raise PublishError(f'gold.{child} tiene una clave ajena compuesta, que la publicación no comprueba')

                # Each side as it will be after the publication: silver if published, gold if not
                child_schema = 'silver' if child in tables else 'gold'
                parent_schema = 'silver' if parent in tables else 'gold'
                cur.execute(
                    sql.SQL(
                        '''SELECT c.{column}, count(*) OVER () FROM {child} c
                        WHERE c.{column} IS NOT NULL
                        AND NOT EXISTS (SELECT 1 FROM {parent} p WHERE p.{parent_column} = c.{column})
                        GROUP BY c.{column} ORDER BY 1 LIMIT {limit}'''
                    ).format(
                        column=sql.Identifier(column),
                        child=sql.Identifier(child_schema, child),
                        parent=sql.Identifier(parent_schema, parent),
                        parent_column=sql.Identifier(parent_column),
                        limit=sql.Literal(SAMPLE_ROWS),
                    )
                )
                orphans = cur.fetchall()
                if orphans:
                    steps_of_child = [published.step for published in TABLES if published.name == child]
                    hint = '' if child in tables else f'; lanza también el paso {", ".join(steps_of_child)}'
                    raise PublishError(
                        f'{child_schema}.{child}.{column} apunta a {orphans[0][1]} valores que no están en '
                        f'{parent_schema}.{parent}, por ejemplo {[row[0] for row in orphans]}{hint}: no se publica nada'
                    )

            # Phases, so foreign keys hold: dimension inserts and updates, then facts whole, then dimension deletes
            for table in dimensions:
                counts[table] = merge(cur, table, should_delete=False)
            for table in facts:
                counts[table] = merge(cur, table, should_delete=True)
            for table in reversed(dimensions):
                cur.execute(
                    sql.SQL(
                        '''DELETE FROM gold.{table} d
                        WHERE NOT EXISTS (SELECT 1 FROM silver.{table} s WHERE s.id = d.id)'''
                    ).format(table=sql.Identifier(table))
                )
                counts[table]['delete'] = cur.rowcount

            # What changed in each table
            for table in tables:
                logger.info(
                    'Publicada %s: %s altas, %s cambios, %s bajas',
                    table,
                    counts[table]['insert'],
                    counts[table]['update'],
                    counts[table]['delete'],
                )

            # Gold has to be identical to silver: rows of each side missing from the other
            for table in tables:
                column_list = sql.SQL(', ').join(business_columns(cur, table))
                differences = {}
                for left, right in (('silver', 'gold'), ('gold', 'silver')):
                    query = sql.SQL('SELECT {columns} FROM {left} EXCEPT ALL SELECT {columns} FROM {right}').format(
                        columns=column_list,
                        left=sql.Identifier(left, table),
                        right=sql.Identifier(right, table),
                    )
                    cur.execute(sql.SQL('SELECT count(*) FROM ({query}) AS q').format(query=query))
                    missing = cur.fetchone()[0]
                    if missing:
                        cur.execute(
                            sql.SQL('{query} LIMIT {limit}').format(query=query, limit=sql.Literal(SAMPLE_ROWS)),
                        )
                        differences[f'{left} sin {right}'] = (missing, cur.fetchall())
                if differences:
                    for side, (missing, sample) in differences.items():
                        logger.error('%s: %s filas en %s, por ejemplo %s', table, missing, side, sample)
                    raise PublishError(f'gold.{table} no ha quedado idéntica a silver.{table}: no se publica nada')

        # Publish
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.autocommit = autocommit

    # Refresh the planner statistics of the tables that changed
    with con.cursor() as cur:
        for table, actions in counts.items():
            if any(actions.values()):
                cur.execute(sql.SQL('ANALYZE gold.{}').format(sql.Identifier(table)))
    if not con.autocommit:
        con.commit()
    return counts
