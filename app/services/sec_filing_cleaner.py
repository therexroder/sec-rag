"""Utilities for cleaning and processing SEC filings."""

from bs4 import BeautifulSoup, Tag, NavigableString
import re
import unicodedata
from typing import Dict, Generator, Any
from pathlib import Path

from llama_index.core import Document
from llama_index.core.extractors import BaseExtractor


def parse_sec_header(header_text: str) -> Dict[str, str]:
    """Parses the SEC header to extract key metadata."""
    metadata = {}
    patterns = {
        "company_name": r"COMPANY CONFORMED NAME:\s*(.*)",
        "cik": r"CENTRAL INDEX KEY:\s*(.*)",
        "form_type": r"CONFORMED SUBMISSION TYPE:\s*(.*)",
        "filing_date": r"FILED AS OF DATE:\s*(.*)",
        "period_of_report": r"CONFORMED PERIOD OF REPORT:\s*(.*)",
        "sic_code": r"STANDARD INDUSTRIAL CLASSIFICATION:\s*(.*)",
        "state_of_incorp": r"STATE OF INCORPORATION:\s*(.*)",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, header_text)
        if match:
            if key == "filing_date":
                # only use the year
                metadata[key] = match.group(1).strip()[:4]
            else:
                metadata[key] = match.group(1).strip()
    return metadata


def clean_html_content(html_content: str) -> str:
    """Clean HTML content while preserving important structure."""

    # First, remove GRAPHIC sections which contain binary image data
    # These sections start with <TYPE>GRAPHIC and end with </TEXT>
    graphic_pattern = r"<TYPE>GRAPHIC.*?</TEXT>"
    html_content = re.sub(
        graphic_pattern,
        "[GRAPHIC REMOVED]",
        html_content,
        flags=re.DOTALL | re.IGNORECASE,
    )

    # Remove other binary data sections (XML, XBRL schemas, etc.)
    binary_patterns = [
        r"<XBRL.*?</XBRL>",  # XBRL data blocks
        r"<SCHEMA.*?</SCHEMA>",  # Schema definitions
        r"begin \d+ .*?\nend",  # UUencoded data blocks
        r"Content-Type:.*?(?=<DOCUMENT>|$)",  # MIME headers
    ]

    for pattern in binary_patterns:
        html_content = re.sub(
            pattern,
            "[BINARY DATA REMOVED]",
            html_content,
            flags=re.DOTALL | re.IGNORECASE,
        )

    soup = BeautifulSoup(html_content, "lxml")

    # Remove script and style elements
    for tag in soup(["script", "style", "meta", "link"]):
        tag.decompose()

    # Handle line breaks and spacing
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for p in soup.find_all("p"):
        if isinstance(p, Tag) and p.string and isinstance(p.string, NavigableString):
            new_string = str(p.string) + "\n\n"
            p.string.replace_with(new_string)

    # Clean up XBRL attributes and namespaces
    for tag in soup.find_all():
        if isinstance(tag, Tag):
            # Remove XBRL-specific attributes
            xbrl_attrs = [
                attr
                for attr in tag.attrs
                if any(
                    x in attr.lower()
                    for x in ["xbrl", "xmlns", "ix:", "dei:", "us-gaap:", "srt:"]
                )
            ]
            for attr in xbrl_attrs:
                del tag.attrs[attr]

    # Convert tables to readable text
    tables_text = []
    for table in soup.find_all("table"):
        if isinstance(table, Tag):
            table_text = []
            for row in table.find_all("tr"):
                if isinstance(row, Tag):
                    row_text = []
                    for cell in row.find_all(["td", "th"]):
                        if isinstance(cell, Tag):
                            cell_text = cell.get_text(strip=True)
                            if cell_text:
                                row_text.append(cell_text)
                    if row_text:
                        table_text.append(" | ".join(row_text))
            if table_text:
                tables_text.append("\n".join(table_text) + "\n\n")
            table.decompose()  # Remove table from soup

    # Get the main text content
    text_content = soup.get_text()

    # Add tables back at the end
    if tables_text:
        text_content += "\n\n--- TABLES ---\n\n" + "".join(tables_text)

    return text_content


