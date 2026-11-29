import os
from fpdf import FPDF
import markdown2

def generate_pdf(task_id: str, markdown_content: str):
    """
    Converts markdown content to a PDF file.
    Saves it to the 'results' folder and returns the path.
    """
    RESULTS_DIR = "results"
    os.makedirs(RESULTS_DIR, exist_ok=True)
    pdf_path = os.path.join(RESULTS_DIR, f"report_{task_id}.pdf")
    
    # Very basic conversion: Strip MD tags or use a library
    # For a robust solution, you'd use markdown2 -> html -> pdf
    # But for a quick MVP, we'll do simple text rendering
    
    class PDF(FPDF):
        def header(self):
            self.set_font('Arial', 'B', 15)
            self.cell(80)
            self.cell(30, 10, 'Deep Research Gemini Report', 0, 0, 'C')
            self.ln(20)

        def footer(self):
            self.set_y(-15)
            self.set_font('Arial', 'I', 8)
            self.cell(0, 10, f'Page {self.page_no()}', 0, 0, 'C')

    pdf = PDF()
    pdf.add_page()
    
    # Handling fonts (simplified)
    # If we need Cyrillic, we'd need to add_font('DejaVu', '', 'DejaVuSans.ttf', uni=True)
    pdf.set_font("Times", size=12)
    
    # Simple markdown to text (removing some tags)
    clean_text = markdown_content.replace("#", "").replace("**", "").replace("*", "")
    
    pdf.multi_cell(0, 10, txt=clean_text)
    
    pdf.output(pdf_path)
    return pdf_path
