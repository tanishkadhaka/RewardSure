-- Judge one amount read from the portal against the cashback due for a statement.
-- Python passes in what the page said; the comparison and the tolerance stay here.
SELECT
    r.expected,
    seen.shown,
    seen.shown - r.expected AS difference,
    CASE
        WHEN seen.shown_text IS NULL THEN 'not_shown'
        WHEN seen.shown IS NULL THEN 'unreadable'
        WHEN ABS(seen.shown - r.expected) > terms.tolerance THEN 'mismatch'
        ELSE 'match'
    END AS outcome
FROM statement_results r
JOIN offer_terms terms ON terms.version = 1
CROSS JOIN (
    SELECT CAST(:shown AS NUMERIC(14, 2)) AS shown, CAST(:shown_text AS TEXT) AS shown_text
) seen
WHERE r.statement_id = :statement_id
