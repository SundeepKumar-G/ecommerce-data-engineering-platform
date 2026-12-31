
import csv
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "generated"

def read_csv(filename):
    with open(DATA_DIR / filename, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))

customers = read_csv("customers.csv")
products = read_csv("products.csv")
orders = read_csv("orders.csv")
order_items = read_csv("order_items.csv")
payments = read_csv("payments.csv")

customer_ids = {row["customer_id"] for row in customers}
product_ids = {row["product_id"] for row in products}
order_ids = {row["order_id"] for row in orders}

invalid_customers = [
    row for row in orders
    if row["customer_id"] not in customer_ids
]

invalid_orders = [
    row for row in order_items
    if row["order_id"] not in order_ids
]

invalid_products = [
    row for row in order_items
    if row["product_id"] not in product_ids
]

invalid_payment_orders = [
    row for row in payments
    if row["order_id"] not in order_ids
]

print("DATA QUALITY REPORT")
print("-------------------")
print("Customers:", len(customers))
print("Products:", len(products))
print("Orders:", len(orders))
print("Order items:", len(order_items))
print("Payments:", len(payments))

print("\nREFERENTIAL INTEGRITY")
print("Invalid customer references:", len(invalid_customers))
print("Invalid order references:", len(invalid_orders))
print("Invalid product references:", len(invalid_products))
print("Invalid payment references:", len(invalid_payment_orders))

assert not invalid_customers
assert not invalid_orders
assert not invalid_products
assert not invalid_payment_orders

print("\nAll relationship checks passed!")
