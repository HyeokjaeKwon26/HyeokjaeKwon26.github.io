import urllib.request
import urllib.error
import argparse
from datetime import datetime, timezone
import json
import os
import re
import difflib
import sys
import shutil
import subprocess
import html
from html.parser import HTMLParser

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

ORCID_ID = "0000-0002-1418-3448"
ORCID_WORKS_URL = f"https://pub.orcid.org/v3.0/{ORCID_ID}/works"
ORCID_PEER_REVIEWS_URL = f"https://pub.orcid.org/v3.0/{ORCID_ID}/peer-reviews"

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLICATIONS_FILE = os.path.join(BASE_DIR, "publications.json")
REVIEWERS_FILE = os.path.join(BASE_DIR, "reviewers.json")
INDEX_HTML_FILE = os.path.join(BASE_DIR, "index.html")
KO_HTML_FILE = os.path.join(BASE_DIR, "ko.html")
CV_HTML_FILE = os.path.join(BASE_DIR, "cv.html")
SCRIPT_JS_FILE = os.path.join(BASE_DIR, "script.js")
LLMS_TXT_FILE = os.path.join(BASE_DIR, "llms.txt")
SITEMAP_FILE = os.path.join(BASE_DIR, "sitemap.xml")
PDF_FILE = os.path.join(BASE_DIR, "assets", "Hyeokjae_Kwon_CV.pdf")

GITHUB_OWNER = "HyeokjaeKwon26"
GITHUB_PROJECTS = [
    {
        "repo": "Solarless-Navi",
        "jsonld_name": "SolarLess Navi",
        "cli_label": "SolarLess Navi",
        "mode": "semver",
        "tag_prefix": "app-v",
        "default_version": "1.3.79",
    },
    {
        "repo": "My-Travel-Diary",
        "jsonld_name": "My Travel Diary",
        "cli_label": "My Travel Diary",
        "mode": "semver",
        "tag_prefix": "v",
        "default_version": "4.0.0",
    },
    {
        "repo": "My-Travel-Diary-3D",
        "jsonld_name": "My Travel Diary 3D",
        "cli_label": "My Travel Diary 3D",
        "mode": "semver",
        "tag_prefix": "v",
        "default_version": "4.0.0",
    },
    {
        "repo": "My-Travel-Diary-Maps",
        "jsonld_name": None,
        "cli_label": "My Travel Diary Maps",
        "mode": "tag",
        "default_version": "world-v1.0.0",
    },
]
_LATEST_PROJECT_VERSIONS = {}

JOURNAL_MAP = {
    "J Craniofac Surg": "Journal of Craniofacial Surgery",
    "Plast Reconstr Surg": "Plastic and Reconstructive Surgery",
    "Front Surg": "Frontiers in Surgery",
    "World J Clin Cases": "World Journal of Clinical Cases",
    "Arch Hand Microsurg": "Archives of Hand and Microsurgery",
    "Archives of Hand & Microsurgery": "Archives of Hand and Microsurgery",
    "J Clin Med": "Journal of Clinical Medicine",
    "Arch Aesthetic Plast Surg": "Archives of Aesthetic Plastic Surgery",
    "J Clin Monit Comput": "Journal of Clinical Monitoring and Computing",
    "J Dermatol Treat": "Journal of Dermatological Treatment",
    "Arch Plast Surg": "Archives of Plastic Surgery",
    "J Craniomaxillofac Surg": "Journal of Cranio-Maxillofacial Surgery",
    "J Wound Manag Res": "Journal of Wound Management and Research",
    "J Oral Maxillofac Surg": "Journal of Oral and Maxillofacial Surgery",
    "PLoS One": "PLOS ONE",
    "Medicine (Baltimore)": "Medicine"
}

ISSN_JOURNAL_MAP = {
    "2673-7426": "BioMedInformatics",
    "1718-7729": "Current Oncology",
    "1660-4601": "International Journal of Environmental Research and Public Health (IJERPH)",
    "2077-0383": "Journal of Clinical Medicine (JCM)",
    "2227-9032": "Healthcare",
    "2586-0402": "Journal of Wound Management and Research (JWMR)",
    "2234-6171": "Archives of Plastic Surgery (APS)",
    "2673-351x": "Sinusitis",
    "2673-351X": "Sinusitis",
    "1742-481x": "International Wound Journal",
    "1742-481X": "International Wound Journal",
    "1742-4801": "International Wound Journal",
    "2054-1058": "Nursing Open",
    "2079-7737": "Biology"
}

ISSN_URL_MAP = {
    "2673-7426": "https://www.mdpi.com/journal/biomedinformatics",
    "1718-7729": "https://www.mdpi.com/journal/curroncol",
    "1660-4601": "https://www.mdpi.com/journal/ijerph",
    "2077-0383": "https://www.mdpi.com/journal/jcm",
    "2227-9032": "https://www.mdpi.com/journal/healthcare",
    "2673-351x": "https://www.mdpi.com/journal/sinusitis",
    "2079-7737": "https://www.mdpi.com/journal/biology"
}

def expand_journal_name(journal_str):
    if not journal_str:
        return "Peer-Reviewed Journal"
    clean = journal_str.strip()
    return JOURNAL_MAP.get(clean, clean)

def normalize_text(text):
    if not text:
        return ""
    return re.sub(r'[^a-z0-9]', '', text.lower())

def normalize_doi(doi):
    if not doi:
        return ""
    return doi.strip().lower().replace("https://doi.org/", "").replace("http://doi.org/", "").replace("doi:", "")

def normalize_issn(issn_str):
    if not issn_str:
        return ""
    clean = issn_str.lower().replace("issn:", "").strip()
    return clean

def resolve_journal_from_issn(issn):
    clean_issn = normalize_issn(issn)
    if clean_issn in ISSN_JOURNAL_MAP:
        return ISSN_JOURNAL_MAP[clean_issn]
    
    url = f"https://api.crossref.org/journals/{clean_issn}"
    req = urllib.request.Request(url, headers={'User-Agent': 'AcademicWeb/1.0 (mailto:kwon.hyeokjae@cnuh.co.kr)'})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            data = json.loads(res.read().decode('utf-8'))
            title = data.get('message', {}).get('title', '').strip()
            if title:
                return title
    except Exception as e:
        print(f"[ISSN Lookup] Could not resolve ISSN {clean_issn} via CrossRef: {e}")
        
    return f"Peer-Reviewed Journal (ISSN: {clean_issn})"

def format_author_name(author):
    family = author.get('family', '').strip()
    given = author.get('given', '').strip()
    
    if not family and not given:
        return ""
    if not given:
        return family
    if not family:
        return given
        
    parts = given.replace('.', '').split()
    initials_parts = []
    for p in parts:
        subparts = p.split('-')
        init_sub = "-".join([sp[0].upper() for sp in subparts if sp])
        if init_sub:
            initials_parts.append(init_sub)
    initials = "".join(initials_parts)
    
    return f"{family} {initials}".strip()

def normalize_single_name(name):
    name = name.strip()
    if not name:
        return ""
    if re.match(r'^[A-Z][a-zA-Z\'-]+(\-[A-Z][a-zA-Z\'-]+)?\s+[A-Z](\-[A-Z])?$', name):
        return name
    if re.match(r'^[A-Z][a-zA-Z\'-]+(\-[A-Z][a-zA-Z\'-]+)?\s+[A-Z]{1,3}$', name):
        return name
        
    if ',' in name:
        parts = name.split(',', 1)
        family = parts[0].strip()
        given = parts[1].strip()
    else:
        parts = name.split()
        if len(parts) == 1:
            return parts[0]
        family = parts[-1].strip()
        given = ' '.join(parts[:-1]).strip()

    given_clean = given.replace('.', '')
    subparts = given_clean.split()
    initials_parts = []
    for p in subparts:
        hyph_parts = p.split('-')
        init_hyph = '-'.join([hp[0].upper() for hp in hyph_parts if hp])
        if init_hyph:
            initials_parts.append(init_hyph)
    initials = ''.join(initials_parts)
    return f"{family} {initials}".strip()

def normalize_authors_string(authors_str):
    if not authors_str:
        return ""
    author_items = [a.strip() for a in authors_str.split(',') if a.strip()]
    cleaned = []
    for item in author_items:
        if item.lower().startswith('et al'):
            cleaned.append('et al.')
        else:
            cleaned.append(normalize_single_name(item))
    return ', '.join(cleaned)

