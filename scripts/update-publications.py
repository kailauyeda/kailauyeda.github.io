
import requests
import re
import json
from pathlib import Path

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

ORCID = "0009-0002-3042-1132"

API_BASE = f"https://pub.orcid.org/v3.0/{ORCID}"

OUTPUT_DIR = Path("markdown_generator")
OUTPUT_DIR.mkdir(exist_ok=True)

HEADERS = {
    "Accept": "application/vnd.orcid+json"
}

# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def clean_bibtex(value):
    """Escape special BibTeX characters."""
    if not value:
        return ""

    replacements = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
    }

    for char, replacement in replacements.items():
        value = value.replace(char, replacement)

    return value.replace("{", r"\{").replace("}", r"\}")


def get_year(work):
    date = work.get("publication-date") or {}
    year = date.get("year") or {}
    return year.get("value", "")


def get_month(work):
    date = work.get("publication-date") or {}
    month = date.get("month") or {}
    return month.get("value", "")


def get_authors(work):
    contributors = (
        work.get("contributors", {})
        .get("contributor", [])
    )

    authors = []

    for person in contributors:
        credit_name = person.get("credit-name") or {}
        name = credit_name.get("value")

        if name:
            authors.append(name)

    return " and ".join(authors)


def get_doi(work):
    identifiers = (
        work.get("external-ids", {})
        .get("external-id", [])
    )

    for identifier in identifiers:
        if identifier.get("external-id-type", "").lower() == "doi":
            return identifier.get("external-id-value", "")

    return ""


def bibtex_entry(entry_type, key, fields):
    lines = [f"@{entry_type}{{{key},"]

    for field, value in fields.items():
        if value:
            lines.append(
                f"  {field} = {{{clean_bibtex(value)}}},"
            )

    if len(lines) > 1:
        lines[-1] = lines[-1].rstrip(",")

    lines.append("}")
    return "\n".join(lines)


# --------------------------------------------------
# FETCH ORCID WORKS
# --------------------------------------------------

print("Retrieving ORCID publications...")

response = requests.get(
    f"{API_BASE}/works",
    headers=HEADERS,
    timeout=30
)

response.raise_for_status()

groups = response.json().get("group", [])

print(f"Found {len(groups)} work groups.")

journal_entries = []
conference_entries = []
seen = set()

# --------------------------------------------------
# FETCH FULL RECORDS
# --------------------------------------------------

for group in groups:

    summaries = group.get("work-summary", [])

    if not summaries:
        continue

    summary = summaries[0]
    put_code = summary.get("put-code")

    if put_code in seen:
        continue

    seen.add(put_code)

    url = f"{API_BASE}/work/{put_code}"

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30
    )

    if not response.ok:
        print(f"Could not retrieve work {put_code}")
        continue

    work = response.json()

    title = (
        work.get("title", {})
        .get("title", {})
        .get("value", "")
    )

    journal = (
        work.get("journal-title", {})
        .get("value", "")
    )

    year = get_year(work)
    month = get_month(work)
    authors = get_authors(work)
    doi = get_doi(work)

    work_type = work.get("type", "")

    if not title:
        print(f"Skipping record {put_code}: no title")
        continue

    # Create a stable citation key
    key_source = doi if doi else str(put_code)
    key = re.sub(r"[^a-zA-Z0-9]", "", key_source)

    fields = {
        "title": title,
        "author": authors,
        "year": year,
        "month": month,
        "doi": doi,
        "url": f"https://doi.org/{doi}" if doi else "",
    }

    # Journal articles
    if work_type == "journal-article":

        fields["journal"] = journal

        entry = bibtex_entry(
            "article",
            key,
            fields
        )

        journal_entries.append(entry)

    # Conference papers
    elif work_type in [
        "conference-paper",
        "conference-abstract"
    ]:

        fields["booktitle"] = journal

        entry = bibtex_entry(
            "inproceedings",
            key,
            fields
        )

        conference_entries.append(entry)

    else:
        print(
            f"Skipping unsupported type: "
            f"{work_type} - {title}"
        )
        continue

    print(f"Added: {title}")

# --------------------------------------------------
# WRITE BIBTEX FILES
# --------------------------------------------------

(OUTPUT_DIR / "pubs.bib").write_text(
    "\n\n".join(journal_entries) + "\n",
    encoding="utf-8"
)

(OUTPUT_DIR / "proceedings.bib").write_text(
    "\n\n".join(conference_entries) + "\n",
    encoding="utf-8"
)

print("\n--------------------------------")
print("ORCID synchronization complete!")
print("Journal articles:", len(journal_entries))
print("Conference papers:", len(conference_entries))
print("Files saved in:", OUTPUT_DIR)
print("--------------------------------")

