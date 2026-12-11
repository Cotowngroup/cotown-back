# ==============================================================================
# library/business/ids.py
# ------------------------------------------------------------------------------
# Stable ids of the facts calculated in Python (ticket carga-dw 05). The id of a
# row is its prefix and the columns of its grain, joined with '|', so the same
# fact gets the same id in every run whatever its position, a new row does not
# change the ids of the others, and the MERGE into gold only rewrites what
# really changed. A grain that is not unique is an error: the step fails
# instead of publishing ids that the MERGE would reject.
#
# Copyright Oimbra Technology 2026
# ==============================================================================

# Third-party libraries
import pandas as pd

# Separator between the prefix and the values of the grain
SEPARATOR = '|'

# Repeated grains shown in the error
SAMPLE_IDS = 10


# Id of each row: the prefix and its grain; ValueError if the grain repeats
def stable_id(df: pd.DataFrame, prefix: str, columns: list[str]) -> pd.Series:
    # Each value as in the CSV: dates without time, whole floats without decimals, empty if missing
    ids = pd.Series(prefix, index=df.index)
    for column in columns:
        values = df[column]
        if pd.api.types.is_datetime64_any_dtype(values):
            values = values.dt.strftime('%Y-%m-%d')
        elif pd.api.types.is_float_dtype(values):
            values = values.map(lambda value: f'{value:.0f}' if value.is_integer() else str(value), na_action='ignore')
        ids = ids + SEPARATOR + values.astype(object).where(values.notna(), '').astype(str)

    # A repeated grain would give repeated ids
    repeated = ids[ids.duplicated()].unique()
    if len(repeated):
        sample = ', '.join(repeated[:SAMPLE_IDS])
        raise ValueError(f'El grano de {prefix} se repite: {len(repeated)} ids repetidos, como {sample}')
    return ids
