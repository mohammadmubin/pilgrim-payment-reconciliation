# Build log — Track 02

This is an AI-assisted working example for review. The commits labeled OpenAI Codex are the assistant’s work. The candidate should describe their own review, changes, tests and limitations in their own words before submitting.

## 1. Check the evidence
The store’s reporting month is in India time. Razorpay exports UTC, so consulting only its CSV drops some early captures and adds attempts from the following month. Use the dated store cohort, keep IDs as text and process amounts in integer paise. Link order → payment → payout → bank. Group COD by remittance reference. Use the bank file’s last date as the evidence cutoff. Skip customer email when storing rows.
