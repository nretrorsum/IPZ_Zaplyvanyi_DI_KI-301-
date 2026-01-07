import unittest
import socket
import json
import random
import time

SERVER_HOST = '127.0.0.1'
SERVER_PORT = 65432


class TestWarehouseServer(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.test_sku = f"TEST_SKU_{random.randint(1000, 9999)}"
        cls.test_product_name = f"Test Widget {random.randint(1, 100)}"
        print(f"\n--- Початок тестування для SKU: {cls.test_sku} ---")

    def send_request(self, command_dict):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(2)
                s.connect((SERVER_HOST, SERVER_PORT))

                s.sendall(json.dumps(command_dict).encode('utf-8'))

                data = s.recv(4096)
                if not data:
                    return None
                return json.loads(data.decode('utf-8'))
        except ConnectionRefusedError:
            self.fail("Не вдалося підключитися до сервера. Переконайтеся, що він запущений.")
        except Exception as e:
            self.fail(f"Помилка комунікації: {e}")

    def test_01_add_product_success(self):
        payload = {
            "action": "ADD",
            "product": {
                "sku": self.test_sku,
                "name": self.test_product_name,
                "unit": "шт",
                "quantity": 10
            }
        }
        response = self.send_request(payload)

        self.assertIsNotNone(response)
        self.assertEqual(response.get("status"), "success")
        print(f"[PASS] Додавання товару: {response.get('message')}")

    def test_02_add_product_duplicate(self):
        payload = {
            "action": "ADD",
            "product": {
                "sku": self.test_sku,
                "name": "Duplicate Name",
                "unit": "kg",
                "quantity": 5
            }
        }
        response = self.send_request(payload)

        self.assertIsNotNone(response)
        self.assertEqual(response.get("status"), "error")
        self.assertIn("вже існує", response.get("message", ""))
        print(f"[PASS] Обробка дубліката: {response.get('message')}")

    def test_03_supply_product(self):
        payload = {
            "action": "SUPPLY",
            "sku": self.test_sku,
            "quantity": 5
        }
        response = self.send_request(payload)

        self.assertEqual(response.get("status"), "success")
        self.assertIn("15", response.get("message", ""))
        print(f"[PASS] Постачання товару: {response.get('message')}")

    def test_04_distribute_product_success(self):
        payload = {
            "action": "DISTRIBUTE",
            "sku": self.test_sku,
            "quantity": 3
        }
        response = self.send_request(payload)

        self.assertEqual(response.get("status"), "success")
        self.assertIn("12", response.get("message", ""))
        print(f"[PASS] Відвантаження товару: {response.get('message')}")

    def test_05_distribute_product_fail(self):
        payload = {
            "action": "DISTRIBUTE",
            "sku": self.test_sku,
            "quantity": 100
        }
        response = self.send_request(payload)

        self.assertEqual(response.get("status"), "error")
        self.assertIn("Недостатньо товару", response.get("message", ""))
        print(f"[PASS] Блокування надмірного списання: {response.get('message')}")

    def test_06_get_all_products(self):
        payload = {"action": "GET_ALL"}
        response = self.send_request(payload)

        self.assertEqual(response.get("status"), "success")
        data = response.get("data", [])
        self.assertIsInstance(data, list)

        found_item = next((item for item in data if item["sku"] == self.test_sku), None)

        self.assertIsNotNone(found_item, "Тестовий товар не знайдено у списку GET_ALL")
        self.assertEqual(found_item['quantity'], 12)
        print(f"[PASS] Отримання списку: знайдено SKU {self.test_sku} із залишком {found_item['quantity']}")

    def test_07_invalid_json(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(2)
                s.connect((SERVER_HOST, SERVER_PORT))
                s.sendall(b"NOT A JSON STRING")
                data = s.recv(4096)
                response = json.loads(data.decode('utf-8'))

                self.assertEqual(response.get("status"), "error")
                self.assertEqual(response.get("message"), "Некоректний JSON.")
                print(f"[PASS] Обробка невалідного JSON: {response.get('message')}")
        except Exception as e:
            self.fail(f"Помилка тесту JSON: {e}")


if __name__ == '__main__':
    unittest.main(verbosity=2)