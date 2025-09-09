"""
Query router for SEC RAG API.
Handles the ask endpoint for querying SEC filings.
"""

import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.api.query.schemas import (
    QueryRequest,
    QueryResponse,
    SourceInfo,
    StreamingToken,
)
from app.api.query.service import QueryService

logger = logging.getLogger(__name__)

# Create router instance
query_router = APIRouter(
    tags=["query"],
    responses={500: {"description": "Internal server error"}},
)


@query_router.post("/", response_model=QueryResponse)
async def ask_question(request: QueryRequest):
    """
    Ask a question against the SEC filings vector database.

    The question will be automatically rewritten to include CIK numbers
    if company names are detected.
    """
    try:
        # Initialize service on demand to avoid module-level initialization issues
        query_service = QueryService()
        return query_service.query(request.question)

    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error processing question: {str(e)}"
        )


@query_router.post("/stream", response_class=StreamingResponse)
async def ask_question_stream(request: QueryRequest):
    """
    Ask a question against the SEC filings vector database with streaming response.

    The question will be automatically rewritten to include CIK numbers
    if company names are detected.
    Returns a streaming response with tokens as they are generated in AI SDK format.
    """
    try:
        logger.info(f"Processing streaming query: {request.question[:50]}...")
        query_service = QueryService()

        return StreamingResponse(
            generate_sse_stream(query_service.query_stream(request.question)),
            media_type="text/plain; charset=utf-8",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Vercel-AI-Data-Stream": "v1",
            },
        )
    except Exception as e:
        logger.error(f"Error processing streaming question: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Error processing streaming question: {str(e)}"
        )


def _build_source_payload(source: SourceInfo) -> dict[str, object]:
    """Convert SourceInfo into AI SDK compatible source payload."""

    metadata = source.metadata or {}

    company_name = metadata.get("company_name") or "SEC Filing"
    form_type = metadata.get("form_type") or "Document"
    filing_date = metadata.get("filing_date")
    cik = metadata.get("cik")

    # Build a user-friendly title
    title_parts = [company_name, form_type]
    if filing_date:
        title_parts.append(str(filing_date))
    title = " - ".join(title_parts)

    # Determine a sensible URL for the source
    url = (
        metadata.get("edgar_url")
        or metadata.get("source_url")
        or metadata.get("url")
    )

    if not url and cik:
        url = f"https://www.sec.gov/edgar/browse/?CIK={cik}"

    if not url:
        url = "https://www.sec.gov/edgar/searchedgar/companysearch.html"

    provider_metadata: dict[str, dict[str, object]] = {
        "sec-rag": {
            "score": source.score,
            "content_preview": source.content_preview,
            "metadata": metadata,
        }
    }

    # Remove empty values so the payload stays compact
    provider_metadata["sec-rag"] = {
        key: value
        for key, value in provider_metadata["sec-rag"].items()
        if value is not None
    }

    return {
        "sourceType": "url",
        "id": str(source.source_id),
        "url": url,
        "title": title,
        "providerMetadata": provider_metadata,
    }


def generate_sse_stream(token_stream):
    """Generate Server-Sent Events stream for the query response.

    Uses AI SDK data stream protocol format.
    Protocol format: TYPE_ID:CONTENT_JSON\n
    - Type 0: Text delta
    - Type 2: Data (sources, etc.)
    - Type d: Finish message

    Args:
        token_stream: Generator yielding token data dictionaries

    Yields:
        SSE formatted strings following AI SDK data protocol
    """
    import json

    # Collect sources for metadata
    sources_data = []
    sources_sent = False

    for token_data in token_stream:
        logger.debug(f"Processing token data: {token_data.get('token', '')[:50]}...")
        streaming_token = StreamingToken(**token_data)

        # Send status updates as data parts (type 2)
        if streaming_token.status:
            status_data = [{"type": "status", "status": streaming_token.status}]
            status_payload = json.dumps(status_data)
            yield f"2:{status_payload}\n"

        # Collect sources from the first token that has them
        if streaming_token.sources and not sources_data:
            sources_data = streaming_token.sources
            logger.info(f"Collected {len(sources_data)} sources")

        # Stream text tokens using AI SDK data protocol format (type 0)
        if streaming_token.token:
            # Escape the token for JSON and send as type 0 (text delta)
            escaped_token = json.dumps(streaming_token.token)
            yield f"0:{escaped_token}\n"

        # Send sources after the first text token so they attach to the message
        if sources_data and not sources_sent and streaming_token.token:
            source_payloads = [_build_source_payload(s) for s in sources_data]

            # Emit dedicated source parts (code "h") so UI messages receive them
            for payload in source_payloads:
                yield f"h:{json.dumps(payload)}\n"

            # Also include the richer source context in a data event for status UI
            sources_json = [
                {
                    "id": payload["id"],
                    "title": payload.get("title"),
                    "url": payload["url"],
                    "metadata": s.metadata,
                    "content_preview": s.content_preview,
                    "score": s.score,
                }
                for payload, s in zip(source_payloads, sources_data)
            ]

            data_payload = json.dumps(
                [{"type": "sources", "sources": sources_json}]
            )
            yield f"2:{data_payload}\n"
            sources_sent = True

    # Send finish message (type d) - required to complete the stream
    finish_payload = json.dumps({
        "finishReason": "stop",
        "usage": {"promptTokens": 0, "completionTokens": 0}
    })
    yield f"d:{finish_payload}\n"

