"""Period aggregation in forecast must agree with the exact analytical ledger."""
import unittest
from datetime import date, timedelta
from backend.analysis import parse
from backend.intelligence import forecast


class ForecastPeriodPrecisionTests(unittest.TestCase):
    def cancellation_fixture(self):
        records = ["Day,Amount"]
        for i in range(12):
            d = date(2026, 1, 1) + timedelta(days=i)
            records.extend([f"{d},99999999999999.9", f"{d},-99999999999999.8"])
        return parse(("\n".join(records)+"\n").encode())

    def check_aggregation(self, op, wanted):
        data = self.cancellation_fixture()
        ledger = data.analyze(plan=dict(op=op, measure="Amount", group="Day", grain="day", limit=100))
        self.assertEqual([p["value"] for p in ledger["points"]], [wanted]*12)
        result = forecast(data, "Amount", "Day", "day", 2, [], op)
        self.assertEqual(result["history"], ledger["points"])
        self.assertEqual([p["value"] for p in result["forecast"]], [wanted]*2)
        self.assertEqual(result["mae"], 0)

    def test_decimal_sum_cancellation(self):
        self.check_aggregation("sum", 0.1)

    def test_decimal_mean_cancellation(self):
        self.check_aggregation("mean", 0.05)

    def test_simple_integer_linear_trend(self):
        rows = ["Day,Amount"]+[f"{date(2026,1,1)+timedelta(days=i)},{10+2*i}" for i in range(12)]
        data=parse(("\n".join(rows)+"\n").encode())
        r=forecast(data,"Amount","Day","day",2,[],"sum")
        self.assertEqual([p["value"] for p in r["forecast"]],[34,36])

    def test_missing_period_still_rejected(self):
        rows = ["Day,Amount"]+[f"{date(2026,1,1)+timedelta(days=i)},{10+2*i}" for i in range(13) if i != 5]
        data=parse(("\n".join(rows)+"\n").encode())
        with self.assertRaisesRegex(ValueError,"consecutive observed periods"):
            forecast(data,"Amount","Day","day",2,[],"sum")
