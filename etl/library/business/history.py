# ###################################################
# Imports
# ###################################################

# System includes
import pandas as pd

# Logging
import logging
logger = logging.getLogger('COTOWN')

# Custom includes
from library.business.constants import START_DATE, END_DATE
from library.business.ids import stable_id


# ###################################################
# Calculate resource history: True if csv/history_real.csv was written
# ###################################################

def history(dbClient):

  # Get valuation
  def valuate(row, val_grouped):
    # Data
    status = row['status']
    resource = row['resource']
    date = row['date']
    
    # Not valuated
    if resource not in val_grouped.groups:
      return pd.Series([0, 0, 0])
    
    # Get recent valuation or oldest one
    values = val_grouped.get_group(resource)
    valid_values = values[values['Valuation_date'] <= date]
    if not valid_values.empty:
      best = valid_values.iloc[-1]
    else:
      best = values.iloc[0]

    # Current value
    current = best['Pre_capex_long_term'] or 0
    if status == 'COSHARING':
      current = best['Post_capex'] or 0
    elif status in ('PRECAPEX', 'CAPEX', ):
      current = best['Pre_capex_vacant'] or 0

    # Return
    return pd.Series([current, best['Post_capex_residential'] or 0, best['Post_capex'] or 0])


  # Get status
  def status(row, avail_grouped, out_grouped):

    # Status type
    def default_type(resource_type):
      if resource_type == 'local':
        return 'RETAIL'
      elif resource_type == 'parking':
        return 'PARKING'
      elif resource_type == 'trastero':
        return 'STORAGE'
      return 'COSHARING'
    
    # Data
    date = row['date']
    flat_id = row['flat']

    # Building not active
    if date < row['Start_date']:
      return 'OUT'

    # Resource not existent: date in any of its leaves
    if row['resource'] in out_grouped.groups:
      for _, r in out_grouped.get_group(row['resource']).iterrows():
        if r['Date_from'] <= date <= r['Date_to']:
          return 'OUT'

    # No unavailabilities
    if flat_id not in avail_grouped.groups:
      return default_type(row['Resource_type'])

    # Search availability for that resource and date
    availability = avail_grouped.get_group(flat_id)
    for _, r in availability.iterrows():
      if r['Date_from'] <= date <= r['Date_to']:
        return r['Type']

    # Default
    return default_type(row['Resource_type'])


  # Connection
  logger.info('Calculating resources history...')
  con = dbClient.getconn()

  # Existing (all) resources
  sql = '''
    SELECT
      r."Code" as "resource",
      b."Start_date",
      r."Resource_type",
      ra."Date_from",
      ra."Date_to",
      CASE 
        WHEN r."Resource_type" = 'piso' THEN r.id
        ELSE r."Flat_id"
      END AS "flat",
      CASE 
        WHEN r."Resource_type" in ('habitacion', 'plaza') THEN 0
        ELSE COALESCE(r."Area", 0)
      END AS "area",
      CASE 
        WHEN r."Resource_type" in ('habitacion', 'plaza') THEN 0
        ELSE COALESCE(r."Area_woc", 0)
      END AS "area_woc",
      CASE 
        WHEN r."Resource_type" = 'plaza' THEN 1
        WHEN r."Resource_type" = 'habitacion' THEN (
          SELECT CASE WHEN COUNT(*) > 0 THEN 0 ELSE 1 END
          FROM "Resource"."Resource" rr
          WHERE rr."Room_id" = r.id )
        WHEN r."Resource_type" = 'piso' THEN (
          SELECT CASE WHEN COUNT(*) > 0 THEN 0 ELSE 1 END
          FROM "Resource"."Resource" rr
          WHERE rr."Flat_id" = r.id )
        ELSE 0
      END AS "beds",
      CASE
        WHEN r."Resource_type" = 'habitacion' THEN 1
        WHEN r."Resource_type" = 'piso' THEN (
          SELECT CASE WHEN COUNT(*) > 0 THEN 0 ELSE 1 END
          FROM "Resource"."Resource" rr
          WHERE rr."Flat_id" = r.id )
        ELSE 0
      END AS "rooms",
      CASE
        WHEN r."Resource_type" IN ('habitacion', 'plaza') THEN 0
        ELSE 1
      END AS "units"
    FROM "Resource"."Resource" r
      INNER JOIN "Building"."Building" b ON b.id = r."Building_id"
      -- Same joins as sql/resource.sql: only resources that are in gold.resource get history
      INNER JOIN "Provider"."Provider" p ON p.id = r."Owner_id"
      INNER JOIN "Auxiliar"."Segment" s ON s.id = b."Segment_id"
      INNER JOIN "Geo"."District" d ON d.id = b."District_id"
      INNER JOIN "Geo"."Location" l ON l.id = d."Location_id"
      INNER JOIN "Resource"."Resource_flat_type" rft ON rft.id = r."Flat_type_id"
      LEFT JOIN "Resource"."Resource_availability" ra ON (r.id = ra."Resource_id" OR r."Room_id" = ra."Resource_id") AND ra."Status_id" = 5 
    ORDER BY 1
  '''
  try:
    cur = dbClient.execute(con, sql)
    columns = [desc[0] for desc in cur.description]
    df_res = pd.DataFrame.from_records(cur.fetchall(), columns=columns)
  except Exception as e:
    logger.error(e)
    con.rollback()
    dbClient.putconn(con)
    return False
  finally:
    cur.close()

  # A resource with several leaves comes once per leave: one row per resource, its leaves apart
  out_grouped = df_res[['resource', 'Date_from', 'Date_to']].dropna().groupby('resource')
  df_res = df_res.drop(columns=['Date_from', 'Date_to']).drop_duplicates('resource')
  logger.info('- Resources retrieved')

  # Valuations
  sql = '''
    SELECT 
      r."Code" as "resource", 
      rv."Valuation_date",
      rv."Pre_capex_long_term",
      rv."Pre_capex_vacant",
      rv."Post_capex_residential",
      rv."Post_capex"
    FROM "Resource"."Resource_value" rv 
      INNER JOIN "Resource"."Resource" r on r.id = rv."Resource_id"
  '''
  try:
    cur = dbClient.execute(con, sql)
    columns = [desc[0] for desc in cur.description]
    df_values = pd.DataFrame.from_records(cur.fetchall(), columns=columns)
  except Exception as e:
    logger.error(e)
    con.rollback()
    dbClient.putconn(con)
    return False
  finally:
    cur.close()
  df_val_by_resource = df_values.groupby('resource')
  logger.info('- Valuations retrieved')

  # Availability each month
  sql = '''
    SELECT
      r.id, 
      ra."Date_from",
      ra."Date_to",
      CASE
        WHEN ra."Status_id" = 2 THEN 
          CASE
            WHEN bo.id IS NULL THEN 'FTC'
            WHEN bo."Date_to" IS NULL AND bo."Date_estimated" IS NOT NULL THEN 'LTC'
            WHEN bo."Date_to" IS NOT NULL THEN 'FTC'
            ELSE 'LTNC'
          END
        WHEN ra."Status_id" = 3 THEN 'PRECAPEX'
        WHEN ra."Status_id" = 4 THEN 'CAPEX'
        ELSE UPPER(rs."Name")
      END AS "Type" 
    FROM "Resource"."Resource" r
      LEFT JOIN "Resource"."Resource_availability" ra ON r.id = ra."Resource_id" 
      LEFT JOIN "Resource"."Resource_status" rs ON rs.id = ra."Status_id"
      LEFT JOIN "Booking"."Booking_other" bo ON r.id = bo."Resource_id"
    WHERE r."Resource_type" NOT IN ('habitacion', 'plaza')
      AND rs."Available" = FALSE
    ORDER BY 1, 2
  '''
  try:
    cur = dbClient.execute(con, sql)
    columns = [desc[0] for desc in cur.description]
    df_avail = pd.DataFrame.from_records(cur.fetchall(), columns=columns)
  except Exception as e:
    logger.error(e)
    con.rollback()
    dbClient.putconn(con)
    return False
  finally:
    cur.close()
  df_avail_by_flat = df_avail.groupby('id')
  logger.info('- Unavailabilities retrieved')

  # Dates
  df_dates = pd.DataFrame({'date': [date.date() for date in pd.date_range(start=START_DATE, end=END_DATE, freq='MS')]})

  # Resources x dates Cross table
  df_dates['key'] = 1
  df_res['key'] = 1
  df = pd.merge(df_res, df_dates, on='key').drop('key', axis=1)

  # Status
  df['status'] = df.apply(lambda row: status(row, df_avail_by_flat, out_grouped), axis=1)
  logger.info('- Status calculated')

  # Valuation
  df[['val_current', 'val_residential', 'val_cosharing']] = df.apply(lambda row: valuate(row, df_val_by_resource), axis=1)
  logger.info('- Valuations calculated')

  # Index
  df['data_type'] = 'Real'
  df['id'] = stable_id(df, 'HIS', ['resource', 'date'])

  # To CSV
  df.to_csv('csv/history_real.csv', index=False, sep=',', encoding='utf-8', columns=['id', 'data_type', 'resource', 'date', 'status', 'area', 'area_woc', 'units', 'rooms', 'beds', 'val_current','val_residential','val_cosharing'])
  logger.info('- History saved')
  dbClient.putconn(con)
  return True
