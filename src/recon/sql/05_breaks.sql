-- Everything that is not a clean match, one row per item to investigate,
-- aged against the day after the last date in the data.
DROP TABLE IF EXISTS breaks;
CREATE TABLE breaks AS
WITH as_of AS (
    SELECT DATE(MAX(d), '+1 day') AS as_of_date
    FROM (SELECT MAX(value_date) AS d FROM ledger UNION ALL SELECT MAX(booking_date) FROM statement)
),
items AS (
    SELECT 'AMOUNT_MISMATCH' AS break_type, l.account_id, l.ledger_id, s.stmt_id,
           l.value_date AS item_date, l.amount_pence AS ledger_pence, s.amount_pence AS statement_pence,
           l.reference
    FROM matches m
    JOIN ledger_w l ON l.ledger_id = m.ledger_id
    JOIN statement_w s ON s.stmt_id = m.stmt_id
    WHERE m.status = 'AMOUNT_MISMATCH'
    UNION ALL
    SELECT 'DUPLICATE_IN_LEDGER', l.account_id, l.ledger_id, NULL, l.value_date, l.amount_pence, NULL, l.reference
    FROM ledger_duplicates d JOIN ledger_w l ON l.ledger_id = d.ledger_id
    UNION ALL
    SELECT 'MISSING_IN_STATEMENT', account_id, ledger_id, NULL, value_date, amount_pence, NULL, reference
    FROM open_ledger
    UNION ALL
    SELECT 'MISSING_IN_LEDGER', account_id, NULL, stmt_id, booking_date, NULL, amount_pence, reference
    FROM open_statement
)
SELECT i.*,
       COALESCE(i.ledger_pence, 0) - COALESCE(i.statement_pence, 0) AS difference_pence,
       CAST(julianday(a.as_of_date) - julianday(i.item_date) AS INTEGER) AS age_days,
       CASE
           WHEN julianday(a.as_of_date) - julianday(i.item_date) <= 2 THEN '0-2 days'
           WHEN julianday(a.as_of_date) - julianday(i.item_date) <= 7 THEN '3-7 days'
           WHEN julianday(a.as_of_date) - julianday(i.item_date) <= 30 THEN '8-30 days'
           ELSE 'over 30 days'
       END AS age_bucket
FROM items i CROSS JOIN as_of a;
