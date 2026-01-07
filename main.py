import socket
import threading
import json
import os
import time
import sys
import logging
import psycopg2
from psycopg2.extras import RealDictCursor


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("WarehouseServer")

HOST = '0.0.0.0'
PORT = 65432

DB_HOST = os.environ.get('DB_HOST', 'db')
DB_PORT = os.environ.get('DB_PORT', '5432')
DB_NAME = os.environ.get('DB_NAME', 'warehouse')
DB_USER = os.environ.get('DB_USER', 'admin')
DB_PASSWORD = os.environ.get('DB_PASSWORD', 'secretpassword')


class DatabaseManager:
    def __init__(self):
        self.wait_for_db()
        self.create_table()

    def get_connection(self):
        return psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )

    def wait_for_db(self):
        logger.info(f"Спроба підключення до БД {DB_HOST}:{DB_PORT}...")
        retries = 10
        while retries > 0:
            try:
                conn = self.get_connection()
                conn.close()
                logger.info("Успішне підключення до PostgreSQL!")
                return
            except psycopg2.OperationalError as e:
                logger.warning(f"БД ще не готова. Залишилось спроб: {retries}. Помилка: {e}")
                time.sleep(2)
                retries -= 1

        logger.critical("Не вдалося підключитися до БД після всіх спроб. Зупинка сервера.")
        sys.exit(1)

    def create_table(self):
        conn = self.get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute('''
                               CREATE TABLE IF NOT EXISTS products
                               (
                                   sku
                                   TEXT
                                   PRIMARY
                                   KEY,
                                   name
                                   TEXT
                                   NOT
                                   NULL,
                                   unit
                                   TEXT,
                                   quantity
                                   INTEGER
                                   NOT
                                   NULL
                               )
                               ''')
            conn.commit()
            logger.debug("Таблиця 'products' перевірена/створена.")
        except Exception as e:
            logger.error(f"Помилка ініціалізації таблиці: {e}", exc_info=True)
        finally:
            conn.close()


    def add_product(self, name: str, sku: str, unit: str, quantity: int):
        conn = self.get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute('''
                               INSERT INTO products (sku, name, unit, quantity)
                               VALUES (%s, %s, %s, %s)
                               ''', (sku, name, unit, quantity))
            conn.commit()
            logger.info(f"Додано товар: {name} (SKU: {sku})")
            return {"status": "success", "message": "Товар успішно додано."}
        except psycopg2.errors.UniqueViolation:
            conn.rollback()
            logger.warning(f"Спроба додати дублікат SKU: {sku}")
            return {"status": "error", "message": f"Товар з артикулом {sku} вже існує."}
        except Exception as e:
            conn.rollback()
            logger.error(f"Помилка додавання товару: {e}", exc_info=True)
            return {"status": "error", "message": f"Помилка при додаванні: {e}"}
        finally:
            conn.close()

    def update_quantity(self, sku: str, quantity_change: int):
        conn = self.get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT quantity FROM products WHERE sku = %s", (sku,))
                result = cursor.fetchone()

                if result is None:
                    logger.warning(f"Спроба оновлення неіснуючого SKU: {sku}")
                    return {"status": "error", "message": f"Товар {sku} не знайдено."}

                current_quantity = result[0]
                new_quantity = current_quantity + quantity_change

                if new_quantity < 0:
                    logger.warning(
                        f"Недостатньо товару SKU {sku}. Поточно: {current_quantity}, запит: {abs(quantity_change)}")
                    return {"status": "error", "message": f"Недостатньо товару. Є лише: {current_quantity}."}

                cursor.execute('UPDATE products SET quantity = %s WHERE sku = %s', (new_quantity, sku))
            conn.commit()

            action = "постачання" if quantity_change > 0 else "відвантаження"
            logger.info(f"Успішне {action} для SKU {sku}. Зміна: {quantity_change}. Новий залишок: {new_quantity}")
            return {"status": "success", "message": f"Успішне {action}. Нова кількість: {new_quantity}"}
        except Exception as e:
            conn.rollback()
            logger.error(f"Помилка оновлення кількості: {e}", exc_info=True)
            return {"status": "error", "message": f"Помилка: {e}"}
        finally:
            conn.close()

    def get_all_products(self):
        conn = self.get_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute("SELECT name, sku, unit, quantity FROM products")
                products = cursor.fetchall()
            logger.debug(f"Запитано список товарів. Знайдено: {len(products)} шт.")
            return {"status": "success", "data": products}
        except Exception as e:
            logger.error(f"Помилка читання списку товарів: {e}", exc_info=True)
            return {"status": "error", "message": f"Помилка читання: {e}"}
        finally:
            conn.close()


db_manager = DatabaseManager()



def handle_client(conn, addr):
    logger.info(f"Нове підключення: {addr}")
    try:
        while True:
            data = conn.recv(4096)
            if not data: break
            try:
                command = json.loads(data.decode('utf-8'))
                logger.debug(f"CMD від {addr}: {command}")
                response = process_command(command)
            except json.JSONDecodeError:
                logger.warning(f"Отримано некоректний JSON від {addr}")
                response = {"status": "error", "message": "Некоректний JSON."}

            conn.sendall(json.dumps(response).encode('utf-8'))
    except ConnectionResetError:
        logger.info(f"Клієнт {addr} примусово розірвав з'єднання.")
    except Exception as e:
        logger.error(f"Помилка з'єднання {addr}: {e}", exc_info=True)
    finally:
        conn.close()
        logger.info(f"Відключено: {addr}")


def process_command(command: dict) -> dict:
    action = command.get('action')
    if action == 'ADD':
        p = command.get('product', {})
        return db_manager.add_product(p.get('name'), p.get('sku'), p.get('unit'), p.get('quantity', 0))
    elif action == 'SUPPLY':
        return db_manager.update_quantity(command.get('sku'), command.get('quantity'))
    elif action == 'DISTRIBUTE':
        return db_manager.update_quantity(command.get('sku'), -command.get('quantity'))
    elif action == 'GET_ALL':
        return db_manager.get_all_products()
    else:
        logger.warning(f"Отримано невідому команду: {action}")
        return {"status": "error", "message": "Невідома команда."}


def start_server():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, PORT))
        s.listen()
        logger.info(f"=== Сервер Warehouse (UV Edition) запущено на порту {PORT} ===")

        try:
            while True:
                conn, addr = s.accept()
                t = threading.Thread(target=handle_client, args=(conn, addr))
                t.daemon = True
                t.start()
        except KeyboardInterrupt:
            logger.info("Отримано сигнал зупинки. Завершення роботи...")
        except Exception as e:
            logger.critical(f"Критична помилка сервера: {e}", exc_info=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    start_server()