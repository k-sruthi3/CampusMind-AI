from pprint import pprint

from src.information_extractor import extract_information


title = "Microsoft Internship Opportunity"

description = """
Company: Microsoft
Job Role: Software Engineer Intern
Graduation Batch: 2027
Eligible Branches: CSE, IT, ECE
Minimum CGPA: 7.5
Application Deadline: 25 December 2026
Stipend: Rs. 30000 per month
Duration: 6 months
Location: Hyderabad
"""

result = extract_information(title, description)

print("=" * 60)
print("CAMPUSMIND AI - INFORMATION EXTRACTION TEST")
print("=" * 60)

pprint(result)

print("=" * 60)