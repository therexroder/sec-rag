from pathlib import Path

import chromadb
from llama_index.core import SimpleDirectoryReader, StorageContext, VectorStoreIndex
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.node_parser import SentenceSplitter
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore
from sec_edgar_downloader import Downloader

from app.api.edgar.tasks import tasks
from app.services.pipeline_extractors import (
    HtmlCleaner,
    SecFillingMetadataExtractor,
    TextNormalizer,
)
from app.api.edgar.schemas import TaskInfo, TaskStatus


class EdgarService:
    def __init__(self):
        project_root = Path(__file__).parent.parent.parent.parent
        self.output_path = str(project_root / "data" / "edgar")
        self.downloader = Downloader(
            "MyCompanyName", "my.email@domain.com", self.output_path
        )
        self.filing_type = "10-K"

        # All variables used for embedding
        chroma_db_path = str(project_root / "chroma_db")
        self.db = chromadb.PersistentClient(path=chroma_db_path)
        self.chroma_collection = self.db.get_or_create_collection("edgar_chunks")

        # Set up vector store and storage context
        self.vector_store = ChromaVectorStore(chroma_collection=self.chroma_collection)
        self.storage_context = StorageContext.from_defaults(
            vector_store=self.vector_store
        )

        # Initialize embedding model (use the same one you used originally)
        self.embed_model = HuggingFaceEmbedding(model_name="BAAI/bge-small-en-v1.5")

        # Load existing index from vector store
        self.index = VectorStoreIndex.from_vector_store(
            self.vector_store,
            storage_context=self.storage_context,
            embed_model=self.embed_model,
        )

        self.pipeline = IngestionPipeline(
            transformations=[
                SecFillingMetadataExtractor(),
                HtmlCleaner(),
                TextNormalizer(),
                SentenceSplitter(chunk_size=1024, chunk_overlap=120),
                self.embed_model,
            ],
            vector_store=self.vector_store,
        )

    def run_edgar_downloader(self, ticker: str, task_id: str) -> None:
        # Mark as downloading before starting network IO
        tasks[task_id] = TaskInfo(
            task_id=task_id, ticker=ticker, status=TaskStatus.DOWNLOADING
        )
        self.downloader.get(self.filing_type, ticker)

    def run_edgar_embedding(self, task_id: str) -> None:
        # SEC downloader writes into nested directories under output_path.
        # Enable recursive reading so files inside subfolders are discovered.
        docs = SimpleDirectoryReader(self.output_path, recursive=True).load_data(
            show_progress=True
        )
        batch_size = 1
        total_nodes = 0

        for i in range(0, len(docs), batch_size):
            batch_docs = docs[i : i + batch_size]
            print(f"Processing batch {i // batch_size + 1} ({len(batch_docs)} docs)")
            tasks[task_id] = TaskInfo(
                task_id=task_id,
                ticker=tasks[task_id].ticker,
                status=TaskStatus.EMBEDDING,
            )
            nodes = self.pipeline.run(documents=batch_docs, show_progress=True)
            total_nodes += len(nodes)
            print(f"Batch processed: {len(nodes)} chunks")

        print(f"Total processed: {total_nodes} chunks to vector store")
        tasks[task_id] = TaskInfo(
            task_id=task_id, ticker=tasks[task_id].ticker, status=TaskStatus.COMPLETED
        )

    def run_full_pipeline(self, ticker: str, task_id: str) -> None:
        try:
            self.run_edgar_downloader(ticker, task_id)
            self.run_edgar_embedding(task_id)
        except Exception as e:
            print(f"Error in full pipeline for {ticker} (task {task_id}): {str(e)}")
            tasks[task_id] = TaskInfo(
                task_id=task_id, ticker=ticker, status=TaskStatus.FAILED
            )
            raise
