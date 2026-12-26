-- Report queries. The runner splits this file on the "-- name:" markers.

-- name: summary_by_rule
SELECT m.rule, m.status, COUNT(*) AS items, ROUND(SUM(ABS(l.amount_pence)) / 100.0, 2) AS gross_value_gbp
FROM matches m JOIN ledger_w l ON l.ledger_id = m.ledger_id
GROUP BY m.rule, m.status
ORDER BY m.rule;

-- name: breaks_by_type
SELECT break_type, COUNT(*) AS items,
       ROUND(SUM(ABS(COALESCE(ledger_pence, statement_pence))) / 100.0, 2) AS gross_value_gbp,
       ROUND(SUM(difference_pence) / 100.0, 2) AS net_difference_gbp
FROM breaks
GROUP BY break_type
ORDER BY items DESC;

-- name: break_ageing
SELECT break_type,
       SUM(age_bucket = '0-2 days') AS "0-2 days",
       SUM(age_bucket = '3-7 days') AS "3-7 days",
       SUM(age_bucket = '8-30 days') AS "8-30 days",
       SUM(age_bucket = 'over 30 days') AS "over 30 days"
FROM breaks
GROUP BY break_type
ORDER BY break_type;

-- name: control_totals
-- Both sides must be fully accounted for: every record is matched, probable
-- or a break. If either check column is not zero the run is wrong.
SELECT
    (SELECT COUNT(*) FROM ledger) AS ledger_items,
    (SELECT COUNT(*) FROM matches) + (SELECT COUNT(*) FROM breaks WHERE break_type IN ('DUPLICATE_IN_LEDGER', 'MISSING_IN_STATEMENT')) AS ledger_accounted,
    (SELECT COUNT(*) FROM statement) AS statement_items,
    (SELECT COUNT(*) FROM matches) + (SELECT COUNT(*) FROM breaks WHERE break_type = 'MISSING_IN_LEDGER') AS statement_accounted,
    (SELECT SUM(amount_pence) FROM ledger) - (SELECT SUM(amount_pence) FROM statement) AS net_difference_pence,
    (SELECT SUM(difference_pence) FROM breaks) AS explained_by_breaks_pence;

-- name: daily_position
SELECT l.value_date,
       COUNT(*) AS ledger_items,
       SUM(m.status = 'MATCHED') AS auto_matched,
       SUM(m.status = 'PROBABLE') AS probable,
       COUNT(*) - SUM(m.status IN ('MATCHED', 'PROBABLE')) AS breaks,
       ROUND(100.0 * SUM(m.status = 'MATCHED') / COUNT(*), 2) AS auto_match_pct
FROM ledger_w l LEFT JOIN matches m ON m.ledger_id = l.ledger_id
GROUP BY l.value_date
ORDER BY l.value_date;

-- name: accounts_with_most_breaks
SELECT account_id, COUNT(*) AS breaks,
       ROUND(SUM(ABS(COALESCE(ledger_pence, statement_pence))) / 100.0, 2) AS gross_value_gbp
FROM breaks
GROUP BY account_id
ORDER BY breaks DESC, gross_value_gbp DESC
LIMIT 10;
