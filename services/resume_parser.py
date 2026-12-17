from pathlib import Path
from pypdf import PdfReader
from docx import Document
def extract_text(path):
    if Path(path).suffix.lower()==".pdf":
        return "\n".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)
    return "\n".join(p.text for p in Document(str(path)).paragraphs)
