"""KE-012 rule extensions for the existing KE-003 comparator, offline only."""
from datetime import date
from decimal import Decimal
import re

from . import structured_probe as v1

VERSION = "ke012.bilingual.v1"
H = r"[ \t]*"
S = r"[ \t]+"
BOUND = r"(?<![\w/.-])"
END = r"(?![\w/\-]|[.,]\w)"
N = r"[0-9௦-௯]"
NUM = rf"(?:{N}{{1,3}}(?:,{N}{{2}})*,{N}{{3}}|{N}{{1,3}}(?:,{N}{{3}})+|{N}{{1,15}})(?:\.{N}{{1,3}})?"
CODE = rf"(?:[A-Z]{{1,12}}[/-])?{N}{{1,12}}(?:[/-](?:[A-Z]{{1,10}}[/-])?{N}{{1,12}}){{0,4}}"
PORTAL = r"[0-9]{4}_[A-Z][A-Z0-9]{1,15}_[0-9]{1,12}_[0-9]{1,6}"
SURVEY = rf"{N}{{1,8}}(?:/{N}{{1,6}}[A-Z\u0B85-\u0BB9]?){{0,3}}[A-Z\u0B85-\u0BB9]?"
MARK = r"(?:₹|INR\b|Rs\.?|rupees?\b|ரூபாய்|ரூ\.)"
SCALE = r"(?:lakhs?|lacs?|crores?|இலட்சம்|லட்சம்|கோடி)"
MONEY = rf"(?:{MARK}{H}{NUM}(?:{S}{SCALE})?(?:/-)?|{NUM}(?:{S}{SCALE})?{S}(?:rupees?\b|ரூபாய்))"
CASE_NUMBER = rf"{N}{{1,9}}{H}(?:/|of{S}){H}{N}{{4}}"
CASE_PREFIX = (
    rf"(?:(?P<cue>Current|Present|Previous|Prior|Earlier|Trial|Appellate|Appeal|தற்போதைய|முந்தைய|விசாரணை|மேல்முறையீட்டு){S})?"
    rf"(?:Case{S}(?:No\.?|Number)|(?:வழக்கு|மனு|மேல்முறையீடு){S}எண்)"
)
GO = rf"(?:G\.{H}O\.{H}(?:\((?:Ms\.?|D\.?|Rt\.?|2D|3D)\){H})?No\.?|Government{S}Order{S}(?:No\.?|Number)|அரசு{S}ஆணை{H}(?:\([^)\n]{{1,20}}\){H})?எண்|அரசாணை{H}(?:\([^)\n]{{1,20}}\){H})?எண்)"
TENDER = rf"(?:Tender{S}(?:ID|No\.?|Number|Reference)|Contract{S}(?:ID|No\.?|Number)|Work{S}Order{S}(?:ID|No\.?|Number)|(?:ஒப்பந்தப்புள்ளி|ஒப்பந்தம்|பணி{S}ஆணை){S}எண்)"
LAND = rf"(?:Survey{S}(?:No\.?|Number)|Sub[- ]?division{S}(?:No\.?|Number)|(?:புல|சர்வே|உட்பிரிவு){S}எண்)"
PROPERTY = rf"(?:Property{S}(?:ID|No\.?|Number)|Patta{S}(?:ID|No\.?|Number)|(?:சொத்து|பட்டா){S}எண்)"
NUM_DATE = rf"(?:{N}{{4}}-{N}{{2}}-{N}{{2}}|{N}{{1,2}}[-/.]{N}{{1,2}}[-/.]{N}{{4}})"
TIME_BODY = rf"{N}{{1,2}}:{N}{{2}}(?::{N}{{2}})?"
AMPM = r"(?:a\.?m\.?|p\.?m\.?|காலை|முற்பகல்|மாலை|பிற்பகல்|இரவு)"
TIME = rf"(?:{AMPM}{S}{TIME_BODY}|{TIME_BODY}{S}{AMPM}|{TIME_BODY})"
SUFFIX = rf"{H}(?:[:#=]{H})?"
DESIGNATIONS = (
    "Deputy Secretary to Government", "Additional Secretary to Government", "Secretary to Government",
    "Principal District Judge", "Additional District Judge", "District Judge", "Sessions Judge",
    "Judicial Magistrate", "Chief Judicial Magistrate", "District Collector", "Assistant Commissioner",
    "Superintendent of Police", "Deputy Superintendent of Police", "Assistant Superintendent of Police",
    "Inspector of Police", "Sub-Inspector of Police", "Sub Inspector of Police", "Police Constable",
    "Head Constable", "Executive Engineer", "Assistant Executive Engineer", "Municipal Commissioner",
    "Revenue Divisional Officer", "Tahsildar", "Village Administrative Officer", "Village Officer",
    "அரசு துணைச் செயலாளர்", "அரசுத் துணைச் செயலாளர்", "அரசுச் செயலாளர்", "துணைச் செயலாளர்",
    "முதன்மை மாவட்ட நீதிபதி", "மாவட்ட நீதிபதி", "நீதித்துறை நடுவர்", "முதன்மை நீதித்துறை நடுவர்",
    "மாவட்ட ஆட்சியர்", "மாநகராட்சி ஆணையர்", "நகராட்சி ஆணையர்", "செயற்பொறியாளர்",
    "காவல் கண்காணிப்பாளர்", "துணை காவல் கண்காணிப்பாளர்", "காவல் ஆய்வாளர்", "காவல் உதவி ஆய்வாளர்",
    "உதவி காவல் ஆய்வாளர்", "காவல் துணை ஆய்வாளர்", "தலைமைக் காவலர்", "கிராம நிர்வாக அலுவலர்",
    "வட்டாட்சியர்", "வருவாய் கோட்டாட்சியர்", "உதவிப் பொறியாளர்",
)
DES = "|".join(re.escape(x) for x in sorted(set(DESIGNATIONS),key=lambda s:(-len(s),s)))
DATE_WORDS = {**v1.MONTH, "ஜனவரி":1,"பிப்ரவரி":2,"பெப்ரவரி":2,"மார்ச்":3,"ஏப்ரல்":4,
              "மே":5,"ஜூன்":6,"ஜூலை":7,"ஆகஸ்ட்":8,"ஆகத்து":8,"செப்டம்பர்":9,
              "அக்டோபர்":10,"ஒக்டோபர்":10,"நவம்பர்":11,"டிசம்பர்":12}
