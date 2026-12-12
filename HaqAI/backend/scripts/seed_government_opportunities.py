"""Add official-source Pakistani public opportunities without overwriting reviewed data.

Run from backend with the deployed DATABASE_URL configured:
    python -m scripts.seed_government_opportunities

Rows are keyed by stable slugs. Existing rows are deliberately left untouched so
that a repeat seed cannot overwrite administrator edits or verification decisions.
"""

from datetime import date, datetime, timezone
from urllib.parse import urlsplit

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Location
from app.opportunity_models import Opportunity, OpportunityCategory, OpportunitySource


VERIFIED_AT = datetime(2026, 12, 12, 0, 0, tzinfo=timezone.utc)


def source(url: str, title: str, notes: str = "Official programme information") -> dict:
    return {"url": url, "title": title, "notes": notes}


CATALOGUE = [
    {
        "slug": "kpef-merit-cum-inaffordability-2026-27",
        "title": "KPEF Merit-cum-Inaffordability Scholarship Scheme 2026–27",
        "organization": "Khyber Pakhtunkhwa Education Foundation",
        "category": "scholarships-education",
        "government_level": "provincial", "province": "Khyber Pakhtunkhwa",
        "eligible_regions": ["Khyber Pakhtunkhwa, including the Newly Merged Districts"],
        "locations": ["PK-KP"], "target_audience": ["students", "undergraduate", "postgraduate", "first-year BS", "first-year MS"],
        "keywords": ["KPEF", "scholarship", "merit", "need", "tuition"],
        "funding_type": "scholarship", "amount_or_benefit": "Financial assistance toward tuition; the current scheme page does not publish a fixed award amount.",
        "short_description": "Tuition support for eligible first-year BS and MS students with KP domicile.",
        "description": "KPEF invites online applications from freshly enrolled first-year BS and MS students with Khyber Pakhtunkhwa domicile for the 2026–27 Merit-cum-Inaffordability Scholarship. The published deadline is 31 December 2026. Applicants should recheck the official page for any change before applying.",
        "benefits": ["Scholarship financial assistance; the current scheme page does not state a fixed amount."],
        "eligibility": ["Valid Khyber Pakhtunkhwa domicile, including Newly Merged Districts.", "Freshly enrolled in the first year of a BS or MS programme at an approved institution in Pakistan.", "At least 70% marks or 3.00 CGPA; specialized arts institutions may use an aptitude test.", "Parent/guardian monthly income must not exceed Rs. 160,000.", "A student availing another scholarship is not eligible under the published scheme criteria.", "Preference is stated for orphans/children of Shuhada, physically disabled students, and Zakat-entitled students."],
        "required_documents": [],
        "application_procedure": "KPEF states that applications are processed through its online digital portal and that direct applications to KPEF or a university are not accepted. The portal registration page asks for a student account/profile; account registration alone is not a submitted scholarship application. The official scheme page describes campus interviews for final recommendations.",
        "application_method": "online",
        "application_steps": ["Read the official eligibility criteria and confirm your institution is on the approved list.", "Create a student account in the KPEF online portal.", "Complete and submit the 2026–27 scholarship application online before 31 December 2026.", "Check the official portal and your university campus for interview and selection updates."],
        "application_url": "https://ef.kp.gov.pk/studentregistration",
        "information_url": "https://ef.kp.gov.pk/scholarship/merit_cum_inaffordability",
        "official_contact": {"email": "info.ef@kp.gov.pk", "phone": "091-9216290"},
        "opening_date": date(2026, 11, 6), "deadline": date(2026, 12, 31), "status": "active",
        "sources": [
            source("https://ef.kp.gov.pk/scholarship/merit_cum_inaffordability", "KPEF scheme and eligibility", "Official 2026–27 scheme page; deadline, eligibility, preference and application mode."),
            source("https://ef.kp.gov.pk/studentregistration", "KPEF student registration portal", "Official online account and registration portal."),
            source("https://ef.kp.gov.pk/frequently-asked-questions", "KPEF scholarship FAQs", "Official clarification on first-year eligibility and tuition support."),
        ],
    },
    {
        "slug": "hec-balochistan-fata-phase-iii-batch-v",
        "title": "HEC Balochistan and Erstwhile FATA Scholarship — Phase III, Batch V",
        "organization": "Higher Education Commission Pakistan",
        "category": "scholarships-education", "government_level": "federal", "province": None,
        "eligible_regions": ["Balochistan", "Erstwhile FATA / eligible merged districts"], "locations": ["PK-FED"],
        "target_audience": ["students", "undergraduate", "Balochistan domicile", "Erstwhile FATA domicile"],
        "keywords": ["HEC", "Balochistan", "FATA", "undergraduate scholarship", "aptitude test"],
        "funding_type": "scholarship", "amount_or_benefit": "Scholarship funding for undergraduate study and eligible education/living expenses under programme terms; a fixed amount is not stated on the cited FAQ page.",
        "short_description": "Undergraduate scholarship call for eligible Balochistan and Erstwhile FATA candidates.",
        "description": "HEC's Phase III, Batch V call invites eligible candidates from Balochistan and Erstwhile FATA for undergraduate scholarships at HEC-recognized universities and degree-awarding institutions in Pakistan. HEC lists 14 December 2026 as the online submission deadline. Admission to a university is the applicant's responsibility; the scholarship provides funding only.",
        "benefits": ["Funding for undergraduate studies and eligible education and living expenses, subject to programme terms.", "HEC states that admission and placement are the applicant's responsibility."],
        "eligibility": ["Valid candidate and father/guardian domicile or local certificate from Balochistan or Erstwhile FATA.", "Age no more than 22 years on the advertised closing date.", "Completed 12 years of education with at least 60% marks; result-awaiting applicants are not eligible.", "Applicants already receiving another HEC/Government scholarship are not eligible.", "Selection includes academic record and HEC/ETC aptitude-test score, merit and district quota."],
        "required_documents": ["Applicant CNIC front and back or NADRA Juvenile Card, as applicable.", "Applicant and father/guardian domicile or local certificates, verified/attested by district administration.", "Educational documents attested by the relevant boards.", "IBCC equivalence certificate for O-Level/A-Level or other qualifications requiring equivalence."],
        "application_procedure": "Apply online through HEC's BAL/FATA Phase III scholarship page or scholarship.hec.gov.pk. Upload the required attested documents. Hard copies are not required at this stage. Pay the aptitude-test fee through the 1Link 1Bill payment instructions generated by the HEC portal. The submitted application is locked, so verify every field and upload before final submission.",
        "application_method": "online", "application_steps": ["Read the official advertisement, FAQs and application instructions.", "Create/sign in to the HEC scholarship portal and select the BAL/FATA Phase III undergraduate scholarship.", "Complete the application and upload the required attested documents.", "Pay the generated aptitude-test fee using an available 1Link 1Bill channel.", "Review every field and document, submit before 14 December 2026, then monitor HEC/email updates."],
        "application_url": "https://scholarship.hec.gov.pk/", "information_url": "https://www.hec.gov.pk/site/bf3",
        "official_contact": {"email": "bf3@hec.gov.pk", "phone": "051-111-119-432"},
        "deadline": date(2026, 12, 14), "status": "active",
        "sources": [
            source("https://www.hec.gov.pk/english/scholarshipsgrants/BF-III/Pages/default.aspx", "HEC Phase III Batch V call", "Official active call and 14 December 2026 closing date."),
            source("https://www.hec.gov.pk/english/scholarshipsgrants/BF-III/Pages/How-to-Apply.aspx", "HEC how to apply", "Official portal, attested uploads and 1Link 1Bill fee steps."),
            source("https://www.hec.gov.pk/english/scholarshipsgrants/BF-III/Pages/FAQs.aspx", "HEC eligibility and programme FAQs", "Official eligibility, benefit scope and document list."),
        ],
    },
    {
        "slug": "chinese-government-scholarship-type-a-2027-28",
        "title": "Chinese Government Scholarship Programme 2027–28 (Type-A / HEC nomination)",
        "organization": "Higher Education Commission Pakistan / China Scholarship Council",
        "category": "scholarships-education", "government_level": "federal", "province": None,
        "eligible_regions": ["Pakistan"], "locations": ["PK-FED"],
        "target_audience": ["students", "undergraduate", "masters", "PhD", "study abroad"],
        "keywords": ["China", "CSC", "Type-A", "HEC nomination", "CSCA"],
        "funding_type": "scholarship", "amount_or_benefit": "61 scholarship seats are listed for 2027: 25 bachelor's, 21 master's and 15 PhD; award coverage is defined in the official advertisement/guidelines.",
        "short_description": "HEC nomination route for Chinese Government Scholarship study in China; both HEC and CSC submissions are required.",
        "description": "HEC is the nominating agency for Type-A applications to the Chinese Government Scholarship Programme 2027–28. HEC lists 61 seats (25 bachelor's, 21 master's and 15 PhD) and a 5 January 2027, 4:00 PM Pakistan Standard Time HEC portal deadline. Both HEC and CSC portal applications are mandatory for Type-A. Undergraduate applicants must also meet the CSCA requirement described by HEC.",
        "benefits": ["Scholarship seats for bachelor's, master's and PhD study in Chinese universities; consult the current HEC advertisement and CSC guidelines for award coverage."],
        "eligibility": ["Meet the degree-level, age and academic requirements in the current HEC advertisement.", "Type-A applicants must complete both the HEC and CSC portal applications.", "Undergraduate applicants must submit a valid CSCA score report under HEC's current instructions.", "Only HEC applications marked submitted (not saved) are considered for nomination."],
        "required_documents": ["Documents required by HEC and the CSC application system; consult the official Required Documents page before applying.", "HEC's current checklist includes notarized education/CNIC/domicile/birth/equivalence documents, study plan or research proposal, applicable language proof, valid passport, physical examination form and police clearance; later/conditional items are specified on the HEC page.", "CSCA score report for bachelor's applicants."],
        "application_procedure": "HEC says Type-A candidates must apply in both systems: complete and submit the HEC Learning Opportunities Abroad application, then submit a CSC application with Program Category Type A and Agency Number 5861 (HEC/Pakistan). Keep records of both submitted forms. Do not mail hard copies at the initial application stage. Undergraduate applicants must also provide a valid CSCA score report.",
        "application_method": "online", "application_steps": ["Read HEC's 2027–28 advertisement, required-documents page and application instructions.", "Complete your HEC profile and submit the application through Learning Opportunities Abroad at scholarship.hec.gov.pk before 5 January 2027, 4:00 PM PST.", "Complete a separate CSC online application at campuschina.org using Type A and agency number 5861.", "For bachelor's applications, complete the CSCA assessment and provide the valid score report.", "Confirm both applications show submitted status and keep copies for your records."],
        "application_url": "https://scholarship.hec.gov.pk/", "information_url": "https://www.hec.gov.pk/Site/CGSP/default.aspx",
        "official_contact": {"department": "HEC Learning Opportunities Abroad"},
        "deadline": date(2027, 1, 5), "status": "active",
        "sources": [
            source("https://www.hec.gov.pk/Site/CGSP/default.aspx", "HEC Chinese Government Scholarship 2027–28", "Official programme seats and HEC portal deadline."),
            source("https://www.hec.gov.pk/english/scholarshipsgrants/lao/CGSP/Pages/How-to-Apply.aspx", "HEC Type-A application instructions", "Official instructions confirm separate HEC and CSC applications, Type-A and agency number 5861."),
            source("https://www.hec.gov.pk/english/scholarshipsgrants/lao/CGSP/Pages/Required-Documents.aspx", "HEC required documents", "Official checklist and submission conditions."),
            source("https://www.campuschina.org/", "China Scholarship Council online application system", "CSC application portal referenced by HEC."),
        ],
    },
    {
        "slug": "us-pakistan-knowledge-corridor-phd-fall-2027",
        "title": "US–Pakistan Knowledge Corridor PhD Scholarship — Fall 2027",
        "organization": "Higher Education Commission Pakistan",
        "category": "scholarships-education", "government_level": "federal", "province": None,
        "eligible_regions": ["Pakistan", "Azad Jammu and Kashmir"], "locations": ["PK-FED"],
        "target_audience": ["students", "PhD", "study abroad", "faculty", "researchers"],
        "keywords": ["US Pakistan Knowledge Corridor", "HEC", "PhD", "GRE", "HAT", "USA"],
        "funding_type": "scholarship", "amount_or_benefit": "Category I (top 50 QS US universities): tuition fully funded, annual stipend USD 19,200, annual health insurance up to USD 2,000 (or actual, whichever is lower), and return airfare PKR 250,000. Category II (QS 51–100): tuition up to USD 12,000 plus the listed stipend, insurance and airfare. Maximum grant period is five years, subject to programme terms.",
        "short_description": "HEC PhD scholarship support for eligible applicants admitted to highly ranked US universities.",
        "description": "HEC's US–Pakistan Knowledge Corridor provides PhD scholarship opportunities at eligible US universities in two ranking categories. HEC lists the Fall 2027 application cycle and a 30 March 2027 closing date on its active scholarships information. Candidates must secure eligible US admission and meet the GRE/HAT and general requirements. Awardees undertake a return-and-service bond with HEC.",
        "benefits": ["Category I: full tuition, USD 19,200 annual stipend, health insurance up to USD 2,000 or actual cost (whichever is lower), and PKR 250,000 return airfare.", "Category II: annual tuition up to USD 12,000, USD 19,200 annual stipend, health insurance up to USD 2,000 or actual cost (whichever is lower), and PKR 250,000 return airfare.", "Grant may be offered for a maximum of five years, subject to programme rules."],
        "eligibility": ["Pakistani or AJK national; four-year bachelor's degree (16 years of formal education); no more than one second division across academic career.", "Age by closing date: at most 40 for regular government/public-sector faculty or approved R&D researchers; at most 35 for other applicants.", "Must not be availing another scholarship and must not already hold a PhD.", "Category I: secured admission at a top-50 QS-ranked US university; valid GRE General score at least 300 or HEC-HAT at least 60%.", "Category II: secured admission at a QS-ranked 51–100 US university; valid GRE General score at least 300 or HEC-HAT at least 60%.", "Successful candidates commit to return and serve in Pakistan under HEC's agreement."],
        "required_documents": ["Submit the online HEC form and email scanned application/supporting documents as directed by HEC; documents should be attested by a Grade-17-or-above gazetted officer.", "For the Provisional Award Letter stage, HEC lists confirmed admission, GRE 300+ or HEC-HAT 60%+, attested academic documents, attested CNIC/domicile/passport copies, university/advisor contact details, and employment/experience certificate where applicable.", "HEC says HEC attestation is not required at initial application; shortlisted candidates may be asked for it later."],
        "application_procedure": "Register/sign in at HEC's scholarship portal using CNIC as instructed, complete the profile, open Scholarships and Grants → US-PAK Knowledge Corridor Application, submit the form, then email scanned copies of the application and required documents to pmu@hec.gov.pk. HEC states hard copies are not required at initial submission. Secure qualifying university admission and meet the GRE/HAT requirement for the applicable category.",
        "application_method": "online", "application_steps": ["Check the current HEC call and confirm university ranking, admission, age and test-score eligibility.", "Register/sign in at scholarship.hec.gov.pk and complete the HEC profile.", "Open Scholarships and Grants → US-PAK Knowledge Corridor Application; complete and submit the online form.", "Email scanned copies of the submitted form and required supporting documents to pmu@hec.gov.pk as HEC directs.", "Save the submitted form and check HEC/email for review and provisional award instructions."],
        "application_url": "https://scholarship.hec.gov.pk/", "information_url": "https://www.hec.gov.pk/english/scholarshipsgrants/US-Pakcorridor/Pages/default.aspx",
        "official_contact": {"email": "pmu@hec.gov.pk", "phone": "051-111-119-432"},
        "deadline": date(2027, 3, 30), "status": "active",
        "sources": [
            source("https://www.hec.gov.pk/english/services/students/HRD/Pages/Active-Scholarships.aspx", "HEC active scholarships", "HEC active-cycle listing and Fall 2027 deadline."),
            source("https://www.hec.gov.pk/english/scholarshipsgrants/US-Pakcorridor/Pages/default.aspx", "HEC Knowledge Corridor programme", "Official programme and scholarship category requirements."),
            source("https://www.hec.gov.pk/english/scholarshipsgrants/US-Pakcorridor/Pages/How-to-Apply.aspx", "HEC application steps", "Official profile, online form, scanned document email and submission instructions."),
            source("https://www.hec.gov.pk/english/scholarshipsgrants/US-Pakcorridor/Pages/FAQ.aspx", "HEC Knowledge Corridor FAQ", "Official eligibility, funding, PAL document checklist and Fall 2027 age reference."),
        ],
    },
    {
        "slug": "pm-youth-business-agriculture-loan-scheme",
        "title": "Prime Minister's Youth Business and Agriculture Loan Scheme (PMYB&ALS)",
        "organization": "Prime Minister's Youth Programme / participating banks",
        "category": "business-support", "government_level": "federal", "province": None,
        "eligible_regions": ["Pakistan"], "locations": ["PK-FED"],
        "target_audience": ["youth", "entrepreneurs", "small business", "agriculture", "IT", "e-commerce"],
        "keywords": ["PMYP", "PMYBALS", "business loan", "agriculture loan", "SME", "startup"],
        "funding_type": "loan", "amount_or_benefit": "The official portal currently lists four loan tiers: Tier 1 up to PKR 0.5 million at 0%; Tier 2 above PKR 0.5m to PKR 1.5m at 5%; Tier 3 above PKR 1.5m to PKR 7.5m at 7%; Tier 4 above PKR 7.5m to PKR 25m at 8%. This is repayable financing, not a grant.",
        "short_description": "Repayable business and agriculture financing through participating banks, with online applications.",
        "description": "PMYB&ALS provides repayable financing through participating commercial, Islamic and SME banks for eligible business and agriculture activities. The current official loan portal lists four tiers and their markup rates. Applications are submitted online. The scheme is a loan and must not be treated as a grant or guaranteed approval.",
        "benefits": ["Business and agriculture financing through participating banks.", "The official portal lists 0%, 5%, 7% and 8% markup across four loan tiers; repayment and approval are subject to bank appraisal and scheme terms."],
        "eligibility": ["Resident Pakistani applicants aged 21–45; the minimum age is 18 for IT/e-commerce businesses.", "Non-residents and government employees are not eligible under the published portal criteria.", "Business proposal must fall within scheme-supported business/agriculture activity and pass participating bank appraisal.", "The portal states no general minimum education requirement; relevant credentials may be required where the business legally requires them."],
        "required_documents": [],
        "application_procedure": "Applications are online only through the PM Youth Programme applicant form linked from the official PMYB&ALS portal. No physical application form is used. The portal collects applicant/business information and routes applications to a participating bank for assessment; use the official form's current document checklist rather than relying on an unofficial list.",
        "application_method": "online", "application_steps": ["Review the live official loan portal for eligibility, current tiers and terms.", "Open the PMYP online applicant form from the official portal.", "Complete the application with accurate personal and business/agriculture information.", "Submit online and follow application updates or requests from the assigned participating bank."],
        "application_url": "https://pmyp.gov.pk/bankform/newapplicantform", "information_url": "https://pmloans.pmyp.gov.pk/",
        "official_contact": {"support": "SMEDA regional helpdesks are listed on the official PMYB&ALS portal."},
        "status": "ongoing", "sources": [
            source("https://pmloans.pmyp.gov.pk/", "Official PMYB&ALS loan portal", "Current eligibility, tier values, markup rates and online-only application flow."),
            source("https://pmyp.gov.pk/", "Prime Minister's Youth Programme", "Official programme portal and applicant form link."),
        ],
    },
    {
        "slug": "bisp-benazir-kafaalat",
        "title": "Benazir Kafaalat",
        "organization": "Benazir Income Support Programme",
        "category": "social-welfare", "government_level": "federal", "province": None,
        "eligible_regions": ["Pakistan"], "locations": ["PK-FED"],
        "target_audience": ["low-income households", "women", "social protection"],
        "keywords": ["BISP", "Kafaalat", "cash assistance", "NSER", "8171"],
        "funding_type": "service", "amount_or_benefit": "Unconditional cash assistance for eligible beneficiary households; payment amounts and eligibility decisions must be confirmed through BISP's current official channels.",
        "short_description": "BISP's household social-protection programme; check survey/eligibility through official 8171 channels.",
        "description": "Benazir Kafaalat provides unconditional cash assistance to eligible households under BISP's poverty-targeting and NSER processes. This is an ongoing beneficiary programme, not a newly announced application window. A household survey or portal result does not promise eligibility; BISP makes the final decision.",
        "benefits": ["Unconditional cash assistance for households selected under BISP's current eligibility rules."],
        "eligibility": ["Eligibility is assessed by BISP using its current household registry and programme rules; Dastak cannot determine or promise qualification.", "A household with no survey record or missing information may contact a Benazir Registration Desk at the nearest BISP Tehsil Office for survey/update guidance."],
        "required_documents": ["CNIC for an eligibility check. BISP may require identity or household information at its registration desk; confirm current requirements with BISP."],
        "application_procedure": "Check survey/eligibility status at 8171.pass.gov.pk or send the CNIC number by SMS to 8171. If there is no record, or BISP asks for an update, visit a Benazir Registration Desk at the nearest BISP Tehsil Office and follow the NSER survey process. Registration is not a guarantee of selection and there is no general closing date listed here.",
        "application_method": "ongoing_registration", "application_steps": ["Check status on the official 8171 web portal or send the CNIC number by SMS to 8171.", "If the official result says a survey/update is needed or there is no record, visit the nearest BISP Tehsil Office registration desk.", "Provide the requested household information for the NSER survey or update.", "Follow status and payment updates only through BISP/8171 official channels; survey completion does not guarantee selection."],
        "application_url": "https://8171.pass.gov.pk/", "information_url": "https://www.bisp.gov.pk/",
        "official_contact": {"helpline": "0800-26477", "sms": "8171"},
        "status": "ongoing", "sources": [
            source("https://www.bisp.gov.pk/", "BISP official website", "Official programme and public contact hub."),
            source("https://www.bisp.gov.pk/SiteImage/Misc/files/NSEREngUrdu_2022.pdf", "BISP NSER registration process", "Official instructions list the 8171 portal/SMS status check and tehsil registration desks."),
            source("https://8171.pass.gov.pk/", "BISP 8171 eligibility and survey portal", "Official check portal referenced in BISP NSER guidance."),
        ],
    },
    {
        "slug": "bisp-benazir-taleemi-wazaif",
        "title": "Benazir Taleemi Wazaif",
        "organization": "Benazir Income Support Programme",
        "category": "scholarships-education", "government_level": "federal", "province": None,
        "eligible_regions": ["Pakistan"], "locations": ["PK-FED"],
        "target_audience": ["children", "school students", "BISP Kafaalat families"],
        "keywords": ["BISP", "Taleemi Wazaif", "education stipend", "school attendance"],
        "funding_type": "grant", "amount_or_benefit": "Quarterly education stipends: primary Rs. 1,500 per boy / Rs. 2,000 per girl; secondary Rs. 2,500 / Rs. 3,000; higher secondary Rs. 3,500 / Rs. 4,000. The official page also lists a one-time Rs. 3,000 girls' primary-completion bonus. Confirm current rates with BISP.",
        "short_description": "Conditional education stipends for eligible children in active BISP Kafaalat families.",
        "description": "Benazir Taleemi Wazaif is a conditional cash-transfer programme for children of active BISP Kafaalat beneficiary families. Enrollment requires school/college admission; continued payments depend on the programme's attendance rules. The registration process runs through BISP enrolment camps/field offices and the official self-enrollment application. This is ongoing programme enrollment, not a published time-limited call.",
        "benefits": ["Quarterly education stipends by education level and child gender as listed on the current BISP programme page.", "A one-time graduation bonus for girls completing primary education is listed by BISP."],
        "eligibility": ["Child must belong to an active BISP Kafaalat beneficiary family.", "Age bands listed by BISP: primary 4–12, secondary 8–18, higher secondary 13–22 years.", "Child must be admitted to a school/college; at least 70% quarterly attendance is required for continued payment under BISP's published programme rules."],
        "required_documents": ["Beneficiary's CNIC.", "Child's NADRA B-Form/Child Registration Certificate (CRC); BISP lists NADRA verification as mandatory.", "School/college admission slip showing class and institution, verified by the teacher."],
        "application_procedure": "BISP says an eligible active Kafaalat beneficiary visits a Taleemi Wazaif enrolment camp/field office with the child and listed documents. BISP also publishes a self-enrollment Android app for children of active Kafaalat beneficiaries. Confirm the currently supported channel with BISP before submitting.",
        "application_method": "online_and_in_person", "application_steps": ["Confirm the family is an active BISP Kafaalat beneficiary and check the child's age/education band.", "Prepare the beneficiary CNIC, child's NADRA B-Form/CRC and teacher-verified school/college admission slip.", "Visit a BISP enrolment camp/field office with the child, or use the official BISP self-enrollment application if available to you.", "Maintain at least 70% attendance each quarter and follow BISP status updates."],
        "application_url": "https://play.google.com/store/apps/details?id=pk.gov.bisp.enrollment", "information_url": "https://www.bisp.gov.pk/Detail/YzNlY2Q2ZGYtNjIwZS00MjNiLWFhMmEtZGM5NWNkMjZhMjQ3",
        "official_contact": {"helpline": "0800-26477"}, "status": "ongoing",
        "sources": [
            source("https://www.bisp.gov.pk/Detail/YzNlY2Q2ZGYtNjIwZS00MjNiLWFhMmEtZGM5NWNkMjZhMjQ3", "BISP Taleemi Wazaif", "Official criteria, age bands, attendance, enrollment steps and stipend table."),
            source("https://www.bisp.gov.pk/SiteImage/Misc/files/Taleemi%20Wazaif_09162022.pdf", "BISP Taleemi Wazaif guidance", "Official document list and self-enrollment app link."),
        ],
    },
    {
        "slug": "bisp-benazir-nashonuma",
        "title": "Benazir Nashonuma Programme",
        "organization": "Benazir Income Support Programme",
        "category": "healthcare", "government_level": "federal", "province": None,
        "eligible_regions": ["Pakistan"], "locations": ["PK-FED"],
        "target_audience": ["pregnant women", "lactating women", "infants", "BISP Kafaalat families"],
        "keywords": ["BISP", "Nashonuma", "maternal health", "child nutrition"],
        "funding_type": "service", "amount_or_benefit": "Nutrition and maternal/child support under the programme; consult BISP for current transfer amounts and conditions.",
        "short_description": "Maternal and child nutrition support for eligible active BISP Kafaalat families.",
        "description": "Benazir Nashonuma supports eligible active BISP Kafaalat households with pregnant or lactating women and children aged 6–23 months. BISP's published enrollment guidance directs eligible beneficiaries to a nearby Nashonuma Facilitation Centre. This is an ongoing enrollment programme with no general closing date stated in the cited BISP information.",
        "benefits": ["Maternal and child nutrition support through the Nashonuma programme; current details are provided by BISP facilitation centres."],
        "eligibility": ["The household must be an active BISP Kafaalat beneficiary.", "The relevant beneficiary is a pregnant or lactating woman, or a child aged 6–23 months, under BISP's published criteria.", "BISP checks beneficiary/NSER status during enrollment; selection and ongoing support are subject to BISP rules."],
        "required_documents": [],
        "application_procedure": "BISP's published Nashonuma guidance instructs eligible Kafaalat beneficiaries to visit a nearby Nashonuma Facilitation Centre for enrollment. Confirm current centre locations and any required records through BISP or the nearest Tehsil Office.",
        "application_method": "in_person", "application_steps": ["Confirm the household is an active BISP Kafaalat beneficiary.", "Locate/contact the nearest BISP Nashonuma Facilitation Centre or Tehsil Office.", "Visit the centre and follow the official enrollment and verification instructions."],
        "application_url": None, "information_url": "https://www.bisp.gov.pk/",
        "official_contact": {"helpline": "0800-26477"}, "status": "ongoing",
        "sources": [
            source("https://www.bisp.gov.pk/SiteImage/Misc/files/NashonomaUrdu_2022.pdf", "BISP Nashonuma eligibility and enrollment", "Official target population and facilitation-centre enrollment instructions."),
            source("https://www.bisp.gov.pk/", "BISP official website", "Official current programme and contact hub."),
        ],
    },
    {
        "slug": "benazir-hunarmand-programme",
        "title": "Benazir Hunarmand Programme",
        "organization": "Benazir Income Support Programme",
        "category": "skills-training", "government_level": "federal", "province": None,
        "eligible_regions": ["Pakistan"], "locations": ["PK-FED"],
        "target_audience": ["BISP beneficiaries", "youth", "skills training"],
        "keywords": ["Benazir Hunarmand", "BISP", "vocational training", "skills"],
        "funding_type": "training", "amount_or_benefit": "Registration for consideration for skills training; registration alone does not mean selection or guaranteed placement.",
        "short_description": "BISP Dynamic Registry families can register a qualifying member for skills-training consideration.",
        "description": "The official Benazir Hunarmand portal says registration is for people listed in the BISP Dynamic Registry. It publishes a minimum Matric education level, age 18–40, and a limit of one registering person per family. The portal is for registration; applicants are reviewed and only eligible people are selected.",
        "benefits": ["Opportunity to register for review and possible participation in skills training; selection is not guaranteed."],
        "eligibility": ["Registered in the BISP Dynamic Registry.", "At least Matric (10th grade) education.", "Age 18–40 years.", "Only one person per family may register."],
        "required_documents": ["Original and valid CNIC and an active mobile number when registering at a Tehsil Office, as stated on the official portal."],
        "application_procedure": "Register on the official Benazir Hunarmand portal, or visit the nearest Tehsil Office with an original valid CNIC and active mobile number. The portal is for registration only; BISP reviews applicants and makes selections.",
        "application_method": "online_and_in_person", "application_steps": ["Check that your family is registered in the BISP Dynamic Registry and that you meet the age and education criteria.", "Register on the official Benazir Hunarmand portal, or visit your nearest Tehsil Office with original valid CNIC and active mobile number.", "Wait for BISP's review and selection decision; registration does not guarantee selection."],
        "application_url": "https://hunarmand.bisp.gov.pk/Home.aspx", "information_url": "https://hunarmand.bisp.gov.pk/Home.aspx",
        "official_contact": {"parent_program": "BISP"}, "status": "ongoing",
        "sources": [source("https://hunarmand.bisp.gov.pk/Home.aspx", "Benazir Hunarmand official portal", "Official eligibility, age/education criteria, per-family limit and registration instructions.")],
    },
    {
        "slug": "gb-peef-scholarship-2026-27",
        "title": "PEEF Scholarships for Deserving and Talented Students of Gilgit-Baltistan 2026–27",
        "organization": "Directorate of Higher Education Colleges, Gilgit-Baltistan / PEEF",
        "category": "scholarships-education", "government_level": "provincial", "province": "Gilgit-Baltistan",
        "eligible_regions": ["Gilgit-Baltistan"], "locations": ["PK-GB"],
        "target_audience": ["students", "intermediate", "BS", "ADP", "Gilgit-Baltistan domicile"],
        "keywords": ["GB", "PEEF", "scholarship", "Intermediate", "BS", "ADP"],
        "funding_type": "scholarship", "amount_or_benefit": "50 scholarships: 30 for Intermediate and 20 for Graduation (BS/ADP), as stated in the official Directorate notice.",
        "short_description": "Fifty PEEF scholarships for eligible GB students in Intermediate and BS/ADP programmes.",
        "description": "The Government of Gilgit-Baltistan Directorate of Higher Education Colleges notice dated 12 November 2026 announces 50 PEEF scholarships for deserving and talented GB students: 30 Intermediate and 20 Graduation (BS/ADP). The notice gives 15 March 2027 as the application-form submission deadline and requires physical submission to the Directorate office at Sakwar, Gilgit.",
        "benefits": ["50 PEEF scholarships: 30 Intermediate and 20 Graduation (BS/ADP); the notice does not state individual award amounts."],
        "eligibility": ["Gilgit-Baltistan domicile/Form-B/CNIC.", "Passed the relevant Matriculation or Intermediate exam in 2026 (annual) through a Government school/college.", "At least 60% marks.", "Admitted as a regular full-time student in the current 2026–27 academic year at the applicable Intermediate first-year or Graduation Part-I level."],
        "required_documents": ["Completed PEEF scholarship application form and supporting evidence required by the official notice; check the notice/form for its complete checklist."],
        "application_procedure": "Submit the PEEF Scholarship Application Form to the office of the Directorate of Higher Education Colleges GB, Sakwar, Gilgit by 15 March 2027. This notice specifies physical submission; it does not direct applicants to an online application portal.",
        "application_method": "in_person", "application_steps": ["Read the complete Government of GB notice and obtain the prescribed PEEF application form.", "Confirm domicile, 2026 examination, government-institution and 60% criteria.", "Complete the form and attach the documents specified in the notice/form.", "Submit it to the Directorate of Higher Education Colleges GB, Sakwar, Gilgit by 15 March 2027."],
        "application_url": None, "information_url": "https://www.doecgb.gov.pk/pdf/download/65",
        "official_contact": {"office": "Directorate of Higher Education Colleges GB, Sakwar, Gilgit"},
        "deadline": date(2027, 3, 15), "status": "active",
        "sources": [source("https://www.doecgb.gov.pk/pdf/download/65", "Government of GB PEEF scholarship notice 2026–27", "Official Directorate notice with scholarship count, eligibility and 15 March 2027 physical submission deadline.")],
    },
    {
        "slug": "beef-out-of-province-scholarship",
        "title": "BEEF Out-of-Province Scholarship Scheme",
        "organization": "Balochistan Education Endowment Fund",
        "category": "scholarships-education", "government_level": "provincial", "province": "Balochistan",
        "eligible_regions": ["Balochistan domicile; study at eligible public institutions in Punjab, Sindh, Khyber Pakhtunkhwa, AJK, Gilgit-Baltistan or ICT"],
        "locations": ["PK-BA"], "target_audience": ["students", "Balochistan domicile", "BS", "professional degree", "Masters", "MS", "MPhil"],
        "keywords": ["BEEF", "out-of-province scholarship", "Balochistan", "public university"],
        "funding_type": "scholarship", "amount_or_benefit": "Merit-based scholarship support; the current programme page does not state a fixed award amount or application deadline.",
        "short_description": "BEEF support for eligible Balochistan-domiciled students at public institutions outside the province.",
        "description": "BEEF's official scheme page describes scholarships for local/domiciled students of Balochistan enrolled in public-sector institutions outside the province, including Punjab, Sindh, Khyber Pakhtunkhwa, AJK, Gilgit-Baltistan and Islamabad Capital Territory. Applications are routed through the institution's focal person/Financial Aid Office. The page does not show a current closing date, so current intake status must be confirmed with BEEF or the institution.",
        "benefits": ["Merit-based scholarship support for eligible programmes; the current page does not specify the award amount."],
        "eligibility": ["Local/domicile certificate of Balochistan.", "Enrolled in an eligible public-sector institution in Pakistan outside Balochistan.", "At least 60% marks or 3.0 GPA/CGPA and included in the merit list provided by the institution.", "Students receiving another scholarship are not eligible under the listed criteria.", "Private-institution students and individual direct applications are not accepted."],
        "required_documents": ["Relevant transcript/annual result.", "Local/domicile certificate.", "Student CNIC or B-Form (or CNIC of guardian, as applicable).", "Two passport-size photographs."],
        "application_procedure": "BEEF says eligible students apply through the focal person/Financial Aid Office or other designated office of their institution. It does not accept individual application forms directly. The official page has no current deadline; ask the institution/ BEEF whether this cycle is receiving applications before preparing a submission.",
        "application_method": "institution", "application_steps": ["Confirm your Balochistan domicile, public-sector institution and programme/merit eligibility.", "Contact the institution's Financial Aid Office/focal person to confirm whether it is forwarding applications in the current cycle.", "Prepare the transcript, domicile, identity document and two photos listed by BEEF.", "Submit through the institution's designated office; there is no direct individual submission to BEEF."],
        "application_url": None, "information_url": "https://beef.org.pk/out-of-province-new/",
        "official_contact": {"website": "https://beef.org.pk/"}, "status": "unknown",
        "sources": [source("https://beef.org.pk/out-of-province-new/", "BEEF Out-of-Province scheme", "Official scheme scope, eligibility, document list and institutional application route; no current deadline stated.")],
    },
    {
        "slug": "punjab-asaan-karobar-card",
        "title": "CM Punjab Asaan Karobar Card",
        "organization": "Government of Punjab / Punjab Small Industries Corporation",
        "category": "business-support", "government_level": "provincial", "province": "Punjab",
        "eligible_regions": ["Punjab"], "locations": ["PK-PB"],
        "target_audience": ["entrepreneurs", "small business", "startups", "Punjab residents"],
        "keywords": ["Asaan Karobar Card", "Punjab", "interest-free loan", "SME", "business"],
        "funding_type": "loan", "amount_or_benefit": "Interest-free borrower financing up to PKR 1,000,000 through a digital SME card; repayable over three years under published terms. Processing and annual card fees apply as specified by PSIC.",
        "short_description": "Punjab small-business financing through a repayable digital card facility.",
        "description": "The Government of Punjab describes the Asaan Karobar Card as a three-year digital financing facility for existing or prospective small entrepreneurs in Punjab. The official information page says borrower markup is 0% and lists an upper limit of PKR 1 million. Applications are routed through the official programme portal. The source pages do not confirm whether a new application window is currently open, so check the portal before applying.",
        "benefits": ["Financing up to PKR 1 million for business-related use through digital channels.", "0% borrower markup as published by PSIC; processing/card fees and repayment obligations still apply."],
        "eligibility": ["Age 21–57 years.", "Resident Pakistani national in Punjab as shown by a valid CNIC.", "Existing/prospective business location in Punjab.", "Valid CNIC and mobile phone registered in the applicant's own name.", "Loan approval and terms remain subject to programme and bank assessment."],
        "required_documents": ["Valid CNIC. The current official overview does not publish a full document checklist; follow the live application portal checklist."],
        "application_procedure": "The official Punjab programme page directs applicants to the Asaan Karobar Card portal. The programme uses a digital process; the portal must be checked for current intake availability and its live application requirements. This is repayable financing, not a grant.",
        "application_method": "online", "application_steps": ["Review the official PSIC eligibility and repayment terms.", "Check the programme portal for current application-window availability.", "If applications are being accepted, complete the official online form and provide information requested in the live portal.", "Follow status updates and bank/programme instructions; repay any approved financing under the signed terms."],
        "application_url": "https://akc.punjab.gov.pk/cmpunjabfinance", "information_url": "https://psic.punjab.gov.pk/node/177",
        "official_contact": {"website": "https://akc.punjab.gov.pk/cmpunjabfinance"}, "status": "unknown",
        "sources": [
            source("https://psic.punjab.gov.pk/node/177", "Punjab Small Industries Corporation scheme details", "Official eligibility, loan cap, term, borrower markup and fees."),
            source("https://smu.punjab.gov.pk/cm-punjab-asaan-karobar-card", "CM Punjab Asaan Karobar Card overview", "Official programme overview and online portal URL; no current intake window stated."),
        ],
    },
    {
        "slug": "sindh-educational-endowment-fund-scholarship",
        "title": "Sindh Educational Endowment Fund (SEEF) Scholarship",
        "organization": "Sindh Educational Endowment Fund Trust / College Education Department, Government of Sindh",
        "category": "scholarships-education", "government_level": "provincial", "province": "Sindh",
        "eligible_regions": ["Sindh"], "locations": ["PK-SD"],
        "target_audience": ["students", "Sindh domicile", "higher education", "financial need"],
        "keywords": ["SEEF", "Sindh scholarship", "tuition support", "education"],
        "funding_type": "scholarship", "amount_or_benefit": "SEEF's official programme information says selected students' tuition is paid directly to the institution; the current cycle's specific coverage must be checked in its announcement.",
        "short_description": "Sindh's need-and-merit higher-education scholarship; current application status is not confirmed on the source pages.",
        "description": "SEEF is a Government of Sindh scholarship programme for deserving students from Sindh. Its official guidance describes Sindh domicile, admission to a SEEF-panel institution, and academic/financial need requirements. The official website lists a 2026 programme notice but the cited pages do not verify whether applications are currently being accepted or provide a current deadline. Check the latest official notice before preparing or submitting an application.",
        "benefits": ["Official SEEF information describes full tuition-fee payment directly to the selected student's institution; check the current call for exact coverage and conditions."],
        "eligibility": ["Sindh domicile.", "Admission to a local institution included in the SEEF panel.", "SEEF's general guidance lists at least 2.5 GPA or 60%, and family income limits; criteria can be amended for each advertised cycle.", "Exact eligibility must be checked in the current official advertisement; Dastak cannot determine or promise selection."],
        "required_documents": [],
        "application_procedure": "SEEF says applications are invited through advertisements and links its online scholarship form from its website. The cited current official pages do not confirm an open application window or a deadline. Check the latest SEEF announcement and apply only if a current call is posted.",
        "application_method": "unknown", "application_steps": ["Open SEEF's official announcements and check whether a new application call is currently open.", "Check the current call's eligibility, panel institution list, deadline and document checklist.", "If the official call is open, use the application link provided by SEEF and follow its instructions.", "Contact SEEF if the current notice or portal status is unclear."],
        "application_url": None, "information_url": "https://seef.sindh.gov.pk/",
        "official_contact": {"phone": "021-99211221", "email": "sindhendowmentfund@gmail.com"},
        "status": "unknown", "sources": [
            source("https://seef.sindh.gov.pk/", "SEEF official website", "Official portal lists a 2026 scholarship notice and online application entry; current intake status is not confirmed."),
            source("https://seef.sindh.gov.pk/about-us", "SEEF eligibility and award process", "Official general domicile, institution, academic and tuition payment details."),
            source("https://seef.sindh.gov.pk/faqs", "SEEF scholarship FAQs", "Official general criteria and notice that criteria/apply dates vary by cycle."),
            source("https://seef.sindh.gov.pk/contact-us", "SEEF contact details", "Official office phone, email and address."),
        ],
    },
    {
        "slug": "psf-wuhan-textile-university-csc-2027",
        "title": "PSF–Wuhan Textile University Chinese Government Scholarship (Admissions 2027)",
        "organization": "Pakistan Science Foundation / Wuhan Textile University",
        "category": "scholarships-education", "government_level": "federal", "province": None,
        "eligible_regions": ["Pakistan"], "locations": ["PK-FED"],
        "target_audience": ["students", "Masters", "PhD", "textile engineering", "China"],
        "keywords": ["PSF", "Wuhan Textile University", "China scholarship", "materials engineering", "textile science"],
        "funding_type": "scholarship", "amount_or_benefit": "Published benefits: full tuition, university accommodation, monthly living allowance and comprehensive medical insurance.",
        "short_description": "Two listed graduate study routes at Wuhan Textile University through the PSF–WTU MoU.",
        "description": "The Pakistan Science Foundation's official advertisement invites Pakistani students for Admissions 2027 under its MoU with Wuhan Textile University. Listed programmes are a Master's in Materials and Chemical Engineering (Textile Engineering) and a PhD in Textile Science and Engineering. PSF lists full tuition, university accommodation, monthly living allowance and medical insurance, with an application deadline of 31 December 2026.",
        "benefits": ["Full tuition fee.", "University accommodation.", "Monthly living allowance.", "Comprehensive medical insurance."],
        "eligibility": ["Pakistani national with relevant completed degree.", "Master's applicants: bachelor's degree; maximum age 30.", "PhD applicants: master's degree; maximum age 40.", "Final admission decision rests with Wuhan Textile University under its admission criteria."],
        "required_documents": ["Detailed CV.", "CNIC and passport copies.", "Copies of academic degrees/certificates.", "Any additional items in the official WTU guidance."],
        "application_procedure": "PSF directs interested students to submit the application to the named focal person by email with a detailed CV and copies of CNIC, passport and academic records. PSF forwards complete applications to Wuhan Textile University. Consult the WTU guidelines for full requirements and use the contact information in the official advertisement.",
        "application_method": "online", "application_steps": ["Read the PSF advertisement and linked WTU guidelines; confirm degree, discipline and age eligibility.", "Prepare a detailed CV and copies of CNIC, passport and academic degrees/certificates.", "Email the complete application to the PSF focal person listed in the advertisement before 31 December 2026.", "Follow PSF/WTU communications; WTU makes the final admission decision."],
        "application_url": None, "information_url": "https://psf.gov.pk/images/Advertisements/advertisement.pdf",
        "official_contact": {"focal_person": "Dr. Rubina Tahir", "email": "rubina663@gmail.com", "phone": "+92-51-9203566"},
        "deadline": date(2026, 12, 31), "status": "active",
        "sources": [source("https://psf.gov.pk/images/Advertisements/advertisement.pdf", "Pakistan Science Foundation official advertisement", "Official seats, benefits, eligibility, required documents, email route and 31 December 2026 deadline."), source("https://iec.wtu.edu.cn/info/1171/7031.htm", "Wuhan Textile University programme guidelines", "Official university guidelines linked by PSF.")],
    },
]


