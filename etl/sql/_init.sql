-- Drop Core tables
DROP TABLE IF EXISTS gold.date CASCADE;
DROP TABLE IF EXISTS gold.flat_type CASCADE;
DROP TABLE IF EXISTS gold.place_type CASCADE;
DROP TABLE IF EXISTS gold.product CASCADE;
DROP TABLE IF EXISTS gold.owner CASCADE;
DROP TABLE IF EXISTS gold.location CASCADE;
DROP TABLE IF EXISTS gold.resource_history CASCADE;
DROP TABLE IF EXISTS gold.resource CASCADE;
DROP TABLE IF EXISTS gold.building_value CASCADE;
DROP TABLE IF EXISTS gold.building CASCADE;
DROP TABLE IF EXISTS gold.income CASCADE;
DROP TABLE IF EXISTS gold.occupancy CASCADE;
DROP TABLE IF EXISTS gold.beds CASCADE;
DROP TABLE IF EXISTS gold.booking CASCADE;
DROP TABLE IF EXISTS gold.marketplace CASCADE;

-- Drop retired tables (general ledger and mapping of SAP): no longer created, dropped from existing DWs
DROP TABLE IF EXISTS gold.gl CASCADE;
DROP TABLE IF EXISTS gold.mapping CASCADE;


-- -------------------------------------
-- Dates
-- -------------------------------------

-- Create dates table
CREATE TABLE gold.date (
  "date" date NOT NULL,
  "day" int2 NOT NULL,
  "dow" int2 NOT NULL,
  "downame" varchar NOT NULL,
  "week" int2 NOT NULL,
  "month" int2 NOT NULL,
  "monthname" varchar NOT NULL,
  "monthshort" varchar NOT NULL,
  "year" int2 NOT NULL,
  "quarter" int2 NOT NULL,
  "quartername" varchar NOT NULL,
  "semester" int2 NOT NULL,
  "semestername" varchar NOT NULL,
  "yearsemester" varchar NOT NULL,
  "yearquarter" varchar NOT NULL,
  "yearmonth" varchar NOT NULL,
  "yearweek" varchar NOT NULL,
CONSTRAINT date_pk PRIMARY KEY ("date")
);

