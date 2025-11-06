# --------------------------------------------------------------
# optometry_doc_generator.py
# --------------------------------------------------------------
import csv
import re
import os
import sys
import io
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
from reportlab.lib.pagesizes import A4, letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.pdfgen import canvas
from PyPDF2 import PdfReader, PdfWriter

# ---------- AUTO-DETECT BASE DIRECTORY (works on network, USB, local) ----------
if getattr(sys, 'frozen', False):
    BASE_DIR = sys._MEIPASS
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------- GLOBAL PATHS ----------
CSV_FILE_PATH   = os.path.join(BASE_DIR, "doctors_list-2.csv")
LETTERHEAD_IMAGE = os.path.join(BASE_DIR, "letterhead.png")

# ---------- CLINIC INFO ----------
CLINIC_NAME    = "Bancroft Eye Care"
CLINIC_ADDRESS = "225 Hastings St. N., PO Box 820, Bancroft, ON K0L 1C0"
CLINIC_PHONE   = "613-332-1234"
CLINIC_FAX     = "613-332-9959"
CLINIC_WEBSITE = "www.bancrofteyecare.com"

# ---------- SIGNATURES ----------
SIGNATURES = ["J. Rawal, O.D.", "J. Guthrie, O.D.", "None"]

# Month mapping for DD/MMM/YYYY
MONTH_ABBR = {
    '01': 'JAN', '02': 'FEB', '03': 'MAR', '04': 'APR', '05': 'MAY', '06': 'JUN',
    '07': 'JUL', '08': 'AUG', '09': 'SEP', '10': 'OCT', '11': 'NOV', '12': 'DEC'
}

# --------------------------------------------------------------
# Helper: clean phone/fax numbers
# --------------------------------------------------------------
def clean_phone_number(number):
    if not number or number.lower() == 'n/a':
        return ''
    cleaned = re.sub(r'[^\d]', '', str(number))
    if len(cleaned) == 10:
        return f"{cleaned[:3]}-{cleaned[3:6]}-{cleaned[6:]}"
    return ''

