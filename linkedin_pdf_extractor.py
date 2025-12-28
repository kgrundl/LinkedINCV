import pdfplumber
import re
import os
import pandas as pd

class LinkedInPDFExtractor:
    """
    Extrahiert Daten unter Berücksichtigung von Koordinaten, Textfarbe und Schriftgrößen.
    Optimiert für mehrzeilige Titel, Firmennamen und intelligente Zeilenumbrüche in Beschreibungen.
    """
    def __init__(self, pdf_path):
        self.pdf_path = pdf_path
        # Schwellenwerte basierend auf dem LinkedIn PDF-Styling
        self.SIZE_LARGE = 11.8
        self.SIZE_MEDIUM = 11.3
        self.SIZE_BASE = 10.4
        self.months = [
            "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
            "Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"
        ]

    def is_gray(self, color_val):
        if not color_val: return False
        if isinstance(color_val, (list, tuple)) and len(color_val) >= 3:
            return color_val[0] > 0.3 and abs(color_val[0] - color_val[1]) < 0.05
        elif isinstance(color_val, (list, tuple)) and len(color_val) == 1:
            return color_val[0] > 0.3
        return False

    def is_actual_date(self, text):
        has_digit = any(char.isdigit() for char in text)
        has_month = any(month in text for month in self.months)
        return (has_digit and has_month)

    def extract_data(self, language='de'):
        print(f"Analysiere Layout für: {self.pdf_path}...")
        all_elements = []
        
        with pdfplumber.open(self.pdf_path) as pdf:
            for page in pdf.pages:
                width = page.width
                # Bereich für den Hauptinhalt
                main_x0 = width * 0.25
                main_bbox = (main_x0, 0, width, page.height)
                max_content_width = width - main_x0 - 40 # Puffer für Ränder
                
                chars = page.within_bbox(main_bbox).chars
                if not chars: continue
                
                lines = {}
                for char in chars:
                    y = round(char['top'], 1)
                    if y not in lines: lines[y] = []
                    lines[y].append(char)
                
                sorted_y = sorted(lines.keys())
                for y in sorted_y:
                    line_chars = sorted(lines[y], key=lambda x: x['x0'])
                    text = "".join([c['text'] for c in line_chars]).strip()
                    if not text: continue
                    
                    # Berechnung der Zeilenbreite für Umbruch-Logik
                    line_width = line_chars[-1]['x1'] - line_chars[0]['x0']
                    
                    color = line_chars[0].get('non_stroking_color', [0, 0, 0])
                    size = line_chars[0].get('size', 0)
                    font = line_chars[0].get('fontname', '')
                    
                    all_elements.append({
                        'text': text, 
                        'top': y, 
                        'size': size,
                        'width': line_width,
                        'max_width': max_content_width,
                        'is_gray': self.is_gray(color),
                        'is_bold': "Bold" in font or "bold" in font.lower()
                    })

        positions = []
        education = []
        current_section = None
        
        active_company_parts = []
        active_title_parts = []
        active_dates = ""
        active_location = ""
        active_desc = ""
        last_y = 0
        
        curr_edu = {"School Name": "", "Degree Name": "", "Start Date": "", "End Date": ""}

        def commit_position():
            nonlocal active_title_parts, active_company_parts, active_dates, active_location, active_desc
            title = " ".join(active_title_parts).strip()
            company = " ".join(active_company_parts).strip()
            
            if language == 'de' and company.lower() == "self-employed":
                company = "Selbstständig"
            if language == 'en' and company.lower() == "Selbstständig":
                company = "self-employed"
                
            if title and (company or active_dates):
                started_on = active_dates.split('-')[0] if '-' in active_dates else active_dates
                finished_on = ""
                if '-' in active_dates:
                    finished_on = active_dates.split('-')[1].split(' · ')[0]
                    if language == 'de' and finished_on.strip() == "Present":
                        finished_on = "Heute"

                positions.append({
                    "Title": title, 
                    "Company Name": company or "Unknown",
                    "Started On": started_on,
                    "Finished On": finished_on,
                    "Location": active_location.strip(),
                    "Description": active_desc.strip()
                })
                active_title_parts = []
                active_dates = ""
                active_location = ""
                active_desc = ""

        def commit_education():
            if curr_edu["School Name"]:
                education.append(curr_edu.copy())
                curr_edu.update({"School Name": "", "Degree Name": "", "Start Date": "", "End Date": ""})

        for i, el in enumerate(all_elements):
            txt, size, gray, bold = el['text'], el['size'], el['is_gray'], el['is_bold']
            y_pos = el['top']
            
            # Sektions-Erkennung
            if txt in ["Experience", "Berufserfahrung"]:
                commit_education(); current_section = "pos"; continue
            elif txt in ["Education", "Ausbildung"]:
                commit_position(); current_section = "edu"; continue
            elif txt in ["Contact", "Kontakt", "Skills", "Kenntnisse"]:
                commit_position(); commit_education(); current_section = None; continue
            
            if current_section == "pos":
                if size >= self.SIZE_LARGE:
                    if active_title_parts and active_dates: commit_position()
                    if i > 0 and all_elements[i-1]['size'] >= self.SIZE_LARGE:
                        active_company_parts.append(txt)
                    else:
                        active_company_parts = [txt]
                
                elif size >= self.SIZE_MEDIUM:
                    if active_title_parts and active_dates: commit_position()
                    active_title_parts.append(txt)
                
                elif self.SIZE_BASE - 0.5 <= size <= self.SIZE_BASE + 0.5:
                    if self.is_actual_date(txt):
                        active_dates = re.sub(r'\s*\(.*?\)$', '', txt).strip()
                    elif gray:
                        active_location = txt
                    else:
                        if active_location:
                            # --- Intelligente Zeilenbruch-Logik ---
                            
                            # 1. Leerzeilen-Erkennung via vertikalem Abstand (Gap > 14 Einheiten)
                            if last_y > 0 and (y_pos - last_y) > 20:
                                active_desc += "\n"
                            
                            # 2. Erkennung gewollter Zeilenumbrüche (kurze Zeilen < 80% Breite)
                            # Wir prüfen die VORGÄNGER-Zeile. Wenn diese kurz war, erzwingen wir hier einen Umbruch.
                            is_prev_line_short = False
                            if i > 0:
                                prev_el = all_elements[i-1]
                                # Wenn die vorherige Zeile Text der Beschreibung war und kurz war
                                if prev_el['width'] < (prev_el['max_width'] * 0.7) and not prev_el['is_gray']:
                                    is_prev_line_short = True

                            if txt.strip().startswith('-') or txt.strip().startswith('•'):
                                active_desc += "\n" + txt
                            elif is_prev_line_short:
                                active_desc += "\n" + txt
                            else:
                                # Normaler Textfluss (nur Leerzeichen hinzufügen, falls nicht gerade ein \n gesetzt wurde)
                                if not active_desc.endswith("\n"):
                                    active_desc += " "
                                active_desc += txt
                            
                            last_y = y_pos

            elif current_section == "edu":
                # (Education Logik bleibt wie gehabt)
                if size >= self.SIZE_LARGE:
                    if curr_edu["School Name"] and (curr_edu["Degree Name"] or curr_edu["Start Date"]):
                        commit_education()
                    if not curr_edu["School Name"]:
                        curr_edu["School Name"] = txt
                    else:
                        curr_edu["School Name"] += " " + txt
                elif "·" in txt or "(" in txt:
                    parts = txt.split("·")
                    curr_edu["Degree Name"] = parts[0].strip()
                    year_match = re.search(r'\(?(\d{4})\s*-\s*(\d{4})\)?', txt)
                    if year_match:
                        curr_edu["Start Date"] = year_match.group(1); curr_edu["End Date"] = year_match.group(2)
                    elif len(parts) > 1:
                        date_part = parts[1].strip().strip('()')
                        if "-" in date_part:
                            curr_edu["Start Date"] = date_part.split("-")[0].strip()
                            curr_edu["End Date"] = date_part.split("-")[1].strip()
                            if language == 'de' and curr_edu["End Date"] == "Present": curr_edu["End Date"] = "Heute"

        commit_position(); commit_education()

        base_dir = f"./{language}"
        os.makedirs(base_dir, exist_ok=True)
        pd.DataFrame(positions).to_csv(f"{base_dir}/Positions.csv", index=False, encoding='utf-8-sig')
        pd.DataFrame(education).to_csv(f"{base_dir}/Education.csv", index=False, encoding='utf-8-sig')
        print(f"Extraktion abgeschlossen. Dateien unter {base_dir} gespeichert.")