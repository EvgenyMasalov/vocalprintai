import io
import PyPDF2
import docx
import pandas as pd

def parse_pdf(content: bytes) -> str:
    try:
        reader = PyPDF2.PdfReader(io.BytesIO(content))
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
        return text
    except Exception as e:
        return f"[Error parsing PDF: {str(e)}]"

def parse_docx(content: bytes) -> str:
    try:
        doc = docx.Document(io.BytesIO(content))
        return "\n".join([para.text for para in doc.paragraphs])
    except Exception as e:
        return f"[Error parsing DOCX: {str(e)}]"

def parse_excel(content: bytes) -> str:
    try:
        df = pd.read_excel(io.BytesIO(content))
        return df.to_string()
    except Exception as e:
        return f"[Error parsing Excel: {str(e)}]"

def parse_csv(content: bytes) -> str:
    try:
        df = pd.read_csv(io.BytesIO(content))
        return df.to_string()
    except Exception as e:
        return f"[Error parsing CSV: {str(e)}]"

def parse_text(content: bytes) -> str:
    try:
        return content.decode('utf-8')
    except UnicodeDecodeError:
        return content.decode('latin-1', errors='replace')

PARSERS = {
    '.pdf': parse_pdf,
    '.docx': parse_docx,
    '.doc': parse_docx,
    '.xlsx': parse_excel,
    '.xls': parse_excel,
    '.csv': parse_csv,
    '.txt': parse_text,
    '.md': parse_text,
    '.rtf': parse_text
}