def seed() -> tuple[int, int]:
    inserted = skipped = 0
    with SessionLocal() as db:
        categories = {row.slug: row for row in db.scalars(select(OpportunityCategory))}
        locations = {row.code: row for row in db.scalars(select(Location))}
        for item in CATALOGUE:
            existing = db.scalar(select(Opportunity).where(Opportunity.slug == item["slug"]))
            if existing is not None:
                skipped += 1
                continue
            category = categories.get(item["category"])
            if category is None:
                raise RuntimeError(f"Missing expected opportunity category: {item['category']}")
            values = {key: value for key, value in item.items() if key not in {"category", "locations", "sources"}}
            values["category_id"] = category.id
            values["verification_status"] = "verified"
            values["verified_at"] = VERIFIED_AT
            values["last_verified_at"] = VERIFIED_AT
            values["source_review_pending"] = False
            values["publication_date"] = date(2026, 12, 12)
            row = Opportunity(**values)
            row.locations = [locations[code] for code in item["locations"] if code in locations]
            if len(row.locations) != len(item["locations"]):
                missing = sorted(set(item["locations"]) - locations.keys())
                raise RuntimeError(f"Missing expected location codes: {missing}")
            db.add(row)
            db.flush()
            for source_data in item["sources"]:
                parsed = urlsplit(source_data["url"])
                db.add(OpportunitySource(
                    opportunity_id=row.id,
                    url=source_data["url"],
                    domain=(parsed.hostname or "").lower(),
                    title=source_data["title"],
                    source_type="official",
                    is_official=True,
                    notes=source_data["notes"],
                    retrieved_at=VERIFIED_AT,
                    last_checked_at=VERIFIED_AT,
                    last_successful_check_at=VERIFIED_AT,
                ))
            inserted += 1
        db.commit()
    return inserted, skipped


if __name__ == "__main__":
    inserted, skipped = seed()
    print(f"Inserted {inserted} official-source opportunities; preserved {skipped} existing slugs.")
