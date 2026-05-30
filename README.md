# A-1 Cycle Mart — Flask + SQLite Web App

## Project Structure

```
a1cyclemart/
├── app.py               # Flask backend + all API routes
├── requirements.txt     # Python dependencies
├── cyclemart.db         # SQLite database (auto-created on first run)
└── templates/
    └── index.html       # Full frontend (HTML/CSS/JS)
```

## Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the app
```bash
python app.py
```

### 3. Open in browser
```
http://localhost:5000
```

The SQLite database (`cyclemart.db`) is created automatically with seed data on first run.

---

## Database Schema

### `products`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER PK | Auto-increment |
| name | TEXT | Product name |
| category | TEXT | cycle / accessory / part |
| description | TEXT | Short description |
| price | REAL | Price in INR |
| stock | INTEGER | Available stock |
| icon | TEXT | Emoji icon |
| created_at | TEXT | Timestamp |

### `services`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER PK | Auto-increment |
| name | TEXT | Service name |
| description | TEXT | What's included |
| price | REAL | Price in INR |
| duration | TEXT | Estimated time |
| icon | TEXT | Emoji icon |

### `bookings`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER PK | Auto-increment |
| customer_name | TEXT | Customer name |
| phone | TEXT | Phone number |
| service_id | INTEGER FK | → services.id |
| cycle_model | TEXT | Cycle brand/model |
| booking_date | TEXT | Appointment date |
| notes | TEXT | Extra notes |
| status | TEXT | pending / confirmed / completed |
| created_at | TEXT | Timestamp |

### `orders`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER PK | Auto-increment |
| customer_name | TEXT | Customer name |
| contact | TEXT | Phone/email |
| address | TEXT | Delivery address |
| payment_method | TEXT | UPI / Card / Net Banking / Cash |
| subtotal | REAL | Before discount |
| discount | REAL | Discount amount |
| total | REAL | Final amount |
| status | TEXT | pending / paid / cancelled |
| created_at | TEXT | Timestamp |

### `order_items`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER PK | Auto-increment |
| order_id | INTEGER FK | → orders.id |
| product_id | INTEGER FK | → products.id |
| quantity | INTEGER | Quantity ordered |
| unit_price | REAL | Price at time of purchase |

### `payments`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER PK | Auto-increment |
| order_id | INTEGER FK | → orders.id (nullable) |
| booking_id | INTEGER FK | → bookings.id (nullable) |
| amount | REAL | Amount paid |
| method | TEXT | Payment method |
| transaction_ref | TEXT | Unique transaction ID |
| status | TEXT | success / failed |
| paid_at | TEXT | Timestamp |

---

## API Endpoints

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/products` | List products (filter: `?category=cycle`) |
| GET | `/api/products/<id>` | Single product detail |
| GET | `/api/services` | List all services |
| POST | `/api/bookings` | Create a service booking |
| GET | `/api/bookings` | List all bookings |
| POST | `/api/orders` | Create order + payment |
| GET | `/api/orders` | List all orders |
| POST | `/api/payments/booking` | Pay for a booking |
| GET | `/api/admin/stats` | Dashboard statistics |

---

## Promo Codes
| Code | Discount |
|------|----------|
| CYCLE10 | 10% off |

---

## Extending the App

- **Real payments**: Integrate Razorpay or Cashfree by replacing the payment endpoint
- **Auth**: Add Flask-Login for admin authentication
- **Images**: Add a product image upload endpoint using `werkzeug.utils.secure_filename`
- **Email**: Use Flask-Mail to send booking confirmations
