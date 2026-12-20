"""Draft-only research evidence utilities. No network or moderation writes.

Policy (Mike, Nov 16 2026 9:00 PM Pacific): Worth a Second Look and Possible
Mooners stay draft-only and are not buy ideas until the data shows an edge.
Gates in classify() / tg.py / research_publish.py stay in place; this note
does not change thresholds or auto-publish anything in those sections.
"""
import json
import re
import uuid
import liquidity_check as LC
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

CORE = ('identity', 'controls', 'transfers', 'liquidity', 'concentration', 'promotion')

def resolve_mint(symbol, candidates):
    """Never resolve a ticker collision by market volume."""
    hits = {x['mint'] for x in candidates if x.get('chain') == 'solana'
            and x.get('symbol', '').lstrip('$').casefold() == symbol.lstrip('$').casefold()}
    if len(hits) != 1:
        raise ValueError('Mint ambiguous or absent; require exact chain+mint evidence')
    return hits.pop()

def qualification(record):
    """Eligibility for further research, never endorsement or forecast."""
    reasons = []
    if record.get('chain') != 'solana' or not re.fullmatch(r'[1-9A-HJ-NP-Za-km-z]{32,44}', record.get('mint', '')):
        reasons.append('exact Solana identity missing')
    if record.get('identity_verified') is not True:
        reasons.append('identity not verified')
    fdv = record.get('fdv_usd')
    if not isinstance(fdv, (int, float)) or isinstance(fdv, bool) or not 0 < fdv <= 10_000_000:
        reasons.append('outside proposed $10m FDV cohort or unknown')
    if record.get('unknowns') or record.get('critical_risks'):
        reasons.append('unknowns or critical risks unresolved')
    checks = record.get('checks') or {}
    for key in CORE:
        c = checks.get(key) or {}
        if not (c.get('assessed') is True and c.get('fresh') is True and c.get('reliable') is True
                and c.get('sources') and c.get('observed_at')):
            reasons.append(key + ' evidence incomplete')
    return {'eligible_for_research': not reasons, 'reasons': reasons,
            'label': 'Research eligibility only; not safety approval or return prediction'}

