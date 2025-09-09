"""
Documents router for SEC RAG API.
Handles document retrieval, insertion, and Context7 documentation endpoints.
"""

from typing import List, Set
from fastapi import APIRouter, HTTPException

from app.api.documents.document_service import DocumentManager
from app.api.documents.schemas import DocumentMetadata

# Create router instance
documents_router = APIRouter(
    tags=["documents"],
    responses={
        404: {"description": "Document not found"},
        500: {"description": "Internal server error"}
    },
)

@documents_router.get("/all", response_model=List[DocumentMetadata])
async def get_all_documents():
    """
    Retrieve all documents with metadata from the vector database.

    Returns:
        List of document metadata objects
    """
    try:
        # Initialize document manager on demand
        doc_manager = DocumentManager()
        return doc_manager.get_all_documents()

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving documents: {str(e)}"
        )


@documents_router.delete("/", response_model=Set[str])
async def delete_documents(documents_file_paths: List[str]):
    """
    Delete documents from the vector database.

    Args:
        documents_file_paths: List of file paths to delete

    Returns:
        Set of successfully deleted document file paths
    """
    try:
        # Initialize document manager on demand
        doc_manager = DocumentManager()
        return doc_manager.delete_documents(documents_file_paths)

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error deleting documents: {str(e)}"
        )


@documents_router.post("/batch", status_code=200)
async def add_new_documents(documents: List[str]):
    """
    Add new documents to the vector database.

    Args:
        documents: List of file paths to add

    Returns:
        Success message confirming document addition
    """
    try:
        # Initialize document manager on demand
        doc_manager = DocumentManager()
        doc_manager.add_new_documents(documents)
        return {"message": f"Successfully processed {len(documents)} documents"}

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error adding documents: {str(e)}"
        )