TAMIL_MONTH = "|".join(x for x in DATE_WORDS if ord(x[0])>127)

def rx(value):
    return re.compile(value,re.IGNORECASE)

RULES = {
    "literal_case": rx(BOUND+rf"(?P<value>{CASE_PREFIX}{SUFFIX}{CASE_NUMBER})"+END),
    "government_order": rx(BOUND+rf"(?P<value>{GO}{SUFFIX}{N}{{1,7}})"+END),
    "survey_number": rx(BOUND+rf"(?P<value>{LAND}{SUFFIX}{SURVEY})"+END),
    "property_identifier": rx(BOUND+rf"(?P<value>{PROPERTY}{SUFFIX}{CODE})"+END),
    "tender_contract": rx(BOUND+rf"(?P<value>{TENDER}{SUFFIX}(?:{PORTAL}|{CODE}))"+END),
    "money": rx(BOUND+rf"(?P<value>{MONEY})"+END),
    "time_label": rx(BOUND+rf"(?:Time|நேரம்|மணி){SUFFIX}(?P<value>{TIME})"+END),
    "time_marker": rx(BOUND+rf"(?P<value>(?:{AMPM}{S}{TIME_BODY}|{TIME_BODY}{S}{AMPM}))"+END),
    "tamil_date_long": rx(BOUND+rf"(?P<value>{N}{{4}}{S}(?:ஆம்{S})?ஆண்டு{S}(?:{TAMIL_MONTH}){S}(?:மாதம்{S})?{N}{{1,2}}(?:{S}ஆம்)?(?:{S}தேதி)?)(?![\w/])"),
    "labelled_date": rx(BOUND+rf"(?:தேதி|நாள்|Date|Dated){SUFFIX}(?P<value>{NUM_DATE})"+END),
    "designation": rx(BOUND+rf"(?P<value>{DES})(?![\w/\-])"),
    "department": rx(BOUND+rf"(?:Department|துறை){H}[:=]{H}(?P<value>[^;|\n:0-9௦-௯]{{1,95}}?(?:Department|துறை))(?=[.;,|\n]|{H}$)(?!\w)"),
    "quantity_extra": rx(BOUND+rf"(?P<value>{NUM}{H}(?:%|percent\b|per{S}cent\b|சதவீதம்|ஹெக்டேர்|ஏக்கர்|சென்ட்|மூட்டைகள்|சதுர{S}மீட்டர்|hectares?|acres?|sq\.{S}ft|lots?|km|m²|m³))(?![\w/]|[.,]\d)"),
    "section_tamil": rx(BOUND+rf"(?P<value>பிரிவு(?:கள்)?{S}{N}{{1,4}}(?:\([0-9௦-௯A-Z]{{1,6}}\)){{0,3}})"+END),
    "exhibit_tamil": rx(BOUND+rf"(?P<value>(?:சான்றாவணம்|சான்று{S}ஆவணம்|ஆவண|சான்று){S}எண்{SUFFIX}(?:[A-Z]{{1,4}}[.-])?{N}{{1,6}})"+END),
}

