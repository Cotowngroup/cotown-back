# ###################################################
# Imports
# ###################################################

# System includes
from io import BytesIO
import calendar
import openpyxl

# Logging
import logging
logger = logging.getLogger('COTOWN')


# ###################################################
# Utils
# ###################################################

def to_int(x):
  try:
    return int(x)
  except:
    return 0
  

def to_float(x):
  try:
    return float(x)
  except:
    return 0.0


# ###################################################
# Lambda functions
# ###################################################

def budget(apiClient):

  # Log
  logger.info('Retrieving budgets...')

  # CSV header
  budget_result = '"id","doc_id","doc_type","booking","date","provider","customer","resource","product","amount","rate","price","data_type","stay_length","discount_type"\n' 

  # Get files
  files = apiClient.call('{ data: Admin_FilesList ( where: { Name: { LIKE: "Budget%" } } ) { id File { name } } }')
  for file in files['data']:

    # Retrieve file
    data = apiClient.getFile(file['id'], 'Admin/Files')
    bytes = BytesIO(data.content)

    # Log
    logger.info('Calculating budget from "' + file['File']['name'] + '"...')

    # Open XLSX and get each sheet
    workbook = openpyxl.load_workbook(bytes, data_only=True)
    for name in workbook.sheetnames:
    
      # Process sheet
      sheet = workbook[name]
      for row in sheet.iter_rows(min_row=5):
        month = str(row[0].value)[:10]
        key = f'{row[1].value}|{month}'

        # Data
        budget = to_float(row[ 2].value)
        uw     = to_float(row[ 3].value)
        line = ['LUB|' + key, '-', '-', '(budget)', month, '', '', row[1].value, 'Retail', budget, budget, None, 'Budget', 'RETAIL', '' ]
        budget_result += ','.join([f'"{e}"' for e in line]) + '\n'
        line = ['LUW|' + key, '-', '-', '(uw)', month, '', '', row[1].value, 'Retail', uw, uw, None, 'UW', 'RETAIL', '' ]
        budget_result += ','.join([f'"{e}"' for e in line]) + '\n'

    # Close worksheet
    workbook.close()

  # Save all results to CSV
  with open('csv/income_budget.csv', 'w') as f:
    f.write(budget_result)

  # Log
  logger.info('Done')


