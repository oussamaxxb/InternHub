import mysql.connector
from mysql.connector import Error

def get_db_connection():
    try:
        connection = mysql.connector.connect(
            host='localhost',
            user='root',      # المستخدم الافتراضي في XAMPP
            password='',      # اتركه فارغاً إذا كنت تستخدم XAMPP الافتراضي
            database='internhub_db'
        )
        if connection.is_connected():
            return connection
            
    except Error as e:
        print(f"خطأ أثناء الاتصال بـ MySQL: {e}")
        return None