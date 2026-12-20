"""Run from the project folder with python -m unittest -v"""
import hashlib
import hmac
import json
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from ledger_db import evidence, load_reports, receive, paise, TABLES
from reconcile import reconcile, export
from notify import deliver, summary


class InboxTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "test.sqlite"
        load_reports(self.db, Path(__file__).parent / "data")
        self.event = {"id":"test_01","type":"payment.captured","created_at":"2026-11-06T02:00:00+05:30",
                      "data":{"gateway":"razorpay","payment_id":"test_p","order_id":"test_o","amount":10}}

    def submit(self, event, header="test_01", signer="local"):
        body = json.dumps(event).encode()
        signature = hmac.new(signer.encode(),body,hashlib.sha256).hexdigest()
        return receive(self.db,"local",body,signature,header)

    def test_forgery_and_mismatched_header(self):
        self.assertEqual(self.submit(self.event,signer="other"),401)
        self.assertEqual(self.submit(self.event,header="wrong"),422)
        self.assertFalse(evidence(self.db)[2])

    def test_retry_and_id_conflict(self):
        self.assertEqual(self.submit(self.event),201)
        self.assertEqual(self.submit(self.event),200)
        self.event["data"]["amount"]=15
        self.assertEqual(self.submit(self.event),409)
        self.assertEqual(len(evidence(self.db)[2]),1)

    def test_bad_amount(self):
        self.event["data"]["amount"]="10.001"
        self.assertEqual(self.submit(self.event),422)
        self.assertEqual(paise("0.29"),29)


class LogicTests(unittest.TestCase):
    def setUp(self):
        self.files={n:[] for n in TABLES}
        self.files["bank_statement"]=[dict(date="25-Jan-2027",narration="OTHER",credit="",debit="20")]
        self.order=dict(order_id="ONE",total="100",payment_method="prepaid",financial_status="paid",
                        delivered_at="2027-01-15T09:00:00+05:30")
        self.files["store_orders"]=[self.order]

    def run_month(self,events=None):
        return reconcile("2027-01",self.files,events or [])

    def test_deadline_is_strictly_after_ten_days(self):
        self.order["payment_method"]="cod"
        self.assertEqual(self.run_month()["totals"]["transit"],10000)
        self.order["delivered_at"]="2027-01-14T09:00:00+05:30"
        self.assertEqual(self.run_month()["findings"][0]["issue_type"],"COD_OVERDUE")

    def test_bank_not_inferred_from_capture(self):
        evt = dict(id="new",type="payment.captured",created_at="2027-01-25T12:00:00+05:30",
                   data=dict(payment_id="pay",order_id="ONE",amount="100"))
        late = dict(evt,id="old",type="payment.failed",created_at="2027-01-25T11:00:00+05:30")
        r=self.run_month([evt,late,dict(evt,id="retry")])
        self.assertEqual(r["totals"]["received"],0)
        self.assertEqual(r["totals"]["transit"],10000)
        self.assertFalse(r["findings"])
        self.assertEqual(r["totals"]["residual"],0)

    def test_unrelated_credit_does_not_count(self):
        self.files["bank_statement"][0].update(narration="NEFT/OTHER",credit="100")
        self.assertEqual(self.run_month()["totals"]["received"],0)

    @patch("notify.urlopen")
    def test_slack_payload_with_stub_only(self, mock):
        reply=mock.return_value.__enter__.return_value
        reply.status=200
        reply.read.return_value=b"ok"
        text=summary(self.run_month())
        self.assertNotIn("ONE",text)
        deliver(text,"https://hooks.slack.com/services/T/B/FAKE")
        self.assertEqual(json.loads(mock.call_args.args[0].data),{"text":text})


class PackTests(unittest.TestCase):
    def test_supplied_month_after_replay(self):
        path=Path(__file__).parent/"demo.sqlite"
        if not path.exists():
            self.skipTest("Run python app.py --export-only first")
        p,f,e=evidence(path)
        if p!="2026-11" or len(f["store_orders"])!=5000:
            self.skipTest("Different report set")
        r=reconcile(p,f,e)
        self.assertFalse(any(x["id"].startswith("evt_forged") for x in e))
        self.assertEqual(r["totals"]["residual"],0)
        self.assertEqual(r["totals"]["received"],508472013)
        self.assertEqual(r["resolved"],4)
        counts=Counter(i["issue_type"] for i in r["findings"])
        self.assertEqual(counts["DUPLICATE_PAYMENT"],4)
        self.assertEqual(counts["COD_OVERDUE"],10)
        self.assertEqual(counts["MISSING_BANK_CREDIT"],1)
        self.assertEqual(len(r["findings"]),48)
        self.assertEqual(export(r["findings"]),export(reconcile(p,f,list(reversed(e)))["findings"]))
        self.assertEqual(export(r["findings"]).splitlines()[0],"issue_type,order_id,payment_id,amount,explanation")


if __name__=="__main__":
    unittest.main()
