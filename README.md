# SmartAir

SmartAir is a smart home climate and energy management system built for the
TOBB ETÜ BIL 372 Database Systems course project.

A home owner controls the air conditioners of the home, plans weekly comfort
schedules, follows solar production, battery charge and energy cost, orders
devices and reports faults. SmartAir staff manage users, products, fault reports
and planned power outages, and analyse the data with complex SQL queries.

## Technologies

- **Database:** PostgreSQL 18
- **Application:** Python, Streamlit (web interface)
- **Database connection:** ODBC (psqlODBC driver + pyodbc)
- **Other:** pandas (query results as tables), Git / GitHub

The application has three layers:

```
views/ (Streamlit screens)  ->  services/ (SQL, transactions)  ->  db.py (ODBC)  ->  PostgreSQL
```

## Repository structure

| Path | Content |
|---|---|
| `sql/01_schema.sql` | 15 tables, keys, CHECK / UNIQUE / FOREIGN KEY constraints, trigger |
| `sql/02_indexes.sql` | 10 secondary indexes |
| `sql/03_roles.sql` | Roles and privileges (GRANT / REVOKE) |
| `sql/04_views.sql` | Views |
| `sql/05_queries.sql` | Complex analytical queries Q1–Q5 |
| `sql/demo_index.sql` | Query plans with and without an index (EXPLAIN ANALYZE) |
| `datagen/generate.py` | Synthetic data generator (standard library only, seed 42) |
| `datagen/load.sql` | Bulk load of the generated CSV files |
| `app/` | Streamlit application (`app.py`, `auth.py`, `db.py`, `services/`, `views/`) |
| `Docs/` | Interim report, project definition, index comparison results |

## Requirements

- PostgreSQL 18 (with `psql`)
- psqlODBC driver, 64-bit (installed with PostgreSQL Stack Builder or from https://odbc.postgresql.org/)
- Python 3.11 or newer

On Windows, `psql` is in `C:\Program Files\PostgreSQL\18\bin`. Add this folder to
`PATH`, or write the full path instead of `psql` in the commands below.

## Setup

Run every command from the **project root** (the folder that contains `sql/`,
`datagen/` and `app/`), because `load.sql` reads the CSV files with relative paths.

**1. Install the Python packages**

```
py -m pip install -r requirements.txt
```

**2. Create the database**

```
psql -U postgres -c "CREATE DATABASE smartair ENCODING 'UTF8'"
```

**3. Build the database (in this order)**

```
psql -U postgres -d smartair -f sql/01_schema.sql
py datagen/generate.py
psql -U postgres -d smartair -f datagen/load.sql
psql -U postgres -d smartair -f sql/02_indexes.sql
psql -U postgres -d smartair -f sql/03_roles.sql
psql -U postgres -d smartair -f sql/04_views.sql
```

- `generate.py` writes the CSV files to `datagen/out/` (about 1.37 million
  measurements and 300,000 commands). The data ends at the moment the script
  runs, so run it again shortly before a demo to keep "last 7 days" screens full.
- The data is loaded before the indexes are created, because bulk loading is
  faster without indexes.
- `03_roles.sql` creates the login roles the application uses:
  `app_customer`, `app_admin` and `app_analyst`.

**4. Configure the connection**

Copy `app/config.example.ini` as `app/config.ini` and check the values.
The `driver` value must match the driver name shown in
*ODBC Data Sources (64-bit) > Drivers* (with the PostgreSQL 18 installer it is
`PostgreSQL ODBC Driver(UNICODE)`, which is already the value in the example file).
`config.ini` is not uploaded to GitHub.

**5. Start the application**

```
py -m streamlit run app/app.py
```

The application opens in the browser at http://localhost:8501.

## Demo accounts

All demo customer accounts belong to the same home (Çankaya, Ankara).

| E-mail | Password | Role |
|---|---|---|
| demo@smartair.com | demo123 | Customer, home owner |
| sena.ozturk7@example.com | customer123 | Customer, home member |
| yusuf.cetin8@example.com | customer123 | Customer, guest (view only) |
| admin@smartair.com | admin123 | SmartAir staff (admin) |

Every other generated customer account also uses the password `customer123`.
There is no separate analyst account: the **Analytics** screen of the admin menu
runs its queries as the `app_analyst` database role.

## Analytical queries and index demo

- `sql/05_queries.sql` can be run in pgAdmin or psql, for example as `app_analyst`.
  The same queries and their plans are also on the **Analytics** screen.
- The index comparison drops each index inside a transaction and rolls it back,
  so it needs the database owner and is run from psql:

```
psql -U postgres -d smartair -f sql/demo_index.sql
```

The database is unchanged afterwards. Example output: `Docs/demo_index_sonuc.txt`.