CASE_ROLES = {
    "current": ("current_case","current"), "present": ("current_case","current"), "தற்போதைய": ("current_case","current"),
    "previous": ("prior_case","previous"), "prior": ("prior_case","previous"), "earlier": ("prior_case","previous"),
    "முந்தைய": ("prior_case","previous"), "trial": ("case_identifier","trial"), "விசாரணை": ("case_identifier","trial"),
    "appellate": ("case_identifier","appellate"),"appeal": ("case_identifier","appellate"),
    "மேல்முறையீட்டு": ("case_identifier","appellate"),
}


def normalize_money(literal):
    s = v1.ascii_digits(literal)
    num = re.search(r"\d[\d,.]*",s)
    if num is None:
        return None
    amt = Decimal(num.group().replace(",",""))
    scale = re.search(SCALE,s,re.I)
    fac = 1
    if scale:
        fac=10_000_000 if scale.group().lower().startswith(("cr","கோடி")) else 100_000
    return {"currency":"INR","amount":format(amt*fac,"f")}


def normalize_time(literal):
    s=v1.ascii_digits(literal).lower()
    hit=re.search(r"(\d{1,2}):(\d{2})(?::(\d{2}))?",s)
    h,m,sec=(int(n) if n is not None else 0 for n in hit.groups())
    suffix=(s[:hit.start()]+s[hit.end():]).strip().replace(".","")
    if h>23 or m>59 or sec>59 or (suffix and not 1<=h<=12):
        return None
    if suffix in {"pm","மாலை","பிற்பகல்","இரவு"}:
        h=h%12+12
    elif suffix in {"am","காலை","முற்பகல்"}:
        h=h%12
    elif h<=12:
        return None  # literal 1–12 time is kept; no unstated half-day or timezone.
    return f"{h:02}:{m:02}"+(f":{sec:02}" if hit.group(3) is not None else "")


def normalize_tamil_long(literal):
    y,d=re.findall(r"\d+",v1.ascii_digits(literal))
    m=next((n for n in DATE_WORDS if n in literal),None)
    try:
        return date(int(y),DATE_WORDS[m],int(d)).isoformat()
    except (KeyError,ValueError):
        return None
