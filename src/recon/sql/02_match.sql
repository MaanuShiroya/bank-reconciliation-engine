-- Matching passes, strictest first. Each pass pairs items one to one: where
-- several records share the same key, ROW_NUMBER lines them up first with
-- first, second with second, so one statement line is never used twice.

-- Pass 1: reference, amount and date all agree exactly.
INSERT INTO matches
SELECT l.ledger_id, s.stmt_id, 'P1_EXACT', 'MATCHED'
FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, reference, amount_pence, value_date ORDER BY ledger_id) AS rn
    FROM open_ledger WHERE reference <> ''
) l
JOIN (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, reference, amount_pence, booking_date ORDER BY stmt_id) AS rn
    FROM open_statement WHERE reference <> ''
) s
  ON  s.account_id = l.account_id
  AND s.reference = l.reference
  AND s.amount_pence = l.amount_pence
  AND s.booking_date = l.value_date
  AND s.rn = l.rn;

-- Pass 2: same reference once formatting is removed, same amount, and the
-- statement books on the ledger date or up to 5 calendar days later.
INSERT INTO matches
SELECT l.ledger_id, s.stmt_id, 'P2_REF_NORMALISED', 'MATCHED'
FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, nref, amount_pence ORDER BY value_date, ledger_id) AS rn
    FROM open_ledger WHERE nref <> ''
) l
JOIN (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, nref, amount_pence ORDER BY booking_date, stmt_id) AS rn
    FROM open_statement WHERE nref <> ''
) s
  ON  s.account_id = l.account_id
  AND s.nref = l.nref
  AND s.amount_pence = l.amount_pence
  AND s.rn = l.rn
  AND julianday(s.booking_date) - julianday(l.value_date) BETWEEN 0 AND 5;

-- Pass 3: the reference agrees but the amount does not. These are paired so
-- the difference can be investigated, and reported as breaks, not matches.
INSERT INTO matches
SELECT l.ledger_id, s.stmt_id, 'P3_REF_AMOUNT_DIFFERS', 'AMOUNT_MISMATCH'
FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, nref ORDER BY value_date, ledger_id) AS rn
    FROM open_ledger WHERE nref <> ''
) l
JOIN (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, nref ORDER BY booking_date, stmt_id) AS rn
    FROM open_statement WHERE nref <> ''
) s
  ON  s.account_id = l.account_id
  AND s.nref = l.nref
  AND s.rn = l.rn
  AND s.amount_pence <> l.amount_pence
  AND julianday(s.booking_date) - julianday(l.value_date) BETWEEN 0 AND 5;
