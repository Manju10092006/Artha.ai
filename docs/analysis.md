# How Artha calculates an answer

The workspace uses three Python modules. Follow a CSV through them with the education example below.

1. [analysis.py](../backend/analysis.py) reads bytes, checks the table shape and assigns roles. Each field has an original header and a typed vector. The preview reads the original rows. The analytical engine reads the typed vectors.
2. [question.py](../backend/question.py) chooses a default plan, builds schema-specific prompts and turns supported questions into structured operations. A form can send the same operations directly.
3. [analytical_plan.py](../backend/analytical_plan.py) validates the entire plan, applies its filters and calculates the results. The answer, explanation and chart all use that single computation.

The authenticated API resolves the dataset before calling these modules. A plan cannot supply another table, file, network location, owner or expression. Neither a prompt nor a CSV cell is executed. The workspace makes no model call, requires no AI key and transmits no sample rows to an AI provider. Legacy scripts containing provider calls are outside this path.

## Reproduce a question

```python
from backend.analysis import parse

data = parse(b"Student,Subject,Score\nA,Math,90\nB,Math,70\nC,Science,50\nD,Science,")
first = data.analyze(question="Average score by subject")
print(first["plan"], first["points"], first["notes"])
next_answer = data.analyze(question="where Score > 60", previous=first["plan"])
assert next_answer["points"] == [{"label": "Math", "value": 80.0}]
```

Four records match the original question. Three contain a score. Math averages 80 from 90 and 70. Science averages 50 from its single observation. Blank scores never become zero. The follow-up adds a filter to the previous plan, leaving just the two Math records. A complete new question starts a fresh plan. The server checks previous plans against the current schema. The client must discard conversation and previous plans on a dataset switch, even when the next file has identical headers.

## Ingestion and roles

