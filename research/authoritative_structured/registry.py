"""Versioned form mappings. PDF definitions are not automatic acceptance rules."""
from engine import Field,Schema

MANUAL="https://www.tnurbantree.tn.gov.in/wp-content/uploads/2020/10/Municipal-Account-Manual.pdf"
MANUAL_SHA="7b0dedc7cbe1f8a5132b43a3116f5e822042e1c56b2504b6cd01faf70c6281e8"
GAZETTE="https://stationeryprinting.tn.gov.in/extraordinary/2026/33_Ex_VI_1_2026.pdf"
GAZETTE_SHA="d50a661d010a87cf7231765f31f1b2858725490589c157e32e3c1c5619101ec7"
PORTAL="https://tnidb.tn.gov.in/media/filer_public/9e/c3/9ec34e11-4c48-45e6-900c-ebe2223afd47/tntit_rules.pdf"
PORTAL_SHA="89ea03aebd9fbd448acad6f59a17ffa2634e4eec93ef3b67d39f543399f0a6cb"

def web(key,aliases,kind="literal",limitation="Advertised tender observation; not award, contract, or payment."):
    return Field(key,tuple(aliases.split("|")),kind,("direct_label_value_cell_pair",),
                 "single attested detail page, unique explicit Tender ID",limitation,
                 {"percentage":"percent","days":"days"}.get(kind),"INR" if kind=="money" else None)

PROCUREMENT=Schema("tn.nicgep.tender","0.1","procurement","Tamil Nadu eProcurement / NIC",
    PORTAL,PORTAL_SHA,"FrontEndViewTender or FrontEndTenderDetails","Indexed development variant, unqualified",(
web("id","Tender ID","tender_id"),web("reference","Tender Reference Number"),
web("organisation_chain","Organisation Chain|Organization Chain"),
web("procuring_authority","Inviting Authority|Tender Inviting Authority Name"),
web("category","Tender Category"),web("contract_form","Form Of Contract"),
web("description","Work Description"),web("title","Title"),
web("tender_value","Tender Value in ₹|Tender Value in Rs","money","Advertised value; no inferred direction or contract amount."),
web("tender_fee","Tender Fee in ₹|Tender Fee in Rs","money","Participation fee; not tender value or payment."),
web("emd","EMD Amount in ₹|EMD Amount in Rs","money","Bid security/deposit; not licence price, winning bid, expenditure or annual income."),
web("emd_percent","EMD Percentage","percentage"),web("emd_type","EMD Fee Type"),
web("minimum_direct_emd","Minimum Direct EMD Payment in ₹|Minimum Direct EMD Payment in Rs","money"),
web("emd_exemption","EMD Exemption Allowed"),web("fee_exemption","Tender Fee Exemption Allowed"),
web("publication","Published Date","date_time"),web("submission_start","Bid Submission Start Date","date_time"),
web("submission_end","Bid Submission End Date","date_time"),web("opening","Bid Opening Date","date_time"),
web("work_duration","Period Of Work(Days)|Period Of Work (Days)","days"),
    ),"Explicit source-byte digest, original decoded value, unique record ID, captured DOM path", "Withhold repeated or competing labels; retain revisions; no stage inference.")

def pdf(key,form,page,lines):
    fields=[]
    for line in lines.splitlines():
        if not line:continue
        fid,loc,kind,alias=line.split("|")
        fields.append(Field(fid,(alias,),kind,(loc,),f"verified {form} block/side and row identity",
            "Printed form meaning only; not truth, ownership, settlement or approval.",
            "m²" if kind=="sqm" else "hectare-based printed notation" if kind=="extent_literal" else None,
            "INR" if kind=="money" else None))
    url,sha=(GAZETTE,GAZETTE_SHA) if key=="gazette.land33" else (MANUAL,MANUAL_SHA)
    return Schema(key,"0.1","land schedule" if key=="gazette.land33" else "municipal accounting",
        "Tamil Nadu Commissioner of Land Administration" if key=="gazette.land33" else "Tamil Nadu Commissionerate of Municipal Administration",
        url,sha,form,f"pinned source edition; physical page {page}",
        tuple(fields),"Source digest and revision; exact text anchor, physical page/box; canonical offsets only when verified; externally attested form/version and native cell ownership.",
        "Withhold stale form version, merged/unbound geometry, scope mismatch, conflicting values or missing anchors.")

