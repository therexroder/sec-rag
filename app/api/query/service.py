import os
import logging
import time
from threading import Thread

import chromadb
from llama_index.core import (
    Document,
    QueryBundle,
    Settings,
    StorageContext,
    VectorStoreIndex,
    get_response_synthesizer,
)
from llama_index.core.indices.query.query_transform.base import BaseQueryTransform

# This connects to ALL LlamaIndex operations automatically
from llama_index.core.instrumentation import get_dispatcher
from llama_index.core.prompts import PromptTemplate
from llama_index.core.query_engine import RetrieverQueryEngine, TransformQueryEngine
from llama_index.core.response_synthesizers import ResponseMode
from llama_index.core.retrievers import VectorIndexAutoRetriever
from llama_index.core.vector_stores.types import MetadataInfo, VectorStoreInfo
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.google_genai import GoogleGenAI
from llama_index.vector_stores.chroma import ChromaVectorStore

from app.api.query.query_event_handler import QueryEventHandler
from app.api.query.schemas import QueryResponse, SourceInfo


logger = logging.getLogger(__name__)


dispatcher = get_dispatcher()
# Register our simple handler to log all LlamaIndex events
handler = QueryEventHandler()
dispatcher.add_event_handler(handler)
logger.info("QueryEventHandler registered successfully")


import sys
# Configure logging to output to stdout
logging.basicConfig(stream=sys.stdout, level=logging.INFO)
logging.getLogger().addHandler(logging.StreamHandler(stream=sys.stdout))
class CIKRewriteTransform(BaseQueryTransform):
    """Query transform that rewrites questions to include CIK numbers."""

    def __init__(self, llm):
        super().__init__()
        self.llm = llm
        self.prompt = CIK_REWRITE_PROMPT

    def _get_prompts(self):
        """Get prompts."""
        return {"cik_rewrite_prompt": self.prompt}

    def _update_prompts(self, prompts):
        """Update prompts."""
        if "cik_rewrite_prompt" in prompts:
            self.prompt = prompts["cik_rewrite_prompt"]

    def _run(self, qb: QueryBundle, metadata: dict) -> QueryBundle:
        query_str = qb.query_str

        formatted_prompt = self.prompt.format(query_str=query_str)
        rewritten = self.llm.complete(formatted_prompt).text.strip()
        embedding_strs = [rewritten]

        logger.debug(f"Rewritten query: {rewritten}")

        handler.publish_custom_status(
            label="Query transformed",
            type="QueryTransformed",
            data={"transformed_query": rewritten},
        )

        return QueryBundle(query_str=rewritten, custom_embedding_strs=embedding_strs)


# CIK Rewrite Prompt Template
CIK_REWRITE_PROMPT = PromptTemplate(
    """Rewrite the user's finance question by replacing any company name or ticker
with its SEC CIK (10 digits, keep leading zeros). Also adjut the question wording to be more specific and fix all typos.
Output ONLY the rewritten question text.

If you are not certain of the exact CIK, return the original question unchanged.

Examples:
- "What was revnue for Apple in 2021?" ->
  "What was revenue for cik 0000320193 in 2021?"
- "Total shareholders' equity for Apple Inc., FY 2021"
  ->
  "Total shareholders' equity for cik 0000320193, FY 2021"

User question: {query_str}
""",
)


class InstrumentedVectorIndexAutoRetriever(VectorIndexAutoRetriever):
    """Vector index auto retriever that emits status updates for metadata usage."""

    def _build_retriever_from_spec(self, spec):  # type: ignore[override]
        retriever, new_query_bundle = super()._build_retriever_from_spec(spec)

        filters_description: list[str] = []
        filters = getattr(retriever, "_filters", None)
        if filters and getattr(filters, "filters", None):
            for filter_item in filters.filters:  # type: ignore[attr-defined]
                operator = getattr(getattr(filter_item, "operator", None), "value", "==")
                value = getattr(filter_item, "value", "")
                filters_description.append(
                    f"{getattr(filter_item, 'key', '')} {operator} {value}"
                )

        metadata = {
            "metadata_filters": filters_description or ["(no filters applied)"],
        }
        top_k = getattr(retriever, "similarity_top_k", None)
        if top_k is not None:
            metadata["top_k"] = top_k

        handler.publish_custom_status(
            label="Embedding table queried",
            type="EmbeddingQuery",
            data=metadata,
        )

        return retriever, new_query_bundle


