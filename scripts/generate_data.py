
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

# ---------------------------------------
# Configuration
# ---------------------------------------

random.seed(42)

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "generated"

OUTPUT_DIR.mkdir(exist_ok=True)

def write_csv(filename, rows, columns):
    filepath = OUTPUT_DIR / filename

    with open(filepath, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print(f"{filename}: {len(rows)} records generated")


# ---------------------------------------
# 1. Customers
# ---------------------------------------

# Change 3: expanded first name pool (30 names, up from 10)
first_names = [
    "James", "John", "Robert", "Michael", "William",
    "David", "Richard", "Joseph", "Thomas", "Charles",
    "Mary", "Patricia", "Jennifer", "Linda", "Barbara",
    "Emily", "Sarah", "Jessica", "Karen", "Lisa",
    "Priya", "Ananya", "Sandeep", "Ravi", "Meera",
    "Chen", "Wei", "Sofia", "Carlos", "Fatima",
]

# Change 1: added last name pool
last_names = [
    "Smith", "Johnson", "Williams", "Brown", "Jones",
    "Garcia", "Miller", "Davis", "Wilson", "Taylor",
    "Anderson", "Thomas", "Jackson", "White", "Harris",
    "Martin", "Thompson", "Young", "Allen", "King",
    "Patel", "Sharma", "Kumar", "Singh", "Nair",
    "Zhang", "Wang", "Rossi", "Lopez", "Ahmed",
]

cities = [
    "Memphis", "New York", "Chicago",
    "Dallas", "Los Angeles", "Houston",
]

# Change 2: multiple email domains with weighted distribution
email_domains = ["gmail.com", "yahoo.com", "outlook.com", "example.com"]
email_weights = [40, 25, 20, 15]

customers = []

for customer_id in range(1, 101):
    first_name = random.choice(first_names)
    last_name  = random.choice(last_names)
    domain     = random.choices(email_domains, weights=email_weights)[0]

    customers.append({
        "customer_id":        customer_id,
        "first_name":         first_name,
        "last_name":          last_name,
        "city":               random.choice(cities),
        "email":              f"{first_name.lower()}.{last_name.lower()}{customer_id}@{domain}",
        "registration_date":  (
            datetime(2024, 1, 1) +
            timedelta(days=random.randint(0, 364))
        ).strftime("%Y-%m-%d"),
    })

write_csv(
    "customers.csv",
    customers,
    ["customer_id", "first_name", "last_name", "city",
     "email", "registration_date"],
)


# ---------------------------------------
# 2. Products
# ---------------------------------------

# Change 4: category-aware product names
category_products = {
    "Electronics": [
        "Wireless Headphones", "USB-C Hub", "Mechanical Keyboard",
        "Bluetooth Speaker", "Portable Charger", "Webcam HD",
        "Smart Watch", "Laptop Stand",
    ],
    "Clothing": [
        "Running Jacket", "Slim Fit Jeans", "Cotton T-Shirt",
        "Wool Sweater", "Cargo Shorts", "Fleece Hoodie",
        "Denim Jacket", "Linen Shirt",
    ],
    "Books": [
        "Data Engineering Fundamentals", "Clean Code",
        "Designing Data-Intensive Applications", "The Pragmatic Programmer",
        "SQL Performance Explained", "Python Crash Course",
        "Invisible Man", "Atomic Habits",
    ],
    "Home": [
        "Bamboo Cutting Board", "Stainless Steel Kettle",
        "Non-Stick Frying Pan", "Memory Foam Pillow",
        "Ceramic Mug Set", "Blackout Curtains",
        "Air Purifier", "Digital Kitchen Scale",
    ],
    "Sports": [
        "Resistance Bands Set", "Yoga Mat", "Jump Rope",
        "Foam Roller", "Water Bottle 1L", "Gym Gloves",
        "Dumbbell Pair 5kg", "Skipping Rope",
    ],
}

categories = list(category_products.keys())
products = []

for product_id in range(1, 31):
    category = random.choice(categories)
    name     = random.choice(category_products[category])

    products.append({
        "product_id":   product_id,
        "product_name": f"{name} (P{product_id})",
        "category":     category,
        "price":        round(random.uniform(10, 500), 2),
    })

write_csv(
    "products.csv",
    products,
    ["product_id", "product_name", "category", "price"],
)


# ---------------------------------------
# 3. Orders
# ---------------------------------------

# Change 8: lifecycle-aware order status weights
# DELIVERED 55%, SHIPPED 20%, PLACED 15%, CANCELLED 10%
order_statuses        = ["DELIVERED", "SHIPPED", "PLACED", "CANCELLED"]
order_status_weights  = [55, 20, 15, 10]

# Build a lookup for customer registration dates
# (needed for Change 5: order dates relative to registration)
cust_reg_map = {
    str(c["customer_id"]): datetime.strptime(c["registration_date"], "%Y-%m-%d")
    for c in customers
}

orders = []

for order_id in range(1, 501):
    customer_id  = random.randint(1, 100)
    reg_date     = cust_reg_map[str(customer_id)]

    # Change 5: order date is 1–540 days after the customer registered
    order_date   = reg_date + timedelta(days=random.randint(1, 540))
    order_status = random.choices(order_statuses, weights=order_status_weights)[0]

    orders.append({
        "order_id":     order_id,
        "customer_id":  customer_id,
        "order_date":   order_date.strftime("%Y-%m-%d"),
        "order_status": order_status,
    })

write_csv(
    "orders.csv",
    orders,
    ["order_id", "customer_id", "order_date", "order_status"],
)


# ---------------------------------------
# 4. Order Items
# ---------------------------------------

order_items = []
item_id = 1

for order in orders:
    number_of_items = random.randint(1, 5)

    for _ in range(number_of_items):
        product  = random.choice(products)
        quantity = random.randint(1, 4)

        order_items.append({
            "order_item_id": item_id,
            "order_id":      order["order_id"],
            "product_id":    product["product_id"],
            "quantity":      quantity,
            "unit_price":    product["price"],
        })

        item_id += 1

write_csv(
    "order_items.csv",
    order_items,
    ["order_item_id", "order_id", "product_id",
     "quantity", "unit_price"],
)


# ---------------------------------------
# 5. Payments
# ---------------------------------------

# Change 7 + 9: payment status conditioned on order status,
# with weighted distributions that keep a small intentional
# percentage of anomalies for quarantine / anomaly-detection testing.
#
# DELIVERED  -> mostly SUCCESS, rare FAILED/PENDING  (~5% anomaly)
# CANCELLED  -> mostly FAILED/PENDING, rare SUCCESS  (~8% anomaly)
# PLACED     -> mix of SUCCESS/PENDING, small FAILED
# SHIPPED    -> mostly SUCCESS/PENDING, small FAILED
#
# Change 4 (payment method): kept as-is for future business-rule validation.

payment_status_weights = {
    "DELIVERED": {"statuses": ["SUCCESS", "FAILED",  "PENDING"], "weights": [92,  5,  3]},
    "CANCELLED": {"statuses": ["FAILED",  "PENDING", "SUCCESS"], "weights": [60, 30, 10]},
    "PLACED":    {"statuses": ["SUCCESS", "PENDING", "FAILED"],  "weights": [70, 20, 10]},
    "SHIPPED":   {"statuses": ["SUCCESS", "PENDING", "FAILED"],  "weights": [70, 20, 10]},
}

payment_methods = ["CREDIT_CARD", "PAYPAL", "DEBIT_CARD"]

payments = []

for payment_id, order in enumerate(orders, start=1):
    order_status   = order["order_status"]
    config         = payment_status_weights[order_status]
    payment_status = random.choices(config["statuses"], weights=config["weights"])[0]

    order_date     = datetime.strptime(order["order_date"], "%Y-%m-%d")
    # Change 6: payment date is 0–3 days after the order date
    payment_lag    = random.randint(0, 3)
    payment_date   = order_date + timedelta(days=payment_lag)

    payments.append({
        "payment_id":     payment_id,
        "order_id":       order["order_id"],
        "payment_method": random.choice(payment_methods),
        "payment_status": payment_status,
        "payment_date":   payment_date.strftime("%Y-%m-%d"),
    })

write_csv(
    "payments.csv",
    payments,
    ["payment_id", "order_id", "payment_method",
     "payment_status", "payment_date"],
)

print("\nAll five datasets generated successfully!")