def normalize_text(text: str) -> str:
    """Normalize text for better indexing."""
    # Normalize unicode characters
    text = unicodedata.normalize("NFKC", text)

    # Remove excessive whitespace
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    text = re.sub(r" +", " ", text)

    # Remove page numbers and filing artifacts
    text = re.sub(r"\n\s*\d+\s*\n", "\n", text)
    text = re.sub(r"Page \d+", "", text)

    # Clean up common SEC filing artifacts
    text = re.sub(r"Edgar Online.*?\n", "", text, flags=re.IGNORECASE)
    text = re.sub(r"© \d{4}.*?\n", "", text)

    # Remove binary data artifacts (lines starting with M followed by encoded data)
    text = re.sub(
        r"^M[A-Z0-9!@#$%^&*()_+\-=\[\]{}|;':\",./<>?`~ ]{10,}.*$",
        "",
        text,
        flags=re.MULTILINE,
    )

    # Remove any remaining uuencoded artifacts
    text = re.sub(
        r"^[A-Z][A-Z0-9!@#$%^&*()_+\-=\[\]{}|;':\",./<>?`~ ]{20,}.*$",
        "",
        text,
        flags=re.MULTILINE,
    )

    # Remove lines that are clearly binary/encoded data
    lines = text.split("\n")
    clean_lines = []
    for line in lines:
        line = line.strip()
        # Skip lines that look like encoded binary data
        if (
            len(line) > 50
            and not any(char.isalpha() and char.islower() for char in line[:20])
            and sum(1 for c in line if not c.isalnum() and c not in " .,-()")
            > len(line) * 0.3
        ):
            continue
        if line and line != "[BINARY DATA REMOVED]" and line != "[GRAPHIC REMOVED]":
            clean_lines.append(line)

    text = "\n".join(clean_lines)

    # Final cleanup of excessive whitespace
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)

    return text.strip()


def extract_document_sections(text: str) -> Dict[str, str]:
    """Extract major sections from SEC filing for better chunking."""
    sections = {}

    # Common SEC filing section patterns
    section_patterns = {
        "business": r"(?i)(item\s+1\.?\s*business|business\s+overview)",
        "risk_factors": r"(?i)(item\s+1a\.?\s*risk\s+factors|"
        r"risk\s+factors)",
        "properties": r"(?i)(item\s+2\.?\s*properties)",
        "legal_proceedings": r"(?i)(item\s+3\.?\s*legal\s+proceedings)",
        "executive_officers": r"(?i)(item\s+10\.?\s*executive\s+officers|"
        r"executive\s+officers)",
        "financial_statements": r"(?i)(consolidated\s+financial\s+statements|"
        r"financial\s+statements)",
    }

    for section_name, pattern in section_patterns.items():
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            # Find the start and next section
            start_pos = match.start()
            next_section = None
            for other_name, other_pattern in section_patterns.items():
                if other_name != section_name:
                    other_match = re.search(
                        other_pattern, text[start_pos + 1 :], re.IGNORECASE
                    )
                    if other_match:
                        next_pos = start_pos + 1 + other_match.start()
                        if next_section is None or next_pos < next_section:
                            next_section = next_pos

            end_pos = next_section if next_section else len(text)
            sections[section_name] = text[start_pos:end_pos].strip()

    return sections


def process_sec_filing(file_path: str) -> Dict:
    """Main function to process SEC filing with comprehensive cleaning."""
    # Load the raw filing
    with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
        full_submission = file.read()

    # Extract SEC header metadata
    doc_start_match = re.search(r"<\s*DOCUMENT\s*>", full_submission)
    doc_start_index = doc_start_match.start() if doc_start_match else -1
    sec_header_raw = full_submission[:doc_start_index]
    metadata = parse_sec_header(sec_header_raw)

    # Extract document content
    doc_content = full_submission[doc_start_index:]

    # Clean HTML content
    cleaned_content = clean_html_content(doc_content)

    # Normalize text
    normalized_content = normalize_text(cleaned_content)

    # Extract sections for better indexing
    sections = extract_document_sections(normalized_content)

    return {
        "metadata": metadata,
        "original_length": len(full_submission),
        "cleaned_length": len(normalized_content),
        "content": normalized_content,
        "sections": sections,
        "file_path": file_path,
    }