def fetch_crossref_metadata(doi):
    if not doi:
        return None
    clean_doi = doi.strip().replace("https://doi.org/", "").replace("http://doi.org/", "").replace("doi:", "")
    url = f"https://api.crossref.org/works/{clean_doi}"
    req = urllib.request.Request(url, headers={'User-Agent': 'AcademicWeb/1.0 (mailto:kwon.hyeokjae@cnuh.co.kr)'})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            data = json.loads(res.read().decode('utf-8')).get('message', {})
            authors_data = data.get('author', [])
            formatted_authors = []
            for a in authors_data:
                fa = format_author_name(a)
                if fa:
                    formatted_authors.append(fa)
                    
            volume = (data.get('volume') or '').strip()
            issue = (data.get('issue') or '').strip()
            raw_page = (data.get('page') or '').strip()
            page_or_article = raw_page or (data.get('article-number') or '').strip()
            vol_str = ""
            if volume:
                vol_str = volume
                if issue:
                    vol_str += f"({issue})"
                if page_or_article:
                    vol_str += f":{page_or_article}"
            elif raw_page:
                vol_str = f"pp. {raw_page}"
            elif data.get('published-online') and data.get('type') != 'posted-content':
                vol_str = "Online First"
                    
            date_parts = None
            for date_key in ('published-print', 'published-online', 'created'):
                date_obj = data.get(date_key)
                if isinstance(date_obj, dict) and date_obj.get('date-parts'):
                    date_parts = date_obj['date-parts'][0]
                    break
                
            year_val = str(date_parts[0]) if date_parts and date_parts[0] else None

            journal_title = None
            if 'container-title' in data and data['container-title']:
                journal_title = data['container-title'][0].strip()

            return {
                'authors': formatted_authors,
                'raw_authors': authors_data,
                'volume': vol_str,
                'year': year_val,
                'journal': journal_title
            }
    except Exception:
        return None

def apply_et_al_rule(authors_list):
    if not authors_list:
        return "Kwon H, et al."
    if len(authors_list) <= 13:
        return ", ".join(authors_list)
    else:
        return ", ".join(authors_list[:13]) + ", et al."

KNOWN_PRIMARY_DOIS = {
    '10.1097/md.0000000000043410',
    '10.12998/wjcc.v12.i28.6204',
    '10.12998/wjcc.v12.i20.4446',
    '10.1007/s10877-023-00988-5',
    '10.3390/healthcare14172866',
    '10.3390/medicina62112054',
    '10.3390/jcm15229035',
    '10.3390/healthcare14244325',
    '10.1177/10556656261518329',
}

PUBLIC_CORRESPONDING_EMAILS = [
    'kwon.hyeokjae@cnuh.co.kr',
    'kwon.hyeokjae@cnu.ac.kr',
]

def get_corresponding_emails():
    """Return lowercase corresponding-author email patterns (public + optional secret env)."""
    emails = list(PUBLIC_CORRESPONDING_EMAILS)
    extra = os.environ.get('CORRESPONDING_EMAILS', '')
    for item in extra.split(','):
        addr = item.strip().lower()
        if addr and addr not in emails:
            emails.append(addr)
    return emails

def check_direct_doi_corresponding(clean_doi):
    """
    Directly accesses the article landing page via DOI to search for
    corresponding author indicators (email in mailto or name in Correspondence note).
    """
    if not clean_doi:
        return False
    url = f"https://doi.org/{clean_doi}"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'
    }
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status == 200:
                html = resp.read().decode('utf-8', errors='ignore')
                
                # 1. Search for Dr. Kwon's emails in mailto: links (never log matched address verbatim)
                mailtos = re.findall(r'mailto:([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)', html, re.IGNORECASE)
                kwon_emails = get_corresponding_emails()
                for m in mailtos:
                    m_low = m.lower()
                    if any(ke in m_low for ke in kwon_emails):
                        print(f"[DOI Direct] Verified corresponding author email on landing page for {clean_doi}!")
                        return True
                            
                # 2. Search for correspondence author name specifically
                clean_text = re.sub(r'<[^>]+>', ' ', html)
                corresp_matches = re.findall(r'(?:Correspondence|Corresponding\s+author)\s*:\s*([A-Za-z\s\.\-]+?)(?:\s+[a-zA-Z0-9_\.\+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-\.]+|$|\n|\. )', clean_text, re.IGNORECASE)
                for cm in corresp_matches:
                    name_clean = cm.strip().lower()
                    if 'kwon' in name_clean and ('h' in name_clean or 'hyeokjae' in name_clean):
                        print(f"[DOI Direct] Verified corresponding author name '{cm.strip()}' on landing page for {clean_doi}!")
                        return True
    except Exception:
        # Expected if publisher blocks automated access (e.g. 403 Forbidden) or times out
        pass
    return False

def check_openalex_corresponding(clean_doi):
    url = f"https://api.openalex.org/works/https://doi.org/{clean_doi}"
    req = urllib.request.Request(url, headers={'User-Agent': 'AcademicWeb/1.0 (mailto:kwon.hyeokjae@cnuh.co.kr)'})
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            data = json.loads(res.read().decode('utf-8'))
            for a in data.get('authorships', []):
                name = a.get('author', {}).get('display_name', '').lower()
                if 'kwon' in name and ('h' in name or 'hyeokjae' in name):
                    if a.get('author_position') == 'first' or a.get('is_corresponding') is True:
                        print(f"[OpenAlex] Verified First / Corresponding authorship for {clean_doi}!")
                        return True
    except Exception:
        pass
    return False

def check_europepmc_corresponding(clean_doi):
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:{clean_doi}&resultType=core&format=json"
    req = urllib.request.Request(url, headers={'User-Agent': 'AcademicWeb/1.0 (mailto:kwon.hyeokjae@cnuh.co.kr)'})
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            data = json.loads(res.read().decode('utf-8'))
            results = data.get('resultList', {}).get('result', [])
            if results:
                authors = results[0].get('authorList', {}).get('author', [])
                for a in authors:
                    fam = a.get('lastName', '').lower()
                    giv = (a.get('firstName', '') + ' ' + a.get('initials', '')).lower()
                    if 'kwon' in fam and ('h' in giv or 'hyeokjae' in giv):
                        if a.get('isCorresponding') in ('Y', 'true', True):
                            print(f"[EuropePMC] Verified Corresponding authorship for {clean_doi}!")
                            return True
                        aff_low = a.get('affiliation', '').lower()
                        if any(ke in aff_low for ke in get_corresponding_emails()):
                            print(f"[EuropePMC] Verified Corresponding email affiliation for {clean_doi}!")
                            return True
    except Exception:
        pass
    return False

def check_pubmed_corresponding(clean_doi):
    esearch_url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term={clean_doi}&retmode=json"
    try:
        req = urllib.request.Request(esearch_url, headers={'User-Agent': 'AcademicWeb/1.0 (mailto:kwon.hyeokjae@cnuh.co.kr)'})
        with urllib.request.urlopen(req, timeout=5) as res:
            data = json.loads(res.read().decode('utf-8'))
            id_list = data.get('esearchresult', {}).get('idlist', [])
            if id_list:
                pmid = id_list[0]
                efetch_url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id={pmid}&retmode=xml"
                req_xml = urllib.request.Request(efetch_url, headers={'User-Agent': 'AcademicWeb/1.0 (mailto:kwon.hyeokjae@cnuh.co.kr)'})
                with urllib.request.urlopen(req_xml, timeout=5) as res_xml:
                    xml_text = res_xml.read().decode('utf-8', errors='ignore')
                    xml_low = xml_text.lower()
                    if any(ke in xml_low for ke in get_corresponding_emails()):
                        print(f"[PubMed] Verified Corresponding author email in PubMed XML for {clean_doi} (PMID {pmid})!")
                        return True
                    match = re.search(r'<Author[\s\S]*?<LastName>Kwon</LastName>[\s\S]*?</Author>', xml_text, re.IGNORECASE)
                    if match and ('equalcontrib' in match.group(0).lower() or 'kwon.hyeokjae' in match.group(0).lower()):
                        print(f"[PubMed] Verified Equal / Corresponding authorship for {clean_doi} (PMID {pmid})!")
                        return True
    except Exception:
        pass
    return False

def determine_authorship_category(doi, authors_str='', crossref_authors=None, existing_category=None):
    # Tier 1: Preservation rule - never demote an already confirmed primary paper
    if existing_category == 'primary':
        return 'primary'

    # Tier 2: Check first author in authors_str or crossref_authors
    if authors_str:
        first_author = authors_str.split(',')[0].strip().lower()
        if 'kwon' in first_author and ('h' in first_author or 'hyeokjae' in first_author):
            return 'primary'

    if crossref_authors:
        for idx, a in enumerate(crossref_authors):
            fam = a.get('family', '').lower()
            giv = a.get('given', '').lower()
            if 'kwon' in fam and ('h' in giv or 'hyeokjae' in giv):
                if idx == 0 or a.get('sequence') == 'first':
                    return 'primary'

    # Tier 3: Verified known primary DOIs
    if doi and doi.strip().lower() in KNOWN_PRIMARY_DOIS:
        return 'primary'

    # Tier 4: Direct DOI Landing Page inspection & Academic APIs
    if doi:
        clean_doi = doi.strip().replace('https://doi.org/', '').replace('http://doi.org/', '').replace('doi:', '')
        
        # Step 4A: Try direct DOI landing page fetch
        if check_direct_doi_corresponding(clean_doi):
            return 'primary'

        # Step 4B: Multi-source academic APIs cross-check
        if check_openalex_corresponding(clean_doi):
            return 'primary'
        if check_europepmc_corresponding(clean_doi):
            return 'primary'
        if check_pubmed_corresponding(clean_doi):
            return 'primary'

    return 'coauthor'

