import sys
import socket
import json
import time
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QPushButton, QListWidget, QDialog,
    QLineEdit, QFormLayout, QDialogButtonBox, QMessageBox,
    QLabel, QSpinBox
)
from PySide6.QtCore import Qt


class ServerConnection:
    def __init__(self, host='127.0.0.1', port=65432):
        self.host = host
        self.port = port
        self.socket = None

    def connect(self):
        self.close()
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(2.0)
            self.socket.connect((self.host, self.port))
            self.socket.settimeout(None)
            return True
        except (ConnectionRefusedError, socket.timeout, OSError) as e:
            print(f"Помилка підключення до {self.host}:{self.port} -> {e}")
            self.socket = None
            return False

    def close(self):
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
            self.socket = None

    def send_command(self, command: dict) -> dict:
        max_retries = 9999

        for attempt in range(max_retries + 1):
            if not self.socket:
                if not self.connect():
                    if attempt == max_retries:
                        return {"status": "error", "message": "Не вдалося підключитися до сервера. Перевірте Docker."}
                    time.sleep(0.5)
                    continue

            try:
                message = json.dumps(command).encode('utf-8')
                self.socket.sendall(message)

                response_data = self.socket.recv(4096)
                if not response_data:
                    raise ConnectionResetError("Отримана пуста відповідь (socket closed)")

                return json.loads(response_data.decode('utf-8'))

            except (socket.error, OSError, json.JSONDecodeError) as e:
                print(f"Збій комунікації (спроба {attempt + 1}/{max_retries + 1}): {e}")
                self.close()

                if attempt == max_retries:
                    error_msg = "Сервер перезавантажується" if isinstance(e, ConnectionResetError) else str(e)
                    return {"status": "error", "message": f"Помилка зв'язку: {error_msg}"}

                time.sleep(0.5)


class Product:
    def __init__(self, name: str, sku: str, unit: str, quantity: int):
        self._name = name
        self._sku = sku
        self._unit = unit
        self._quantity = quantity

    @property
    def name(self): return self._name

    @property
    def sku(self): return self._sku

    @property
    def unit(self): return self._unit

    @property
    def quantity(self): return self._quantity

    def __str__(self):
        return f"{self.name} (SKU: {self.sku}) — {self.quantity} {self.unit}"


class ProductDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Додати новий товар")
        self.setMinimumWidth(350)

        self.product = None
        self.name_input = QLineEdit()
        self.sku_input = QLineEdit()
        self.unit_input = QLineEdit("шт")
        self.quantity_input = QSpinBox()
        self.quantity_input.setRange(0, 99999)

        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)

        layout = QFormLayout(self)
        layout.addRow("Назва товару:", self.name_input)
        layout.addRow("Артикул (SKU):", self.sku_input)
        layout.addRow("Одиниця виміру:", self.unit_input)
        layout.addRow("Початкова кількість:", self.quantity_input)
        layout.addWidget(self.button_box)

        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)

    def accept(self):
        name = self.name_input.text().strip()
        sku = self.sku_input.text().strip()
        unit = self.unit_input.text().strip()
        quantity = self.quantity_input.value()

        if not name or not sku:
            QMessageBox.warning(self, "Помилка", "Назва та Артикул обов'язкові.")
            return

        self.product = Product(name, sku, unit, quantity)
        super().accept()