BANK=pdf("mam.04","MAM 04",121,"""
receipt_date|receipts/1|date|Date
receipt_voucher|receipts/2|literal|Voucher type and number
receipt_particulars|receipts/3|literal|Particulars
receipt_lf|receipts/unnumbered-lf|literal|L.F.
receipt_bank_amount|receipts/5|money|Bank
receipt_bank_date|receipts/6|date|Bank Date
payment_date|payments/7|date|Date
payment_voucher|payments/8|literal|Voucher type and number
payment_particulars|payments/9|literal|Particulars
payment_lf|payments/unnumbered-lf|literal|L.F.
payment_bank_amount|payments/11|money|Bank
payment_bank_date|payments/12|date|Bank Date
""")
VOUCHER=pdf("mam.05","MAM 05",121,"""
issuer|header/issuer|literal|Municipality or corporation
bank|header/bank|literal|Bank
fund|header/fund|literal|Fund
functionary|header/functionary|literal|Functionary
function|header/function|literal|Function
field|header/field|literal|Field
voucher|header/voucher-no|literal|Voucher No
entry_date|header/voucher-date|date|Date
cost_centre|entries/1|literal|Cost Centre
account|entries/2|literal|Account Code
head|entries/3|literal|Head
debit|entries/4|money|Debit
credit|entries/5|money|Credit
journal_ref|footer/journal|literal|JV Ref
narration|footer/narration|literal|Narration
prepared_mark|footer/prepared|literal|Prepared by
approved_mark|footer/approved|literal|Approved by
""")
BILL=pdf("mam.24","MAM 24",133,"""
contractor|part1/header/contractor|literal|Contractor
bill_type|part1/header/bill-type|literal|Part or final bill
inward_reference|part1/header/inward|literal|Bills inward no and date
measurement_book_from|part1/header/m-book-from|literal|Measurement Book page from
measurement_book_to|part1/header/m-book-to|literal|Measurement Book page to
estimate_reference|part1/header/estimate-number|literal|Estimate No
estimate_amount|part1/header/estimate-amount|money|Estimate amount
appropriation_reference|part1/header/appropriation|literal|Appropriation No and date
work_name|part1/header/work-name|literal|Name of work
work_started|part1/header/commencement|date|Date of commencement
work_completed|part1/header/completion|date|Date of completion
work_item|part1/rows/1|literal|Item
description|part1/rows/2|literal|Description
quantity_cumulative|part1/rows/3/up-to-date|number|Up to date
quantity_delta|part1/rows/3/since-last-bill|number|Since last bill
unit_rate|part1/rows/4|money|Rate
unit|part1/rows/5|literal|Per unit
value_cumulative|part1/rows/6/up-to-date|money|Up to date
value_delta|part1/rows/6/since-last-bill|money|Since last bill
remarks|part1/rows/7|literal|Remarks
work_previous|part2/work-value/1/previous|money|Previous
work_present|part2/work-value/1/present|money|Present
work_total|part2/work-value/1/total|money|Total
recovery_detail|part2/recoveries/2|literal|Recovery detail
recovered|part2/recoveries/3|money|Already recovered
recoverable_now|part2/recoveries/4|money|Now recoverable
previous_paid|part2/bill/5|money|Part bill previously paid
net_payment|part2/bill/6|money|Net payment
c_jv|part2/footer/cjv|literal|CJV number and date
b_pv|part2/footer/bpv|literal|BPV number and date
""")
LEDGER=pdf("mam.34","MAM 34",138,"""
sanction|header/sanction|literal|Sanction reference and date
department|header/department|literal|Department
project_description|header/description|literal|Project description
project|header/project-code|literal|Project code
financing|header/financing|literal|Source of financing
asset|header/asset|literal|Asset code and folio
wip|header/wip|literal|WIP code
estimate|header/estimate-no|literal|Estimate No
estimate_date|header/estimate-date|date|Estimate date
estimate_amount|header/estimate-amount|money|Estimate amount
entry_date|row/entry-date|date|Date
work_order_issue|row/work-order-issue|date|Work Order Issue
work_started|row/commencement|date|Commencement
completion_or_purchase|row/completion-or-purchase|date|Completion or purchase
source_voucher|row/cjv-pjv|literal|CJV/PJV
direct_cost|row/direct-cost|money|Direct cost
indirect_details|row/indirect-details|literal|Indirect cost details
amount_unqualified|row/printed-amount|money|Amount
interest|row/interest|money|Interest on capital
capitalised|row/capitalised-cost|money|Project cost capitalised
journal|row/journal|literal|JV number and date
""")
LAND=pdf("gazette.land33","No. 33 Part VI Section 1; notice VI(1)/57(a-1)/2026",8,"""
serial|row/1|literal|Serial number
survey_before|row/2|literal|Before Subdivision
survey_after|row/3|literal|After Subdivision
total_extent|row/4|extent_literal|Total Extent (Hect)
classification|row/5|literal|Type of Lands
acquisition_extent|row/6|sqm|Extent to be acquired in Sq Mtrs
structures|row/7|literal|Details of structures
trees|row/8|literal|Details of trees
interested_party_text|row/9|literal|Patta number land owner(s) or interested persons
""")
REGISTRY={s.key:s for s in (PROCUREMENT,BANK,VOUCHER,BILL,LEDGER,LAND)}
