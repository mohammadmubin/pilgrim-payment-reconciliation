# Build log — Track 02

This is an AI-assisted working example for review. The commits labeled OpenAI Codex are the assistant’s work. The candidate should describe their own review, changes, tests and limitations in their own words before submitting.

## 1. Check the evidence
The store’s reporting month is in India time. Razorpay exports UTC, so consulting only its CSV drops some early captures and adds attempts from the following month. Use the dated store cohort, keep IDs as text and process amounts in integer paise. Link order → payment → payout → bank. Group COD by remittance reference. Use the bank file’s last date as the evidence cutoff. Skip customer email when storing rows.

## 2. Reconcile in stages
Count successful captures, group by order, and offset only a processed refund attached to the extra payment. Match each net payment, refund and in-scope deduction to a settlement item. Then group payout items by bank reference. An absent bank transfer affects its whole batch once. A failed refund is an obligation to a customer, with zero change to the bank bridge until it succeeds. The CSV uses positive exposure. The dashboard additionally shows signed impact, so extra collections offset shortages. Matched chargebacks are legitimate deductions and remain visible in order history.

## 3. Test a real local HTTP round trip
The provided gateway simulator sent 3,740 requests on its default seed. The local endpoint returned 3,739 successful responses and rejected the invalid signature. SQLite kept 3,619 distinct event IDs. The same month’s nine reports and verified inbox produced 48 candidate findings and zero unexplained paise. This is a local result, not a score from Pilgrim. The interface exposes order evidence, a filterable queue, signed net totals and an unfiltered CSV download.

## 4. Verify the starter
Eight local Python tests cover invalid signatures, mismatched headers, retries, event conflicts, currency precision, another reporting period, late delivery, unrelated credits, the original pack and a mocked Slack request. Separate local HTTP checks compared the download with the generated CSV. JavaScript filtering, pagination and lookup were exercised against the real local API using a simulated DOM. No visual browser QA, hosted deployment, real Slack delivery, public Git push or submission has been performed.

## Assumptions and remaining work
* Use one store month per import. An attempt without a store order is in scope only if its IST timestamp is in that month. For an order present in the store, allow an attempt through the cutoff. Treat the latest bank row as end of day. COD becomes overdue only after 10 calendar days. Gateway items get two days.
* Use reported fees and tax for all captures. Where a signed capture has no CSV fee, use its payout fee when available, otherwise zero provisionally. Missing payouts are shown net. Overpayment and orphan credit reduce the signed gap. Full duplicate reversals appear in history. Open and lost disputes through the cutoff reduce expected receipts, while won and future disputes do not.
* The mock gateway is a simulator. A separate outbound Slack integration is provided and requires a private test workspace, configuration and live verification. Check the detailed portal rules for what qualifies.
* These are review candidates. A zero net residual alone does not prove every classification is correct. A processed refund is gateway evidence, not a customer bank receipt.
* The code assumes consistent gateway and order identifiers across files, one COD report row per order, one settlement item per entity, single-capture prepaid purchases and the supplied CSV schemas. It does not model legitimate split tenders, partial batch allocations, cross-period carryovers, multiple currencies or conflicting source amounts in signed versus exported evidence. A confirmed capture takes priority over a failed attempt. The implementation targets fictional challenge data and has no multi-user authorization.

## 5. Handoff
Added a local run guide and an optional Docker deployment template. The integration preview and template still need verification with a private test channel and hosting environment.

## 6. Deployment and Final Validation - 21 December 2026

This entry updates the earlier local development status.

### Deployment
- Deployed using Docker and Gunicorn on Render.
- Hosted in the Singapore region.
- Connected the GitHub repository for automatic deployment.
- Configured environment variables and the health check endpoint.

Live application:
https://pilgrim-payment-reconciliation.onrender.com

### Reconciliation Results
- Orders processed: 5,000
- Verified webhook events: 3,619
- Exceptions identified: 48
- Expected net: INR 5,361,271.86
- Received: INR 5,084,720.13
- In transit: INR 185,327.35
- Net exceptions: INR 91,224.38
- Unexplained difference: INR 0.00

### Hosted replay
Tested the deployed webhook endpoint using the supplied simulator.

- Total requests: 12
- Successful responses: 11
- Expected rejection: 1
- Outstanding failures after retries: 0

The event count and financial totals remained unchanged after replay.

### Third-Party Integration
Integrated Slack Incoming Webhooks with a private finance-alerts channel.
Successfully delivered a reconciliation summary using the local Python notification command.

### Testing
All eight automated Python tests passed.
Verified order history, duplicate payments, refunds and CSV export.

### Challenges and Solutions
- Resolved Slack authentication errors by updating webhook configuration.
- Corrected webhook secret handling during deployed endpoint testing.
- Prevented duplicate transaction counting using unique event IDs.
- Handled different currency units and timezone formats.

### Future Improvements
- Persistent database storage across Render restarts.
- Automated Slack notifications.
- Role-based authentication.
- Support for split payments and additional payment gateways.

### AI Assistance
ChatGPT and OpenAI Codex assisted with architecture, implementation,
testing, debugging, deployment guidance and documentation.
The original AI-generated implementation commits are preserved.
My work included local execution, GitHub setup, deployment,
Slack configuration and validation of the application.

