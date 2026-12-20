# Ledger · Pilgrim Track 02

A local, AI-assisted Python starter for studying payment reconciliation. Use only the supplied fictional data. Read the implementation, test it, make your own changes, and describe the help you used accurately. The challenge’s own authorship declaration matters.

## Start in VS Code on Windows

1. Extract the whole ZIP to a normal folder. In VS Code use **File → Open Folder** and select the folder containing app.py. Open **Terminal → New Terminal**.
2. Run the following with Python 3.10 or newer. On Windows you can substitute py for python. The local demo uses the Python standard library.

```powershell
python app.py
```

3. The first run loads the supplied CSVs into SQLite, starts a temporary local receiver and uses the supplied emitter to replay signed test requests. Wait for the server address. Open [the local dashboard](http://127.0.0.1:8000) on the same computer. The local test gateway uses a random temporary secret. The separate persistent webhook endpoint requires WEBHOOK_SECRET if you want to run an additional external replay.
4. Choose **Duplicate payment** in the issue filter. Click **PG102291**. Two captures of ₹2,427.30 leave one extra charge. Choose **Look up any order** and enter **PG100140**. One of the two ₹639.20 charges was refunded. Explain why this order does not belong in the open queue.
5. Click **Export CSV**. It exports the entire queue regardless of the active filters. Stop the terminal with Ctrl+C.

## Verify and learn

```powershell
python app.py --export-only
python -m unittest -v
python notify.py
```

The third command prints an unsent preview. The default sample should yield 5,000 orders, 3,619 distinct verified events and 48 candidate issues. One forged request is expected to fail. Use the operational records rather than hard-coding these counts. The original report lives in output/exceptions.csv and refreshes at startup or with --export-only. The download uses the current inbox.

| November 2026 snapshot | INR |
|---|---:|
| Gross store total | 54,80,521.05 |
| Less fees and tax | 85,836.26 |
| Less regular processed refunds | 29,991.93 |
| Less eligible dispute deductions | 3,421.00 |
| Expected net | 53,61,271.86 |
| Received against bank references | 50,84,720.13 |
| Within payment windows | 1,85,327.35 |
| Net impact of exceptions | 91,224.38 |
| Unexplained difference | 0.00 |

The four bottom amounts add to expected net. The exception CSV shows positive amounts at stake. It cannot be summed to obtain the signed net impact.

## Read the code in this order

1. In ledger_db.py, paise converts ₹10.25 to 1025. load_reports stores only the fields the app needs. receive verifies a signature over raw bytes, checks the header ID against the signed body, then deduplicates by event ID within the reporting month.
2. In reconcile.py, gateways combines exports and verified events by payment ID. The order ID groups attempts. The payment ID identifies an actual charge. The settlement reference groups hundreds of transactions into one bank transfer.
3. In reconcile, follow the three stages from orders to gateway items to bank credits. A processed refund of a second charge offsets that specific payment. Bank evidence alone determines received cash.
4. app.py provides the HTTP endpoints and CLI. web/ui.js renders the report. notify.py is an optional aggregate Slack notification. BUILD_LOG.md lists assumptions.

Try a change yourself. Add a filter that shows only exceptions above ₹1,000, then verify that CSV export still contains all rows. Explain why the filter changes the visible list without changing the report. Commit your work as you go.

## Replays and a different month

With the server stopped, put another supplied month in a separate folder with the same CSV names. Keep the original emitter script in data. For the interview you can run the following from the project root. The second command regenerates output/exceptions.csv for that month, so save the original export first.

```powershell
$env:LEDGER_DB = "second-month.sqlite"
python app.py --data ".\other-month" --replay
```

For CSVs without event fixtures the import runs without replay. Until gateway events arrive, month-boundary payments can be unlinked. To start with CSVs only, choose a fresh database path and add --no-replay. For a deliberate rerun, --replay repeats the supplied event stream. The primary key prevents double counting. Use a fresh database for a changed version of a month with conflicting event IDs. Do not run a replacement import during active service.

## API and deployment checklist

| Method and route | Purpose |
|---|---|
| GET /api/report | Current findings and totals in paise |
| GET /api/count | Number of distinct accepted events |
| GET /api/orders/PG102291 | Example timeline |
| GET /api/exceptions.csv | Full export in rupees |
| GET /health | Database presence and webhook configuration |
| POST /webhooks/payments | Signed gateway requests |

Run the local Python command for development. The optional Dockerfile is an untested hosting template. It uses Gunicorn, a writable /state volume for SQLite, an environment variable for PORT and a required WEBHOOK_SECRET. The startup command imports the fictional reports and replays the sample if needed. Use one service instance and persistent storage. Never include production data. Keep Git private if the challenge inputs are present. The ZIP includes the supplied data folder locally, which is deliberately ignored by Git. A deployment built from a Git clone needs a private copy of that folder at build time. A local Docker build from the extracted ZIP includes it. Do not publish the resulting image or its data publicly. Restrict dashboard access to reviewers.

Configure WEBHOOK_SECRET privately on the host and the test emitter, then run the supplied script from a terminal using the actual deployed HTTPS URL. Share the test secret only via a private reviewer channel. Avoid recording the secret.

```powershell
python data/webhook_emitter.py --url "https://YOUR-HOST/webhooks/payments" --secret "$env:WEBHOOK_SECRET"
```

An unchanged default replay should leave the same 3,619 event IDs and 48 findings. The hosted URL must work from a different device. A localhost URL cannot be submitted.

## Real external integration

The mock payment emitter alone may not meet the portal’s separate integration rule. The operator can send a monthly summary with only amounts, period and counts to a private test Slack channel. No payment references, names or emails are included. Configure an incoming webhook following [Slack’s documentation](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/). Store SLACK_WEBHOOK_URL outside the repo in the environment. Preview first with python notify.py. Only if you intend to post to your own test channel, run python notify.py --send and verify the resulting message. Live delivery has not been tested here. Confirm the full competition rules before relying on it.

## Repo and submission

The ZIP includes a local Git history with assistant-attributed commits. Use git log --oneline to inspect it. If the extractor omits the hidden .git folder, the included history.bundle is a backup. To recover it, run git clone history.bundle recovered from the extracted folder, then copy data into recovered. Continue with your own incremental commits and write your own review notes in BUILD_LOG.md. Do not claim the assistant’s work as unaided work.

Before submitting, verify the full portal rules. Provide a working hosted app, reviewer access, a shared code repository including output/exceptions.csv, an accurate AI disclosure and your own 3–5 minute screen recording. Record an unresolved and a reversed charge, demonstrate an authenticated retry without duplicated money, explain the bank difference, export the CSV and mention limitations. Only confirm the portal declaration if you can honestly do so. Nothing in this folder publishes or submits the challenge automatically.