def forecast(apiClient):

  # Log
  logger.info('Retrieving forecast...')

  # CSV header
  forecast_result = '"id","doc_id","doc_type","booking","date","provider","customer","resource","product","amount","rate","price","data_type","stay_length","discount_type"\n' 
  occupancy_result = '"id","data_type","resource","date","occupied","sold","occupied_t","sold_t","booking","stay_length"\n'
  beds_result = '"id","data_type","resource","date","beds","beds_cnv","beds_pot","beds_pre","beds_cap","available","convertible","val_current","val_residential","val_cosharing"\n'

  # Get files
  files = apiClient.call('{ data: Admin_FilesList ( where: { Name: { LIKE: "Forecast%" } } ) { id File { name } } }')
  for file in files['data']:

    # Retrieve file
    data = apiClient.getFile(file['id'], 'Admin/Files')
    bytes = BytesIO(data.content)

    # Log
    logger.info('Calculating forecast from "' + file['File']['name'] + '"...')

    # Open XLSX and get each sheet
    workbook = openpyxl.load_workbook(bytes, data_only=True)
    for name in workbook.sheetnames:
    
      # Process sheet
      sheet = workbook[name]
      for row in sheet.iter_rows(min_row=5):
        month = str(row[0].value)[:10]
        key = f'{row[1].value}|{month}'
        days = calendar.monthrange(int(month[:4]), int(month[5:7]))[1]

        # Data
        mgmt_fee  = to_float(row[ 2].value)
        beds      = to_float(row[ 3].value)
        beds_c    = to_float(row[ 4].value)
        occu      = to_float(row[ 8].value)
        occ_l     = to_float(row[15].value)
        occ_m     = to_float(row[16].value)
        occ_s     = to_float(row[17].value)
        occ_g     = to_float(row[18].value)
        rent_l    = to_float(row[23].value)
        rent_m    = to_float(row[24].value)
        rent_s    = to_float(row[25].value)
        rent_g    = to_float(row[26].value)
        rent_tot  = to_float(row[27].value)
        srvs_tot  = to_float(row[28].value)
        srvs_cln  = to_float(row[29].value)
        bfee      = to_float(row[30].value)
        reinv     = to_float(row[31].value)
        occ_stab  = to_float(row[39].value)
        mpr       = to_float(row[40].value)
        mpr_st    = to_float(row[41].value)
        mpr_pot   = to_float(row[42].value)
        mfee      = round(rent_tot * mgmt_fee, 2)

        # Income forecast
        line = ['FRL|' + key, '-', '-', '(forecast)', month, '', '', row[1].value, 'Monthly rent', rent_l, rent_l, None, 'Forecast', 'LONG', '' ]
        forecast_result += ','.join([f'"{e}"' for e in line]) + '\n'
        line = ['FRM|' + key, '-', '-', '(forecast)', month, '', '', row[1].value, 'Monthly rent', rent_m, rent_m, None, 'Forecast', 'MEDIUM', '' ]
        forecast_result += ','.join([f'"{e}"' for e in line]) + '\n'
        line = ['FRS|' + key, '-', '-', '(forecast)', month, '', '', row[1].value, 'Monthly rent', rent_s, rent_s, None, 'Forecast', 'SHORT', '' ]
        forecast_result += ','.join([f'"{e}"' for e in line]) + '\n'
        line = ['FRG|' + key, '-', '-', '(forecast)', month, '', '', row[1].value, 'Monthly rent', rent_g, rent_g, None, 'Forecast', 'GROUP', '' ]
        forecast_result += ','.join([f'"{e}"' for e in line]) + '\n'
        line = ['FSP|' + key, '-', '-', '(forecast)', month, '', '', row[1].value, 'Periodic cleaning service', srvs_tot, 0, None, 'Forecast', '', '' ]
        forecast_result += ','.join([f'"{e}"' for e in line]) + '\n'
        line = ['FSC|' + key, '-', '-', '(forecast)', month, '', '', row[1].value, 'Check-out cleaning services', srvs_cln, 0, None, 'Forecast', '', '' ]
        forecast_result += ','.join([f'"{e}"' for e in line]) + '\n'
        line = ['FOT|' + key, '-', '-', '(forecast)', month, '', '', row[1].value, 'Others', reinv, 0, None, 'Forecast', '', '' ]
        forecast_result += ','.join([f'"{e}"' for e in line]) + '\n'
        line = ['FBF|' + key, '-', '-', '(forecast)', month, '', '', row[1].value, 'Membership fee', bfee, 0, None, 'Forecast', '', '' ]
        forecast_result += ','.join([f'"{e}"' for e in line]) + '\n'
        line = ['FMF|' + key, '-', '-', '(forecast)', month, '', '', row[1].value, 'Management fee', mfee, 0, None, 'Forecast', '', '' ]
        forecast_result += ','.join([f'"{e}"' for e in line]) + '\n'

        # Beds forecast
        if beds > 0:
          line = ['FOC|' + key, 'Forecast', row[1].value, month, beds, beds, beds, 0, 0, days * beds, 0, 0, 0, 0]
          beds_result += ','.join([f'"{e}"' for e in line]) + '\n'

        # Occupancy forecast
        if beds_c > 0:
          line = ['OFL|' + key, 'Forecast', row[1].value, month, occ_l * days * occu * beds_c, occ_l * days * occu * beds_c, 0, 0, 0, 'LONG']
          occupancy_result += ','.join([f'"{e}"' for e in line]) + '\n'
          line = ['OFM|' + key, 'Forecast', row[1].value, month, occ_m * days * occu * beds_c, occ_m * days * occu * beds_c, 0, 0, 0, 'MEDIUM']
          occupancy_result += ','.join([f'"{e}"' for e in line]) + '\n'
          line = ['OFS|' + key, 'Forecast', row[1].value, month, occ_s * days * occu * beds_c, occ_s * days * occu * beds_c, 0, 0, 0, 'SHORT']
          occupancy_result += ','.join([f'"{e}"' for e in line]) + '\n'
          line = ['OFG|' + key, 'Forecast', row[1].value, month, occ_g * days * occu * beds_c, occ_g * days * occu * beds_c, 0, 0, 0, 'GROUP']
          occupancy_result += ','.join([f'"{e}"' for e in line]) + '\n'

        
    # Close worksheet
    workbook.close()

  # Save all results to CSV
  with open('csv/income_forecast_xls.csv', 'w') as f:
    f.write(forecast_result)
  with open('csv/occupancy_forecast_xls.csv', 'w') as f:
    f.write(occupancy_result)
  with open('csv/beds_forecast_xls.csv', 'w') as f:
    f.write(beds_result)

  # Log
  logger.info('Done')