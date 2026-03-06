import os
from pypdf import PdfReader

def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extracts plain text from a PDF file.
    
    Args:
        pdf_path (str): The absolute or relative path to the PDF file.
        
    Returns:
        str: The extracted plain text from all pages.
        
    Raises:
        FileNotFoundError: If the PDF file does not exist.
        Exception: If the PDF cannot be read or parsed.
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"Resume PDF not found at path: {pdf_path}")
        
    try:
        reader = PdfReader(pdf_path)
        text_parts = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)
                
        full_text = "\n".join(text_parts).strip()
        if not full_text:
            raise ValueError("No text could be extracted from the PDF.")
            
        return full_text
    except Exception as e:
        raise Exception(f"Failed to extract text from PDF: {str(e)}")