def save_snapshot(root, evidence, draft):
    now = datetime.now(ZoneInfo('America/Dawson_Creek'))
    directory = Path(root) / now.strftime('%Y-%m-%d') / (now.strftime('%H%M%S-%f%z') + '-' + uuid.uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    jp, tp = directory / 'evidence.json', directory / 'draft.txt'
    with jp.open('x') as f:
        json.dump(evidence, f, indent=2, ensure_ascii=False)
    with tp.open('x') as f:
        f.write(draft + '\n')
    return str(jp), str(tp)

def append_result(root, record):
    """Immutable local result/correction records for EVERY shortlisted candidate."""
    if not all(record.get(k) for k in ('chain', 'mint', 'shortlisted_at', 'event_type', 'observed_at')):
        raise ValueError('Result identity, original shortlist time and event time required')
    if record['event_type'] not in ('shortlisted', 'followup_24h', 'followup_7d', 'correction', 'unavailable'):
        raise ValueError('Unsupported result event')
    return save_snapshot(Path(root) / 'results_corrections', record,
                         record.get('summary', 'Research record; not a return claim'))

DIMENSIONS = {
    'observed_extraction_risk': ('attributable_selling', 'unlocks', 'liquidity_removability', 'exit_depth', 'adjusted_concentration'),
    'durable_demand_evidence': ('returning_buyers', 'holder_retention', 'post_promotion_demand'),
}

def evaluation_schema(chain, mint, observed_at):
    """Unknown by default; no fetchers or prediction implied."""
    return {'chain': chain, 'mint': mint, 'observed_at': observed_at,
            'dimensions': {d: {k: {'state': 'unknown', 'value': None, 'sources': [], 'observed_at': None,
                                  'limitation': 'Fetcher/evidence not supplied'} for k in keys} for d, keys in DIMENSIONS.items()},
            'exit_assumptions': {'trade_sizes_usd': [], 'route': None, 'quote_time': None, 'fees': None, 'slippage': None,
                                 'simulation_only': True, 'limitation': 'Pool liquidity is not executable exit depth'},
            'changes': [], 'comparison_cohort': {'matched_mints': [], 'chain': chain, 'age_band': None,
                    'size_band': None, 'liquidity_band': None, 'timestamp': observed_at, 'selection_rule': None},
            'outcomes': {'24h': None, '7d': None, 'max_drawdown': None, 'liquidity_loss': None,
                         'transaction_costs': None, 'slippage_assumptions': None, 'missing_or_delisted': None}}

def dimension_status(evaluation):
    result = {}
    for dim, keys in DIMENSIONS.items():
        metrics = evaluation.get('dimensions', {}).get(dim, {})
        complete = all(metrics.get(k, {}).get('state') == 'observed'
                       and metrics[k].get('sources') and metrics[k].get('observed_at') for k in keys)
        result[dim] = 'evidence supplied; interpret with limitations' if complete else 'insufficient evidence'
    return result

# Versioned draft-only selection. Scores measure supplied evidence, NOT upside/safety.
WATCHLIST_VERSION = 'tiered-v1'
QUALITY_FLOOR = 50
HARD_SIGNALS = ('honeypot', 'cannot_sell', 'cant_sell', 'creator_dumping',
                'linked_wallet_dumping', 'extreme_concentration', 'liquidity_pull',
                'serious_security_risk', 'scam_evidence', 'heavy_red_flags')

# ---- Promotion-only gate (Nov 15 2026, Mike approved "fix the Second Look evaluator") ----
# Promotion (X calls, "Nx on my call", TG shills, KOL posts) is a LEAD, never evidence. Pool liquidity, pair age and
# null authorities are not demand either (a creator can seed them). Only these components count as organic evidence.
ORGANIC_COMPONENTS = ('two_sided_activity', 'holder_breadth', 'durable_demand')
PROMO_ONLY_FLAG = 'Promotion-only evidence: no two-sided trading, holder breadth or durable demand observed; not scored up'
PROMO_TERMS = ('call', 'calls', 'caller', 'callers', 'shill', 'promot', 'kol', 'x post', 'x posts', 'tweet', 'mention',
               'telegram', ' tg', 'tg ', 'on my call', 'gain claim', 'x accounts', 'influencer', 'raid', 'hype', 'trending')
ORGANIC_TERMS = ('buy', 'sell', 'trading', 'trade', 'volume', 'holder', 'retention', 'returning', 'liquidity', 'organic',
                 'wallet', 'distribution', 'pool', 'chart', 'demand', 'transactions', 'txns')
PROMO_BASIS = {'promotion', 'social', 'calls', 'x_posts', 'kol', 'telegram', 'caller', 'callers'}

def organic_evidence_points(components):
    return sum(max(0, (components or {}).get(k) or 0) for k in ORGANIC_COMPONENTS)

def promotion_only_text(text):
    """True when a reviewer's 'why interesting' cites promotion and nothing non-promotional."""
    t = ' ' + str(text or '').lower() + ' '
    if not t.strip():
        return False
    has_promo = any(w in t for w in PROMO_TERMS)
    has_organic = any(w in t for w in ORGANIC_TERMS)
    return has_promo and not has_organic

def promotion_only_evidence(assessment, review=None):
    """(bool, reason). Any one test is enough to exclude a token from Worth a Second Look / Possible Mooners."""
    review = review or {}
    sl = review.get('second_look') or {}
    basis = sl.get('evidence_basis') or review.get('evidence_basis')
    if basis:
        b = {str(x).lower() for x in (basis if isinstance(basis, (list, tuple, set)) else [basis])}
        if b and b <= PROMO_BASIS:
            return True, 'reviewer evidence_basis is promotion only: ' + ', '.join(sorted(b))
    if assessment.get('promotion_only_evidence') is True:
        return True, PROMO_ONLY_FLAG
    comps = assessment.get('components')
    if comps is not None and organic_evidence_points(comps) == 0:
        return True, PROMO_ONLY_FLAG
    if sl and promotion_only_text(sl.get('why_interesting')):
        return True, 'why_interesting cites promotion only (no trading, holder, liquidity or demand fact)'
    return False, None

def watchlist_score(record):
    """Unknown is not bad; known serious risk always overrides every score."""
    import math
    def num(v):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 else None
    m = record.get('market') or {}
    raw = (record.get('sources', {}).get('security') or {}).get('data') or {}
    facts = record.get('security_facts') or {}
    blocks, flags = [], []
    for flag in record.get('flags') or []:
        if isinstance(flag, dict):
            text = str(flag.get('description') or flag.get('name') or flag)
            if flag.get('hard_block') or str(flag.get('severity', flag.get('level', ''))).lower() in ('heavy','serious','danger','critical','high','severe'):
                blocks.append(text)
            else: flags.append(text)
        else:
            text = str(flag)
            if any(term in text.lower() for term in ('heavy red flag', 'serious unresolved security', 'confirmed scam', 'confirmed honeypot')):
                blocks.append(text)
            else: flags.append(text)
    flags.append('Social promotion is not verified organic demand; promotional gain claims are unverified')
    unchecked = ['Independent control verification', 'Adjusted holder concentration',
                 'Creator/linked-wallet selling', 'Executable sell depth/slippage',
                 'Returning buyers/retention', 'Demand after promotion']
    mint = record.get('mint', '')
    if record.get('chain') != 'solana' or not re.fullmatch(r'[1-9A-HJ-NP-Za-km-z]{32,44}', mint):
        blocks.append('exact Solana identity missing')
    for key in HARD_SIGNALS:
        if record.get(key) is True or raw.get(key) is True:
            blocks.append(key)
    blocks.extend(str(x) for x in record.get('critical_risks', []) if x)
    # A provider identity mismatch must not silently clear existing risk evidence.
    if raw and raw.get('mint') != mint:
        blocks.append('security report identity mismatch unresolved')
        raw = {}
    if raw.get('rugged') is True:
        blocks.append('provider reports rugged token')
    for key in ('mintAuthority', 'freezeAuthority'):
        value = raw.get(key, (facts.get('facts', {}).get(key) or {}).get('value'))
        if value:
            blocks.append(key + ' live')
        elif key not in raw and (facts.get('facts', {}).get(key) or {}).get('state') != 'reported_null':
            unchecked.append(key)
    risks = raw.get('risks') if 'risks' in raw else facts.get('reported_risks')
    if risks is None:
        unchecked.append('Provider security risks')
    for risk in risks or []:
        text = ' '.join(str(risk.get(k) or '') for k in ('name', 'value', 'description'))
        # Serious warnings are blocks even if conflicting/stale: reconcile first.
        heavy = any(w in text.lower() for w in ('honeypot', 'cannot sell', "can't sell", 'rug',
                    'concentration', 'high ownership', 'single holder', 'mint authority',
                    'freeze authority', 'liquidity pull', 'dumping', 'scam'))
        if str(risk.get('level', '')).lower() in ('danger', 'critical', 'high', 'severe') or heavy:
            blocks.append('unresolved security report: ' + text)
        else:
            flags.append('Provider warning: ' + text)
    # Relevant base/quote controls in the observed pool, never LP mint authority.
    pools = raw.get('markets') or []
    pool = next((p for p in pools if p.get('pubkey') == m.get('pool')), None)
    if pool:
        for side in ('A', 'B'):
            for key in ('mintAuthority', 'freezeAuthority'):
                if (pool.get('mint'+side+'Account') or {}).get(key):
                    blocks.append('observed pool mint'+side+' '+key+' live')
    else:
        unchecked.append('Observed pool controls/LP reconciliation')
    fdv = num(m.get('fdv_usd'))
    if fdv is None:
        unchecked.append('FDV')
    elif not 0 < fdv <= 10_000_000:
        blocks.append('outside $10m research cohort')
    score, components = 0, {}
    # Liquidity sanity check (Nov 10 2026): cross-check DexScreener vs RugCheck; always use the lower, conservative
    # figure; no RugCheck number => liquidity_unverified and no liquidity credit (fail-safe).
    rp = m.get('raw_pair') or {}
    lc = LC.assess(m.get('liquidity_usd'), raw or None, (rp.get('quoteToken') or {}).get('address'),
                   m.get('pool') or rp.get('pairAddress'), (rp.get('quoteToken') or {}).get('symbol'))
    liq = num(lc['effective_liquidity_usd'])
    if lc['status'] == LC.MISMATCH:
        blocks.append(LC.MISMATCH + ': ' + '; '.join(lc['reasons']))
    elif lc['status'] == LC.UNVERIFIED:
        unchecked.append('Pool liquidity (' + LC.UNVERIFIED + ': ' + '; '.join(lc['reasons']) + ')')
        flags.append(LC.UNVERIFIED + ': pool liquidity is not counted as adequate')
    components['pool_liquidity'] = 35 if liq is not None and liq >= 50000 else 25 if liq is not None and liq >= 25000 else 15 if liq is not None and liq >= 10000 else 0
    if liq is None:
        if lc['status'] != LC.UNVERIFIED: unchecked.append('Pool liquidity')
    elif liq < 25000: flags.append('Thin observed pool liquidity (not executable depth)')
    tx = (m.get('txns') or {}).get('h1') or {}
    buys, sells = num(tx.get('buys')), num(tx.get('sells'))
    active = buys is not None and sells is not None and buys > 0 and sells > 0
    components['two_sided_activity'] = 25 if active and buys+sells >= 50 else 15 if active and buys+sells >= 10 else 0
    if buys is None or sells is None: unchecked.append('Recent two-sided activity')
    elif not active: flags.append('No recent two-sided trading observed')
    age = num(m.get('pair_age_hours'))
    components['history'] = 10 if age is not None and age >= 6 else 5 if age is not None and age >= 1 else 0
    if age is None: unchecked.append('Pair age/history')
    elif age < 24: flags.append('Young pair; limited history (pair age is not mint age)')
    holders = num(raw.get('totalHolders'))
    components['holder_breadth'] = 10 if holders is not None and holders >= 500 else 5 if holders is not None and holders >= 100 else 0
    if not holders: unchecked.append('Holder breadth (absent/zero provider count)')
    elif holders < 500: flags.append('Limited reported holder breadth')
    demand = (record.get('checks') or {}).get('durable_demand') or {}
    components['durable_demand'] = 10 if (demand.get('assessed') is True and demand.get('fresh') is True and demand.get('reliable') is True and demand.get('sources') and demand.get('observed_at')) else 0
    components['reported_controls'] = 10 if raw and all(k in raw and raw[k] is None for k in ('mintAuthority','freezeAuthority')) else 0
    # Unknowns receive no evidence points, rather than a fake clean pass.
    components['soft_warning_penalty'] = -min(15, 5*len([f for f in flags if f.startswith('Provider warning:')]))
    score = max(0, sum(components.values()))
    promo_only = organic_evidence_points(components) == 0
    if promo_only:
        flags.append(PROMO_ONLY_FLAG)
    return {'chain':record.get('chain'), 'mint':mint,
            'symbol':m.get('raw_pair', {}).get('baseToken', {}).get('symbol', mint),
            'score':score, 'components':components, 'hard_blocks':sorted(set(blocks)),
            'flags':flags, 'unchecked':sorted(set(unchecked + list(record.get('unknowns') or []))),
            'liquidity_check':lc,
            # Nov 15 2026 (Mike approved): promotion is never evidence. A token with zero non-promotional
            # demand evidence keeps its score number (scores are never edited) but cannot clear the floor.
            'promotion_only_evidence':promo_only,
            'eligible':not blocks, 'meets_floor':score >= QUALITY_FLOOR and not promo_only}

def ranked_watchlist(records):
    """Only socially discovered candidates compete; controls remain tracked, not promoted."""
    scored = [watchlist_score(r) for r in records if r.get('role') == 'candidate']
    eligible = [r for r in scored if r['eligible']]
    ranked = sorted((r for r in eligible if r['meets_floor']), key=lambda r:(-r['score'], r['mint']))[:10]
    selected = {r['mint'] for r in ranked}
    for r in scored: r['watchlisted'] = r['mint'] in selected
    return {'version':WATCHLIST_VERSION, 'quality_floor':QUALITY_FLOOR, 'draft_only':True,
            'candidate_count':len(scored), 'total_records_scanned':len(records),
            'eligible_count':len(eligible), 'ranked_count':len(ranked), 'ranked':ranked,
            'assessments':scored, 'empty_reason':None if ranked else 'No candidates cleared both the hard-risk gate and the evidence-quality floor.',
            'disclaimer':'Research watchlist only; unchecked is not safe. No stamp of approval, recommendation or return claim.'}

def format_watchlist(selection):
    lines = ['DRAFT ONLY — Possible Mooner watchlist',
             f"Ranked {selection['ranked_count']} of {selection['eligible_count']} eligible tokens scanned",
             f"{selection['candidate_count']} social candidates / {selection['total_records_scanned']} total tokens including controls; evidence floor {selection['quality_floor']}/100."]
    if selection.get('retrospective'): lines.append('RETROSPECTIVE RE-SCORE — not calls made at the original baseline.')
    if selection['empty_reason']: lines.append(selection['empty_reason'])
    for i, r in enumerate(selection['ranked'], 1):
        lines += [f"{i}. {r['symbol']} — evidence {r['score']}/100 — Solana {r['mint']}",
                  'Flags: ' + ('; '.join(r['flags']) or 'No additional soft flags recorded; not proof of safety'),
                  'Unchecked: ' + '; '.join(r['unchecked']),
                  'Source: https://dexscreener.com/solana/' + r['mint'],
                  'Security: https://api.rugcheck.xyz/v1/tokens/' + r['mint'] + '/report']
    lines.append(selection['disclaimer'])
    return '\n'.join(lines)+'\n'

# ---- Three-section classification (separate, append-only; never edits scores/rankings) ----
CLASSIFICATION_VERSION = 'three-section-v1'
SECTIONS = ('red_flags', 'second_look', 'possible_mooner', 'not_listed')
SECOND_LOOK_FIELDS = ('why_interesting', 'specific_concern', 'missing_evidence', 'next_checks')

def venue_from_record(obj):
    """Return a normalized pool venue from an assessment or decision, or None.

    Looks at dx_dex / dex / venue / launch_venue, including a few nested
    market/pool dicts. Does not open the database.
    """
    if not isinstance(obj, dict):
        return None
    try:
        import venue_warning as VW
        norm = VW.normalize_venue
    except Exception:
        def norm(v):
            return str(v).strip() or None if v is not None else None
    for k in ('dx_dex', 'dex', 'venue', 'launch_venue'):
        v = obj.get(k)
        if v:
            got = norm(v)
            if got:
                return got
    for nest in ('market', 'pool', 'pair', 'token', 'facts', 'liquidity_check'):
        sub = obj.get(nest)
        if not isinstance(sub, dict):
            continue
        for k in ('dx_dex', 'dex', 'venue', 'launch_venue'):
            v = sub.get(k)
            if v:
                got = norm(v)
                if got:
                    return got
    return None


def attach_pool_venue(decision, assessment=None, *, venue=None, con=None, lookup=True):
    """Set dx_dex and venue on a classification row. Mutates and returns it.

    Priority: explicit venue, then the decision, then the assessment, then
    (if lookup=True) venue_warning.venue_for_mint against state.db. Existing
    fields are not overwritten when already set.
    """
    decision = decision or {}
    got = venue or venue_from_record(decision) or venue_from_record(assessment)
    if not got and lookup:
        mint = decision.get('mint') or (assessment or {}).get('mint')
        try:
            import venue_warning as VW
            got = VW.venue_for_mint(mint, con=con)
        except Exception:
            got = None
    if got:
        if not decision.get('dx_dex'):
            decision['dx_dex'] = got
        if not decision.get('venue'):
            decision['venue'] = got
    return decision


def classify(assessment, review=None):
    """Research section for one watchlist_score() assessment.
    Hard blocks (scam/heavy/serious unresolved) -> red_flags triage only, never a candidate section.
    review: explicit human notes {'serious_unresolved': bool, 'second_look': {fields}, 'cleared_for_mooner': bool}.
    No quotas; uncertainty alone is not wrongdoing, and nothing downgrades a serious risk into second_look."""
    review = review or {}
    base = {'version': CLASSIFICATION_VERSION, 'chain': assessment.get('chain', 'solana'),
            'mint': assessment['mint'], 'symbol': assessment.get('symbol'),
            'original_score': assessment.get('score'), 'draft_only': True}
    # RF-a: copy pool venue onto every classification row when the
    # assessment already has it (no database lookup here).
    attach_pool_venue(base, assessment, lookup=False)
    lcheck = assessment.get('liquidity_check')
    if lcheck and lcheck.get('status') in (LC.MISMATCH, LC.UNVERIFIED):
        base['liquidity_check'] = lcheck
    if assessment.get('hard_blocks') or review.get('serious_unresolved'):
        return dict(base, section='red_flags', reasons=list(assessment.get('hard_blocks') or []) + (['reviewer: serious unresolved'] if review.get('serious_unresolved') else []),
                    note='Private triage/rejected tracking; excluded from Worth a Second Look and Possible Mooner')
    if 'serious_unresolved' not in review:
        return dict(base, section='not_listed', reasons=['Existing warnings not yet reviewed for seriousness'])
    sl = review.get('second_look') or {}
    promo_only, promo_reason = promotion_only_evidence(assessment, review)
    if promo_only and (sl or review.get('cleared_for_mooner') is True):
        return dict(base, section='not_listed', promotion_only_evidence=True,
                    reasons=['promotion-only evidence, excluded from Worth a Second Look and Possible Mooner: ' + promo_reason])
    if review.get('cleared_for_mooner') is True and assessment.get('watchlisted') and not sl:
        return dict(base, section='possible_mooner', reasons=['Passed hard-risk gate, evidence floor and review'])
    if sl:
        missing = [f for f in SECOND_LOOK_FIELDS if not sl.get(f)]
        if missing or not assessment.get('eligible'):
            return dict(base, section='not_listed', reasons=['second_look entry incomplete: ' + ', '.join(missing or ['not eligible'])])
        return dict(base, section='second_look', entry={f: sl[f] for f in SECOND_LOOK_FIELDS},
                    reasons=['Research only: interesting activity with non-serious unresolved questions'])
    return dict(base, section='not_listed', reasons=['No section criteria met'])

def append_classification(path, decision, decided_at, *, lookup_venue=False, con=None):
    """Append-only JSONL decision log, separate from immutable baselines/selections.

    lookup_venue: if True, fill dx_dex/venue from state.db when missing.
    Default False so existing tests and offline appends stay side-effect free.
    classify_run scripts should call attach_pool_venue(..., lookup=True)
    before appending, or pass lookup_venue=True.
    """
    if decision.get('section') not in SECTIONS: raise ValueError('bad section')
    row = dict(decision, decided_at=decided_at)
    attach_pool_venue(row, lookup=lookup_venue, con=con)
    with open(path, 'a') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')

def format_second_look(decisions):
    rows = [d for d in decisions if d['section'] == 'second_look']
    lines = ['DRAFT ONLY — Worth a Second Look (research only, not a recommendation)']
    if not rows: lines.append('No entries this run.')
    for d in rows:
        e = d['entry']
        lines += [f"• {d.get('symbol') or '?'} — Solana {d['mint']}",
                  'Why interesting: ' + e['why_interesting'], 'Concern: ' + e['specific_concern'],
                  'Missing evidence: ' + e['missing_evidence'], 'Next checks: ' + e['next_checks']]
    lines.append('Scores measure available evidence, not odds or returns. Verify the exact mint. No guarantees.')
    return '\n'.join(lines) + '\n'

def format_red_flags(decisions, scanned_at_label=None):
    """Draft/group formatter for red_flags rows. Uses research_publish disclaimer rules."""
    import research_publish as RP
    rows = [d for d in decisions if d.get('section') == 'red_flags']
    if not rows:
        return 'DRAFT ONLY — Red Flags\nNo entries this run.\n'
    body = RP.format_red_flags_post(rows, scanned_at_label=scanned_at_label)
    return 'DRAFT ONLY — pending research_publish.red_flags_auto\n' + body
