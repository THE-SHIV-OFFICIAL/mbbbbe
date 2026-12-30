"""Smart caption & filename parser for auto-indexing MBBS videos, PDFs, and photos."""
import re
from typing import Tuple

SUBJECT_MAP = {
    # 1st Year
    "anatomy": (1, "Anatomy"),
    "osteology": (1, "Anatomy"),
    "histology": (1, "Anatomy"),
    "embryology": (1, "Anatomy"),
    "neuroanatomy": (1, "Anatomy"),
    "physiology": (1, "Physiology"),
    "physio": (1, "Physiology"),
    "biochemistry": (1, "Biochemistry"),
    "biochem": (1, "Biochemistry"),
    # 2nd Year
    "pathology": (2, "Pathology"),
    "patho": (2, "Pathology"),
    "pharmacology": (2, "Pharmacology"),
    "pharma": (2, "Pharmacology"),
    "microbiology": (2, "Microbiology"),
    "micro": (2, "Microbiology"),
    # 3rd Year
    "forensic": (3, "Forensic Medicine"),
    "fmt": (3, "Forensic Medicine"),
    "psm": (3, "Community Medicine"),
    "community": (3, "Community Medicine"),
    "ophthalmology": (3, "Ophthalmology"),
    "ophthal": (3, "Ophthalmology"),
    "eye": (3, "Ophthalmology"),
    "ent": (3, "ENT"),
    # 4th Year
    "medicine": (4, "General Medicine"),
    "surgery": (4, "General Surgery"),
    "obg": (4, "Obstetrics & Gynaecology"),
    "gynae": (4, "Obstetrics & Gynaecology"),
    "obstetrics": (4, "Obstetrics & Gynaecology"),
    "pediatrics": (4, "Pediatrics"),
    "paediatrics": (4, "Pediatrics"),
    "ortho": (4, "Orthopaedics"),
}


def parse_metadata(caption: str, filename: str = "", default_year: int = 1, default_subject: str = "Anatomy") -> Tuple[int, str, str, str]:
    """
    Returns (year, subject, chapter, clean_title).
    Recognizes tags like:
      #1stYear #Anatomy #Thorax
      [Year 2] Pharmacology - ANS Drugs
      Chapter: Cardiac Cycle
    """
    text = f"{caption or ''} {filename or ''}".strip()
    lower = text.lower().replace("_", " ")

    # Detect Year
    year = default_year
    m_year = re.search(r"\b(1st|2nd|3rd|4th|final|first|second|third|fourth)\s*(year|yr|prof)?\b", lower)
    if m_year:
        token = m_year.group(1)
        year = {"1st": 1, "first": 1, "2nd": 2, "second": 2, "3rd": 3, "third": 3, "4th": 4, "fourth": 4, "final": 4}.get(token, default_year)

    explicit = re.search(r"\b(?:year|yr)\s*([1-4])\b", lower)
    if explicit:
        year = int(explicit.group(1))
    # Detect Subject
    subject = default_subject
    for key, (subj_year, subj_name) in SUBJECT_MAP.items():
        if re.search(rf"\b{re.escape(key)}\b", lower):
            subject = subj_name
            if not (m_year or explicit):
                year = subj_year
            break

    # Detect Chapter
    chapter = "General"
    m_chap = re.search(r"(?:chapter|ch|topic|unit)\s*[:\-]\s*([^\n|#]+)", caption or filename, re.IGNORECASE)
    if m_chap:
        chapter = m_chap.group(1).strip()[:150]
    else:
        tags = re.findall(r"#([A-Za-z0-9_]+)", caption or "")
        for tag in tags:
            if tag.lower() not in SUBJECT_MAP and not re.match(r"^(1st|2nd|3rd|4th|mbbs|beta|year\d)", tag.lower()):
                chapter = tag.replace("_", " ").title()
                break

    # Clean Title
    first_line = (caption.strip() or filename.strip() or "MBBS Lecture").splitlines()[0]
    clean_title = re.sub(r"#[A-Za-z0-9_]+", "", first_line).strip(" -|") or (filename or "MBBS Study Material")
    clean_title = clean_title[:240]

    return year, subject, chapter, clean_title
