"""LlamaIndex transform components for SEC filing ingestion."""

from llama_index.core.schema import TransformComponent
from llama_index.core.extractors import BaseExtractor

from app.services.sec_filing_cleaner import (
    clean_html_content,
    normalize_text,
    parse_sec_header,
)


class SecFillingMetadataExtractor(BaseExtractor):
    async def aextract(self, nodes) -> list[dict]:
        meta_data_list = []
        for node in nodes:
            text = node.get_content(metadata_mode=None)
            doc_start_match = None
            if text:
                import re

                doc_start_match = re.search(r"<\s*DOCUMENT\s*>", text)
            doc_start_index = doc_start_match.start() if doc_start_match else -1
            sec_header_raw = text[:doc_start_index] if doc_start_index >= 0 else ""
            sec_filling_meta_data = parse_sec_header(sec_header_raw)
            meta_data_list.append(sec_filling_meta_data)
        return meta_data_list


class HtmlCleaner(TransformComponent):
    def __call__(self, nodes, **kwargs):
        for node in nodes:
            # Check if it's a Document or Node object
            if hasattr(node, "set_content"):  # Document object
                current_text = node.get_content()
                cleaned_text = clean_html_content(current_text)
                node.set_content(cleaned_text)
            else:  # Node object
                node.text = clean_html_content(node.text)
        return nodes


class TextNormalizer(TransformComponent):
    def __call__(self, nodes, **kwargs):
        for node in nodes:
            # Check if it's a Document or Node object
            if hasattr(node, "set_content"):  # Document object
                current_text = node.get_content()
                normalized_text = normalize_text(current_text)
                node.set_content(normalized_text)
            else:  # Node object
                node.text = normalize_text(node.text)
        return nodes

