"""Bounded typed reachability; conclusions retain every source-backed step."""
import collections
ALLOWED={
 'FIR':{'registered_by':{'Agency'},'proceeded_as':{'Trial'},'fir_date':{'Date'},'recorded_registration_time':{'Time'},'fir_exhibit_reference':{'Exhibit'}},
 'Trial':{'appealed_as':{'Appeal'},'trial_label_date':{'Date'},'sentence_date':{'Date'},'pronouncement_date':{'Date'},'trial_statute':{'Statute'}},
 'Appeal':{'admission_record':{'Admission'},'merits_record':{'Final'},'cites_precedent':{'Precedent'}},
 'Admission':{'order_date':{'Date'}},
 'Final':{'judgment_date':{'Date'},'operative_disposition':{'Disposition'}},
 'Tender':{'declares_basis':{'Basis'},'contains_annexure':{'Annexure'},'pricing_clause':{'Pricing'}},
 'Basis':{'references_go':{'GO'},'references_statute':{'Statute'}},
 'Annexure':{'lists_monthly_minimum':{'Money'}},
 'Pricing':{'municipal_rate':{'Percent'}},
 'GO':{'printed_issue_date':{'Date'}},
}
def explore(nodes,edges,seed,depth=4):
    assert seed in nodes and 1<=depth<=4
    ad=collections.defaultdict(list)
    for f,p,t,ids in edges:ad[f].append((p,t,ids))
    q=collections.deque([(seed,())]);seen={};blocked=collections.Counter();duplicates=0
    while q:
        cur,path=q.popleft()
        if len(path)==depth:continue
        used={seed,*(s[2] for s in path)}
        for pred,dst,ids in ad.get(cur,()):
            if dst not in nodes or not ids:blocked['missing_evidence']+=1;continue
            nt=nodes[dst]['type']
            if nt not in ALLOWED.get(nodes[cur]['type'],{}).get(pred,set()):
                blocked['unapproved_transition']+=1;continue
            if dst in used:blocked['cycle']+=1;continue
            edge=(cur,pred,dst,tuple(ids)); new=path+(edge,); ident=(pred,dst)
            if ident in seen:
                duplicates+=1
                if new not in seen[ident]:seen[ident].append(new)
                continue
            seen[ident]=[new]
            q.append((dst,new))
    return seen,dict(blocked),duplicates

def compare_claims(left,right):
    if left['subject']!=right['subject'] or left['predicate']!=right['predicate']:
        return 'different_subject_or_predicate'
    if left['scope']!=right['scope']:
        return 'different_stage_scope_or_period'
    if left['mode']!=right['mode']:
        return 'different_statement_status'
    if left['value']==right['value']:return 'same_value_not_conflict'
    if left['root']==right['root']:return 'possible_same_origin_conflict'
    if not left['independent'] or not right['independent']:return 'possible_conflict_independence_unverified'
    return 'independent_potential_conflict'
