-- Looser passes. Anything matched here is marked PROBABLE: it is a
-- suggestion for a person to confirm, not an automatic match.

-- Pass 4: the statement reference is the start of the ledger reference
-- (cut short by the other system), with the same amount. At least 6
-- characters must agree, and the pair is only taken when each side is the
-- other's first choice.
INSERT INTO matches
SELECT ledger_id, stmt_id, 'P4_PARTIAL_REF', 'PROBABLE'
FROM (
    SELECT l.ledger_id, s.stmt_id,
           ROW_NUMBER() OVER (PARTITION BY l.ledger_id ORDER BY s.booking_date, s.stmt_id) AS l_rank,
           ROW_NUMBER() OVER (PARTITION BY s.stmt_id ORDER BY l.value_date, l.ledger_id) AS s_rank
    FROM open_ledger l
    JOIN open_statement s
      ON  s.account_id = l.account_id
      AND s.amount_pence = l.amount_pence
      AND LENGTH(s.reference) >= 6
      AND s.reference <> l.reference
      AND SUBSTR(l.reference, 1, LENGTH(s.reference)) = s.reference
      AND julianday(s.booking_date) - julianday(l.value_date) BETWEEN 0 AND 5
)
WHERE l_rank = 1 AND s_rank = 1;

-- Pass 5a: statement line has no reference; account, amount and date agree.
INSERT INTO matches
SELECT l.ledger_id, s.stmt_id, 'P5A_AMOUNT_SAME_DAY', 'PROBABLE'
FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, amount_pence, value_date ORDER BY ledger_id) AS rn
    FROM open_ledger
) l
JOIN (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, amount_pence, booking_date ORDER BY stmt_id) AS rn
    FROM open_statement WHERE nref = ''
) s
  ON  s.account_id = l.account_id
  AND s.amount_pence = l.amount_pence
  AND s.booking_date = l.value_date
  AND s.rn = l.rn;

-- Pass 5b: as 5a, but the statement may book up to 5 days later.
INSERT INTO matches
SELECT l.ledger_id, s.stmt_id, 'P5B_AMOUNT_DATE_WINDOW', 'PROBABLE'
FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, amount_pence ORDER BY value_date, ledger_id) AS rn
    FROM open_ledger
) l
JOIN (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY account_id, amount_pence ORDER BY booking_date, stmt_id) AS rn
    FROM open_statement WHERE nref = ''
) s
  ON  s.account_id = l.account_id
  AND s.amount_pence = l.amount_pence
  AND s.rn = l.rn
  AND julianday(s.booking_date) - julianday(l.value_date) BETWEEN 0 AND 5;