def is_correction_work(item):
    title = item.get('title', '').strip()
    return bool(re.match(r'^(Correction|Erratum|Corrigendum|Author Correction|Publisher Correction)\s*:', title, re.IGNORECASE))

def is_duplicate(new_item, existing_items):
    if is_correction_work(new_item):
        return True
    new_title_norm = normalize_text(new_item.get('title', ''))
    new_doi_norm = normalize_doi(new_item.get('doi', ''))

    for ex in existing_items:
        ex_title_norm = normalize_text(ex.get('title', ''))
        ex_doi_norm = normalize_doi(ex.get('doi', ''))

        if new_doi_norm and ex_doi_norm and new_doi_norm == ex_doi_norm:
            return True
        if new_title_norm and ex_title_norm and new_title_norm == ex_title_norm:
            return True
        if new_title_norm and ex_title_norm:
            sim = difflib.SequenceMatcher(None, new_title_norm, ex_title_norm).ratio()
            if sim >= 0.75:
                return True

    return False

def fetch_orcid_work_details(put_code):
    detail_url = f"https://pub.orcid.org/v3.0/{ORCID_ID}/work/{put_code}"
    req = urllib.request.Request(detail_url, headers={'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req) as res:
            data = json.loads(res.read().decode('utf-8'))
            title_val = data.get('title', {}).get('title', {}).get('value', '') if data.get('title') else ''
            journal_val = data.get('journal-title', {}).get('value', '') if data.get('journal-title') else ''
            
            pub_date = data.get('publication-date')
            year_val = str(pub_date.get('year', {}).get('value', '')) if pub_date and pub_date.get('year') else ''
            
            doi_val = ''
            url_val = ''
            ext_ids = data.get('external-ids', {}).get('external-id', [])
            for ext in ext_ids:
                if ext.get('external-id-type') == 'doi':
                    doi_val = ext.get('external-id-value', '')
                    url_val = ext.get('external-id-url', {}).get('value', '') if ext.get('external-id-url') else f"https://doi.org/{doi_val}"
                    break

            if not url_val and data.get('url'):
                url_val = data.get('url', {}).get('value', '')

            crossref = fetch_crossref_metadata(doi_val) if doi_val else None
            
            if crossref and crossref.get('authors'):
                authors_str = apply_et_al_rule(crossref['authors'])
            else:
                contributors = data.get('contributors', {}).get('contributor', [])
                authors_list = []
                for c in contributors:
                    cname = c.get('credit-name', {}).get('value', '') if c.get('credit-name') else ''
                    if cname:
                        authors_list.append(normalize_single_name(cname))
                authors_str = apply_et_al_rule(authors_list) if authors_list else "Kwon H, et al."

            authors_str = normalize_authors_string(authors_str)

            volume_val = (crossref.get('volume') if crossref and crossref.get('volume') else '') or 'In press'
            if crossref and crossref.get('year'):
                year_val = crossref['year']

            if crossref and crossref.get('journal'):
                raw_journal = crossref['journal']
            else:
                raw_journal = journal_val

            full_journal = expand_journal_name(raw_journal)

            return {
                'title': title_val,
                'authors': authors_str,
                'journal': full_journal,
                'year': year_val or '2026',
                'volume': volume_val,
                'doi': doi_val,
                'url': url_val or (f"https://doi.org/{doi_val}" if doi_val else f"https://orcid.org/{ORCID_ID}"),
                'category': determine_authorship_category(doi_val, authors_str, crossref.get('raw_authors') if crossref else None)
            }
    except Exception as e:
        print(f"Error fetching put-code {put_code}: {e}")
        return None

def fetch_all_orcid_works():
    req = urllib.request.Request(ORCID_WORKS_URL, headers={'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req) as res:
            data = json.loads(res.read().decode('utf-8'))
            groups = data.get('group', [])
            extracted = []
            
            for g in groups:
                summaries = g.get('work-summary', [])
                if not summaries:
                    continue
                w = summaries[0]
                put_code = w.get('put-code')
                
                if put_code:
                    detail = fetch_orcid_work_details(put_code)
                    if detail and detail.get('title'):
                        extracted.append(detail)
            return extracted
    except Exception as e:
        print(f"Error fetching ORCID summary: {e}")
        return []

def fetch_all_orcid_peer_reviews():
    req = urllib.request.Request(ORCID_PEER_REVIEWS_URL, headers={'Accept': 'application/json'})
    reviews = []
    try:
        with urllib.request.urlopen(req) as res:
            data = json.loads(res.read().decode('utf-8'))
            groups = data.get('group', [])
            
            for g in groups:
                ext_ids = g.get('external-ids', {}).get('external-id', [])
                group_issn = ""
                for eid in ext_ids:
                    if eid.get('external-id-type') == 'peer-review':
                        group_issn = eid.get('external-id-value', '')
                        break
                        
                review_groups = g.get('peer-review-group', [])
                for rg in review_groups:
                    summaries = rg.get('peer-review-summary', [])
                    for s in summaries:
                        issn_val = group_issn or s.get('review-group-id', '')
                        clean_issn = normalize_issn(issn_val)
                        
                        comp_date = s.get('completion-date')
                        date_str = ""
                        if comp_date:
                            y = comp_date.get('year', {}).get('value', '') if comp_date.get('year') else ''
                            m = comp_date.get('month', {}).get('value', '') if comp_date.get('month') else ''
                            d = comp_date.get('day', {}).get('value', '') if comp_date.get('day') else ''
                            if y:
                                date_str = f"{y}-{m.zfill(2)}-{d.zfill(2)}" if (m and d) else y
                                
                        journal_title = resolve_journal_from_issn(clean_issn)
                        entry = {
                            'journal': journal_title,
                            'role': 'Reviewer',
                            'issn': clean_issn,
                            'source': 'ORCID',
                            'verified': True,
                            'completion_date': date_str,
                            'put_code': s.get('put-code')
                        }
                        mapped_url = ISSN_URL_MAP.get(clean_issn)
                        if mapped_url:
                            entry['url'] = mapped_url
                        reviews.append(entry)
    except Exception as e:
        print(f"[Peer Reviews] Error fetching ORCID peer reviews: {e}")
        
    return reviews

def _sort_pubs_desc(pubs):
    return sorted(pubs, key=lambda p: int(p.get('year', 0)) if str(p.get('year', '')).isdigit() else 9999, reverse=True)

def _bold_kwon_authors(authors):
    return re.sub(r'\b(Kwon\s+H\b|Hyeokjae\s+Kwon\b|Kwon,\s*Hyeokjae\b)', r'<strong>\1</strong>', authors)

def update_cv_html_publications(pubs):
    if not os.path.exists(CV_HTML_FILE):
        return
    sorted_pubs = _sort_pubs_desc(pubs)
    pub_items = []
    for idx, p in enumerate(sorted_pubs):
        authors = p.get('authors', '').rstrip('.')
        authors_bold = _bold_kwon_authors(authors)
        title = p.get('title', '').strip()
        if not title.endswith('.'):
            title += '.'
        journal = p.get('journal', '').strip()
        year = p.get('year', '').strip()
        volume = p.get('volume', '').strip()
        doi = p.get('doi', '').strip()
        url = f'https://doi.org/{doi}' if doi else p.get('url', '')
        
        meta_str = f'{journal}. {year}'
        if volume:
            meta_str += f';{volume}'
        meta_str += '.'
        
        corr_html = ""
        corr = p.get('correction')
        if corr:
            c_journal = corr.get('journal', 'Frontiers in Surgery')
            c_year = corr.get('year', '')
            c_vol = corr.get('volume', '')
            c_doi = corr.get('doi', '')
            c_meta = f"{c_journal}. {c_year}"
            if c_vol:
                c_meta += f";{c_vol}"
            c_doi_url = f"https://doi.org/{c_doi}" if c_doi else corr.get('url', '')
            corr_html = f' <span style="font-size:0.88em; color:#475569;">[Correction: {c_meta}. <a href="{c_doi_url}" target="_blank" rel="noopener">doi:{c_doi}</a>]</span>'

        link_html = f' <a href="{url}" target="_blank" rel="noopener">{url}</a>' if url else ''
        item = f'''        <div class="cv-pub-item">
          <div class="cv-pub-authors"><span class="cv-pub-num">{idx+1}.</span> {authors_bold}.</div>
          <div class="cv-pub-title">{title}</div>
          <div class="cv-pub-meta">{meta_str}{link_html}{corr_html}</div>
        </div>'''
        pub_items.append(item)
        
    pubs_html = "\n".join(pub_items)
    with open(CV_HTML_FILE, 'r', encoding='utf-8') as f:
        content = f.read()
    pattern = r'(<div class="cv-pub-list" id="cv-pub-list">)(.*?)(</div>\s*</section>)'
    new_content = re.sub(pattern, r'\g<1>\n' + pubs_html + r'\n      \g<3>', content, flags=re.DOTALL)
    new_content = re.sub(
        r'(<meta property="og:description" content="[^"]*?\b)\d+(\s+publications\b[^"]*">)',
        rf'\g<1>{len(sorted_pubs)}\g<2>',
        new_content,
        count=1,
    )
    with open(CV_HTML_FILE, 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("Successfully updated cv.html publications list.")

def update_index_html_publications(pubs):
    """Pre-render static publications HTML in index.html for SEO/GEO crawlers."""
    if not os.path.exists(INDEX_HTML_FILE):
        return
    sorted_pubs = _sort_pubs_desc(pubs)
    chunks = []
    current_year_group = ""
    for idx, p in enumerate(sorted_pubs):
        year = (p.get('year') or 'Recent').strip()
        if year != current_year_group:
            current_year_group = year
            chunks.append(f'        <h3 class="year-heading">{html.escape(current_year_group)}</h3>')
        is_primary = p.get('category') == 'primary'
        role_text = 'First / Corresponding Author' if is_primary else 'Co-Author'
        badge_cls = 'badge-primary' if is_primary else 'badge-coauthor'
        authors_bold = _bold_kwon_authors(p.get('authors', ''))
        title = p.get('title', '').strip()
        journal = p.get('journal', '').strip()
        volume = p.get('volume', '').strip()
        doi = p.get('doi', '').strip()
        url = f'https://doi.org/{doi}' if doi else p.get('url', '')
        meta_tail = f"{year}; {volume}." if volume else f"{year}."
        links_html = (
            f'\n            <a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer" class="pub-link-btn">[DOI / Publisher Link]</a>\n          '
            if url else ''
        )
        chunks.append(
            f'''        <div class="pub-item">
          <div class="pub-header-row">
            <div class="pub-number">[{idx + 1}]</div>
            <span class="pub-role-badge {badge_cls}">{role_text}</span>
          </div>
          <div class="pub-title-text">{title}</div>
          <div class="pub-authors-text">{authors_bold}</div>
          <div class="pub-meta-text">
            <strong>{journal}</strong>. {meta_tail}
          </div>
          <div class="pub-links">{links_html}</div>
        </div>'''
        )

    inner_html = "\n" + "\n".join(chunks) + "\n        "
    with open(INDEX_HTML_FILE, 'r', encoding='utf-8') as f:
        idx_content = f.read()

    pattern = r'(<!-- PUB_LIST_START -->)(.*?)(<!-- PUB_LIST_END -->)'
    new_idx = re.sub(pattern, lambda m: m.group(1) + inner_html + m.group(3), idx_content, flags=re.DOTALL)
    new_idx = re.sub(
        r'(<button class="tab-btn active" data-filter="all">)All \(\d+\)(</button>)',
        rf'\g<1>All ({len(sorted_pubs)})\g<2>',
        new_idx
    )
    with open(INDEX_HTML_FILE, 'w', encoding='utf-8') as f:
        f.write(new_idx)
    print(f"Successfully pre-rendered {len(sorted_pubs)} publications in index.html.")
    generate_ko_html(idx_html=new_idx, pub_count=len(sorted_pubs))

def _parse_kr_translations():
    """Extract TRANSLATIONS.kr key/value dictionary cleanly from script.js."""
    if not os.path.exists(SCRIPT_JS_FILE):
        return {}
    with open(SCRIPT_JS_FILE, 'r', encoding='utf-8') as f:
        js_src = f.read()
    m = re.search(r'\bkr\s*:\s*\{(.*?)\n\s*\}\s*\n\};', js_src, re.DOTALL)
    if not m:
        return {}
    kr_dict = {}
    for line in m.group(1).splitlines():
        km = re.match(r'^\s*([A-Za-z0-9_]+)\s*:\s*"((?:[^"\\]|\\.)*)"\s*,?\s*$', line)
        if km:
            kr_dict[km.group(1)] = km.group(2).replace('\\"', '"').replace('\\\\', '\\')
    return kr_dict

def _replace_data_i18n(src_html, trans_dict):
    """Replace innerHTML of all non-nested [data-i18n] elements using exact offsets."""
    VOID_TAGS = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    lines = src_html.splitlines(True)
    line_starts = [0]
    for ln in lines[:-1]:
        line_starts.append(line_starts[-1] + len(ln))

    def to_offset(pos):
        return line_starts[pos[0] - 1] + pos[1]

    replacements = []

    class I18nSpanFinder(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.stack = []
        def handle_starttag(self, tag, attrs):
            t = tag.lower()
            if t in VOID_TAGS:
                return
            ad = dict(attrs)
            key = ad.get('data-i18n')
            start_off = to_offset(self.getpos())
            gt_off = src_html.find('>', start_off)
            inner_start = gt_off + 1 if gt_off != -1 else start_off
            self.stack.append((t, key, inner_start))
        def handle_endtag(self, tag):
            t = tag.lower()
            end_off = to_offset(self.getpos())
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == t:
                    _, key, inner_start = self.stack[i]
                    del self.stack[i:]
                    if key and key in trans_dict and inner_start <= end_off:
                        replacements.append((inner_start, end_off, trans_dict[key]))
                    break

    I18nSpanFinder().feed(src_html)
    out = src_html
    for s, e, val in sorted(replacements, key=lambda x: x[0], reverse=True):
        out = out[:s] + val + out[e:]
    return out

def generate_ko_html(idx_html=None, pub_count=None, rev_count=None):
    """Build static Korean mirror (ko.html) from index.html + TRANSLATIONS.kr for KR SEO/GEO."""
    if idx_html is None:
        if not os.path.exists(INDEX_HTML_FILE):
            return
        with open(INDEX_HTML_FILE, 'r', encoding='utf-8') as f:
            idx_html = f.read()
    kr_dict = _parse_kr_translations()
    if not kr_dict:
        return

    if pub_count is None and os.path.exists(PUBLICATIONS_FILE):
        with open(PUBLICATIONS_FILE, 'r', encoding='utf-8') as f:
            pub_count = len(json.load(f))
    if rev_count is None and os.path.exists(REVIEWERS_FILE):
        with open(REVIEWERS_FILE, 'r', encoding='utf-8') as f:
            rev_count = len(json.load(f))
    pub_count = pub_count or 31
    rev_count = rev_count or 11

    ko_html = _replace_data_i18n(idx_html, kr_dict)

    kr_title = html.escape(kr_dict.get('page_title', '권혁재 (Hyeokjae Kwon, M.D., Ph.D.)'))
    kr_desc = (
        "권혁재 (Hyeokjae Kwon, M.D., Ph.D.) 교수 공식 학술 홈페이지. "
        "충남대학교 의과대학(CNU) 성형외과학교실 조교수 & 충남대학교병원(CNUH), "
        "미국 하버드 의과대학(HMS) & 매사추세츠 종합병원(MGH) 방문교수. "
        "의료 AI, 3D Gaussian Splatting, 가상현실(VR) 수술 전 교육, 만성 상처 치료 및 수술부위감염(SSI) 예방 연구."
    )

    ko_html = ko_html.replace('<html lang="en" data-theme="light">', '<html lang="ko" data-theme="light">', 1)
    ko_html = re.sub(r'<title>.*?</title>', f'<title>{kr_title}</title>', ko_html, count=1, flags=re.DOTALL)
    ko_html = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{kr_desc}">', ko_html, count=1)
    ko_html = ko_html.replace('<link rel="canonical" href="https://hyeokjaekwon26.github.io/">', '<link rel="canonical" href="https://hyeokjaekwon26.github.io/ko.html">', 1)
    ko_html = ko_html.replace('<meta property="og:locale" content="en_US">', '<meta property="og:locale" content="ko_KR">', 1)
    ko_html = ko_html.replace('<meta property="og:locale:alternate" content="ko_KR">', '<meta property="og:locale:alternate" content="en_US">', 1)
    ko_html = ko_html.replace('<meta property="og:url" content="https://hyeokjaekwon26.github.io/">', '<meta property="og:url" content="https://hyeokjaekwon26.github.io/ko.html">', 1)
    ko_html = re.sub(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{kr_title}">', ko_html, count=1)
    ko_html = re.sub(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{kr_desc}">', ko_html, count=1)
    ko_html = re.sub(r'<meta name="twitter:title" content="[^"]*">', f'<meta name="twitter:title" content="{kr_title}">', ko_html, count=1)
    ko_html = re.sub(r'<meta name="twitter:description" content="[^"]*">', f'<meta name="twitter:description" content="{kr_desc}">', ko_html, count=1)

    # Localize ProfilePage & Person metadata inside JSON-LD for ko.html
    ko_html = ko_html.replace('"@id": "https://hyeokjaekwon26.github.io/#webpage",\n        "url": "https://hyeokjaekwon26.github.io/",', '"@id": "https://hyeokjaekwon26.github.io/ko.html#webpage",\n        "url": "https://hyeokjaekwon26.github.io/ko.html",', 1)
    ko_html = ko_html.replace('"inLanguage": ["en", "ko"]', '"inLanguage": "ko"', 1)
    ko_html = ko_html.replace('"@id": "https://hyeokjaekwon26.github.io/#webpage"\n        }', '"@id": "https://hyeokjaekwon26.github.io/ko.html#webpage"\n        }', 1)

    # Localize navbar language switcher, tabs, search placeholder, reviewer count pill, and pre-rendered pub badges
    ko_html = ko_html.replace(
        '<span id="lang-text"><img src="assets/flag_kr.svg" alt="KR" style="width:18px; height:12px; vertical-align:-1px; margin-right:5px; border-radius:2px; box-shadow:0 0 1px rgba(0,0,0,0.4); object-fit:cover;"> KR</span>',
        '<span id="lang-text"><img src="assets/flag_us.svg" alt="US" style="width:18px; height:12px; vertical-align:-1px; margin-right:5px; border-radius:2px; box-shadow:0 0 1px rgba(0,0,0,0.4); object-fit:cover;"> EN</span>',
        1
    )
    ko_html = re.sub(
        r'(<button class="tab-btn active" data-filter="all">)All \(\d+\)(</button>)',
        rf'\g<1>전체 ({pub_count})\g<2>',
        ko_html
    )
    ko_html = ko_html.replace(
        'placeholder="Search publications..."',
        f'placeholder="{html.escape(kr_dict.get("search_placeholder", "논문 검색 (제목, 저자, 저널명)..."), quote=True)}"',
        1
    )
    ko_html = re.sub(
        r'(<span class="reviewer-count-pill" id="reviewer-count-pill">).*?(</span>)',
        rf'\g<1>{rev_count}개 학술지\g<2>',
        ko_html
    )
    ko_html = ko_html.replace('<span class="pub-role-badge badge-primary">First / Corresponding Author</span>', '<span class="pub-role-badge badge-primary">주저자 (1저자·교신)</span>')
    ko_html = ko_html.replace('<span class="pub-role-badge badge-coauthor">Co-Author</span>', '<span class="pub-role-badge badge-coauthor">공저자</span>')

    with open(KO_HTML_FILE, 'w', encoding='utf-8') as f:
        f.write(ko_html)
    print("Successfully generated Korean static page ko.html.")

def _get_project_versions():
    """Return latest known display versions keyed by repo name (from cache or current files)."""
    versions = {p["repo"]: p["default_version"] for p in GITHUB_PROJECTS}
    if os.path.exists(INDEX_HTML_FILE):
        with open(INDEX_HTML_FILE, 'r', encoding='utf-8') as f:
            idx_src = f.read()
        for proj in GITHUB_PROJECTS:
            if proj["jsonld_name"]:
                m = re.search(
                    r'"@type"\s*:\s*"SoftwareApplication"\s*,\s*"name"\s*:\s*"'
                    + re.escape(proj["jsonld_name"])
                    + r'"[^{}]*?"softwareVersion"\s*:\s*"([^"]+)"',
                    idx_src,
                    re.DOTALL,
                )
                if m:
                    versions[proj["repo"]] = m.group(1)
    if os.path.exists(SCRIPT_JS_FILE):
        with open(SCRIPT_JS_FILE, 'r', encoding='utf-8') as f:
            js_src = f.read()
        for proj in GITHUB_PROJECTS:
            if proj["mode"] == "tag":
                m = re.search(
                    r'<strong class="cli-success">\d+\.\s*'
                    + re.escape(proj["cli_label"])
                    + r'</strong>\s*\[([^\]]+)\]',
                    js_src,
                )
                if m:
                    versions[proj["repo"]] = m.group(1)
    versions.update(_LATEST_PROJECT_VERSIONS)
    return versions

def _format_display_version(proj, version_value):
    return f"v{version_value}" if proj["mode"] == "semver" else version_value

def _semver_sort_key(ver_str):
    parts = [int(p) for p in re.findall(r'\d+', ver_str.split('-')[0].split('+')[0])]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:4])

def _fetch_latest_github_version(proj):
    """Fetch latest non-draft, non-prerelease GitHub release version for a tracked repo."""
    repo = proj["repo"]
    tag_prefix = proj.get("tag_prefix")
    endpoint = f"releases?per_page=30" if tag_prefix else "releases/latest"
    url = f"https://api.github.com/repos/{GITHUB_OWNER}/{repo}/{endpoint}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "HyeokjaeKwon26-Portfolio-Sync/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
    except Exception as e:
        print(f"[GitHub] Warning: failed to fetch latest release for {repo}: {e}")
        return None

    if tag_prefix:
        candidates = []
        for rel in payload if isinstance(payload, list) else []:
            if rel.get("draft") or rel.get("prerelease"):
                continue
            tag = (rel.get("tag_name") or "").strip()
            if not tag.startswith(tag_prefix):
                continue
            m = re.match(r'^' + re.escape(tag_prefix) + r'(\d+\.\d+\.\d+(?:[-+.][0-9A-Za-z-]+)*)$', tag)
            if m:
                ver = m.group(1)
                candidates.append((_semver_sort_key(ver), rel.get("published_at") or "", ver))
        if not candidates:
            print(f"[GitHub] Warning: no release matching '{tag_prefix}*' found in {repo}.")
            return None
        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return candidates[0][2]

    tag = (payload.get("tag_name") or "").strip()
    if not tag:
        return None
    if proj["mode"] == "semver":
        m = re.search(r'(\d+\.\d+\.\d+(?:[-+.][0-9A-Za-z-]+)*)', tag)
        if not m:
            print(f"[GitHub] Warning: could not parse semver from tag '{tag}' in {repo}.")
            return None
        return m.group(1)
    return tag

def _bump_site_updated_dates(date_str=None, include_cv=False):
    """Update Site Updated, JSON-LD dateModified, and sitemap.xml lastmod dates."""
    date_str = date_str or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if os.path.exists(INDEX_HTML_FILE):
        with open(INDEX_HTML_FILE, 'r', encoding='utf-8') as f:
            idx_src = f.read()
        new_idx = re.sub(r'<!-- Site Updated:\s*\d{4}-\d{2}-\d{2}\s*-->', f'<!-- Site Updated: {date_str} -->', idx_src, count=1)
        new_idx = re.sub(r'("dateModified"\s*:\s*")\d{4}-\d{2}-\d{2}(")', rf'\g<1>{date_str}\g<2>', new_idx, count=1)
        if new_idx != idx_src:
            with open(INDEX_HTML_FILE, 'w', encoding='utf-8') as f:
                f.write(new_idx)
            print(f"Updated index.html metadata date to {date_str}.")

    if os.path.exists(SITEMAP_FILE):
        with open(SITEMAP_FILE, 'r', encoding='utf-8') as f:
            sm_src = f.read()
        targets = ['https://hyeokjaekwon26.github.io/', 'https://hyeokjaekwon26.github.io/ko.html']
        if include_cv:
            targets.append('https://hyeokjaekwon26.github.io/cv.html')
        new_sm = sm_src
        for loc in targets:
            new_sm = re.sub(
                r'(<loc>' + re.escape(loc) + r'</loc>(?:(?!<url>).)*?<lastmod>)\d{4}-\d{2}-\d{2}(</lastmod>)',
                rf'\g<1>{date_str}\g<2>',
                new_sm,
                count=1,
                flags=re.DOTALL,
            )
        if new_sm != sm_src:
            with open(SITEMAP_FILE, 'w', encoding='utf-8') as f:
                f.write(new_sm)
            print(f"Updated sitemap.xml lastmod to {date_str}.")

def sync_github_project_versions():
    """Sync GitHub release versions across index.html, script.js, ko.html, and llms.txt."""
    print("Fetching latest GitHub release versions...")
    fetched = {}
    for proj in GITHUB_PROJECTS:
        ver = _fetch_latest_github_version(proj)
        if ver:
            fetched[proj["repo"]] = ver
            _LATEST_PROJECT_VERSIONS[proj["repo"]] = ver
            print(f"  - {proj['repo']}: {_format_display_version(proj, ver)}")

    if not fetched:
        print("[GitHub] No release versions fetched. Keeping existing versions.")
        return False

    versions_changed = False

    if os.path.exists(INDEX_HTML_FILE):
        with open(INDEX_HTML_FILE, 'r', encoding='utf-8') as f:
            idx_src = f.read()
        new_idx = idx_src
        for proj in GITHUB_PROJECTS:
            repo = proj["repo"]
            if repo not in fetched or not proj["jsonld_name"]:
                continue
            ver = fetched[repo]
            disp = _format_display_version(proj, ver)
            new_idx = re.sub(
                r'("@type"\s*:\s*"SoftwareApplication"\s*,\s*"name"\s*:\s*"'
                + re.escape(proj["jsonld_name"])
                + r'"[^{}]*?"softwareVersion"\s*:\s*")([^"]+)(")',
                rf'\g<1>{ver}\g<3>',
                new_idx,
                flags=re.DOTALL,
            )
            new_idx = re.sub(
                r'(<span class="project-badge project-badge-version">)([^<]+)(</span>\s*</div>\s*<a href="https://github\.com/'
                + re.escape(GITHUB_OWNER) + r'/' + re.escape(repo) + r'")',
                rf'\g<1>{disp}\g<3>',
                new_idx,
            )
        if new_idx != idx_src:
            with open(INDEX_HTML_FILE, 'w', encoding='utf-8') as f:
                f.write(new_idx)
            versions_changed = True
            print("Successfully updated project versions in index.html.")

    if os.path.exists(SCRIPT_JS_FILE):
        with open(SCRIPT_JS_FILE, 'r', encoding='utf-8') as f:
            js_src = f.read()
        new_js = js_src
        for proj in GITHUB_PROJECTS:
            repo = proj["repo"]
            if repo not in fetched:
                continue
            disp = _format_display_version(proj, fetched[repo])
            new_js = re.sub(
                r'(<strong class="cli-success">\d+\.\s*'
                + re.escape(proj["cli_label"])
                + r'</strong>\s*\[)([^\]]+)(\])',
                rf'\g<1>{disp}\g<3>',
                new_js,
            )
        if new_js != js_src:
            with open(SCRIPT_JS_FILE, 'w', encoding='utf-8') as f:
                f.write(new_js)
            versions_changed = True
            print("Successfully updated CLI project versions in script.js.")

    if os.path.exists(LLMS_TXT_FILE):
        with open(LLMS_TXT_FILE, 'r', encoding='utf-8') as f:
            llms_src = f.read()
        for proj in GITHUB_PROJECTS:
            repo = proj["repo"]
            if repo not in fetched:
                continue
            disp = _format_display_version(proj, fetched[repo])
            if f"https://github.com/{GITHUB_OWNER}/{repo})" in llms_src and f", {disp}):" not in llms_src:
                versions_changed = True

    if versions_changed:
        _bump_site_updated_dates()
        update_llms_txt()
        generate_ko_html()
    else:
        print("[GitHub] All project versions are already up to date.")

    return versions_changed

def update_llms_txt(pubs=None, reviewers=None):
    """Generate clean Markdown llms.txt summary for AI Search / GEO crawlers."""
    if pubs is None and os.path.exists(PUBLICATIONS_FILE):
        with open(PUBLICATIONS_FILE, 'r', encoding='utf-8') as f:
            pubs = json.load(f)
    if reviewers is None and os.path.exists(REVIEWERS_FILE):
        with open(REVIEWERS_FILE, 'r', encoding='utf-8') as f:
            reviewers = json.load(f)
    pubs = pubs or []
    reviewers = reviewers or []

    sorted_pubs = _sort_pubs_desc(pubs)
    sorted_revs = sorted(reviewers, key=lambda r: r.get('journal', '').lower())

    pub_lines = []
    for idx, p in enumerate(sorted_pubs, 1):
        role = "First / Corresponding Author" if p.get('category') == 'primary' else "Co-Author"
        title = html.unescape(p.get('title', '').strip())
        authors = p.get('authors', '').strip().rstrip('.')
        journal = html.unescape(p.get('journal', '').strip())
        year = p.get('year', '').strip()
        vol = p.get('volume', '').strip()
        doi = p.get('doi', '').strip()
        url = f"https://doi.org/{doi}" if doi else p.get('url', '').strip()
        cite_meta = f"{journal}. {year}" + (f"; {vol}" if vol else "")
        line = f"{idx}. **[{role}]** {title} — {authors}. *{cite_meta}*."
        if url:
            line += f" {url}"
        pub_lines.append(line)

    rev_lines = []
    for r in sorted_revs:
        j_title = html.unescape(r.get('journal', '').strip())
        j_url = r.get('url', '').strip()
        if j_url:
            rev_lines.append(f"- [{j_title}]({j_url})")
        else:
            rev_lines.append(f"- {j_title}")

    versions = _get_project_versions()
    v_solarless = _format_display_version(GITHUB_PROJECTS[0], versions["Solarless-Navi"])
    v_td2d = _format_display_version(GITHUB_PROJECTS[1], versions["My-Travel-Diary"])
    v_td3d = _format_display_version(GITHUB_PROJECTS[2], versions["My-Travel-Diary-3D"])
    v_maps = _format_display_version(GITHUB_PROJECTS[3], versions["My-Travel-Diary-Maps"])

    content = f"""# Hyeokjae Kwon, M.D., Ph.D. (권혁재)

> Assistant Professor, Department of Plastic & Reconstructive Surgery, College of Medicine, Chungnam National University (CNU) & Chungnam National University Hospital (CNUH), Daejeon, South Korea; Visiting Professor, Department of Radiology, Harvard Medical School (HMS) & Massachusetts General Hospital (MGH), Boston, MA, USA. Interdisciplinary physician-scientist combining Computer Science (B.S., KAIST) and Medicine (M.D., M.S., Ph.D., CNU).

## Official Links & Academic Profiles
- Website (EN / Auto): https://hyeokjaekwon26.github.io/
- Website (Korean / 한국어): https://hyeokjaekwon26.github.io/ko.html
- Curriculum Vitae (HTML): https://hyeokjaekwon26.github.io/cv.html
- Curriculum Vitae (PDF): https://hyeokjaekwon26.github.io/assets/Hyeokjae_Kwon_CV.pdf
- ORCID: https://orcid.org/0000-0002-1418-3448
- Google Scholar: https://scholar.google.com/citations?user=ouc34HsAAAAJ
- LinkedIn: https://www.linkedin.com/in/hyeokjae-kwon-85701724/
- GitHub: https://github.com/HyeokjaeKwon26
- Office Contact: +82 42-280-7380 | Fax: +82 42-280-7384 | kwon.hyeokjae@cnuh.co.kr

## 한국어 요약 (Korean Summary)
- **이름/직함**: 권혁재 (Hyeokjae Kwon, M.D., Ph.D.), 성형외과 전문의 & 컴퓨터 과학자
- **현직**: 충남대학교 의과대학 (CNU) 성형외과학교실 조교수 & 충남대학교병원 (CNUH) | 미국 하버드 의과대학 (HMS) & 매사추세츠 종합병원 (MGH) 영상의학과 방문교수
- **학력**: KAIST 전산학 학사 (2010), 충남대학교 의무석사 (2014), 충남대학교 의학박사 (성형외과학 전공, 2023)
- **주요 연구 분야**: 의료 인공지능(AI) 및 컴퓨터 비전 (안구 노출 비율 EER 분석, 3D Gaussian Splatting 수술 계측, 의료 VLM 신뢰성 평가 MedVIGIL), 가상현실(VR) 수술 전 환자 교육, 만성 상처 치료, 수술 부위 감염(SSI) 퇴원 후 감시 시스템, 유방재건 및 안면외상 재건
- **주요 수상/자격**: 대한성형외과학회 Archives of Plastic Surgery 우수 심사위원상 (2026), 충남대학교병원 의무기록 작성 우수자상 (2024), 대한창상학회(JWMR) 우수 심사위원상 (2023), 전국 성형외과 전공의 골든벨 3위 (PRS Korea 2017), 대한창상학회 창상전문가(FKWA), 정보의학인증의(CPBMI), 정보처리기사
- **학술 실적**: 국제·국내 학술지 논문 및 프리프린트 {len(sorted_pubs)}편, 국제·국내 학술지 {len(sorted_revs)}종 동료 심사위원(Peer Reviewer) 활동
- **한국어 공식 페이지**: https://hyeokjaekwon26.github.io/ko.html

## Current Appointments & Education
- **Assistant Professor** (Sep. 2026 – Present): Dept. of Plastic & Reconstructive Surgery, College of Medicine, Chungnam National University & Chungnam National University Hospital, Daejeon, South Korea
- **Visiting Professor** (Mar. 2026 – Present): Dept. of Radiology, Harvard Medical School & Massachusetts General Hospital, Boston, MA, USA
- **Previous Appointments**: Clinical Assistant Professor (2024–2026) & Clinical Fellow (2022–2024), CNUH; Army Medical Officer (2019–2022), ROK Army; Residency (2015–2019) & Internship (2014–2015), CNUH
- **Education**: Ph.D. in Medicine (2023, Chungnam National University); M.D. / M.S. in Medicine (2014, Chungnam National University); B.S. in Computer Science (2010, KAIST)

## Research Focus & Specializations
- Medical AI & Computer Vision (AI-driven Eyeball Exposure Rate analysis, 3D Gaussian Splatting for surgical volumetry, trustworthy medical Vision-Language Models)
- Digital Health & Preoperative VR (Virtual Reality preoperative patient education, mobile LiDAR wound measurement)
- Clinical Surgical Innovation (Post-discharge surveillance of surgical site infections, chronic wound care, breast reconstruction outcomes, facial trauma & reconstructive microsurgery)

## Research Grants, Honors & Certifications
- **Principal Investigator (PI)** (2024.12 – 2027.11): Development and Performance Testing of an AI-based System for Post-discharge Surveillance of Surgical Site Infections (Biomedical Research Institute, CNUH)
- **Awards**: Outstanding Reviewer Award — Archives of Plastic Surgery (Nov. 2026); Excellence Award for Medical Record Documentation, CNUH (Feb. 2024); Outstanding Reviewer Award — JWMR (Mar. 2023); Outstanding Research Award, CNU Graduate School (Aug. 2022); Brigadier General Commendation, ROK Army 7th Special Forces Brigade (Nov. 2019); 3rd Place, Plastic Surgery Resident Quiz Bowl (PRS Korea 2017)
- **Certifications**: Board Certified Specialist in Plastic & Reconstructive Surgery (MOHW); Fellow of the Korean Wound Academy (FKWA); Certified Physician in Biomedical Informatics (CPBMI); Engineer Information Processing; Medical Doctor (M.D.) License

## Peer-Reviewed Publications & Preprints ({len(sorted_pubs)})
{chr(10).join(pub_lines)}

## Editorial & Peer Reviewer Activities ({len(sorted_revs)} Journals)
Ad-hoc Peer Reviewer for:
{chr(10).join(rev_lines)}

## Open Source Projects
- [SolarLess Navi](https://github.com/HyeokjaeKwon26/Solarless-Navi) (Android App, {v_solarless}): Solar-aware smart navigation with Fastest/Glare/Shade/Comfort routing, 3D vector & tilted satellite views (PiP & thermal fallback), US (50 states & DC) & Korea road atlas prefetch (road-atlas-nation-v1) & precomputed offline rerouting, 2.5D/300 m low-sun horizon shading across 26 regional LiDAR/canopy datasets & seat exposure estimates, fork arrival-time glare comparison, 36 municipal speed-bump datasets, voice-switched cyan alternatives & signal-queue urban ETAs
- [My Travel Diary](https://github.com/HyeokjaeKwon26/My-Travel-Diary) (Android App, {v_td2d}): Offline privacy-first travel diary & video studio with Natural Terrain/Satellite/Cinema & 5 seasonal styles, Route Refinement, Offline Prep, verified charging auto-backup, offline HTML photo books with auto-edit & stop-summary maps (plus route-segment masking for shared images), My Travel Map & Revisited Places, resumable landmark recognition, Scene Editor suggested durations, Yearly Highlights (PDF & musical reels), 60 fps MP4 export & multi-field search
- [My Travel Diary 3D](https://github.com/HyeokjaeKwon26/My-Travel-Diary-3D) (Android App, {v_td3d}): Offline 3D globe & DEM terrain travel reconstructor with Natural Terrain/Satellite/Cinema & 5 terrain-anchored seasonal styles, Route Refinement, Offline Prep, verified charging auto-backup, offline HTML photo books with auto-edit & stop-summary maps, My Travel Map & Revisited Places, resumable landmark recognition, Scene Editor suggested durations, Yearly Highlights, 60 fps MP4 export & multi-field search
- [My Travel Diary Maps](https://github.com/HyeokjaeKwon26/My-Travel-Diary-Maps) (Dataset, {v_maps}): Public versioned 10° regional land-cover packs (432 tiles at 120 cells/deg, world-v1.0.0), 256 regional shoreline/lake/river packs (charts-v1.0.0), Köppen–Geiger climate normals, and ETOPO 2022 elevation grids powering My Travel Diary 2D & 3D
"""
    with open(LLMS_TXT_FILE, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Successfully updated llms.txt ({len(sorted_pubs)} pubs, {len(sorted_revs)} journals).")

def update_reviewers_in_html(reviewers):
    sorted_reviewers = sorted(reviewers, key=lambda r: r.get('journal', '').lower())

    # 1. Update index.html
    if os.path.exists(INDEX_HTML_FILE):
        with open(INDEX_HTML_FILE, 'r', encoding='utf-8') as f:
            idx_content = f.read()

        items = []
        for r in sorted_reviewers:
            j_title = html.escape(r.get('journal', ''))
            j_url = html.escape(r.get('url', '').strip(), quote=True)
            if j_url:
                items.append(
                    f'''            <li>
              <a href="{j_url}" target="_blank" rel="noopener noreferrer" class="reviewer-chip">
                <span>{j_title}</span>
                <i class="ri-external-link-line" aria-hidden="true"></i>
              </a>
            </li>'''
                )
            else:
                items.append(
                    f'''            <li>
              <span class="reviewer-chip">
                <span>{j_title}</span>
              </span>
            </li>'''
                )
        idx_block = "\n" + "\n".join(items) + "\n            "

        pattern = r'(<!-- REVIEWER_LIST_START -->)(.*?)(<!-- REVIEWER_LIST_END -->)'
        new_idx = re.sub(pattern, r'\g<1>' + idx_block + r'\g<3>', idx_content, flags=re.DOTALL)
        new_idx = re.sub(
            r'(<span class="reviewer-count-pill" id="reviewer-count-pill">)(.*?)(</span>)',
            rf'\g<1>{len(sorted_reviewers)} Journals\g<3>',
            new_idx
        )
        with open(INDEX_HTML_FILE, 'w', encoding='utf-8') as f:
            f.write(new_idx)
        print("Successfully updated index.html reviewers list.")

    # 2. Update cv.html
    if os.path.exists(CV_HTML_FILE):
        with open(CV_HTML_FILE, 'r', encoding='utf-8') as f:
            cv_content = f.read()

        items = []
        for r in sorted_reviewers:
            j_title = html.escape(r.get('journal', ''))
            items.append(f'        <div>Reviewer, {j_title}</div>')
        cv_block = "\n" + "\n".join(items) + "\n        "

        pattern = r'(<!-- CV_REVIEWER_LIST_START -->)(.*?)(<!-- CV_REVIEWER_LIST_END -->)'
        new_cv = re.sub(pattern, r'\g<1>' + cv_block + r'\g<3>', cv_content, flags=re.DOTALL)
        with open(CV_HTML_FILE, 'w', encoding='utf-8') as f:
            f.write(new_cv)
        print("Successfully updated cv.html professional activities list.")

    # 3. Update script.js CLI output
    if os.path.exists(SCRIPT_JS_FILE):
        with open(SCRIPT_JS_FILE, 'r', encoding='utf-8') as f:
            js_content = f.read()

        cli_rev_items_1 = []
        cli_rev_items_2 = []
        cli_rev_items_3 = []
        for r in sorted_reviewers:
            j_title = r.get('journal', '')
            badge = ' [ORCID Verified]' if r.get('source') == 'ORCID' else ''
            cli_rev_items_1.append(f'          <div>• Reviewer, {j_title}{badge}</div>')
            cli_rev_items_2.append(f'        <div>• {j_title}{badge}</div>')
            cli_rev_items_3.append(f'        <div>• Reviewer, {j_title}{badge}</div>')

        block1 = '          <div class="cli-highlight">Editorial & Peer Reviewer Activities:</div>\n' + "\n".join(cli_rev_items_1)
        block2 = '        <div style="margin-top:6px;"><strong class="cli-highlight">Peer Reviewer Activities:</strong></div>\n' + "\n".join(cli_rev_items_2)
        block3 = '        <div class="cli-highlight">Editorial & Peer Reviewer Activities:</div>\n' + "\n".join(cli_rev_items_3)

        js_content = re.sub(
            r'([ \t]*<div class="cli-highlight">Editorial & Peer Reviewer Activities:</div>\s*(?:<div>• Reviewer,.*?</div>\s*)+)',
            lambda m: (block1 + "\n        ") if "          <div" in m.group(0) else (block3 + "\n      "),
            js_content
        )
        js_content = re.sub(
            r'([ \t]*<div style="margin-top:6px;"><strong class="cli-highlight">Peer Reviewer Activities:</strong></div>\s*(?:<div>• .*?</div>\s*)+)',
            block2 + "\n      ",
            js_content
        )
        with open(SCRIPT_JS_FILE, 'w', encoding='utf-8') as f:
            f.write(js_content)
        print("Successfully updated script.js CLI reviewer lists.")

    update_llms_txt(reviewers=sorted_reviewers)
    generate_ko_html(rev_count=len(sorted_reviewers))

def recompile_cv_pdf():
    cv_url = f"file:///{os.path.abspath(CV_HTML_FILE).replace(os.sep, '/')}"
    pdf_path = os.path.abspath(PDF_FILE)
    
    candidates = [
        'google-chrome',
        'google-chrome-stable',
        'chromium',
        'chromium-browser',
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
        'msedge'
    ]
    
    browser_bin = next((c for c in candidates if shutil.which(c) or os.path.exists(c)), None)
    if not browser_bin:
        print("[PDF] No suitable headless browser found to compile PDF. Skipping.")
        return False
        
    cmd = [
        browser_bin,
        '--headless=new',
        '--disable-gpu',
        f'--print-to-pdf={pdf_path}',
        '--no-pdf-header-footer',
        cv_url
    ]
    try:
        subprocess.run(cmd, check=True, timeout=30)
        print(f"[PDF] Successfully recompiled {pdf_path}")
        
        # Verify page count
        with open(pdf_path, 'rb') as f:
            pdf_bytes = f.read()
        counts = re.findall(rb'/Count\s+(\d+)', pdf_bytes)
        print(f"[PDF] Page Count: {counts}")
        return True
    except Exception as e:
        print(f"[PDF] Error compiling PDF: {e}")
        return False

def sync_publications():
    existing = []
    if os.path.exists(PUBLICATIONS_FILE):
        with open(PUBLICATIONS_FILE, 'r', encoding='utf-8') as f:
            existing = json.load(f)

    has_changes = False
    print("Refreshing live volume, issue, and authorship categories via CrossRef/OpenAlex APIs...")
    for p in existing:
        doi = p.get('doi', '')
        if doi:
            crossref = fetch_crossref_metadata(doi)
            if crossref:
                if crossref.get('volume') and crossref['volume'] != p.get('volume'):
                    p['volume'] = crossref['volume']
                    has_changes = True
                if crossref.get('year') and crossref['year'] != p.get('year'):
                    p['year'] = crossref['year']
                    has_changes = True
            current_cat = p.get('category', 'coauthor')
            if current_cat == 'primary':
                # Preserve confirmed primary authorship
                pass
            else:
                resolved_cat = determine_authorship_category(doi, p.get('authors', ''), crossref.get('raw_authors') if crossref else None, existing_category=current_cat)
                if resolved_cat == 'primary':
                    p['category'] = 'primary'
                    has_changes = True
                    print(f"[Auto-Promote] Automatically promoted to First / Corresponding Author: {p.get('title')}")
        p['authors'] = normalize_authors_string(p.get('authors', ''))

    print("Fetching publication details from ORCID API...")
    orcid_works = fetch_all_orcid_works()
    print(f"Fetched {len(orcid_works)} works from ORCID API.")

    new_items = []
    corrections_found = []
    for ow in reversed(orcid_works):
        if is_correction_work(ow):
            corrections_found.append(ow)
            continue
        matched_no_doi = None
        ow_title_norm = normalize_text(ow.get('title', ''))
        ow_doi = (ow.get('doi') or '').strip()
        if ow_doi and ow_title_norm:
            for ex in existing:
                if (ex.get('doi') or '').strip():
                    continue
                ex_title_norm = normalize_text(ex.get('title', ''))
                if ex_title_norm and (ow_title_norm == ex_title_norm or difflib.SequenceMatcher(None, ow_title_norm, ex_title_norm).ratio() >= 0.75):
                    matched_no_doi = ex
                    break
        if matched_no_doi is not None:
            matched_no_doi['doi'] = ow_doi
            matched_no_doi['url'] = ow.get('url') or f"https://doi.org/{ow_doi}"
            if ow.get('volume'):
                matched_no_doi['volume'] = ow['volume']
            if ow.get('year'):
                matched_no_doi['year'] = ow['year']
            if ow.get('journal'):
                matched_no_doi['journal'] = ow['journal']
            if ow.get('authors'):
                matched_no_doi['authors'] = normalize_authors_string(ow['authors'])
            if matched_no_doi.get('category') != 'primary' and ow.get('category') == 'primary':
                matched_no_doi['category'] = 'primary'
            has_changes = True
            print(f"[Backfill] Linked newly published DOI {ow_doi} to existing In press entry: {matched_no_doi['title']}")
            continue
        if not is_duplicate(ow, existing) and not is_duplicate(ow, new_items):
            ow['id'] = len(existing) + len(new_items) + 1
            ow['authors'] = normalize_authors_string(ow.get('authors', ''))
            new_items.append(ow)
            print(f"Added new unique publication: {ow['title']}")

    for cw in corrections_found:
        cw_title = cw.get('title', '')
        clean_base = re.sub(r'^(Correction|Erratum|Corrigendum|Author Correction|Publisher Correction)\s*:\s*', '', cw_title, flags=re.IGNORECASE)
        clean_base = re.sub(r'\s*\([^)]*doi[^)]*\)', '', clean_base, flags=re.IGNORECASE).strip()
        norm_base = normalize_text(clean_base)

        matched_pub = None
        for p in existing + new_items:
            p_norm = normalize_text(p.get('title', ''))
            if p_norm and (p_norm in norm_base or norm_base in p_norm or difflib.SequenceMatcher(None, p_norm, norm_base).ratio() >= 0.7):
                matched_pub = p
                break

        if matched_pub:
            corr_data = {
                'journal': cw.get('journal', matched_pub.get('journal', '')),
                'year': cw.get('year', ''),
                'volume': cw.get('volume', ''),
                'doi': cw.get('doi', ''),
                'url': cw.get('url', '')
            }
            if matched_pub.get('correction') != corr_data:
                matched_pub['correction'] = corr_data
                has_changes = True
                print(f"[Correction Attached] Linked {cw_title} to {matched_pub.get('title')}")

    has_changes = has_changes or (len(new_items) > 0)

    combined = new_items + existing
    for i, p in enumerate(combined):
        p['id'] = i + 1
        p['authors'] = normalize_authors_string(p.get('authors', ''))
        
    with open(PUBLICATIONS_FILE, 'w', encoding='utf-8') as f:
        json.dump(combined, f, ensure_ascii=False, indent=2)
        
    print(f"Successfully updated publication database. Total: {len(combined)} publications.")
    update_cv_html_publications(combined)
    update_index_html_publications(combined)
    update_llms_txt(pubs=combined)
    return has_changes

def sync_peer_reviews():
    existing_reviewers = []
    if os.path.exists(REVIEWERS_FILE):
        with open(REVIEWERS_FILE, 'r', encoding='utf-8') as f:
            try:
                existing_reviewers = json.load(f)
            except Exception:
                existing_reviewers = []

    print("Fetching peer-review activities from ORCID API...")
    orcid_reviews = fetch_all_orcid_peer_reviews()
    print(f"Fetched {len(orcid_reviews)} peer review activities from ORCID.")

    has_changes = False
    
    # Track existing journal normalized titles and ISSNs
    existing_map = {}
    for r in existing_reviewers:
        if r.get('issn'):
            existing_map[normalize_issn(r['issn'])] = r
        existing_map[normalize_text(r.get('journal', ''))] = r

    for ow in orcid_reviews:
        issn_key = normalize_issn(ow.get('issn', ''))
        title_key = normalize_text(ow.get('journal', ''))
        
        matched_existing = existing_map.get(issn_key) or existing_map.get(title_key)
        
        if matched_existing:
            # Update verification metadata if needed
            if not matched_existing.get('verified'):
                matched_existing['verified'] = True
                has_changes = True
            if ow.get('completion_date') and not matched_existing.get('completion_date'):
                matched_existing['completion_date'] = ow['completion_date']
                has_changes = True
        else:
            # New reviewer activity detected!
            print(f"[Reviewer] New peer review detected: {ow['journal']} (ISSN: {ow.get('issn')})")
            existing_reviewers.insert(0, ow)
            if issn_key:
                existing_map[issn_key] = ow
            existing_map[title_key] = ow
            has_changes = True

    if has_changes or not os.path.exists(REVIEWERS_FILE):
        existing_reviewers.sort(key=lambda r: r.get('journal', '').lower())
        with open(REVIEWERS_FILE, 'w', encoding='utf-8') as f:
            json.dump(existing_reviewers, f, ensure_ascii=False, indent=2)
        print(f"Saved updated reviewers.json ({len(existing_reviewers)} records).")
        update_reviewers_in_html(existing_reviewers)

    return has_changes

def main():
    parser = argparse.ArgumentParser(description="Sync ORCID publications/reviews and GitHub release versions.")
    parser.add_argument("--versions-only", action="store_true", help="Only sync GitHub release versions without calling ORCID/CrossRef APIs.")
    args = parser.parse_args()

    print("=== Starting Synchronization Pipeline ===")
    versions_changed = sync_github_project_versions()
    if args.versions_only:
        print("=== Version-Only Synchronization Completed ===")
        return

    pubs_changed = sync_publications()
    reviews_changed = sync_peer_reviews()

    if pubs_changed or reviews_changed:
        print("[Pipeline] Changes detected in publications or peer reviews. Bumping dates & recompiling official CV PDF...")
        _bump_site_updated_dates(include_cv=True)
        update_llms_txt()
        generate_ko_html()
        recompile_cv_pdf()
    elif versions_changed:
        print("[Pipeline] Project version updates synced across index.html, ko.html, script.js, llms.txt, and sitemap.xml.")
    else:
        print("[Pipeline] No new publications, peer reviews, or GitHub release versions detected. Everything is up to date.")
    print("=== Synchronization Pipeline Completed ===")

if __name__ == '__main__':
    main()