# --------------------------------------------------------------
# Load doctors from CSV
# --------------------------------------------------------------
def load_doctors():
    doctors = []
    try:
        with open(CSV_FILE_PATH, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = row['Name'].strip()
                address = row['Address'].strip()
                parts = [p.strip() for p in address.split(';') if p.strip()]
                street = parts[0] if parts else ''
                city = parts[1] if len(parts) > 1 else ''
                prov_post = row['Province Postal Code'].strip()
                prov_post = re.sub(r'\b([A-Za-z]{2})\b', lambda m: m.group(1).upper(), prov_post)
                city_prov_post = (city + ', ' if city else '') + prov_post if prov_post else ''
                phone_raw = row['Phone'].strip()
                phone = clean_phone_number(phone_raw)
                ext = row['Phone Extension'].strip()
                if ext and phone:
                    phone += f" ext. {ext}"
                elif not phone:
                    phone = ''
                fax = clean_phone_number(row['Fax'])
                last_name = row['Last_Name'].strip()
                if not last_name or last_name.lower().startswith('n/a'):
                    name_parts = name.split()
                    last_name = name_parts[-1] if name_parts else 'N/A'
                doctors.append({
                    'doctor_name': name,
                    'clinic_name': row['Clinic'].strip(),
                    'street': street,
                    'city_prov_post': city_prov_post,
                    'phone': phone,
                    'fax': fax,
                    'last_name': last_name,
                })
        print(f"Loaded {len(doctors)} doctors from {CSV_FILE_PATH}")
        return doctors
    except FileNotFoundError:
        messagebox.showerror("Error", f"CSV not found: {CSV_FILE_PATH}")
        return []
    except Exception as e:
        messagebox.showerror("Error", f"CSV load error: {e}")
        return []

# --------------------------------------------------------------
# Save new doctor (adds to CSV)
# --------------------------------------------------------------
def save_new_doctor(doctor_data):
    fieldnames = ['Name', 'Clinic', 'Address', 'Province Postal Code', 'Phone', 'Phone Extension', 'Fax', 'Last_Name']
    try:
        file_exists = os.path.isfile(CSV_FILE_PATH)
        with open(CSV_FILE_PATH, 'a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            if not file_exists:
                writer.writeheader()
            address = doctor_data['street']
            if doctor_data['city']:
                address += f"; {doctor_data['city']}"
            prov_post = doctor_data['province_postal']
            prov_post = re.sub(r'\b([A-Za-z]{2})\b', lambda m: m.group(1).upper(), prov_post)
            writer.writerow({
                'Name': doctor_data['doctor_name'],
                'Clinic': doctor_data['clinic_name'],
                'Address': address,
                'Province Postal Code': prov_post,
                'Phone': doctor_data['phone'],
                'Phone Extension': doctor_data['ext'],
                'Fax': doctor_data['fax'],
                'Last_Name': doctor_data['last_name']
            })
        return True
    except Exception as e:
        messagebox.showerror("Error", f"Save failed: {e}")
        return False

# --------------------------------------------------------------
# Parse patient demographics
# --------------------------------------------------------------
def parse_patient_info(text):
    cleaned = {
        'name'   : "Patient Name",
        'dob'    : "DOB",
        'address': "Patient Address",
        'ohip'   : "OHIP Number",
        'phone'  : "Patient Phone"
    }
    if not text:
        return cleaned

    lines = [l.strip() for l in text.split('\n') if l.strip()]
    if len(lines) < 4:
        return cleaned

    salutations = r'(?:Mr\.|Mrs\.|Ms\.|Miss\.|Mstr\.|M\.|Mme|Mlle|Dr\.|Ms|Miss|Rev\.|Br\.|Sr\.|Fr\.|Pstr\.|Jstc\.|Hon\.|Mx\.|Rabbi|-)?'

    m = re.match(rf'^((?:[A-Z][a-z]*\s*)+),\s*{salutations}\s*((?:[A-Z][a-z]*\s*)+)', lines[0], re.IGNORECASE)
    if m and len(lines) >= 4:
        cleaned['name'] = f"{m.group(1).strip()}, {m.group(2).strip()}".title()
        cleaned['address'] = lines[1].title()
        cleaned['address'] = re.sub(r'\b([A-Za-z]{2})\b(?=\s*[A-Z]\d[A-Z]\s*\d[A-Z]\d)', lambda m: m.group(1).upper(), cleaned['address'])
        dob_ohip = re.search(r'(\d{1,2}/\d{1,2}/\d{4})\s+(\d{9,10}\s*[A-Za-z]{2})', lines[2])
        if dob_ohip:
            m,d,y = dob_ohip.group(1).split('/')
            cleaned['dob'] = f"{m.zfill(2)}/{d.zfill(2)}/{y}"
            cleaned['ohip'] = re.sub(r'\s+','',dob_ohip.group(2))
        phones = re.findall(r'([HCB]):\s*(\d{3}\s*-?\s*\d{3}\s*-?\s*\d{4})', lines[3], re.IGNORECASE)
        if phones:
            cleaned['phone'] = ', '.join(f"{p}: {clean_phone_number(n.replace('-','').replace(' ',''))}" for p,n in phones)
        return cleaned

    m = re.match(rf'^{salutations}\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\s+([A-Z]+)$', lines[0], re.IGNORECASE)
    if m and len(lines) >= 5:
        cleaned['name'] = f"{m.group(2).strip()}, {m.group(1).strip()}".upper()
        addr = ', '.join(lines[1:3]).title()
        addr = re.sub(r'\b([A-Za-z]{2})\b(?=\s*[A-Z]\d[A-Z]\s*\d[A-Z]\d)', lambda m: m.group(1).upper(), addr)
        cleaned['address'] = addr
        ohip = re.sub(r'\s+','',lines[3]) if re.match(r'^\d{9,10}\s*[A-Za-z]{2}$',lines[3]) else ''
        cleaned['ohip'] = ohip
        dob_match = re.match(r'^(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s+(\d{4})$', lines[4], re.IGNORECASE)
        if dob_match:
            month = {'january':'01','february':'02','march':'03','april':'04','may':'05','june':'06',
                     'july':'07','august':'08','september':'09','october':'10','november':'11','december':'12'}[dob_match.group(1).lower()]
            cleaned['dob'] = f"{month}/{dob_match.group(2).zfill(2)}/{dob_match.group(3)}"
    return cleaned

# --------------------------------------------------------------
# Helper: format DOB as DD/MMM/YYYY
# --------------------------------------------------------------
def format_dob_for_letter(dob_str):
    if '/' not in dob_str:
        return dob_str
    parts = dob_str.split('/')
    if len(parts) != 3:
        return dob_str
    mm, dd, yyyy = parts[0], parts[1], parts[2]
    mmm = MONTH_ABBR.get(mm, '???')
    return f"{dd.zfill(2)}/{mmm}/{yyyy}"

# --------------------------------------------------------------
# Generate Referral Letter
# --------------------------------------------------------------
def generate_referral_letter(patient_info, referral_doctor, signature, output_file="referral_letter.pdf", custom_date=None):
    doc = SimpleDocTemplate(output_file, pagesize=A4)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('T', parent=styles['Heading1'], alignment=TA_CENTER, fontSize=10)
    normal = ParagraphStyle('N', parent=styles['Normal'], alignment=TA_LEFT, fontSize=10)
    addr  = ParagraphStyle('A', parent=styles['Normal'], alignment=TA_LEFT, fontSize=10)
    bold  = ParagraphStyle('B', parent=styles['Normal'], alignment=TA_LEFT, fontSize=10, leftIndent=72, fontName='Helvetica-Bold')

    story = []
    if os.path.exists(LETTERHEAD_IMAGE):
        story.append(Image(LETTERHEAD_IMAGE, width=6.3*inch, height=1.05*inch, hAlign='CENTER'))
    else:
        story += [Paragraph(f"{CLINIC_NAME}<br/>Dr. Jerry Rawal<br/>Dr. Jeff Guthrie<br/>- OPTOMETRISTS -", title_style),
                  Paragraph(CLINIC_ADDRESS, addr),
                  Paragraph(f"Phone: {CLINIC_PHONE}", addr),
                  Paragraph(f"Fax: {CLINIC_FAX}", addr),
                  Paragraph(CLINIC_WEBSITE, addr)]

    if referral_doctor['doctor_name']:
        story.append(Paragraph(referral_doctor['doctor_name'], normal))
    if referral_doctor['clinic_name']:
        story.append(Paragraph(referral_doctor['clinic_name'], normal))
    if referral_doctor['street']:
        story.append(Paragraph(referral_doctor['street'], addr))
    if referral_doctor['city_prov_post']:
        story.append(Paragraph(referral_doctor['city_prov_post'], addr))
    if referral_doctor['phone']:
        story.append(Paragraph(f"Phone: {referral_doctor['phone']}", addr))
    if referral_doctor['fax']:
        story.append(Paragraph(f"Fax: {referral_doctor['fax']}", addr))
    story.append(Spacer(1, 0.1*inch))

    date_str = custom_date if custom_date else datetime.now().strftime('%B %d, %Y')
    if custom_date:
        m,d,y = custom_date.split('/')
        month = {'01':'January','02':'February','03':'March','04':'April','05':'May','06':'June',
                 '07':'July','08':'August','09':'September','10':'October','11':'November','12':'December'}[m]
        date_str = f"{month} {int(d)}, {y}"
    story.append(Paragraph(date_str, normal))
    story += [Spacer(1,0.1*inch),
              Paragraph(patient_info['name'], bold),
              Paragraph(patient_info['address'], bold),
              Paragraph(f"DOB {format_dob_for_letter(patient_info['dob'])}\tOHIP: {patient_info['ohip']}", bold),
              Paragraph(patient_info['phone'], bold),
              Spacer(1,0.1*inch),
              Paragraph(f"Dear Dr. {referral_doctor['last_name']},", normal),
              Spacer(1,6*inch),
              Paragraph(signature if signature != "None" else "", normal)]

    doc.build(story)
    return True

# --------------------------------------------------------------
# Generate Diabetes Report (template overlay)
# --------------------------------------------------------------
def generate_diabetes_report(patient_info, referral_doctor, signature, output_file="diabetes_report.pdf", custom_date=None):
    template_path = os.path.join(BASE_DIR, "DM Form.pdf")
    if not os.path.exists(template_path):
        messagebox.showerror("Error", f"Template missing: {template_path}")
        return False

    packet = io.BytesIO()
    c = canvas.Canvas(packet, pagesize=letter)
    w, h = letter

    c.setFont("Helvetica", 10)

    px, py = 159.47, 579.85
    for i, line in enumerate([f"RE: {patient_info['name']}",
                              f"DOB: {format_dob_for_letter(patient_info['dob'])}",
                              f"OHIP: {patient_info['ohip']}"]):
        c.drawString(px, py - i*12, line)

    dx, dy = 159.04, 634.05
    doc_lines = []
    first_line = referral_doctor['doctor_name'] or referral_doctor['clinic_name'] or " "
    doc_lines.append(first_line)
    if referral_doctor['fax']:
        doc_lines.append(f"Fax: {referral_doctor['fax']}")
    for i, line in enumerate(doc_lines):
        c.drawString(dx, dy - i*12, line)

    c.drawString(159.27, 525.79, custom_date or datetime.now().strftime('%B %d, %Y'))
    c.drawString(91.77, 43.42, signature if signature != "None" else "")

    c.save()
    packet.seek(0)

    try:
        overlay = PdfReader(packet)
        tmpl    = PdfReader(template_path)
        out     = PdfWriter()
        page    = tmpl.pages[0]
        page.merge_page(overlay.pages[0])
        out.add_page(page)
        with open(output_file, 'wb') as f:
            out.write(f)
        return True
    except Exception as e:
        messagebox.showerror("Error", f"Diabetes report failed: {e}")
        return False

# --------------------------------------------------------------
# Generate MTO Vision Form
# --------------------------------------------------------------
def generate_mto_report(patient_info, signature, output_file="mto_vision_report.pdf", custom_date=None):
    if "Rawal" in signature:
        tmpl_path = os.path.join(BASE_DIR, "MTO JR.pdf")
    else:
        tmpl_path = os.path.join(BASE_DIR, "MTO JG.pdf")

    if not os.path.exists(tmpl_path):
        messagebox.showerror("Error", f"MTO template missing: {tmpl_path}")
        return False

    packet = io.BytesIO()
    c = canvas.Canvas(packet, pagesize=letter)
    w, h = letter
    c.setFont("Helvetica", 10)

    c.drawString(26.85, h - 157.02 - 20.64 + 4, patient_info['name'])

    if '/' in patient_info['dob']:
        y,m,d = patient_info['dob'].split('/')[2], patient_info['dob'].split('/')[0], patient_info['dob'].split('/')[1]
        c.drawString(282.35, h - 120.17 - 19.84 + 4, f"{y}/{m}/{d}")

    today = custom_date or datetime.now().strftime('%m/%d/%Y')
    if today:
        m,d,y = today.split('/')
        today = f"{y}/{m}/{d}"
    c.drawString(425.12, h - 121 - 18.63 + 4, today)

    street = patient_info['address'].split(',')[0].strip()
    c.drawString(27.87, h - 196.66 - 17 + 3, street)

    parts = patient_info['address'].split(',')
    if len(parts) > 1:
        c.drawString(27.65, h - 234.8 - 16.67 + 3, parts[1].strip())

    pc = re.search(r'[A-Z]\d[A-Z]\s?\d[A-Z]\d', patient_info['address'])
    if pc:
        c.drawString(489.73, h - 233.25 - 18.57 + 4, pc.group(0).replace(' ',''))

    c.drawString(456.49, h - 684.85 - 13.74 + 2, today)

    c.save()
    packet.seek(0)

    try:
        overlay = PdfReader(packet)
        tmpl    = PdfReader(tmpl_path)
        out     = PdfWriter()
        page    = tmpl.pages[0]
        page.merge_page(overlay.pages[0])
        out.add_page(page)
        with open(output_file, 'wb') as f:
            out.write(f)
        return True
    except Exception as e:
        messagebox.showerror("Error", f"MTO form failed: {e}")
        return False

# --------------------------------------------------------------
# GUI
# --------------------------------------------------------------
def create_gui():
    root = tk.Tk()
    root.title("Optometry Document Generator")
    root.geometry("780x760")
    root.configure(bg="#F5F5F5")

    style = ttk.Style()
    style.configure("TCombobox", fieldbackground="#FFFFFF")

    doctors = load_doctors()
    if not doctors:
        root.destroy()
        return

    tk.Label(root, text="Paste Patient Demographics:", bg="#F5F5F5", fg="#333").grid(row=0, column=0, padx=10, pady=5, sticky="e")
    demo = tk.Text(root, height=4, width=45, bg="#FFF")
    demo.grid(row=1, column=0, columnspan=3, padx=10, pady=5, sticky="ew")
    demo.focus_set()

    def paste_and_parse():
        try:
            demo.delete("1.0", tk.END)
            demo.insert("1.0", root.clipboard_get())
            auto_parse()
        except tk.TclError:
            pass

    tk.Button(root, text="Paste", command=paste_and_parse, bg="#87CEEB").grid(row=2, column=0, padx=(10,5), pady=5, sticky="w")
    tk.Button(root, text="Clear", command=lambda: demo.delete("1.0", tk.END), bg="#87CEEB").grid(row=2, column=1, padx=(5,10), pady=5, sticky="w")

    def auto_parse(*_):
        info = parse_patient_info(demo.get("1.0", tk.END).strip())
        name_e.delete(0, tk.END); name_e.insert(0, info['name'])
        dob_e.delete(0, tk.END);  dob_e.insert(0, info['dob'])
        addr_e.delete(0, tk.END); addr_e.insert(0, info['address'])
        ohip_e.delete(0, tk.END); ohip_e.insert(0, info['ohip'])
        phone_e.delete(0, tk.END);phone_e.insert(0, info['phone'])

    demo.bind('<Control-v>', lambda e: root.after(100, auto_parse))
    demo.bind('<KeyRelease>', lambda e: root.after(300, auto_parse))

    tk.Label(root, text="Patient Name:", bg="#F5F5F5", fg="#333").grid(row=3, column=0, padx=10, pady=5, sticky="e")
    name_e = tk.Entry(root, width=45, bg="#FFF")
    name_e.grid(row=3, column=1, columnspan=2, padx=10, pady=5, sticky="ew")

    tk.Label(root, text="Date of Birth:", bg="#F5F5F5", fg="#333").grid(row=4, column=0, padx=10, pady=5, sticky="e")
    dob_e = tk.Entry(root, width=45, bg="#FFF")
    dob_e.grid(row=4, column=1, columnspan=2, padx=10, pady=5, sticky="ew")

    tk.Label(root, text="Address:", bg="#F5F5F5", fg="#333").grid(row=5, column=0, padx=10, pady=5, sticky="e")
    addr_e = tk.Entry(root, width=45, bg="#FFF")
    addr_e.grid(row=5, column=1, columnspan=2, padx=10, pady=5, sticky="ew")

    tk.Label(root, text="OHIP Number:", bg="#F5F5F5", fg="#333").grid(row=6, column=0, padx=10, pady=5, sticky="e")
    ohip_e = tk.Entry(root, width=45, bg="#FFF")
    ohip_e.grid(row=6, column=1, columnspan=2, padx=10, pady=5, sticky="ew")

    tk.Label(root, text="Phone:", bg="#F5F5F5", fg="#333").grid(row=7, column=0, padx=10, pady=5, sticky="e")
    phone_e = tk.Entry(root, width=45, bg="#FFF")
    phone_e.grid(row=7, column=1, columnspan=2, padx=10, pady=5, sticky="ew")

    tk.Label(root, text="Date (MM/DD/YYYY):", bg="#F5F5F5", fg="#333").grid(row=8, column=0, padx=10, pady=5, sticky="e")
    date_e = tk.Entry(root, width=45, bg="#FFF")
    date_e.grid(row=8, column=1, columnspan=2, padx=10, pady=5, sticky="ew")
    date_e.insert(0, datetime.now().strftime('%m/%d/%Y'))

    doc_lbl = tk.Label(root, text="Referral Doctor/Clinic:", bg="#F5F5F5", fg="#333")
    doc_lbl.grid(row=9, column=0, padx=10, pady=5, sticky="e")
    doc_var = tk.StringVar()
    doc_search = tk.Entry(root, width=30, bg="#FFF")
    doc_search.grid(row=9, column=1, padx=10, pady=5, sticky="w")
    doc_combo = ttk.Combobox(root, textvariable=doc_var, state="readonly")
    doc_combo.grid(row=9, column=2, padx=10, pady=5, sticky="w")

    def filter_doctors(*_):
        term = doc_search.get().lower()
        opts = []
        for d in doctors:
            label = ""
            if d['doctor_name']:
                label += d['doctor_name']
            if d['clinic_name']:
                label += f" ({d['clinic_name']})"
            label = label.strip()
            if not label:
                continue
            if term in d['doctor_name'].lower() or (d['clinic_name'] and term in d['clinic_name'].lower()):
                opts.append(label)
        doc_combo['values'] = opts
        if opts:
            doc_var.set(opts[0])

    # FIXED: added missing '>' 
    doc_search.bind('<KeyRelease>', filter_doctors)
    filter_doctors()

    doc_frame = tk.LabelFrame(root, text="Document Types", bg="#F5F5F5", fg="#333")
    doc_frame.grid(row=10, column=0, columnspan=3, padx=10, pady=5, sticky="ew")
    ref_var = tk.BooleanVar()
    dia_var = tk.BooleanVar()
    mto_var = tk.BooleanVar()
    tk.Checkbutton(doc_frame, text="Referral Letter", variable=ref_var, bg="#F5F5F5", command=lambda: update_doc_ui()).pack(anchor='w')
    tk.Checkbutton(doc_frame, text="Diabetes Report", variable=dia_var, bg="#F5F5F5", command=lambda: update_doc_ui()).pack(anchor='w')
    tk.Checkbutton(doc_frame, text="MTO Vision Form", variable=mto_var, bg="#F5F5F5").pack(anchor='w')

    sig_frame = tk.LabelFrame(root, text="Signature", bg="#F5F5F5", fg="#333")
    sig_frame.grid(row=11, column=0, columnspan=3, padx=10, pady=5, sticky="ew")
    sig_var = tk.StringVar(value="J. Guthrie, O.D.")
    for s in SIGNATURES:
        tk.Radiobutton(sig_frame, text=s, variable=sig_var, value=s, bg="#F5F5F5").pack(anchor='w')

    def update_doc_ui(*_):
        show = ref_var.get() or dia_var.get()
        for w in (doc_lbl, doc_search, doc_combo):
            (w.grid if show else w.grid_remove)()

    ref_var.trace_add('write', update_doc_ui)
    dia_var.trace_add('write', update_doc_ui)

    def generate():
        try:
            info = {'name':name_e.get(),'dob':dob_e.get(),'address':addr_e.get(),
                    'ohip':ohip_e.get(),'phone':phone_e.get()}
            sig = sig_var.get()
            date = date_e.get()
            files = []

            selected_label = doc_var.get()
            doc = None
            for d in doctors:
                test_label = d['doctor_name']
                if d['clinic_name']:
                    test_label += f" ({d['clinic_name']})"
                if test_label.strip() == selected_label:
                    doc = d
                    break

            if not doc:
                messagebox.showerror("Error", "No doctor/clinic selected")
                return

            if ref_var.get():
                if generate_referral_letter(info, doc, sig, custom_date=date):
                    files.append("Referral Letter")

            if dia_var.get():
                if generate_diabetes_report(info, doc, sig, custom_date=date):
                    files.append("Diabetes Report")

            if mto_var.get():
                if generate_mto_report(info, sig, custom_date=date):
                    files.append("MTO Vision Form")

            messagebox.showinfo("Success", f"Generated: {', '.join(files) or 'nothing'}")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def print_docs():
        # same as generate but saves to fixed filenames for printing
        try:
            info = {'name':name_e.get(),'dob':dob_e.get(),'address':addr_e.get(),
                    'ohip':ohip_e.get(),'phone':phone_e.get()}
            sig = sig_var.get()
            date = date_e.get()
            to_print = []

            selected_label = doc_var.get()
            doc = None
            for d in doctors:
                test_label = d['doctor_name']
                if d['clinic_name']:
                    test_label += f" ({d['clinic_name']})"
                if test_label.strip() == selected_label:
                    doc = d
                    break

            if not doc:
                messagebox.showerror("Error", "No doctor/clinic selected")
                return

            if ref_var.get():
                if generate_referral_letter(info, doc, sig, "referral_letter.pdf", date):
                    to_print.append("referral_letter.pdf")
            if dia_var.get():
                if generate_diabetes_report(info, doc, sig, "diabetes_report.pdf", date):
                    to_print.append("diabetes_report.pdf")
            if mto_var.get():
                if generate_mto_report(info, sig, "mto_vision_report.pdf", date):
                    to_print.append("mto_vision_report.pdf")

            for f in to_print:
                os.startfile(f, "print") if os.name=='nt' else os.system(f"lpr {f}")
            messagebox.showinfo("Print", f"Sent {len(to_print)} file(s) to printer")
        except Exception as e:
            messagebox.showerror("Print Error", str(e))

    def add_new_doctor():
        pop = tk.Toplevel(root)
        pop.title("Add New Doctor / Clinic")
        pop.geometry("420x500")
        pop.configure(bg="#F5F5F5")

        entries = {}
        rows = [
            ("Doctor Name:", "doctor_name"),
            ("Clinic Name:", "clinic_name"),
            ("Street Address:", "street"),
            ("City:", "city"),
            ("Province:", "province"),
            ("Postal Code:", "postal"),
            ("Phone:", "phone"),
            ("Phone Extension:", "ext"),
            ("Fax:", "fax"),
            ("Last Name (for salutation):", "last_name")
        ]
        for i, (lbl, key) in enumerate(rows):
            tk.Label(pop, text=lbl, bg="#F5F5F5", fg="#333").grid(row=i, column=0, padx=10, pady=5, sticky="e")
            width = 12 if key in ("province", "postal", "ext") else 30
            e = tk.Entry(pop, width=width, bg="#FFF")
            if key in ("province", "postal", "ext"):
                e.grid(row=i, column=1, padx=10, pady=5, sticky="w")
            else:
                e.grid(row=i, column=1, padx=10, pady=5, sticky="ew")
            entries[key] = e

        def save():
            prov = entries['province'].get().strip().upper()
            post = entries['postal'].get().strip()
            province_postal = f"{prov} {post}".strip() if prov or post else ''
            data = {
                'doctor_name': entries['doctor_name'].get().strip(),
                'clinic_name': entries['clinic_name'].get().strip(),
                'street': entries['street'].get().strip(),
                'city': entries['city'].get().strip(),
                'province_postal': province_postal,
                'phone': entries['phone'].get().strip(),
                'ext': entries['ext'].get().strip(),
                'fax': entries['fax'].get().strip(),
                'last_name': entries['last_name'].get().strip()
            }
            if save_new_doctor(data):
                phone_full = clean_phone_number(data['phone'])
                if data['ext'] and phone_full:
                    phone_full += f" ext. {data['ext']}"
                city_prov_post = (data['city'] + ', ' if data['city'] else '') + data['province_postal'] if data['province_postal'] else ''
                new_doc = {
                    'doctor_name': data['doctor_name'],
                    'clinic_name': data['clinic_name'],
                    'street': data['street'],
                    'city_prov_post': city_prov_post,
                    'phone': phone_full,
                    'fax': clean_phone_number(data['fax']),
                    'last_name': data['last_name'] or 'N/A'
                }
                if not new_doc['last_name'] or new_doc['last_name'] == 'N/A':
                    name_parts = data['doctor_name'].split()
                    new_doc['last_name'] = name_parts[-1] if name_parts else 'N/A'
                doctors.append(new_doc)
                filter_doctors()
                pop.destroy()
                messagebox.showinfo("Success", "New doctor/clinic added successfully!")

        tk.Button(pop, text="Save", command=save, bg="#87CEEB").grid(row=len(rows), column=0, columnspan=2, pady=20)

    tk.Button(root, text="Add New Doctor / Clinic", command=add_new_doctor, bg="#87CEEB").grid(row=13, column=2, padx=10, pady=20)
    tk.Button(root, text="Save PDF(s)", command=generate, bg="#87CEEB").grid(row=13, column=0, padx=10, pady=20)
    tk.Button(root, text="Print", command=print_docs, bg="#87CEEB").grid(row=13, column=1, padx=10, pady=20)

    root.mainloop()

if __name__ == "__main__":
    create_gui()
