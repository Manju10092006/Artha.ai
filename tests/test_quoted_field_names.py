"""Quoted reserved words are literal schema fields, not grammar separators."""
import unittest
from backend.analysis import parse
from backend.lens import lens

class QuotedFieldNames(unittest.TestCase):
    def setUp(self):
        self.data = parse(b'Revenue by Channel,Region where Sold,Units\n10,East,2\n20,West,3\n30,East,5\n')

    def test_literal_metric_and_group(self):
        ans = self.data.analyze('Total "Revenue by Channel" by "Region where Sold"')
        self.assertEqual(ans["points"], [{"label":"East","value":40},{"label":"West","value":20}])
        self.assertEqual(ans["plan"]["measure"], "Revenue by Channel")
        self.assertEqual(ans["plan"]["group"], "Region where Sold")

    def test_literal_filter(self):
        ans = self.data.analyze('Total Units where "Region where Sold" = East')
        self.assertEqual(ans["points"][0]["value"], 7)
        self.assertEqual(ans["matched"], 2)

    def test_literal_rank(self):
        ans = self.data.analyze('top 1 "Region where Sold" by "Revenue by Channel"')
        self.assertEqual(ans["points"], [{"label":"East","value":40}])

    def test_literal_metric_without_group(self):
        self.assertEqual(self.data.analyze('Total "Revenue by Channel"')["points"][0]["value"], 60)

    def test_doubled_quotes_in_header(self):
        d = parse(b'"Revenue ""net"" by Channel",Region\n10,East\n20,West\n')
        self.assertEqual(d.analyze('Total "Revenue ""net"" by Channel"')["points"][0]["value"],30)

    def test_lens_routes_to_validated_plan(self):
        answer = lens(self.data, 'Total "Revenue by Channel" by "Region where Sold"')
        self.assertEqual(answer["results"][0]["points"][0], {"label":"East","value":40})

    def test_unquoted_normal_group_and_filter(self):
        d = parse(b'Region,Units\nEast,2\nWest,3\nEast,5\n')
        self.assertEqual(d.analyze('Total Units by Region where Region = East')["points"], [{"label":"East","value":7}])

    def test_unclosed_quote_rejected(self):
        with self.assertRaises(ValueError):
            self.data.analyze('Total "Revenue by Channel')

if __name__=="__main__":
    unittest.main()
