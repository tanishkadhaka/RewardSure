-- The cashback rules. Every amount RewardSure reports comes from these views.
-- PostgreSQL rounds NUMERIC ties away from zero, which is "half up" here because
-- nothing below zero is ever rounded.

DROP VIEW IF EXISTS exceptions, statement_results, period_cashback, refund_matches;

-- Each refund with the purchase it refers to. purchase_id is NULL when no purchase
-- on the same card, on or before the refund's date, has that reference.
CREATE VIEW refund_matches AS
SELECT
    r.id AS refund_id,
    r.statement_id,
    r.card_ref,
    rs.period_start AS refund_period,
    r.reference,
    r.original_reference,
    r.amount,
    p.id AS purchase_id,
    p.amount AS purchase_amount
FROM statement_lines r
JOIN statements rs ON rs.id = r.statement_id
LEFT JOIN statement_lines p
    ON p.kind = 'purchase'
    AND p.card_ref = r.card_ref
    AND p.reference = r.original_reference
    AND p.posted_on <= r.posted_on
WHERE r.kind = 'refund';

-- The capped cashback of each period (origin) as it stood just before and just
-- after each statement on the same card, counting only refunds known by then.
CREATE VIEW period_cashback AS
SELECT
    t.id AS statement_id,
    o.id AS origin_id,
    LEAST(terms.period_cap, COALESCE(SUM(
        ROUND(GREATEST(p.amount - refunded.before, 0) * rate.value, 2)), 0)) AS capped_before,
    LEAST(terms.period_cap, COALESCE(SUM(
        ROUND(GREATEST(p.amount - refunded.after, 0) * rate.value, 2)), 0)) AS capped_after
FROM statements t
JOIN statements o ON o.card_ref = t.card_ref AND o.period_start <= t.period_start
JOIN offer_terms terms ON terms.version = 1
LEFT JOIN statement_lines p ON p.statement_id = o.id AND p.kind = 'purchase'
CROSS JOIN LATERAL (
    SELECT CASE WHEN p.category = 'Travel' THEN terms.travel_rate ELSE terms.other_rate END AS value
) rate
CROSS JOIN LATERAL (
    SELECT
        COALESCE(SUM(m.amount) FILTER (WHERE m.refund_period < t.period_start), 0) AS before,
        COALESCE(SUM(m.amount), 0) AS after
    FROM refund_matches m
    WHERE m.purchase_id = p.id AND m.refund_period <= t.period_start
) refunded
GROUP BY t.id, o.id, terms.period_cap;

-- One row per statement: what should have been paid against what was paid.
CREATE VIEW statement_results AS
SELECT
    s.id AS statement_id,
    s.card_ref,
    s.period_start,
    s.period_end,
    due.earned,
    due.reversal,
    due.earned - due.reversal AS expected,
    printed.paid,
    printed.paid - (due.earned - due.reversal) AS difference
FROM statements s
CROSS JOIN LATERAL (
    SELECT
        SUM(c.capped_after) FILTER (WHERE c.origin_id = s.id) AS earned,
        COALESCE(SUM(c.capped_before - c.capped_after)
            FILTER (WHERE c.origin_id <> s.id), 0) AS reversal
    FROM period_cashback c
    WHERE c.statement_id = s.id
) due
CROSS JOIN LATERAL (
    SELECT COALESCE(SUM(CASE l.kind
        WHEN 'cashback' THEN l.amount
        WHEN 'cashback_reversal' THEN -l.amount
    END), 0) AS paid
    FROM statement_lines l
    WHERE l.statement_id = s.id
) printed;

-- Everything a person should look at. `reference` is the refund or purchase concerned.
CREATE VIEW exceptions AS
SELECT
    'cashback_mismatch' AS type,
    r.statement_id,
    r.card_ref,
    r.period_start,
    NULL AS reference,
    r.expected,
    r.paid,
    r.difference
FROM statement_results r
JOIN offer_terms terms ON terms.version = 1
WHERE ABS(r.difference) > terms.tolerance
UNION ALL
SELECT 'unmatched_refund', m.statement_id, m.card_ref, m.refund_period, m.reference, NULL, NULL, NULL
FROM refund_matches m
WHERE m.purchase_id IS NULL
UNION ALL
SELECT
    'refund_exceeds_purchase',
    (ARRAY_AGG(m.statement_id ORDER BY m.refund_period DESC))[1],
    m.card_ref,
    MAX(m.refund_period),
    m.original_reference,
    NULL,
    NULL,
    NULL
FROM refund_matches m
WHERE m.purchase_id IS NOT NULL
GROUP BY m.purchase_id, m.purchase_amount, m.card_ref, m.original_reference
HAVING SUM(m.amount) > m.purchase_amount;
