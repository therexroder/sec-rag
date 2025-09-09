import chromadb
from llama_index.core import VectorStoreIndex, SimpleDirectoryReader, Document
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.node_parser import SentenceSplitter
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.core import StorageContext
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from typing import List, Dict, Any
import os

from app.services.pipeline_extractors import (
    HtmlCleaner,
    SecFillingMetadataExtractor,
    TextNormalizer,
)
from app.api.documents.schemas import DocumentMetadata


class DocumentManager:
    def __init__(self):
        """Initialize the document manager with existing ChromaDB"""
        # Initialize persistent client and collection
        self.db = chromadb.PersistentClient(path="./chroma_db")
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

    def get_all_documents(self) -> List[DocumentMetadata]:
        """Get all documents and their metadata from ChromaDB"""
        all_docs = self.chroma_collection.get()

        # Use a dictionary to deduplicate by file_path
        unique_documents = {}

        for metadata in all_docs["metadatas"]:
            file_path = metadata.get("file_path")
            if file_path and file_path not in unique_documents:
                # Generate human-readable document name from metadata
                document_name = self._generate_document_name(metadata)
                unique_documents[file_path] = DocumentMetadata(
                    file_path=file_path,
                    document_name=document_name,
                    company_name=metadata.get("company_name"),
                    form_type=metadata.get("form_type"),
                    filing_date=metadata.get("filing_date"),
                    cik=metadata.get("cik"),
                    period_of_report=metadata.get("period_of_report")
                )

        return list(unique_documents.values())

    def _generate_document_name(self, metadata: Dict[str, Any]) -> str:
        """Generate a human-readable document name from metadata"""
        company_name = metadata.get("company_name", "Unknown Company")
        form_type = metadata.get("form_type", "")
        filing_date = metadata.get("filing_date", "")

        # Format the name as "Company Name Form-Type Year"
        parts = [company_name]

        if form_type:
            parts.append(form_type.upper())

        if filing_date and len(filing_date) >= 4:
            parts.append(filing_date[:4])  # Just the year

        return " ".join(parts) if parts else "Unknown Document"

    def delete_documents(
        self,
        documents_file_paths: list[str],
    ) -> set[str]:
        """Delete documents and their embeddings from ChromaDB"""
        deleted_docs = set()
        for file_path in documents_file_paths:
            matching_docs = self.chroma_collection.get(where={"file_path": file_path})
            if matching_docs["ids"]:
                self.chroma_collection.delete(ids=matching_docs["ids"])
                deleted_docs.add(file_path)
        return deleted_docs

    def add_new_documents(
        self,
        documents: list[str],
    ) -> None:
        """Add new documents and generate embeddings"""
        docs = SimpleDirectoryReader(input_files=documents).load_data(show_progress=True)
        batch_size = 1
        total_nodes = 0

        for i in range(0, len(docs), batch_size):
            batch_docs = docs[i : i + batch_size]
            print(f"Processing batch {i // batch_size + 1} ({len(batch_docs)} docs)")

            nodes = self.pipeline.run(documents=batch_docs, show_progress=True)
            total_nodes += len(nodes)
            print(f"Batch processed: {len(nodes)} chunks")

        print(f"Total processed: {total_nodes} chunks to vector store")


# Usage Example
if __name__ == "__main__":
    pass
    # Initialize the document manager
    # doc_manager = DocumentManager()

    # # 1. Get all documents
    # print("=== All Documents ===")
    # all_docs = doc_manager.get_all_documents()
