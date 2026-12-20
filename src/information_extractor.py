import re
import spacy
import dateparser

from decimal import Decimal
from functools import lru_cache


@lru_cache(maxsize=1)
def load_nlp():
    return spacy.load("en_core_web_sm")


def extract_labelled_field(text, *labels):

    values = []

    for label in labels:
        matches = re.findall(
            rf"^\s*{re.escape(label)}\s*:\s*([^\r\n]+)",
            text,
            flags=re.IGNORECASE | re.MULTILINE
        )

        values.extend(value.strip() for value in matches)

    unique_values = list(dict.fromkeys(values))

    return unique_values[0] if len(unique_values) == 1 else None


def _labelled_cgpa(text):

    value = extract_labelled_field(
        text, "Minimum CGPA", "Min CGPA"
    )

    if value and re.fullmatch(
        r"\d{1,2}(?:\.\d{1,2})?", value
    ):
        cgpa = Decimal(value)

        if 0 <= cgpa <= 10:
            return cgpa

    return None


def extract_graduation_batch(text):

    value = extract_labelled_field(
        text, "Graduation Batch", "Batch"
    )

    if value and re.fullmatch(r"\d{4}", value):
        year = int(value)

        if 2000 <= year <= 2100:
            return year

    return None


def _labelled_deadline(text):

    value = extract_labelled_field(
        text,
        "Application Deadline",
        "Deadline",
        "Last Date",
        "Last Date to Apply"
    )

    if not value:
        return None

    # Require an explicitly mentioned year
    if not re.search(r"\b(?:19|20)\d{2}\b", value):
        return None

    parsed_date = dateparser.parse(
        value,
        languages=["en"],
        settings={
            "DATE_ORDER": "DMY",
            "PREFER_LOCALE_DATE_ORDER": False,
            "STRICT_PARSING": True
        }
    )

    return parsed_date.date() if parsed_date else None


# Conservative prose extraction. Keep labelled parsing for existing formats.
def _single_prose_value(text, trigger, sentence, label, parse, labelled):
    if not re.search(trigger, text, re.I):
        return labelled(text)

    values = set()
    has_label = False
    for line in text.splitlines():
        line = " ".join(line.split())
        if re.match(label, line, re.I):
            has_label = True
            if re.search(trigger, line, re.I):
                return None
        elif re.search(trigger, line, re.I):
            match = re.fullmatch(sentence, line, re.I)
            if not match:
                return None
            value = parse(match)
            if value is None:
                return None
            values.add(value)
    if has_label:
        value = labelled(text)
        if value is None:
            return None
        values.add(value)
    return values.pop() if len(values) == 1 else None


def _prose_date(match):
    from datetime import date

    months = ("january february march april may june july august september "
              "october november december").split()
    day, month, year = match.groups()
    try:
        return date(int(year), months.index(month.lower()) + 1, int(day))
    except ValueError:
        return None


def extract_deadline(text):
    return _single_prose_value(
        text, r"\bapply\s+by\b",
        r"(?:(?:please|(?:students|candidates|applicants) (?:must|should|can|may)) )?"
        r"apply by ([0-9]{1,2}) ([a-z]+) ((?:19|20)[0-9]{2})[.!]?",
        r"^(?:(?:application )?deadline|last date(?: to apply)?)\s*:",
        _prose_date, _labelled_deadline,
    )


def _prose_cgpa(match):
    value = Decimal(match.group(1))
    return value if 0 <= value <= 10 else None


def extract_cgpa(text):
    return _single_prose_value(
        text, r"\bcgpa\s+(?:of\s+)?at\s+least\b",
        r"(?:(?:students|candidates|applicants) with (?:a )?)?"
        r"cgpa (?:of )?at least ([0-9]{1,2}(?:\.[0-9]{1,2})?)"
        r"(?: (?:can apply|may apply|are eligible|is required))?[.!]?",
        r"^(?:minimum|min) cgpa\s*:",
        _prose_cgpa, _labelled_cgpa,
    )


def extract_branches(text):

    value = extract_labelled_field(
        text,
        "Eligible Branches",
        "Eligible Streams"
    )

    if not value:
        return []

    branch_mapping = {
        "cse": "CSE",
        "computer science and engineering": "CSE",
        "it": "IT",
        "information technology": "IT",
        "ece": "ECE",
        "electronics and communication": "ECE",
        "eee": "EEE",
        "electrical and electronics": "EEE",
        "mechanical": "Mechanical",
        "mechanical engineering": "Mechanical",
        "civil": "Civil",
        "civil engineering": "Civil",
        "aiml": "AI&ML",
        "ai&ml": "AI&ML",
        "artificial intelligence and ml": "AI&ML",
        "data science": "Data Science"
    }

    parts = re.split(r"[,;]", value)

    branches = []

    for part in parts:
        branch = branch_mapping.get(part.strip().lower())

        if not branch:
            return []

        branches.append(branch)

    return list(dict.fromkeys(branches))


def extract_information(title, description):

    text = f"{title}\n{description}"

    nlp = load_nlp()
    doc = nlp(text)

    organizations = list(dict.fromkeys(
        ent.text for ent in doc.ents
        if ent.label_ == "ORG"
    ))

    locations = list(dict.fromkeys(
        ent.text for ent in doc.ents
        if ent.label_ in ["GPE", "LOC"]
    ))

    dates = list(dict.fromkeys(
        ent.text for ent in doc.ents
        if ent.label_ == "DATE"
    ))

    return {
        "company": extract_labelled_field(
            text, "Company", "Organization"
        ) or "",

        "job_role": extract_labelled_field(
            text, "Job Role", "Role"
        ) or "",

        "graduation_batch": extract_graduation_batch(text),

        "eligible_branches": extract_branches(text),

        "minimum_cgpa": extract_cgpa(text),

        "application_deadline": extract_deadline(text),

        "stipend": extract_labelled_field(
            text, "Stipend"
        ) or "",

        "duration": extract_labelled_field(
            text, "Duration"
        ) or "",

        "location": extract_labelled_field(
            text, "Location"
        ) or "",

        "extraction_metadata": {
            "organization_candidates": organizations,
            "location_candidates": locations,
            "date_candidates": dates
        }
    }