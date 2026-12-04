# #####################################
# Imports
# #####################################

import threading
from sshtunnel import SSHTunnelForwarder
import psycopg2
import psycopg2.pool
import psycopg2.extras

# Logging
import logging
logger = logging.getLogger('COTOWN')

# #####################################
# Database class
# #####################################

class DBClient:

  # Init
  def __init__(self, host, port, dbname, user, password, sshuser=None, sshpassword=None, sshprivatekey=None, schema='public', readonly=False, minconn=1, maxconn=3 ):

    self.host = host
    self.port = port
    self.dbname = dbname
    self.user = user
    self.password = password
    self.sshuser = sshuser
    self.sshpassword = sshpassword
    self.sshprivatekey = sshprivatekey
    self.schema = schema
    self.readonly = readonly
    self.minconn = minconn
    self.maxconn = maxconn

    self.tunnel = None
    self.pool = None
    self.autocommit = False

    # connect() overwrites host and port with the local end of the tunnel:
    # keep the originals to be able to open the tunnel again
    self.sshhost = host
    self.dbport = port
    self.lock = threading.Lock()

    
  # Is closed?
  def closed(self):

    return self.pool == None


  # Connect DB
  def connect(self):

    # Check if connected
    if not self.closed():
      return

    # Open SSH tunnel
    if self.sshuser is not None:
      if self.sshprivatekey is not None:
        self.tunnel = SSHTunnelForwarder(
          (self.sshhost, 22),
          ssh_username=self.sshuser,
          ssh_pkey=self.sshprivatekey,
          remote_bind_address=('127.0.0.1', 5432)
        )
      else:
        self.tunnel = SSHTunnelForwarder(
          (self.sshhost, 22),
          ssh_username=self.sshuser,
          ssh_password=self.sshpassword,
          remote_bind_address=('127.0.0.1', 5432)
        )
      self.tunnel.start()
      self.port = self.tunnel.local_bind_port
      self.host='localhost'

    # Connect to DB using pool
    self.pool = psycopg2.pool.SimpleConnectionPool(
      self.minconn,
      self.maxconn,
      host=self.host,
      port=self.port,
      dbname=self.dbname, 
      user=self.user, 
      password=self.password,
      application_name='Cotown Backoffice'
    )
    

  # Disconnet DB
  def disconnect(self):

    if not self.closed():

      # Close connection
      self.pool.closeall()

      # Close tunnel
      if self.tunnel:
        self.tunnel.stop()
        self.tunnel.close()

    self.pool = None
    self.tunnel = None
    self.host = self.sshhost
    self.port = self.dbport


  # Is the SSH tunnel up? (True if there is no tunnel)
  def tunnel_up(self):

    if self.tunnel is None:
      return True
    try:
      self.tunnel.check_tunnels()
      return all(self.tunnel.tunnel_is_up.values())
    except Exception as error:
      logger.error(error)
      return False


  # Rebuild tunnel and pool. The pool seen before taking the lock tells if
  # another thread has already reconnected meanwhile
  def reconnect(self, pool):

    with self.lock:
      if self.pool is not pool:
        return
      logger.warning('SSH tunnel or DB connection down, reconnecting')
      try:
        self.disconnect()
      except Exception as error:
        logger.error(error)
        self.pool = None
        self.tunnel = None
        self.host = self.sshhost
        self.port = self.dbport
      self.connect()


  # Get a connection from the pool, reconnecting once if the tunnel or the DB is down
  def getconn(self):

    pool = self.pool
    if pool is None or not self.tunnel_up():
      self.reconnect(pool)
      pool = self.pool
    try:
      con = pool.getconn()
    except psycopg2.OperationalError as error:
      logger.error(error)
      self.reconnect(pool)
      con = self.pool.getconn()
    con.set_session(autocommit=self.autocommit, readonly=self.readonly)
    return con


  # Free pool connection
  def putconn(self, con):

    if con is None:
      return

    # Commit pending work. If it fails the connection is unusable
    broken = con.closed != 0
    if not broken:
      try:
        con.commit()
      except Exception as error:
        logger.error(error)
        broken = True

    # Always give the slot back to the pool, closing the connection if broken.
    # Never raise from here: a failure would leak the connection out of the pool
    try:
      self.pool.putconn(con, close=broken)
    except Exception as error:
      logger.error(error)


  # Execute SQL command
  def execute(self, con, sql, args=None):

    cur = con.cursor(cursor_factory=psycopg2.extras.DictCursor)
    cur.execute(sql, args)
    return cur


  # Execute SQL many command
  def executemany(self, con, sql, args=None):

    cur = con.cursor(cursor_factory=psycopg2.extras.DictCursor)
    cur.executemany(sql, args)
    return cur


  # Copy from
  def copy_from(self, con, data, schema, table, columns, null, sep):

    cur = con.cursor(cursor_factory=psycopg2.extras.DictCursor)
    cur.execute(f'SET search_path = {schema}, public')
    cur.copy_from(data, table, null=null, columns=columns, sep=sep)
    cur.close()


  # Create large object
  def object(self, con, data):

    obj = con.lobject()
    obj.write(data)
    return obj.oid