# ==============================================================================
# tests/test_ids.py
# ------------------------------------------------------------------------------
# Tests of the stable ids of the calculated facts (ticket carga-dw 05): the id
# depends on the grain of the row, not on its position, so the MERGE into gold
# only rewrites what really changed.
#
# Copyright Oimbra Technology 2026
# ==============================================================================

# Standard libraries
import datetime

# Third-party libraries
import pandas as pd
import pytest

# Application libraries
from library.business.ids import stable_id

# Grain of beds: resource and month (the prefix says the data type)
GRAIN = ['resource', 'date']


# Beds of two resources in January, as beds_real() calculates them
def beds() -> pd.DataFrame:
    return pd.DataFrame(
        {
            'data_type': ['Real', 'Real'],
            'resource': ['AMG026.01.01.H01', 'AMG026.01.01.H02'],
            'date': [datetime.date(2024, 1, 1), datetime.date(2024, 1, 1)],
            'beds': [1.0, 0.0],
        }
    )


# The id is the prefix and the grain, readable and with a separator
def test_id_is_prefix_and_grain() -> None:
    ids = stable_id(beds(), 'BDR', GRAIN)

    assert list(ids) == ['BDR|AMG026.01.01.H01|2024-01-01', 'BDR|AMG026.01.01.H02|2024-01-01']


# The same fact keeps its id when the rows come in another order
def test_same_fact_same_id_in_any_order() -> None:
    df = beds()
    reversed_df = df.iloc[::-1].reset_index(drop=True)

    ids = dict(zip(df['resource'], stable_id(df, 'BDR', GRAIN), strict=True))
    reversed_ids = dict(zip(reversed_df['resource'], stable_id(reversed_df, 'BDR', GRAIN), strict=True))

    assert ids == reversed_ids


# A new row does not change the id of the others
def test_new_row_keeps_other_ids() -> None:
    df = beds()
    new_row = pd.DataFrame(
        {'data_type': ['Real'], 'resource': ['AAA001.01.01.H01'], 'date': [datetime.date(2024, 1, 1)], 'beds': [1.0]}
    )
    grown = pd.concat([new_row, df], ignore_index=True)

    assert list(stable_id(grown, 'BDR', GRAIN))[1:] == list(stable_id(df, 'BDR', GRAIN))


# Empty values, timestamps and whole floats are written as in the CSV
def test_values_are_normalised() -> None:
    df = pd.DataFrame(
        {
            'data_type': ['Forecast'],
            'date': [pd.Timestamp('2025-10-01')],
            'booking': [388.0],
            'stay_length': [None],
        }
    )

    assert list(stable_id(df, 'OFO', list(df.columns))) == ['OFO|Forecast|2025-10-01|388|']


# A repeated grain is an error that names the prefix and an example
def test_repeated_grain_is_an_error() -> None:
    df = pd.concat([beds(), beds().iloc[:1]], ignore_index=True)

    with pytest.raises(ValueError, match=r'BDR.*AMG026\.01\.01\.H01'):
        stable_id(df, 'BDR', GRAIN)
