import getpass
import logging
import os

import mysql.connector
from mysql.connector import Error

logger = logging.getLogger(__name__)


def get_connection():
    """
    إنشاء اتصال بقاعدة البيانات باستخدام إعدادات الخادم.
    """
    try:
        database = os.getenv('DB_NAME', 'assemble_db')
        user = os.getenv('DB_USER', getpass.getuser())
        password = os.getenv('DB_PASSWORD', '')
        unix_socket = os.getenv('DB_UNIX_SOCKET')
        if unix_socket is None and not os.getenv('DB_HOST'):
            default_socket = '/run/mysqld/mysqld.sock'
            if os.path.exists(default_socket):
                unix_socket = default_socket

        connection_options = {
            'user': user,
            'password': password,
            'database': database,
        }
        if unix_socket:
            connection_options['unix_socket'] = unix_socket
        else:
            connection_options['host'] = os.getenv('DB_HOST', 'localhost')
            connection_options['port'] = int(os.getenv('DB_PORT', '3306'))

        connection = mysql.connector.connect(**connection_options)
        
        if not connection.is_connected():
            raise RuntimeError("The database connector returned a closed connection.")

        connection.set_charset_collation('utf8mb4', 'utf8mb4_unicode_ci')
        return connection
    except (Error, RuntimeError):
        logger.exception("Unable to connect to the configured MySQL database")
        raise


def execute_query(query, params=None, *, fetch_one=False):
    """Execute a query and propagate database failures to the caller."""
    connection = get_connection()
    cursor = None
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, params or ())
        if cursor.with_rows:
            result = cursor.fetchone() if fetch_one else cursor.fetchall()
        else:
            result = None
        connection.commit()
        return result
    except Error:
        connection.rollback()
        logger.exception("Unable to execute database query")
        raise
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()