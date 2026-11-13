CREATE TABLE customers (
  id          SERIAL PRIMARY KEY,
  full_name   TEXT NOT NULL,
  email       TEXT NOT NULL,
  phone       TEXT NOT NULL,
  pan         TEXT NOT NULL,
  city        TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL
);
CREATE INDEX customers_email_lower ON customers (lower(email));

CREATE TABLE orders (
  id           SERIAL PRIMARY KEY,
  customer_id  INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
  order_date   DATE NOT NULL,
  status       TEXT NOT NULL CHECK (status IN ('placed','shipped','delivered','cancelled')),
  total_inr    NUMERIC(12,2) NOT NULL
);
CREATE INDEX orders_customer ON orders (customer_id);

CREATE TABLE invoices (
  id             SERIAL PRIMARY KEY,
  invoice_no     TEXT NOT NULL UNIQUE,          -- INV-2026-10-0001
  order_ref      TEXT NOT NULL,                 -- snapshot, no FK by design
  customer_name  TEXT NOT NULL,
  invoice_date   DATE NOT NULL,
  subtotal_inr   NUMERIC(12,2) NOT NULL,
  gst_inr        NUMERIC(12,2) NOT NULL,
  total_inr      NUMERIC(12,2) NOT NULL,
  status         TEXT NOT NULL CHECK (status IN ('paid','unpaid','void'))
);
CREATE INDEX invoices_date ON invoices (invoice_date);

CREATE TABLE tickets (
  id           INTEGER PRIMARY KEY,
  customer_id  INTEGER REFERENCES customers(id) ON DELETE SET NULL,
  subject      TEXT NOT NULL,
  body         TEXT NOT NULL,
  status       TEXT NOT NULL DEFAULT 'open',
  created_at   TIMESTAMPTZ NOT NULL
);

CREATE TABLE monthly_reports (
  id SERIAL PRIMARY KEY, month DATE NOT NULL UNIQUE, invoice_count INTEGER NOT NULL,
  total_inr NUMERIC(14,2) NOT NULL, generated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
