# Build log — Track 02

This is an AI-assisted working example for review. The commits labeled OpenAI Codex are the assistant’s work. The candidate should describe their own review, changes, tests and limitations in their own words before submitting.

## 1. Check the evidence
The store’s reporting month is in India time. Razorpay exports UTC, so consulting only its CSV drops some early captures and adds attempts from the following month. Use the dated store cohort, keep IDs as text and process amounts in integer paise. Link order → payment → payout → bank. Group COD by remittance reference. Use the bank file’s last date as the evidence cutoff. Skip customer email when storing rows.

## 2. Reconcile in stages
Count successful captures, group by order, and offset only a processed refund attached to the extra payment. Match each net payment, refund and in-scope deduction to a settlement item. Then group payout items by bank reference. An absent bank transfer affects its whole batch once. A failed refund is an obligation to a customer, with zero change to the bank bridge until it succeeds. The CSV uses positive exposure. The dashboard additionally shows signed impact, so extra collections offset shortages. Matched chargebacks are legitimate deductions and remain visible in order history.

## 3. Test a real local HTTP round trip
The provided gateway simulator sent 3,740 requests on its default seed. The local endpoint returned 3,739 successful responses and rejected the invalid signature. SQLite kept 3,619 distinct event IDs. The same month’s nine reports and verified inbox produced 48 candidate findings and zero unexplained paise. This is a local result, not a score from Pilgrim. The interface exposes order evidence, a filterable queue, signed net totals and an unfiltered CSV download.
