-- A ledger item still open that is identical to one already matched is a
-- double posting. It is taken out before the looser passes run, otherwise it
-- could be paired with an unrelated statement line of the same amount.
DROP TABLE IF EXISTS ledger_duplicates;
CREATE TABLE ledger_duplicates AS
SELECT o.ledger_id, MIN(m.ledger_id) AS duplicate_of
FROM open_ledger o
JOIN ledger_w k
  ON  k.account_id = o.account_id
  AND k.reference = o.reference
  AND k.amount_pence = o.amount_pence
  AND k.value_date = o.value_date
  AND k.ledger_id <> o.ledger_id
JOIN matches m ON m.ledger_id = k.ledger_id
WHERE o.reference <> ''
GROUP BY o.ledger_id;

DROP VIEW IF EXISTS open_ledger;
CREATE VIEW open_ledger AS
SELECT * FROM ledger_w
WHERE ledger_id NOT IN (SELECT ledger_id FROM matches)
  AND ledger_id NOT IN (SELECT ledger_id FROM ledger_duplicates);