The API limits private uploads to 1 MiB. The parser accepts up to 8 MiB so the public sample can use the same code. Other limits are 100 columns, 100,000 data rows, 1,000,000 cells, 96 characters per header, 4,096 per cell and 16,384 per physical line or logical record. UTF-8 comma-separated input supports a byte-order mark, escaped quotes and multiline quoted cells. Strict [CSV parsing](https://docs.python.org/3/library/csv.html#csv.Dialect.strict) plus width checks rejects malformed quotes, binary NULs, ragged records, empty tables and duplicate headers after trimming and case folding. Empty physical records are skipped. Spreadsheet workbooks, alternate delimiters and automatic legacy encoding guesses are outside this contract.

All rows contribute to the profile. Duplicates count occurrences beyond the first identical raw row. Previews retain original cell text. Analytical values trim surrounding whitespace and treat blank cells as missing. Literal strings such as NA remain available as data. The first three distinct nonblank examples are truncated to 96 characters for display.

The distinction between a storage type and a [semantic role](https://www.metabase.com/docs/latest/data-modeling/metadata/semantic-types) matters for a numeric student ID. Artha recognizes common identifier headers and zero-padded integers before numeric inference. Date detection accepts ISO dates and timestamps. Slash or dash day/month formats need at least one unambiguous value and one consistent interpretation across the field. The calendar day as written is retained, so timezone conversion and sub-day analysis are outside the current engine. Date distinct counts are distinct calendar days.

Measures require every observed value to parse with one consistent unit. Decimal points, grouped thousands, scientific notation, $, £, €, ₹ and percent signs are supported within the precision limits. A cell containing 73% is 73 percentage points. Missing symbols mixed with explicit symbols demote a field to nonnumeric. The engine never invents a currency from a column name. A mixed or ambiguous field remains available as a category or text. Categories are inferred for at most 250 distinct nonblank values up to 96 characters each. Users can create a new revision with corrected roles. A forced measure or date still has to parse successfully.

The public marketing CSV contains browser export metadata and binary bytes after the final valid row. The sample loader recognizes the exact SHA-256 digest after line-ending normalization and excludes only that known trailer. It leaves the tracked file intact. Normal upload parsing never strips trailers. The fixture yields 55,555 data rows, 16 fields and a revenue total of 28,656,364,282 across twelve calendar months. Edge periods may be incomplete.

## Question grammar and plans

Questions are limited to 512 characters. Field matching recognizes casing, spaces, underscores, camel case and simple plurals. Use the form with exact original names for punctuation-heavy headers or collisions. Names, metric roles and filters are checked after parsing.

| Request | Interpretation |
| --- | --- |
| How many rows? | Count records |
| Count distinct SKU | Count unique nonblank values |
| Median score by subject | Median within each subject |
| Top 3 categories by total units | Rank categories by descending sum |
| Which subject has the highest average score? | Rank by arithmetic mean, return the first group and disclose ties at the cutoff |
| Monthly revenue | Use the single recognized date field |
| Outliers in Revenue | Count observations outside the quartile fences |
| Where score is missing | Add a blank filter to the preceding plan |
| Break it down by subject | Replace the previous grouping |
| Bottom 3 | Rank the prior groups in ascending value order |

Bare measure questions use the same heuristic as suggestions. Recognizable additive measures such as units and revenue favor sums. Rates, percentages, scores and unknown measures favor averages. This is a convenience, and the calculation is visible for review. Choose an explicit aggregation for snapshots, weighted measures or non-additive fields. Multiple date columns require an explicit choice. Requests for unsupported calculations, unknown measures or ambiguous names produce an error with guidance. No unrelated fallback query runs.

An equivalent request to `POST /api/datasets/{id}/analyze` can contain a structured plan.

```json
{
  "plan": {
    "op": "mean",
    "measure": "Score",
    "group": "Subject",
    "filters": [{"column": "Score", "op": "gt", "value": "60"}],
    "sort": "desc",
    "limit": 12
  }
}
```

- Operations are `count` with no measure, `distinct` with any field, and `sum`, `mean`, `median`, `min`, `max`, `outliers` on measures. There is at most one grouping field.
- Up to four filters are ANDed. Comparisons include `eq`, `gt`, `lt`, `contains` and `missing`. Text equality is exact in structured plans. Natural-language category filters can resolve a unique case-insensitive value. Substring search ignores case. Ordered comparisons require a date or number. Use YYYY-MM-DD for dates.
- Grouping omits blanks and reports exclusions. `matched` counts records after filtering. `used` counts contributing observations across all groups before display limits. Values are sorted by natural key or by ascending or descending aggregate, with nulls last for ranked results. The default display limit is 12, with a permitted range of 1–100.
- Scalar answers use a number. A line requires at least two consecutive, chronological, nonblank calendar buckets. Missing periods stay absent. Rankings and categorical comparisons use bars. Date grains are day, month and year.
- Integer and [decimal arithmetic](https://docs.python.org/3/library/decimal.html) avoid adding monetary amounts as binary floats. Input precision is limited to 15 digits, up to 10 decimal places. Responses use JSON numbers for plotting and reject displayed magnitudes above 2⁵³ − 1. Decimal fractions and narrative rounding can still lose precision in the browser. This is an analytical summary, unsuitable for ledger reconciliation.

## Interpreting the outlier count

For each filtered group, calculate Q1 and Q3 with [inclusive linear interpolation](https://docs.python.org/3/library/statistics.html#statistics.quantiles) over the sorted observed population. The interquartile range is Q3 minus Q1. Count values strictly below Q1 − 1.5 × IQR or strictly above Q3 + 1.5 × IQR, following the inner fences of the [NIST box plot description](https://www.itl.nist.gov/div898/handbook/eda/section3/boxplot.htm). Values exactly on either fence are ordinary. For up to five eligible groups the evidence includes the numeric fences.

Eight observations is a product minimum to avoid interpreting sparsely populated quartiles. This is a descriptive screening rule with no significance guarantee. Smaller groups show a missing result. If none qualify, the user gets an explanation. With zero IQR, every observation differing from the common quartile is flagged. Large groups can have more flags simply because of their size. Investigate flagged records before drawing conclusions, especially for skewed distributions.

## Execution and trade-offs

The executor has no SQL interface. It uses field lookup and bounded in-memory grouping on one authorized snapshot. Grouping scans at most 100,000 records. Sorting and quantiles can take O(n log n). It checks a cooperative three-second budget during the scan and after aggregation. This cannot preempt a running built-in sort. The service additionally bounds concurrent computations. For substantially larger datasets, reevaluate columnar execution, streaming ingestion and process isolation before raising these limits.

Only unfiltered, validated plans on the immutable public sample share a 64-entry result cache. Keys contain supported operations, known public column names, sort order, time grain and result limit. Question text, filters and private results never enter this cache. Returned results are copied to prevent mutation across requests. The API's separate owner-keyed snapshot cache has its own lifecycle.

A small controlled grammar covers a narrower range of language than open generation. Its behavior is reproducible, auditable and independent of model availability. The [AmbiQT benchmark](https://aclanthology.org/2023.emnlp-main.436/) illustrates how overlapping names can permit several plausible interpretations. [Constrained generation](https://aclanthology.org/2021.emnlp-main.779/) could broaden coverage while preserving the same plan validator. [Local embeddings](https://sbert.net/docs/sentence_transformer/usage/semantic_textual_similarity.html) could suggest aliases, but similarity alone cannot establish the intended metric. Neither option is currently used. Evaluate execution agreement, false answers on unanswerable queries, clarification quality, latency and memory on representative schemas before choosing a model. External inference would also need explicit disclosure and authorization.

Run `python -m pytest -q tests/test_analysis.py` from the repository root for independent arithmetic, browser-safe numeric limits, malformed files, grouped outlier thresholds, sample totals, question grounding, concurrency and cache checks.
