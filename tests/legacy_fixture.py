"""Historical /query regression fixture. Never mounted by the application."""
import logging
import os
import sqlite3

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.data_engine import run_query, get_table_columns, DB_PATH, TABLE_NAME
from backend.query_boundary import quote_identifier, read_query
from backend.chart_engine import select_chart
from backend.response_formatter import format_response


def unavailable(*args):
    raise RuntimeError("No live providers in this test fixture")


get_context = generate_query = llm_generate_insight = store_query = unavailable
HAS_ADVANCED_ENGINES = False
logger = logging.getLogger(__name__)
app = FastAPI()
def local_dataset_access_enabled() -> bool:
    return os.environ.get("ARTHA_DATASET_MODE") == "local-development"


@app.middleware("http")
async def restrict_dataset_access(request: Request, call_next):
    if request.url.path == "/health" and request.method in {"GET", "HEAD"}:
        return await call_next(request)
    if (not local_dataset_access_enabled() or request.client is None
            or request.client.host not in {"127.0.0.1", "::1"}):
        return JSONResponse(status_code=403, content={"detail": "Dataset features are disabled."})
    return await call_next(request)


class QueryRequest(BaseModel):
    question: str

class QueryResponse(BaseModel):
    chart: str
    title: str
    data: list
    insight: str
    suggestions: list = []

def smart_sql(question: str) -> str:
    q = question.lower()
    try:
        cols = get_table_columns()
    except:
        cols = []
    col_lower = {c.lower(): c for c in cols}
    def find_col(*keywords):
        for kw in keywords:
            for cl, c in col_lower.items():
                if kw in cl:
                    return c
        return None
    revenue_col = find_col('revenue', 'sales', 'amount')
    campaign_col = find_col('campaign_type', 'campaign', 'type')
    channel_col = find_col('channel', 'platform', 'source')
    roi_col = find_col('roi', 'return')
    conversion_col = find_col('conversion', 'convert', 'leads')
    language_col = find_col('language', 'lang')
    group_col = campaign_col or channel_col or language_col
    metric_col = revenue_col or conversion_col or roi_col
    if not group_col or not metric_col:
        if len(cols) >= 2:
            first = quote_identifier(cols[0])
            return f"SELECT {first}, COUNT(*) as count FROM {TABLE_NAME} GROUP BY {first} ORDER BY count DESC LIMIT 10"
        return f"SELECT * FROM {TABLE_NAME} LIMIT 10"
    group = quote_identifier(group_col)
    metric = quote_identifier(metric_col)
    if 'revenue' in q and 'campaign' in q and campaign_col and revenue_col:
        campaign = quote_identifier(campaign_col)
        revenue = quote_identifier(revenue_col)
        return f"SELECT {campaign}, SUM({revenue}) as total FROM {TABLE_NAME} GROUP BY {campaign} ORDER BY total DESC LIMIT 10"
    if 'roi' in q:
        channel = quote_identifier(channel_col or group_col)
        roi = quote_identifier(roi_col or metric_col)
        return f"SELECT {channel}, AVG({roi}) as avg_roi FROM {TABLE_NAME} GROUP BY {channel} ORDER BY avg_roi DESC LIMIT 10"
    if 'conversion' in q:
        conversion = quote_identifier(conversion_col or metric_col)
        return f"SELECT {group}, SUM({conversion}) as total FROM {TABLE_NAME} GROUP BY {group} ORDER BY total DESC LIMIT 10"
    return f"SELECT {group}, SUM({metric}) as total FROM {TABLE_NAME} GROUP BY {group} ORDER BY total DESC LIMIT 10"


def pick_chart(sql: str, data: list) -> str:
    if not data:
        return "bar"
    if len(data) <= 5:
        return "pie"
    if any(k in sql.lower() for k in ['month', 'date', 'year']):
        return "line"
    return "bar"

def basic_insight(question: str, data: list) -> str:
    if not data:
        return "No data found for your query."
    top = data[0]
    keys = list(top.keys())
    if len(keys) >= 2:
        label = str(top[keys[0]])
        value = str(top[keys[1]])
        metric = keys[1].replace('_', ' ').title()
        return f"{label} leads with highest {metric} of {value}."
    return f"Found {len(data)} data points."

def run_simple_query(sql: str) -> list:
    columns, rows = read_query(DB_PATH, TABLE_NAME, sql)
    return [dict(zip(columns, row)) for row in rows]


@app.post("/query", response_model=QueryResponse)
def process_query(request: QueryRequest):
    """
    Endpoint to process a natural language question and return structured analytics.
    """
    question = request.question
    logger.info("Received analytics question")

    try:
        if not HAS_ADVANCED_ENGINES:
            raise Exception("Advanced engine modules not available")

        # Retrieve previous conversation context
        context = get_context()

        # 1. Generate query using LLM
        query_info = generate_query(question, context)
        sql = query_info.get("sql")
        chart = query_info.get("chart", "bar")
        title = query_info.get("title", "Analysis Result")

        if not sql:
            raise ValueError("No SQL generated by query engine.")

        # 2. Execute SQL
        df = run_query(sql)
        data = df.to_dict(orient="records")

        # Override chart type using the intelligent chart engine
        chart = select_chart(question, df)

        # 3. Generate insight from the dataframe
        insight = llm_generate_insight(question, df)

        # 4. Return the constructed response
        store_query(question)
        formatted_payload = format_response(df, chart, title, insight)
        return QueryResponse(**formatted_payload)

    except Exception as e:
        logger.warning("Advanced analytics failed (%s); using fallback.", type(e).__name__)
        try:
            sql = smart_sql(request.question)
            data = run_simple_query(sql)
        except (sqlite3.Error, ValueError) as fallback_error:
            logger.warning("Fallback analytics failed (%s).", type(fallback_error).__name__)
            raise HTTPException(status_code=503, detail="Analytics is temporarily unavailable.") from None
        chart_type = pick_chart(sql, data)
        insight = basic_insight(request.question, data)
        return QueryResponse(
            chart=chart_type,
            title=request.question,
            data=data,
            insight=insight,
            suggestions=[
                "Which channel has highest ROI?",
                "Compare conversions by language",
                "Show top performing campaigns",
                "Revenue trend by month"
            ]
        )