-- Insert dates
INSERT INTO gold."date" (
  "date", "day", "dow", "downame", "week", "month", "monthname", "monthshort", "year", "quarter", "quartername", 
  "semester", "semestername", "yearsemester", "yearquarter", "yearmonth", "yearweek"
)
SELECT
  d::DATE AS "date",
  EXTRACT(DAY FROM d) AS "day",
  EXTRACT(ISODOW FROM d) AS "dow",
  (ARRAY['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'])[EXTRACT(ISODOW FROM d)],
  EXTRACT(WEEK FROM d) AS "week",
  EXTRACT(MONTH FROM d) AS "month",
  (ARRAY['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'])[EXTRACT(MONTH FROM d)] AS "monthname",
  (ARRAY['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])[EXTRACT(MONTH FROM d)] AS "monthshort",
  EXTRACT(YEAR FROM d) AS "year",
  EXTRACT(QUARTER FROM d) AS "quarter",
  'Q' || EXTRACT(QUARTER FROM d)::TEXT AS "quartername",
  CASE WHEN EXTRACT(MONTH FROM d) <= 6 THEN 1 ELSE 2 END AS "semester",
  CASE WHEN EXTRACT(MONTH FROM d) <= 6 THEN 'S1' ELSE 'S2' END AS "semestername",
  EXTRACT(YEAR FROM d)::TEXT || '-' || CASE WHEN EXTRACT(MONTH FROM d) <= 6 THEN 'S1' ELSE 'S2' END AS "yearsemester",
  EXTRACT(YEAR FROM d)::TEXT || '-Q' || EXTRACT(QUARTER FROM d)::TEXT AS "yearquarter",
  TO_CHAR(d, 'YYYY-MM') AS "yearmonth",
  TO_CHAR(d, 'YYYY-WW') AS "yearweek"
FROM
  generate_series('2024-01-01'::DATE, '2030-12-31'::DATE, '1 day') AS d;


-- -------------------------------------
-- Dimensions
-- -------------------------------------

-- Create owners table
CREATE TABLE gold.owner (
  "id" varchar NOT NULL,
  "type" varchar NOT NULL,
  "name" varchar NOT NULL,
  "order" int8 NOT NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT owner_pk PRIMARY KEY ("id")
);

-- Create product table
CREATE TABLE gold.product (
  "id" varchar NOT NULL,
  "type" varchar NOT NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT product_pk PRIMARY KEY ("id")
);

-- Create locations table
CREATE TABLE gold.location (
  "id" varchar NOT NULL,
  "province" varchar NOT NULL,
  "country" varchar NOT NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT location_pk PRIMARY KEY ("id")
);

-- Create flat type table
CREATE TABLE gold.flat_type (
  "id" varchar NOT NULL,
  "name" varchar NOT NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT flat_type_pk PRIMARY KEY ("id")
);

-- Create place type table
CREATE TABLE gold.place_type (
  "id" varchar NOT NULL,
  "group" varchar NOT NULL,
  "name" varchar NOT NULL,
  "order" int4 NOT NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT place_type_pk PRIMARY KEY ("id")
);

-- Create buildings table
CREATE TABLE gold.building (
  "id" varchar NOT NULL,
  "city" varchar NOT NULL,
  "name" varchar NOT NULL,
  "address" varchar DEFAULT NULL,
  "lat" numeric DEFAULT NULL,
  "lon" numeric DEFAULT NULL,
  "start_date" date DEFAULT NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT building_pk PRIMARY KEY ("id")
);

-- Create buildings value table
CREATE TABLE gold.building_value (
	"id" varchar NOT NULL,
	"building_id" varchar NOT NULL,
	"valuation_date" date NOT NULL,
	"valuation_type" varchar NOT NULL,
	"pre_capex_long_term" numeric(10, 2) NULL,
	"pre_capex_vacant" numeric(10, 2) NULL,
	"post_capex" numeric(10, 2) NULL,
	"eco_valuation" numeric(10, 2) NULL,
	"eco_rent_update" numeric(10, 2) NULL,
	"eco_refinance" numeric(10, 2) NULL,
	"rics_valuation" numeric(10, 2) NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT building_value_pk PRIMARY KEY ("id")
);

-- Create resources table
CREATE TABLE gold.resource (
  "id" varchar NOT NULL,
  "type" varchar NOT NULL,
  "owner" varchar NOT NULL,
  "location" varchar NOT NULL,
  "estabilised_date" date DEFAULT NULL,
  "building" varchar NOT NULL,
  "segment" varchar NOT NULL,
  "flat" varchar DEFAULT NULL,
  "flat_type" varchar DEFAULT NULL,
  "place_type" varchar DEFAULT NULL,
  "billing_type" varchar DEFAULT NULL,
  "area" numeric DEFAULT NULL,
  "area_woc" numeric DEFAULT NULL,
  "rooms" numeric DEFAULT NULL,
  "beds" numeric DEFAULT NULL,
  "renovation_date" date DEFAULT NULL,
  "energy_certificate" varchar DEFAULT NULL,
  "energy_certificate_rate" varchar DEFAULT NULL,
  "last_lau_date" date DEFAULT NULL,
  "last_lau_free_date" date DEFAULT NULL,
  "last_lau_rent" numeric(8,2) DEFAULT NULL,
  "max_lau_rent" numeric(8,2) DEFAULT NULL,
  "index_rent" numeric(8,2) DEFAULT NULL,
  "limit_type" varchar DEFAULT NULL,
  "max_rent" numeric(8,2) DEFAULT NULL,
  "max_services" numeric(8,2) DEFAULT NULL,
  "max_expenses" numeric(8,2) DEFAULT NULL,
  "max_furniture" numeric(8,2) DEFAULT NULL,
  "big_renovation_date" date DEFAULT NULL,
  "occupancy_certificate" varchar DEFAULT NULL,
  "max_utility" numeric(8,2) DEFAULT NULL,
  "hoa" bool DEFAULT NULL,
  "lau_applicable" bool DEFAULT NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT resource_pk PRIMARY KEY ("id"),
CONSTRAINT resource_owner_fk FOREIGN KEY ("owner") REFERENCES gold.owner("id"),
CONSTRAINT resource_location_fk FOREIGN KEY ("location") REFERENCES gold.location("id")
);


-- -------------------------------------
-- Facts
-- -------------------------------------

-- Create resource history table
CREATE TABLE gold.resource_history (
  "id" varchar NOT NULL,
  "date" date NOT NULL,

  "area" numeric NOT NULL,                -- Area m2
  "area_woc" numeric NULL,                -- Area m2 without commons
  "units" numeric NOT NULL,               -- Units (flats...)
  "rooms" numeric NOT NULL,               -- Rooms
  "beds" numeric NOT NULL,                -- Beds
  "data_type" varchar NOT NULL,           -- Real, OTB, Forecast...
  "resource" varchar NOT NULL,            -- Dimension resource
  "status" varchar NOT NULL,              -- COSHARING, LTC, LTNC, FTC, PRECAPEX, CAPEX, RETAIL, OTHER...
  "val_current" numeric DEFAULT NULL,     -- Current status valuation
  "val_residential" numeric DEFAULT NULL, -- Residential valuation
  "val_cosharing" numeric DEFAULT NULL,   -- Cosharing valuation
  "hash" varchar NULL,                    -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT resource_history_pk PRIMARY KEY ("id"),
CONSTRAINT resource_history_resource_fk FOREIGN KEY ("resource") REFERENCES gold.resource("id")
);

-- Create beds table
CREATE TABLE gold.beds (
  "id" varchar NOT NULL,
  "date" date NOT NULL,

  "available" int NOT NULL,
  "convertible" int NOT NULL,
  "beds" int NOT NULL,                  -- Converted beds
  "beds_cnv" numeric NOT NULL,          -- Convertible beds
  "beds_pot" numeric NOT NULL,          -- Potential beds
  "beds_cap" numeric NOT NULL,          -- Capex beds
  "beds_pre" numeric NOT NULL,          -- Pre capex beds
  "data_type" varchar NOT NULL,         -- Real, OTB, Forecast...
  "resource" varchar NOT NULL,          -- Dimension resource
  "val_current" numeric DEFAULT NULL,
  "val_residential" numeric DEFAULT NULL,
  "val_cosharing" numeric DEFAULT NULL,
  "limit_type" varchar DEFAULT NULL,    -- Libre, LAU, Indice...
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT beds_pk PRIMARY KEY ("id"),
CONSTRAINT beds_resource_fk FOREIGN KEY ("resource") REFERENCES gold.resource("id")
);

-- Create occupancy table
CREATE TABLE gold.occupancy (
  "id" varchar NOT NULL,
  "date" date NOT NULL,

  "booking" varchar DEFAULT NULL,
  "data_type" varchar NOT NULL,         -- Real, OTB, Forecast...
  "occupied" numeric NOT NULL,
  "occupied_t" numeric NOT NULL,
  "resource" varchar NOT NULL,          -- Dimension resource
  "sold" numeric NOT NULL,
  "sold_t" numeric NOT NULL,
  "stay_length" varchar NULL,           -- LONG, MEDIUM, SHORT, GROUP
  "book_type" varchar DEFAULT NULL,     -- Libre, Limitado, Recreativo...
  "limit_type" varchar DEFAULT NULL,    -- Libre, LAU, Indice...
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT occupancy_pk PRIMARY KEY ("id"),
CONSTRAINT occupancy_resource_fk FOREIGN KEY ("resource") REFERENCES gold.resource("id")
);

-- Create income table
CREATE TABLE gold.income (
  "id" varchar NOT NULL,
  "date" date NOT NULL,

  "amount" numeric NOT NULL,
  "booking" varchar DEFAULT NULL,
  "marketplace" varchar DEFAULT NULL,
  "customer" int8 DEFAULT NULL,         -- Dimension resource
  "data_type" varchar NOT NULL,         -- Real, OTB, Forecast...
  "discount_type" varchar NULL,
  "doc_id" varchar NOT NULL,
  "doc_type" varchar NOT NULL,
  "product" varchar NOT NULL,
  "provider" varchar DEFAULT NULL,
  "resource" varchar NOT NULL,          -- Dimension resource
  "rate" numeric NOT NULL,              -- Rent without discounts
  "price" numeric DEFAULT NULL,         -- Standard monthly rate
  "stay_length" varchar NULL,           -- LONG, MEDIUM, SHORT, GROUP
  "book_type" varchar DEFAULT NULL,
  "limit_type" varchar DEFAULT NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
CONSTRAINT income_pk PRIMARY KEY ("id")
);

-- Create booking
CREATE TABLE gold.booking (
  "id" int8 NOT NULL,
  "status" varchar NULL,
  "who" varchar NULL,
  "referral" varchar NULL,
  "channel" varchar NULL,
  "agent" varchar NULL,
  "customer" varchar NULL,
  "email" varchar NULL,
  "phones" varchar NULL,
  "birth_date" date NULL,
  "gender" varchar NULL,
  "nationality" varchar NULL,
  "continent" varchar NULL,
  "language" varchar NULL,
  "reason" varchar NULL,
  "school" varchar NULL,
  "school_type" varchar NULL,
  "school_other" varchar NULL,
  "company" varchar NULL,
  "first_contact" date NULL,
  "request_date" date NULL,
  "confirmation_date" date NULL,
  "resource" varchar NULL,
  "stay_length" varchar NULL,
  "rent" numeric NULL,
  "services" numeric NULL,
  "total_rent" numeric NULL,
  "total_services" numeric NULL,
  "limit" numeric NULL,
  "direct_cost" numeric NULL,
  "date_from" date NULL,
  "date_to" date NULL,
  "check_in" date NULL,
  "check_out" date NULL,
  "tax" numeric NULL,
  "booking_fee" numeric NULL,
  "management_fee" numeric NULL,
  "book_type" varchar DEFAULT NULL,
  "expenses" numeric(8,2) DEFAULT NULL,
  "furniture" numeric(8,2) DEFAULT NULL,
  "incasol_deposit" numeric(8,2) DEFAULT NULL,
  "incasol_type" varchar DEFAULT NULL,
  "limit_type" varchar DEFAULT NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
  CONSTRAINT booking_pk PRIMARY KEY ("id")
);

-- Create marketplace costs
CREATE TABLE gold.marketplace (
  "id" varchar NOT NULL,
  "booking" varchar NOT NULL,
  "marketplace" varchar NULL,
  "amount" numeric NULL,
  "date_from" date NULL,
  "date_to" date NULL,
  "count" int8 NOT NULL,
  "cost" numeric NULL,
  "hash" varchar NULL,                  -- md5 of the business columns, set by the publication (ADR 0002)
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP, -- Last time the row changed
  CONSTRAINT marketplace_pk PRIMARY KEY ("id")
);

-- -------------------------------------
-- TB
-- -------------------------------------

-- Create TB (Trial Balance de Cotown, ticket 09b): una fila por empresa + clave + mes, en formato largo.
-- La escribe batch_tb.py al procesar una carga del TB en ok (sustituye sus meses en una transacción),
-- no el ETL. Sin DROP: init la crea si falta, pero no borra lo cargado, que no sale de la BD de la
-- aplicación. Para rehacerla, se vuelven a poner en pendiente las cargas en ok.
CREATE TABLE IF NOT EXISTS gold.tb (
  "empresa" varchar NOT NULL,           -- Sociedad SAP, p. ej. CTS00
  "cuenta" varchar NOT NULL,            -- Cuenta de mayor, 6 dígitos
  "servicio" varchar NOT NULL,          -- Servicio S_... o la cuenta
  "descripcion" varchar NOT NULL,       -- Texto del servicio o de la cuenta
  "asset" varchar NOT NULL,             -- Edificio, ciudad o Manco
  "categoria" varchar NOT NULL,         -- Categoría de producto de la TB
  "ccaa1" varchar NOT NULL,             -- Agrupación de cuentas anuales, nivel 1
  "ccaa2" varchar NOT NULL,             -- Agrupación de cuentas anuales, nivel 2
  "budget" varchar NULL,                -- Vacío de momento
  "clave" varchar NOT NULL,             -- cuenta servicio asset categoria, igual que TB!K
  "mes" varchar(7) NOT NULL,            -- AAAA-MM, como gold.date.yearmonth
  "date" date NOT NULL,                 -- Primer día del mes, para cruzar con gold.date
  "importe" numeric(15,2) NOT NULL,     -- Movimiento del mes con el signo de SAP, nunca 0
  "tb_upload_id" int8 NOT NULL,         -- Carga de Airflows (Batch.Tb_upload) que generó la fila
  "ts" timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT tb_pk PRIMARY KEY ("empresa", "clave", "mes"),
  CONSTRAINT tb_cuenta_ck CHECK ("cuenta" ~ '^[0-9]{6}$'),
  CONSTRAINT tb_mes_ck CHECK ("mes" ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
  CONSTRAINT tb_date_ck CHECK ("date" = to_date("mes", 'YYYY-MM')),
  CONSTRAINT tb_importe_ck CHECK ("importe" <> 0)
);

-- Meses de una empresa (sustitución de una carga) y filas de una carga (trazabilidad)
CREATE INDEX IF NOT EXISTS tb_empresa_mes_idx ON gold.tb ("empresa", "mes");
CREATE INDEX IF NOT EXISTS tb_upload_idx ON gold.tb ("tb_upload_id");
CREATE INDEX IF NOT EXISTS tb_date_idx ON gold.tb ("date");


-- -------------------------------------
-- Silver
-- -------------------------------------

-- Silver is the staging of gold (ADR 0002): the ETL loads it whole and the publication merges it into gold.
-- One UNLOGGED table per published table of gold (the ones with a hash column), with its columns but without ts,
-- hash, keys or NOT NULL.
DROP SCHEMA IF EXISTS silver CASCADE;
CREATE SCHEMA silver;

DO $$
DECLARE
  t text;
  cols text;
BEGIN
  FOR t IN SELECT table_name FROM information_schema.columns WHERE table_schema = 'gold' AND column_name = 'hash' LOOP
    SELECT string_agg(quote_ident(column_name), ', ' ORDER BY ordinal_position) INTO cols
    FROM information_schema.columns
    WHERE table_schema = 'gold' AND table_name = t AND column_name NOT IN ('ts', 'hash');
    EXECUTE format('CREATE UNLOGGED TABLE silver.%I AS SELECT %s FROM gold.%I WITH NO DATA', t, cols, t);
  END LOOP;
END $$;