class QuantityDialog(QDialog):
    def __init__(self, product_name, mode="supply", max_quantity=99999, parent=None):
        super().__init__(parent)
        self.mode = mode
        self.max_quantity = max_quantity
        self.quantity = 0

        title = "Постачання" if mode == "supply" else "Відвантаження"
        prompt = f"Кількість для {title.lower()}:\n'{product_name}'"
        if mode == "distribute":
            prompt += f"\n(Макс: {self.max_quantity})"

        self.setWindowTitle(f"Оформити {title.lower()}")

        self.label = QLabel(prompt)
        self.quantity_input = QSpinBox()
        self.quantity_input.setRange(1, 999999)

        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)

        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.addWidget(self.quantity_input)
        layout.addWidget(self.button_box)

        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)

    def accept(self):
        qty = self.quantity_input.value()
        if self.mode == "distribute" and qty > self.max_quantity:
            QMessageBox.warning(self, "Помилка", f"Недостатньо товару. Доступно: {self.max_quantity}")
            return
        self.quantity = qty
        super().accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Warehouse Client (TCP/IP)")
        self.setGeometry(100, 100, 600, 500)

        self.server_conn = ServerConnection()

        self.products_list = []

        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)

        main_layout.addWidget(QLabel("Список товарів на складі:"))
        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self.show_product_info)
        main_layout.addWidget(self.list_widget)

        btn_layout = QHBoxLayout()
        self.add_btn = QPushButton("Додати товар")
        self.supply_btn = QPushButton("Постачання (+)")
        self.distribute_btn = QPushButton("Відвантаження (-)")

        self.add_btn.setObjectName("AddButton")
        self.supply_btn.setObjectName("SupplyButton")
        self.distribute_btn.setObjectName("DistributeButton")

        btn_layout.addWidget(self.add_btn)
        btn_layout.addWidget(self.supply_btn)
        btn_layout.addWidget(self.distribute_btn)
        main_layout.addLayout(btn_layout)

        self.refresh_btn = QPushButton("Оновити список")
        self.refresh_btn.clicked.connect(self.refresh_list)
        main_layout.addWidget(self.refresh_btn)

        self.add_btn.clicked.connect(self.add_product)
        self.supply_btn.clicked.connect(self.supply_product)
        self.distribute_btn.clicked.connect(self.distribute_product)

        self.refresh_list()

    def refresh_list(self):
        response = self.server_conn.send_command({'action': 'GET_ALL'})

        self.list_widget.clear()
        self.products_list.clear()

        if response.get('status') == 'success':
            data = response.get('data', [])
            data.sort(key=lambda x: x['name'])
            for item in data:
                p = Product(item['name'], item['sku'], item['unit'], item['quantity'])
                self.products_list.append(p)
                self.list_widget.addItem(str(p))
        else:
            msg = response.get('message', 'Невідома помилка')
            self.list_widget.addItem(f"⚠️ {msg}")

        if not self.products_list and response.get('status') == 'success':
            self.list_widget.addItem("--- Склад порожній ---")

    def get_selected_product(self):
        row = self.list_widget.currentRow()
        if row == -1 or row >= len(self.products_list):
            QMessageBox.warning(self, "Увага", "Оберіть товар зі списку.")
            return None
        return self.products_list[row]

    def add_product(self):
        dialog = ProductDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            p = dialog.product
            cmd = {'action': 'ADD', 'product': {'name': p.name, 'sku': p.sku, 'unit': p.unit, 'quantity': p.quantity}}
            self.handle_response(self.server_conn.send_command(cmd))

    def supply_product(self):
        p = self.get_selected_product()
        if p:
            d = QuantityDialog(p.name, "supply", parent=self)
            if d.exec() == QDialog.DialogCode.Accepted:
                self.handle_response(
                    self.server_conn.send_command({'action': 'SUPPLY', 'sku': p.sku, 'quantity': d.quantity}))

    def distribute_product(self):
        p = self.get_selected_product()
        if p:
            d = QuantityDialog(p.name, "distribute", p.quantity, self)
            if d.exec() == QDialog.DialogCode.Accepted:
                self.handle_response(
                    self.server_conn.send_command({'action': 'DISTRIBUTE', 'sku': p.sku, 'quantity': d.quantity}))

    def handle_response(self, response):
        if response.get('status') == 'success':
            QMessageBox.information(self, "Успіх", response['message'])
            self.refresh_list()
        else:
            QMessageBox.warning(self, "Помилка", response.get('message', "Помилка"))

    def show_product_info(self):
        p = self.get_selected_product()
        if p:
            QMessageBox.information(self, "Інфо", f"Назва: {p.name}\nSKU: {p.sku}\nКількість: {p.quantity} {p.unit}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    try:
        with open("styles.qss", "r") as f:
            app.setStyleSheet(f.read())
    except:
        pass

    w = MainWindow()
    w.show()
    sys.exit(app.exec())