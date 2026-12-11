# ###################################################
# DWH Scripts
# ---------------------------------------------------
# Create tables at DWH
# ###################################################

# ###################################################
# Imports
# ###################################################

# System imports
import argparse
import subprocess
import sys
from collections.abc import Callable

# Cotown includes
from library.services.dbclient import DBClient
from library.services.config import settings
from library.services.apiclient import APIClient
from library.business.load import load, execute
from library.business.history import history
from library.business.beds import beds_real, beds_forecast
from library.business.occupancy import occupancy_real, occupancy_forecast, occupancy_stabilised
from library.business.income import income_forecast, income_stabilised
from library.business.forecast import forecast, budget
from library.business.publish import clear_silver, publish

# Logging
import logging
from logging.handlers import RotatingFileHandler
logger = logging.getLogger('COTOWN')

# ###################################################
# Connect to GraphQL
# ###################################################

def apiConnect():

# ---------------------------------------------------
# Connect to Core
# ---------------------------------------------------

  apiClient = APIClient(settings.DBHOST)
  apiClient.auth(user=settings.GQLUSER, password=settings.GQLPASS)
  return apiClient


# ###################################################
# Connect to BD
# ###################################################

def dbConnect():

# ---------------------------------------------------
# Open origin DB
# ---------------------------------------------------

  dbOrigin = DBClient(
    host=settings.DBHOST,
    port=settings.get('DBPORT', 5432),
    dbname=settings.DBNAME,
    user=settings.DBUSER,
    password=settings.DBPASS,
    sshuser=settings.get('SSHUSER', None),
    sshpassword=settings.get('SSHPASS', None),
    sshprivatekey=settings.get('SSHPKEY', None),
    readonly=False
  )
  dbOrigin.connect()

# ---------------------------------------------------
# Open destination DB
# ---------------------------------------------------

  dbDestination = DBClient(
    host=settings.DWDBHOST,
    port=settings.get('DWDBPORT', 5432),
    dbname=settings.DWDBNAME,
    user=settings.DWDBUSER,
    password=settings.DWDBPASS,
    sshuser=settings.get('DWSSHUSER', None),
    sshpassword=settings.get('DWSSHPASS', None),
    sshprivatekey=settings.get('DWSSHPKEY', None)
  )
  dbDestination.connect()

  return dbOrigin, dbDestination


# ###################################################
# Load a step into silver
# ###################################################

# Static Business Plan CSVs (Feb 2026) cite resources since removed from Core: rows of unknown resources are dropped
BUSINESS_PLAN_QUERIES = {'income_business_plan', 'beds_business_plan', 'occupancy_business_plan'}


# Calculate a step, empty its silver tables and load its (table, query) pairs into them; True if all went well
def load_step(
  dbOrigin: DBClient,
  dbDestination: DBClient,
  step: str,
  loads: list[tuple[str, str]],
  calculate: Callable[[], bool | None] | None = None,
  resources_schema: str = 'gold',
) -> bool:

  try:

    # Calculation: it fails if it raises or returns False
    if calculate and calculate() is False:
      return False

    # Empty silver, so the loads do not add to the previous run
    con = dbDestination.getconn()
    try:
      clear_silver(con, step)
    finally:
      dbDestination.putconn(con)

    # Every load runs, so the log shows all that failed
    results = [
      load(
        dbOrigin,
        dbDestination,
        table,
        query,
        'silver',
        resources_schema if query in BUSINESS_PLAN_QUERIES else None,
      )
      for table, query in loads
    ]
    return all(results)
  except Exception as e:
    logger.error(e)
    return False


# ###################################################
# Main
# ###################################################

