from linkedin_pdf_extractor import LinkedInPDFExtractor
import pandas as pd
from fpdf import FPDF, enums
import os
import re
from datetime import datetime

class PDFCV(FPDF):
    """
    Optimierter PDF-Generator für LinkedIn-Exporte mit strikten Design-Vorgaben.
    Verhindert Seitenumbrüche innerhalb eines Eintrags.
    """
    def __init__(self, lang_config):
        super().__init__()
        self.lang_config = lang_config
        self.set_auto_page_break(auto=True, margin=15)
        # Wir nutzen Helvetica, da dies im PDF-Standard das Äquivalent zu Arial ist.
        self.default_font = 'Helvetica'

    def sanitize_text(self, text):
        if not isinstance(text, str): return str(text)
        replacements = {
            '\u2013': '-', '\u2014': '-', '\u2018': "'", '\u2019': "'",
            '\u201c': '"', '\u201d': '"', '\u2022': '*', '\u2026': '...',
        }
        for unicode_char, ascii_char in replacements.items():
            text = text.replace(unicode_char, ascii_char)
        return text.encode('latin-1', 'replace').decode('latin-1')

    def header(self):
        if self.page_no() == 1:
            # Haupttitel: Schriftgröße 30
            self.set_font(self.default_font, 'B', 13)
            self.set_text_color(0, 10, 102)
            self.cell(0, 10, self.lang_config['main_title'], new_x=enums.XPos.LMARGIN, new_y=enums.YPos.NEXT, align='L')
            
            # Untertitel: Schriftgröße 13
            self.set_font(self.default_font, 'I', 8)
            self.set_text_color(100, 100, 100)
            self.cell(0, 5, self.lang_config['sub_title'], new_x=enums.XPos.LMARGIN, new_y=enums.YPos.NEXT)
            self.ln(5)

    def section_title(self, label):
        self.ln(5)
        # Sektionstitel: Schriftgröße 13
        self.set_font(self.default_font, 'B', 13)
        self.set_text_color(0, 51, 102)
        self.cell(0, 10, self.sanitize_text(label), new_x=enums.XPos.LMARGIN, new_y=enums.YPos.NEXT)
        self.set_draw_color(0, 51, 102)
        self.line(self.get_x(), self.get_y(), 200, self.get_y())
        self.ln(3)

    def entry_item(self, title, subtitle, dates, description, location=None):
        # Zusammenstellung der Texte für die Höhenberechnung
        display_sub = subtitle
        if location and str(location).strip() not in ['', 'nan']:
            display_sub = f"{subtitle} - {location}"

        # Vorab-Check: Wie viel Platz brauchen Titel und Untertitel/Datum mindestens?
        # Wir schätzen die Höhe (Titel ~7mm, Unterzeile ~5mm + Puffer)
        needed_height = 20 
        
        # Falls der Platz nicht reicht, Seite umbrechen bevor wir anfangen zu schreiben
        if (self.get_y() + needed_height) > self.page_break_trigger:
            self.add_page()

        # 1. Titel (Fett, Schwarz): Schriftgröße 13
        self.set_font(self.default_font, 'B', 13)
        self.set_text_color(0)
        self.multi_cell(0, 7, self.sanitize_text(title), align='L')
        
        y_start = self.get_y()
        
        # 2. Linke Spalte: Untertitel (Firma/Schule - Ort): Schriftgröße 8
        self.set_font(self.default_font, 'I', 8)
        self.set_text_color(60)
        self.set_x(self.l_margin)
        self.multi_cell(115, 5, self.sanitize_text(display_sub), align='L')
        y_end_sub = self.get_y()
        
        # 3. Rechte Spalte: Datum: Schriftgröße 8
        self.set_xy(130, y_start)
        self.set_font(self.default_font, '', 8)
        self.set_text_color(100)
        self.multi_cell(0, 5, self.sanitize_text(dates), align='R')
        y_end_dates = self.get_y()
        
        # Cursor unter den längeren Block setzen
        self.set_y(max(y_end_sub, y_end_dates))
        self.set_x(self.l_margin)
        
        # 4. Beschreibung: Schriftgröße 8 (Blocksatz 'J' wie im Quellcode hinterlegt)
        if description and str(description).strip() != '' and str(description).strip() != 'nan':
            self.ln(1)
            self.set_font(self.default_font, '', 8)
            self.set_text_color(40)
            self.multi_cell(0, 4, self.sanitize_text(str(description).strip()), align='J')
        
        self.ln(4)

class LinkedInParser:
    def __init__(self, language='de'):
        self.language = language
        self.base_path = f"./{language}"
        configs = {
            'de': {'main_title': 'Detaillierter CV', 'sub_title': 'Export des LinkedIn Profils', 'exp_title': 'Berufserfahrung', 'edu_title': 'Ausbildung', 'present': 'Heute', 'page': 'Seite'},
            'en': {'main_title': 'Detailed CV', 'sub_title': 'Export of the LinkedIn Profile', 'exp_title': 'Experience', 'edu_title': 'Education', 'present': 'Present', 'page': 'Page'}
        }
        self.config = configs.get(language, configs['de'])

    def load_data(self):
        p_path = os.path.join(self.base_path, "Positions.csv")
        e_path = os.path.join(self.base_path, "Education.csv")
        self.pos_df = pd.read_csv(p_path).fillna('') if os.path.exists(p_path) else pd.DataFrame()
        self.edu_df = pd.read_csv(e_path).fillna('') if os.path.exists(e_path) else pd.DataFrame()
        
        if not self.pos_df.empty:
            self.pos_df['year'] = self.pos_df['Started On'].apply(lambda x: re.search(r'\d{4}', str(x)).group() if re.search(r'\d{4}', str(x)) else "0")
            self.pos_df.sort_values('year', ascending=False, inplace=True)

    def generate_pdf(self):
        pdf = PDFCV(self.config)
        pdf.add_page()
        
        # Berufserfahrung
        if not self.pos_df.empty:
            pdf.section_title(self.config['exp_title'])
            for _, r in self.pos_df.iterrows():
                loc = r.get('Location', '')
                pdf.entry_item(
                    r['Title'], 
                    r['Company Name'], 
                    f"{r['Started On']} - {r['Finished On'] or self.config['present']}", 
                    r['Description'],
                    location=loc
                )
        
        # Ausbildung
        if not self.edu_df.empty:
            pdf.section_title(self.config['edu_title'])
            for _, r in self.edu_df.iterrows():
                loc = r.get('Location', '')
                description = r.get('Notes', '')
                pdf.entry_item(
                    r['Degree Name'], 
                    r['School Name'], 
                    f"{r['Start Date']} - {r['End Date']}", 
                    description,
                    location=loc
                )
        
        pdf.output(f"{self.base_path}/CV_{self.language.upper()}.pdf")

if __name__ == "__main__":
    lang = "en"
    pdf_input = "Profile.pdf"
    input_path = os.path.join(lang, pdf_input)

    if os.path.exists(input_path):
        extractor = LinkedInPDFExtractor(input_path)
        extractor.extract_data(lang)

    p = LinkedInParser(lang)
    p.load_data()
    p.generate_pdf()