def batch_process_filings(directory_path: str, output_dir: str) -> Dict[str, Dict]:
    """Process multiple SEC filings in a directory with metadata-based organization."""

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    results = {}
    processed_count = 0

    # Find all .txt files in the directory (recursive)
    for txt_file in Path(directory_path).rglob("*.txt"):
        if txt_file.name.endswith("_cleaned.txt"):
            continue  # Skip already cleaned files

        try:
            print(f"Processing: {txt_file.name}")
            result = process_sec_filing(str(txt_file))

            # Extract metadata for directory structure
            metadata = result.get("metadata", {})
            form_type = metadata.get("form_type", "UNKNOWN").replace("-", "").lower()
            filing_date = metadata.get("filing_date", "unknown")

            # Extract company name from metadata and clean it for directory use
            company_name = metadata.get("company_name", "UNKNOWN").strip()

            # Clean company name for directory use (remove spaces, special chars)
            company_dir_name = (
                re.sub(r"[^\w\-_]", "_", company_name).replace("__", "_").strip("_")
            )

            # Create directory structure: output_dir/Apple_Inc/10k/
            company_dir = Path(output_dir) / company_dir_name
            form_dir = company_dir / form_type
            form_dir.mkdir(parents=True, exist_ok=True)

            # Create readable filename: Apple_Inc_10-K_2024-09-28.txt
            # Format date for readability
            if filing_date and len(filing_date) == 8:
                formatted_date = (
                    f"{filing_date[:4]}-{filing_date[4:6]}-{filing_date[6:]}"
                )
            else:
                formatted_date = filing_date or "unknown"

            filename = f"{company_dir_name}_{form_type.upper()}_{formatted_date}.txt"
            output_file = form_dir / filename

            # Save cleaned content
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(result["content"])

            print(f"  → Saved to: {output_file}")

            results[str(txt_file)] = result
            processed_count += 1

        except Exception as e:  # pragma: no cover - defensive logging
            print(f"Error processing {txt_file}: {e}")
            continue

    print("\nBatch processing complete!")
    print(f"Processed {processed_count} filings")
    print(f"Files organized in: {output_dir}/")

    return results


def process_sec_filing_generator(
    directory_path: str,
) -> Generator[Dict[str, Any], None, None]:
    """Generator that yields cleaned SEC filings one at a time"""

    for txt_file in Path(directory_path).rglob("*.txt"):
        if txt_file.name.endswith("_cleaned.txt"):
            continue

        try:
            print(f"Processing: {txt_file.name}")

            # Use your existing process_sec_filing function
            result = process_sec_filing(str(txt_file))

            # Add file info to result
            result["source_file"] = txt_file

            yield result

        except Exception as e:  # pragma: no cover - defensive logging
            print(f"Error processing {txt_file}: {e}")
            continue


def create_documents_generator(directory_path: str) -> Generator[Document, None, None]:
    """Generator that yields LlamaIndex Documents on-the-fly"""

    for result in process_sec_filing_generator(directory_path):
        metadata = result["metadata"]

        # Create main document
        doc = Document(
            text=result["content"],
            metadata={
                "file_path": str(result["source_file"]),
                "company_name": metadata.get("company_name", "Unknown"),
                "cik": metadata.get("cik", ""),
                "form_type": metadata.get("form_type", ""),
                "filing_date": metadata.get("filing_date", ""),
                "period_of_report": metadata.get("period_of_report", ""),
            },
        )
        yield doc


class SecSectionExtractor(BaseExtractor):
    async def aextract(self, nodes) -> list[dict]:
        metadata_list = [
            {
                "custom": node.metadata["document_title"]
                + "\n"
                + node.metadata["excerpt_keywords"],
            }
            for node in nodes
        ]
        return metadata_list


if __name__ == "__main__":  # pragma: no cover - manual utility
    # Default to batch processing if no arguments
    print("Running batch processing...")
    data_dir = "/Users/danielhess/code/sec-rag/data/edgar"
    output_dir = "/Users/danielhess/code/sec-rag/data/cleaned"
    for result in process_sec_filing_generator(data_dir):
        print(result)