def main(interfaces):

  # Connect
  try:
    dbOrigin, dbDestination = dbConnect()
    apiClient = apiConnect()
  except Exception as e:
    logger.error(e)
    return


  # ------------------------------------
  # Init destination
  # ------------------------------------

  if 'init' in interfaces:
    execute(dbDestination, '_init')

  # Steps loaded into silver that failed: if any did, nothing is published
  failed = []
  
  # ------------------------------------
  # General
  # ------------------------------------

  # Load dimensions
  if 'general' in interfaces:
    queries = ['owner', 'flat_type', 'place_type', 'location', 'product', 'building', 'building_value', 'resource']
    is_ok = load_step(
      dbOrigin,
      dbDestination,
      'general',
      [(query, query) for query in queries],
    )
    if not is_ok:
      failed.append('general')

  # Resources the Business Plan is checked against: the ones published in this run if general is in it
  resources_schema = 'silver' if 'general' in interfaces and 'general' not in failed else 'gold'

  # ------------------------------------
  # Core
  # ------------------------------------

  # Booking
  if 'booking' in interfaces:
    is_ok = load_step(
      dbOrigin,
      dbDestination,
      'booking',
      [('booking', 'booking'), ('marketplace', 'marketplace')],
    )
    if not is_ok:
      failed.append('booking')

  # Forecast 2024 (Excel files of Core): income, beds and occupancy load its CSVs, so they fail with it
  # TO BE REMOVED?
  forecast_steps = [step for step in ['income', 'beds', 'occupancy'] if step in interfaces]
  if forecast_steps:
    try:
      forecast(apiClient)
    except Exception as e:
      logger.error(e)
      failed.extend(forecast_steps)

  # Income
  if 'income' in interfaces and 'income' not in failed:

    # Budget, forecast and stabilised income into their CSVs
    def calculate_income():
      budget(apiClient)
      income_forecast(dbOrigin)
      income_stabilised(dbOrigin)

    queries = [
      'income_b2b_real',
      'income_b2b_otb',
      'income_b2c_real',
      'income_b2c_otb',
      'income_lau_real',
      'income_lau_otb',
      'mf_real',
      'mf_b2c_otb',
      'mf_b2b_otb',
      'income_budget',
      'income_forecast_xls',
      'income_forecast',
      'income_stabilised',
      'income_business_plan',
    ]
    is_ok = load_step(
      dbOrigin,
      dbDestination,
      'income',
      [('income', query) for query in queries],
      calculate_income,
      resources_schema,
    )
    if not is_ok:
      failed.append('income')

  # Beds
  if 'beds' in interfaces and 'beds' not in failed:

    # Real and forecast beds into their CSVs
    def calculate_beds():
      beds_real(dbOrigin)
      beds_forecast(dbOrigin)

    queries = ['beds_real', 'beds_forecast_xls', 'beds_forecast', 'beds_business_plan']
    is_ok = load_step(
      dbOrigin,
      dbDestination,
      'beds',
      [('beds', query) for query in queries],
      calculate_beds,
      resources_schema,
    )
    if not is_ok:
      failed.append('beds')

  # Occupancy
  if 'occupancy' in interfaces and 'occupancy' not in failed:

    # Real, forecast and stabilised occupancy into their CSVs
    def calculate_occupancy():
      occupancy_real(dbOrigin)
      occupancy_forecast(dbOrigin)
      occupancy_stabilised(dbOrigin)

    queries = [
      'occupancy_real',
      'occupancy_forecast_xls',
      'occupancy_forecast',
      'occupancy_stabilised',
      'occupancy_business_plan',
    ]
    is_ok = load_step(
      dbOrigin,
      dbDestination,
      'occupancy',
      [('occupancy', query) for query in queries],
      calculate_occupancy,
      resources_schema,
    )
    if not is_ok:
      failed.append('occupancy')

  # History
  if 'history' in interfaces:

    # Resource history into its CSV; False if a query failed
    def calculate_history():
      return history(dbOrigin)

    is_ok = load_step(
      dbOrigin,
      dbDestination,
      'history',
      [('resource_history', 'history_real')],
      calculate_history,
    )
    if not is_ok:
      failed.append('history')

  # ------------------------------------
  # Publish silver into gold (ADR 0002)
  # ------------------------------------

  is_published = not failed
  if failed:
    logger.error('No se publica nada en gold: han fallado los pasos %s', failed)
  else:
    con = dbDestination.getconn()
    try:
      publish(con, interfaces, settings.PUBLISH_MAX_DROP, settings.PUBLISH_MIN_DROP_ROWS)
    except Exception as e:
      logger.error(e)
      is_published = False
    finally:
      dbDestination.putconn(con)

  # ------------------------------------
  # Copy stabilised
  # ------------------------------------

  copied = None
  try:
    con = dbOrigin.getconn()
    cur = dbOrigin.execute(con, 'SELECT "Value" FROM "Admin"."Param" WHERE "Name" = \'COPY_STABILISED\';')
    copied = cur.fetchall()[0][0]
    cur.close()
    dbOrigin.putconn(con)
    logger.info('Copying stabilised param: {}'.format(copied))
    if not copied:
      result = subprocess.run(["bash", "copy.sh"], capture_output=True, text=True)
      logger.info(result.stdout)
      logger.info(result.stderr)
      logger.info(result.returncode)
      execute(dbOrigin, '_update_copy')
  except Exception as e:
    logger.error(e)

  # Disconnect
  dbDestination.disconnect()
  dbOrigin.disconnect()

  # Exit status for the scheduler: whether gold got this load
  return is_published


# ###################################################
# Startup
# ###################################################

if __name__ == '__main__':

  # Argument parser
  parser = argparse.ArgumentParser()
  parser.add_argument('--steps', nargs='+', help='ETL Steps to execute', required=True)
  args = parser.parse_args()

  # Logging
  logger.setLevel(settings.LOGLEVEL)
  formatter = logging.Formatter('[%(asctime)s] [%(name)s] [%(module)s] [%(funcName)s/%(lineno)3d] [%(levelname)s] %(message)s')
  console_handler = logging.StreamHandler()
  console_handler.setLevel(settings.LOGLEVEL)
  console_handler.setFormatter(formatter)
  file_handler = RotatingFileHandler('log/etl.log', maxBytes=1000000, backupCount=5)
  file_handler.setLevel(settings.LOGLEVEL)
  file_handler.setFormatter(formatter)
  logger.addHandler(console_handler)
  logger.addHandler(file_handler)
  logger.info('Started')

  logger.info(str(args.steps))
  sys.exit(0 if main(args.steps) else 1)
