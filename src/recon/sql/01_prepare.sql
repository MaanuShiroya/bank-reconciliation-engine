-- Working copies of both sides with a normalised reference, plus the table
-- that every matching pass writes to.
DROP TABLE IF EXISTS ledger_w;
DROP TABLE IF EXISTS statement_w;
DROP TABLE IF EXISTS matches;
DROP TABLE IF EXISTS breaks;

CREATE TABLE ledger_w AS
SELECT ledger_id, account_id, value_date, amount_pence, reference, norm_ref(reference) AS nref
FROM ledger;

CREATE TABLE statement_w AS
SELECT stmt_id, account_id, booking_date, amount_pence, reference, norm_ref(reference) AS nref
FROM statement;

CREATE INDEX ix_ledger_w ON ledger_w (account_id, nref);
CREATE INDEX ix_statement_w ON statement_w (account_id, nref);
CREATE INDEX ix_ledger_amt ON ledger_w (account_id, amount_pence);
CREATE INDEX ix_statement_amt ON statement_w (account_id, amount_pence);

CREATE TABLE matches (
    ledger_id TEXT NOT NULL UNIQUE,
    stmt_id   TEXT NOT NULL UNIQUE,
    rule      TEXT NOT NULL,
    status    TEXT NOT NULL CHECK (status IN ('MATCHED', 'PROBABLE', 'AMOUNT_MISMATCH'))
);

-- Items still open. Every pass reads these views, so a record can only be
-- matched once and later passes see only what earlier passes left behind.
DROP VIEW IF EXISTS open_ledger;
DROP VIEW IF EXISTS open_statement;
CREATE VIEW open_ledger AS
SELECT * FROM ledger_w WHERE ledger_id NOT IN (SELECT ledger_id FROM matches);
CREATE VIEW open_statement AS
SELECT * FROM statement_w WHERE stmt_id NOT IN (SELECT stmt_id FROM matches);
