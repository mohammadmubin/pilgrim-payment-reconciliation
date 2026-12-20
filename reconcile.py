"""One pass per evidence layer. All calculations are in integer paise."""
import csv
import io
from collections import Counter, defaultdict
from datetime import date, datetime
from ledger_db import IST, india, paise, rupees

COLUMNS = ["issue_type", "order_id", "payment_id", "amount", "explanation"]


def export(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(dict(row, amount=rupees(row["amount"])))
    return stream.getvalue()


def gateways(files, events):
    """Merge attempts by payment ID, never by order ID or delivery count."""
    payments, refunds = {}, {}
    for p in files["razorpay_payments"]:
        payments[p["id"]] = dict(order=p["order_receipt"], amount=int(p["amount"]),
            fee=int(p["fee"])+int(p["tax"]), captured=p["status"]=="captured",
            at=datetime.fromtimestamp(int(p["created_at"]), IST))
    for p in files["cashfree_payments"]:
        payments[p["cf_payment_id"]] = dict(order=p["order_id"], amount=paise(p["payment_amount"]),
            fee=paise(p["service_charge"])+paise(p["service_tax"]), captured=p["payment_status"]=="SUCCESS",
            at=datetime.strptime(p["payment_time"], "%d-%m-%Y %H:%M:%S").replace(tzinfo=IST))
    for r in files["refunds"]:
        refunds[r["refund_id"]] = dict(order=r["order_id"], pid=r["payment_id"],
            amount=paise(r["amount"]), processed=r["status"]=="processed", at=india(r["created_at"]))
    for event in sorted(events, key=lambda e: (india(e["created_at"]), e["id"])):
        d = event["data"]
        pid, at = d["payment_id"], india(event["created_at"])
        info = dict(order=d["order_id"], amount=paise(d["amount"]), at=at)
        # A failed attempt cannot undo a confirmed capture or a processed refund.
        if event["type"].startswith("payment."):
            old = payments.get(pid, {})
            if not old.get("captured"):
                payments[pid] = dict(**info, fee=old.get("fee"), captured=event["type"]=="payment.captured")
        else:
            rid = d["refund_id"]
            if not refunds.get(rid, {}).get("processed"):
                refunds[rid] = dict(**info, pid=pid, processed=event["type"]=="refund.processed")
    return payments, refunds


def reconcile(period, files, events):
    orders = {o["order_id"]:o for o in files["store_orders"]}
    payments, refunds = gateways(files, events)
    findings, history = [], defaultdict(list)
    bank, batches, batch_ids, lines = Counter(), Counter(), {}, {}
    credits = set()
    end = max(datetime.strptime(row["date"], "%d-%b-%Y").date() for row in files["bank_statement"])

    def flag(kind, order, ref, impact, text, risk=None):
        # risk is positive for the export. impact can be negative or zero.
        risk = abs(impact) if risk is None else abs(risk)
        if risk:
            findings.append(dict(issue_type=kind, order_id=order, payment_id=ref,
                                 amount=risk, explanation=text, impact=impact))
            if order:
                history[order].append(text)

    for row in files["bank_statement"]:
        parts = row["narration"].split("/")
        if row["credit"] and len(parts) >= 2 and parts[0] in ("NEFT", "IMPS"):
            bank[parts[1]] += paise(row["credit"])
            credits.add(parts[1])

    def settle(entity, sid, ref, gross, fee):
        if entity in lines:
            raise ValueError("Duplicate payout item: " + entity)
        lines[entity] = (gross, fee, ref)
        batches[ref] += gross - fee
        batch_ids[ref] = sid

    for s in files["razorpay_settlements"]:
        if date.fromisoformat(s["settled_on"]) <= end:
            settle(s["entity_id"], s["settlement_id"], s["utr"], int(s["amount"]), int(s["fee"])+int(s["tax"]))
    for s in files["cashfree_settlements"]:
        if datetime.strptime(s["settlement_date"], "%d/%m/%Y").date() <= end:
            settle(s["reference_id"], s["settlement_id"], s["utr_no"], paise(s["amount"]),
                   paise(s["service_charge"])+paise(s["service_tax"]))

    cod = {}
    for r in files["cod_remittances"]:
        if date.fromisoformat(r["remittance_date"]) <= end:
            ref = r["remittance_ref"]
            cod[r["order_id"]] = r
            batches[ref] += paise(r["remitted_amount"])
            batch_ids[ref] = ref

    # Stage 1. Compare actual customer charges and courier evidence with orders.
    by_order, failed, returned = defaultdict(list), {}, Counter()
    expected_lines = {}
    fees = gross = transit = refunds_total = disputes = resolved = 0
    for pid, p in sorted(payments.items(), key=lambda pair: pair[1]["at"]):
        oid = p["order"]
        if p["at"].date() > end or (oid not in orders and p["at"].strftime("%Y-%m") != period):
            continue
        if not p["captured"]:
            failed[oid] = pid
            history[oid].append(f"Failed attempt {pid} did not collect funds.")
            continue
        fee = p["fee"]
        if fee is None:
            fee = lines.get(pid, (0,0,None))[1]
        fees += fee
        expected_lines[pid] = (p["amount"]-fee, oid, p["at"].date())
        by_order[oid].append(pid)
        history[oid].append(f"Captured ₹{rupees(p['amount'])} on {pid}. Fee and tax ₹{rupees(fee)}.")
        if oid not in orders:
            flag("ORPHAN_PAYMENT", oid, pid, -p["amount"], "The gateway captured money for an order absent from this month's store file.")

    for rid, r in refunds.items():
        pid, oid = r["pid"], r["order"]
        if r["at"].date() > end or (oid not in orders and pid not in expected_lines):
            continue
        if not r["processed"]:
            flag("FAILED_REFUND", oid, pid, 0, f"Refund {rid} failed and the customer still needs review.", r["amount"])
            continue
        returned[pid] += r["amount"]
        refunds_total += r["amount"]
        expected_lines[rid] = (-r["amount"], oid, r["at"].date())
        history[oid].append(f"Refund {rid} processed for ₹{rupees(r['amount'])} on {pid}.")

    for oid, o in orders.items():
        price = paise(o["total"])
        gross += price
        history[oid].insert(0, f"Store total ₹{rupees(price)} · {o['payment_method']} · {o['financial_status']}.")
        if o["payment_method"] == "cod":
            if oid in cod:
                row = cod[oid]
                paid = paise(row["remitted_amount"])
                ref = row["remittance_ref"]
                history[oid].append(f"Courier remitted ₹{rupees(paid)} in {ref}.")
                history[oid].append("Bank matched this batch." if bank[ref]==batches[ref]
                                    else "Bank credit for this batch needs review.")
                if paid != price:
                    flag("COD_SHORT" if paid < price else "COD_EXCESS", oid, row["awb"], price-paid,
                         f"Courier collected ₹{row['cod_collected']} and remitted ₹{rupees(paid)} against ₹{rupees(price)} due.")
            elif o["delivered_at"] and (end-india(o["delivered_at"]).date()).days > 10:
                flag("COD_OVERDUE", oid, "", price, "No remittance is recorded more than 10 days after delivery.")
            else:
                transit += price
                history[oid].append("Still inside the courier remittance window.")
            continue
        ids = by_order[oid]
        if not ids:
            if price:
                flag("PAID_WITHOUT_CAPTURE" if o["financial_status"]=="paid" else "UNPAID_ORDER",
                     oid, failed.get(oid,""), price, "No successful capture supports this order in the available evidence.")
            continue
        # A reversed extra charge is not a second sale or a regular return.
        if len(ids) > 1:
            ids = sorted(ids, key=lambda pid: returned[pid] >= payments[pid]["amount"])
        first = ids[0]
        charge = payments[first]["amount"]
        if charge != price:
            flag("AMOUNT_MISMATCH", oid, first, price-charge,
                 f"Store total ₹{rupees(price)} differs from the ₹{rupees(charge)} captured.")
        for pid in ids[1:]:
            extra = payments[pid]["amount"]
            reversed_amount = min(extra, returned[pid])
            refunds_total -= reversed_amount
            if extra == reversed_amount:
                resolved += 1
                history[oid].append("Extra capture fully refunded. No duplicate charge remains open.")
            else:
                flag("DUPLICATE_PAYMENT", oid, pid, reversed_amount-extra,
                     f"An extra capture after {first} has ₹{rupees(extra-reversed_amount)} still unreturned.")

    for d in files["chargebacks"]:
        opened = date.fromisoformat(d["opened_at"])
        if opened > end or d["status"] not in ("lost","open"):
            continue
        oid = payments.get(d["payment_id"],{}).get("order","")
        value = paise(d["amount"])
        disputes += value
        expected_lines[d["dispute_id"]] = (-value, oid, opened)
        history[oid].append(f"{d['status'].title()} dispute {d['dispute_id']} deducted ₹{rupees(value)}.")

    # Stage 2. Compare net gateway obligations to individual settlement lines.
    for entity, (amount, oid, when) in expected_lines.items():
        if entity not in lines:
            if (end-when).days <= 2:
                transit += amount
            else:
                flag("MISSING_SETTLEMENT" if amount > 0 else "MISSING_DEDUCTION", oid, entity, amount,
                     "No matching payout item appears after the two-day settlement window.")
            continue
        amount_paid, charge, ref = lines[entity]
        history[oid].append(f"{entity} → {batch_ids[ref]} → {ref} · bank " +
                            ("matched the batch." if bank[ref]==batches[ref] else "needs review."))
        if amount_paid-charge != amount:
            flag("SETTLEMENT_MISMATCH", oid, entity, amount-amount_paid+charge,
                 f"Net settlement on {ref} differs from the payment or deduction record.")
    for entity, (amount, fee, ref) in lines.items():
        if entity not in expected_lines:
            flag("UNLINKED_SETTLEMENT", "", entity, fee-amount, f"No supporting transaction was found for this item in {ref}.")

    # Stage 3. One transfer can cover many items. Compare it once, at batch level.
    received = 0
    for ref, amount in batches.items():
        received += bank[ref]
        delta = amount - bank[ref]
        if delta:
            kind = "BANK_SHORTFALL" if delta > 0 else "BANK_EXCESS"
            if ref not in credits:
                kind = "MISSING_BANK_CREDIT"
            flag(kind, "", batch_ids[ref], delta,
                 f"Batch {ref} should credit ₹{rupees(amount)} but the bank shows ₹{rupees(bank[ref])}.")
    expected = gross - fees - refunds_total - disputes
    impact = sum(f["impact"] for f in findings)
    findings.sort(key=lambda f: (-f["amount"], f["issue_type"], f["order_id"], f["payment_id"]))
    totals = dict(gross=gross, fees=fees, refunds=refunds_total, disputes=disputes,
                  expected=expected, received=received, transit=transit, impact=impact,
                  residual=expected-received-transit-impact)
    return dict(period=period, cutoff=end.isoformat(), orders=len(orders), events=len(events),
                resolved=resolved, totals=totals, findings=findings, history=history)