class QueryService:
    """Service class for handling SEC filing queries."""

    def __init__(self):
        self._setup_components()

    def _setup_components(self):
        """Initialize all query pipeline components."""
        # Vector store info
        self.vector_store_info = VectorStoreInfo(
            content_info="SEC filing documents containing financial reports, "
            "risk factors, business descriptions, and corporate disclosures",
            metadata_info=[
                MetadataInfo(
                    name="company_name",
                    type="str",
                    description="Name of the company that filed the SEC document",
                ),
                MetadataInfo(
                    name="cik",
                    type="str",
                    description="Central Index Key - unique SEC identifier for "
                    "the company",
                ),
                MetadataInfo(
                    name="form_type",
                    type="str",
                    description="Type of SEC filing (e.g., 10-K, 10-Q, 8-K)",
                ),
                MetadataInfo(
                    name="filing_date",
                    type="str",
                    description="Date when the filing was submitted to SEC "
                    "(YYYY format)",
                ),
                MetadataInfo(
                    name="period_of_report",
                    type="str",
                    description="Period covered by the report (YYYY format)",
                ),
                MetadataInfo(
                    name="sic_code",
                    type="str",
                    description="Standard Industrial Classification code",
                ),
                MetadataInfo(
                    name="state_of_incorp",
                    type="str",
                    description="State where the company is incorporated",
                ),
            ],
        )

        # Initialize embedding model
        EMBED_MODEL_NAME = "BAAI/bge-small-en-v1.5"
        self.embed_model = HuggingFaceEmbedding(model_name=EMBED_MODEL_NAME)

        # Initialize ChromaDB
        self.client = chromadb.PersistentClient(path="./chroma_db")
        self.collection = self.client.get_or_create_collection("edgar_chunks")
        self.vector_store = ChromaVectorStore(chroma_collection=self.collection)

        # Initialize storage context and index
        self.storage_context = StorageContext.from_defaults(
            vector_store=self.vector_store
        )
        self.index = VectorStoreIndex.from_vector_store(
            self.vector_store, embed_model=self.embed_model
        )

        # Initialize LLM
        google_api_key = os.getenv("GOOGLE_API_KEY")
        if not google_api_key:
            raise ValueError("GOOGLE_API_KEY environment variable is not set")

        logger.info(
            "Initializing GoogleGenAI with model: gemini-1.5-flash, "
            f"API key: {google_api_key[:10]}..."
        )
        self.llm = GoogleGenAI(
            model="gemini-2.5-flash",  # Use the latest Gemini model
            api_key=google_api_key,
        )
        logger.info("GoogleGenAI initialized successfully")

        # Configure LlamaIndex settings to use our Google LLM
        Settings.llm = self.llm
        Settings.embed_model = self.embed_model
        logger.info("LlamaIndex settings configured")

        # Initialize retriever
        self.retriever = InstrumentedVectorIndexAutoRetriever(
            self.index,
            vector_store_info=self.vector_store_info,
            llm=self.llm,
            similarity_top_k=7,
        )

        # Initialize streaming response synthesizer with GoogleGenAI LLM
        self.streaming_synthesizer = get_response_synthesizer(
            streaming=True, response_mode=ResponseMode.COMPACT, llm=self.llm
        )

        # Initialize CIK rewrite transform
        self.cik_transform = CIKRewriteTransform(self.llm)

        # Initialize streaming query engine with CIK rewriting
        self.streaming_query_engine = TransformQueryEngine(
            RetrieverQueryEngine.from_args(
                self.retriever,
                llm=self.llm,
                response_synthesizer=self.streaming_synthesizer,
            ),
            query_transform=self.cik_transform,
        )

        # Initialize regular query engine with CIK rewriting (for non-streaming queries)
        self.query_engine = TransformQueryEngine(
            RetrieverQueryEngine.from_args(
                self.retriever,
                llm=self.llm,
                response_synthesizer=get_response_synthesizer(llm=self.llm),
            ),
            query_transform=self.cik_transform,
        )

    def query(self, question: str) -> QueryResponse:
        """Query the SEC filings database."""
        response = self.query_engine.query(question)
        sources = self._extract_sources_from_response(response)

        answer_text = str(response).strip()
        if self._should_send_no_results_message(answer_text, sources):
            answer_text = self._build_no_results_message()
            sources = []

        return QueryResponse(answer=answer_text, sources=sources)

    def query_stream(self, question: str):
        """Query the SEC filings database with streaming response.

        Returns:
            Generator yielding dictionaries with token, sources, and status information.
        """
        logger.info(f"Starting streaming query for: {question[:50]}...")
        handler.reset()
        handler.publish_custom_status(
            label="Question submitted",
            type="QuestionSubmitted",
            data={"question": question},
        )

        try:
            return self._create_token_generator(question)
        except Exception as e:
            logger.error(f"Error in streaming query: {str(e)}")
            raise

    def _extract_sources_from_response(self, streaming_response):
        """Extract source information from streaming response.

        Args:
            streaming_response: The streaming response from the query engine

        Returns:
            List of SourceInfo objects
        """
        sources = []
        if streaming_response.source_nodes:
            for i, node in enumerate(streaming_response.source_nodes):
                sources.append(
                    SourceInfo(
                        source_id=i + 1,
                        metadata=node.node.metadata,
                        content_preview=self._get_content_preview(node.node),
                        score=self._extract_score(node),
                    )
                )
        return sources

    def _get_content_preview(self, node) -> str:
        """Get a preview of the node content, truncated if necessary.

        Args:
            node: The document node

        Returns:
            Content preview string
        """
        content = node.get_content()
        if len(content) > 500:
            return content[:500] + "..."
        return content

    def _extract_score(self, node) -> float | None:
        """Extract score from node if available.

        Args:
            node: The document node

        Returns:
            Score as float or None if not available
        """
        if hasattr(node, "score") and node.score is not None:
            return float(node.score)
        return None

    def _create_token_generator(self, question: str):
        """Create a generator that yields streaming tokens with status updates.

        Args:
            question: Original user question text

        Yields:
            Dictionary containing token, sources, and status information
        """
        last_sequence = 0
        sources_sent = False
        collected_tokens: list[str] = []
        streaming_response_holder: dict[str, object] = {}
        error_holder: dict[str, Exception] = {}

        def emit_status_updates():
            """Emit any new status updates since last check."""
            nonlocal last_sequence
            for status in handler.get_statuses_since(last_sequence):
                last_sequence = status["sequence"]
                yield {"token": "", "sources": [], "status": status}

        logger.info("Starting query processing with real-time status updates...")

        def run_query():
            try:
                streaming_response_holder["response"] = self.streaming_query_engine.query(
                    question
                )
            except Exception as exc:  # pragma: no cover - defensive logging
                logger.error(f"Background query failed: {exc}")
                error_holder["error"] = exc

        query_thread = Thread(target=run_query, daemon=True)
        query_thread.start()

        # Flush any statuses gathered before token streaming begins (e.g., Question submitted)
        for status_payload in emit_status_updates():
            yield status_payload

        # While the query thread is working, keep emitting new status updates as they arrive
        while (
            query_thread.is_alive()
            and "response" not in streaming_response_holder
            and not error_holder
        ):
            for status_payload in emit_status_updates():
                yield status_payload
            time.sleep(0.05)

        query_thread.join()

        # Flush statuses that may have been recorded right as the thread finished
        for status_payload in emit_status_updates():
            yield status_payload

        if error_holder:
            exc = error_holder["error"]
            handler.publish_custom_status(
                label="Query failed",
                type="QueryFailed",
                data={"detail": str(exc)},
            )
            for status_payload in emit_status_updates():
                yield status_payload
            fallback_message = (
                "I hit an issue while processing that question. Please try again in a moment."
            )
            yield {"token": fallback_message, "sources": [], "status": None}
            return

        streaming_response = streaming_response_holder.get("response")

        if streaming_response is None:
            logger.error("Streaming query did not return a response object")
            handler.publish_custom_status(
                label="No response returned",
                type="QueryFailed",
                data={"detail": "The query engine did not return any data."},
            )
            for status_payload in emit_status_updates():
                yield status_payload
            fallback_message = (
                "I couldn't generate a response this time. Please try asking again."
            )
            yield {"token": fallback_message, "sources": [], "status": None}
            return

        token_generator = getattr(streaming_response, "response_gen", None)
        sources = self._extract_sources_from_response(streaming_response)

        if self._is_empty_response_generator(token_generator):
            handler.publish_custom_status(
                label="No supporting filings found",
                type="NoResults",
                data={
                    "detail": "Vector search returned no relevant SEC filings",
                    "hint": "Try including the ticker symbol (e.g., AAPL) or adjusting the year",
                    "question": question,
                },
            )

            for status_payload in emit_status_updates():
                yield status_payload

            fallback_message = self._build_no_results_message()
            streaming_response.response_txt = fallback_message
            yield {"token": fallback_message, "sources": [], "status": None}

            for status_payload in emit_status_updates():
                yield status_payload
            return

        if token_generator is None:
            logger.warning(
                "Streaming response missing generator; falling back to buffered response."
            )
            response_text = getattr(streaming_response, "response_txt", None)
            if response_text is None:
                response_text = str(streaming_response)

            if not response_text or not response_text.strip():
                logger.warning("Empty response from LLM")
                fallback_message = (
                    "I apologize, but I couldn't generate a response. Please try rephrasing your question."
                )
                yield {"token": fallback_message, "sources": sources, "status": None}
            else:
                yield {"token": response_text, "sources": sources, "status": None}

            for status_payload in emit_status_updates():
                yield status_payload
            return

        try:
            token_iterator = iter(token_generator)
        except TypeError:
            logger.error("response_gen is not iterable; aborting streaming.")
            fallback_message = (
                "I apologize, but I couldn't generate a response. Please try rephrasing your question."
            )
            yield {"token": fallback_message, "sources": sources, "status": None}
            for status_payload in emit_status_updates():
                yield status_payload
            return

        try:
            while True:
                # Emit status updates before requesting the next token
                for status_payload in emit_status_updates():
                    yield status_payload

                try:
                    token = next(token_iterator)
                except StopIteration:
                    break

                if token is None:
                    continue

                token_text = str(token)
                if not token_text:
                    continue

                collected_tokens.append(token_text)

                yield {
                    "token": token_text,
                    "sources": sources if not sources_sent else [],
                    "status": None,
                }
                sources_sent = True

        except Exception as e:  # pragma: no cover - defensive logging
            logger.error(f"Error while streaming tokens: {e}")

        if collected_tokens:
            streaming_response.response_txt = "".join(collected_tokens)
            logger.info(
                "Finished streaming, total characters: %s",
                len(streaming_response.response_txt),
            )
        else:
            logger.warning("Empty response from LLM during streaming")
            fallback_message = (
                "I apologize, but I couldn't generate a response. Please try rephrasing your question."
            )
            yield {"token": fallback_message, "sources": sources, "status": None}

        # Emit any remaining statuses after streaming finishes
        for status_payload in emit_status_updates():
            yield status_payload

    def _is_empty_response_generator(self, token_generator) -> bool:
        """Return True when the response generator is LlamaIndex's empty response."""
        if token_generator is None:
            return False

        code_obj = getattr(token_generator, "gi_code", None)
        if not code_obj:
            return False

        return code_obj.co_name == "empty_response_generator"

    def _should_send_no_results_message(
        self, answer_text: str, sources: list[SourceInfo]
    ) -> bool:
        """Determine whether to replace the model output with a no-results notice."""
        if sources:
            return False

        normalized = answer_text.strip().lower()
        return normalized == "" or normalized == "empty response"

    def _build_no_results_message(self) -> str:
        """Create a user-facing explanation when we have no matching filings."""
        return (
            "I couldn't find any SEC filings that match that question. "
            "Try including the company's ticker symbol (e.g., 'AAPL') and confirming the "
            "year or filing type you want to analyze."
        )

    def get_raw_documents(self, limit: int = 100, offset: int = 0):
        """Get raw documents from the vector database."""
        # Get all documents from the collection
        results = self.collection.get(limit=limit + offset)

        # Skip the offset and return the requested number of documents
        all_documents = []
        for i, (doc_id, metadata, content) in enumerate(
            zip(
                results.get("ids", []),
                results.get("metadatas", []),
                results.get("documents", []),
            )
        ):
            if i >= offset:
                # Create a document-like object that mimics the node structure
                class MockNode:
                    def __init__(self, content, metadata):
                        self.content = content
                        self.metadata = metadata

                    def get_content(self):
                        return self.content

                all_documents.append(MockNode(content, metadata or {}))

            if len(all_documents) >= limit:
                break

        return all_documents

    def insert_raw_document(self, content: str, metadata: dict):
        """Insert a new document into the vector database."""
        # Create a document
        document = Document(text=content, metadata=metadata)

        # Add to the index
        self.index.insert(document)

        # Persist the changes
        self.index.storage_context.persist()

        logger.info(f"Document inserted successfully with metadata: {metadata}")
        return {"message": "Document inserted successfully", "status": "success"}


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    query_service = QueryService()
    x = query_service.streaming_query_engine.query(
        "What is the latest revenue for Apple?"
    )
    x.print_response_stream()
