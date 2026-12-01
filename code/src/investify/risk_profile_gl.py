"""Thirteen-item Grable-Lytton scoring, capacity constraints and risk allowance.

UI wording was reviewed on 15 November 2026 against the published items (SOURCE). It is a plain-language
paraphrase in the project's own words and keeps the published choices and weights. Local wording and the
confidence policy have not undergone population validation. Review: evidence/risk_wording_review_20261115.json.
"""
from dataclasses import asdict, dataclass
from math import fsum, nextafter
from investify.risk_profile import CAPACITY_OPTIONS, CAPACITY_WEIGHTS, tier_for_score

VERSION = 'grable-lytton-capacity-policy-v2'
SOURCE = 'https://static.arnaudsylvain.fr/2017/03/The-Grable-and-Lytton-risk-tolerance-scale-15-year-retrospective.pdf'
GL_ITEMS = (
    ('How would your closest friend describe you when it comes to taking risks?', ('Takes big gambles', 'Takes risks only after enough research', 'Generally cautious', 'Avoids risk whenever possible'), (4, 3, 2, 1)),
    ('On a TV game show, you can pick one of these options. Which do you take?', ('$1,000 cash, guaranteed', 'A 50% chance to win $5,000', 'A 25% chance to win $10,000', 'A 5% chance to win $100,000'), (1, 2, 3, 4)),
    ('Three weeks before a once-in-a-lifetime holiday you saved for, you lose your job. What do you do?', ('Cancel the holiday', 'Take a much cheaper holiday instead', 'Go as planned to prepare for job-hunting', 'Extend it: maybe your last luxury trip'), (1, 2, 3, 4)),
    ('You are suddenly given $20,000 to invest. Where would you put it?', ('Bank savings or insured deposits', 'Safe, top-rated bonds or bond funds', 'Company shares or stock funds'), (1, 2, 3)),
    ('Based on your experience so far, how comfortable are you putting money into stocks or stock funds?', ('Not comfortable at all', 'Fairly comfortable', 'Very comfortable'), (1, 2, 3)),
    ("What do you think of first when you hear the word 'risk'?", ('Losing something', 'Not knowing what will happen', 'A chance to gain', 'A thrill or excitement'), (1, 2, 3, 4)),
    ('Your savings are mostly in safe government bonds. Experts expect gold and property to do better. What do you do?', ('Keep the bonds', 'Half to cash, half to gold or property', 'Put it all in gold or property', 'All in gold or property, plus a loan'), (1, 2, 3, 4)),
    ("Each choice shows an investment's best-case gain and worst-case loss. Which investment would you pick?", ('Best: gain $200; worst: lose nothing', 'Best: gain $800; worst: lose $200', 'Best: gain $2,600; worst: lose $800', 'Best: gain $4,800; worst: lose $2,400'), (1, 2, 3, 4)),
    ('You are given $1,000 on top of what you already own. Which of these do you choose?', ('Gain $500 for sure', '50% chance: gain $1,000 or nothing'), (1, 3)),
    ('You are given $2,000 on top of what you already own. Which of these do you choose?', ('Lose $500 for sure', '50% chance: lose $1,000 or nothing'), (1, 3)),
    ('You inherit $100,000, but must put all of it into one investment. Which do you choose?', ('Bank savings or a money-market fund', 'A fund mixing stocks and bonds', 'Shares in 15 different companies', 'Gold, silver, oil or other commodities'), (1, 2, 3, 4)),
    ('You must invest $20,000. Which mix of low-, medium- and high-risk investments appeals to you most?', ('60% low, 30% medium, 10% high risk', '30% low, 40% medium, 30% high risk', '10% low, 40% medium, 50% high risk'), (1, 2, 3)),
    ("How much would you put into a trusted geologist friend's gold mine: 20% chance of 50-100 times your money, otherwise nothing?", ('Nothing at all', "1 month's pay", "3 months' pay", "6 months' pay"), (1, 2, 3, 4)),
)


def tolerance_band(raw):
    if type(raw) is not int or not 13 <= raw <= 47:
        raise ValueError('Grable-Lytton total must be within 13..47')
    return ('Low' if raw <= 18 else 'Below average' if raw <= 22 else
            'Average' if raw <= 28 else 'Above average' if raw <= 32 else 'High')


@dataclass(frozen=True)
class InvestorProfile:
    capacity_raw: float
    capacity_score: float
    tolerance_raw: int
    tolerance_score: float
    tolerance_band: str
    capacity_tier: str
    tolerance_tier: str
    tier: str
    score: float
    binding_axis: str
    matched_caps: tuple
    version: str = VERSION

    def to_dict(self):
        return asdict(self)


def example_answers(level):
    if level not in (0, 1, 2):
        raise ValueError('Example level must be low, middle or high')
    return [min(range(len(weights)), key=lambda i: weights[i]) if level == 0 else
            max(range(len(weights)), key=lambda i: weights[i]) if level == 2 else
            min(range(len(weights)), key=lambda i: abs(weights[i] - 2))
            for _, _, weights in GL_ITEMS]


def score_profile(capacity, answers):
    if not isinstance(capacity, dict) or set(capacity) != set(CAPACITY_OPTIONS):
        raise ValueError('Answer all five capacity questions')
    values = {}
    for key, choices in CAPACITY_OPTIONS.items():
        if capacity[key] not in choices:
            raise ValueError('Invalid or unanswered capacity question: ' + key)
        values[key] = choices[capacity[key]]
    if not isinstance(answers, (list, tuple)) or len(answers) != len(GL_ITEMS):
        raise ValueError('Answer all thirteen tolerance questions')
    points = []
    for answer, (_, options, weights) in zip(answers, GL_ITEMS):
        if type(answer) is not int or not 0 <= answer < len(options):
            raise ValueError('Every tolerance answer must be an explicit valid choice')
        points.append(weights[answer])
    raw_capacity = fsum(values[k] * CAPACITY_WEIGHTS[k] for k in values)
    caps = []
    if capacity['buffer'] == 'None':
        caps.append('No emergency buffer')
    if capacity['horizon'] == 'Under 1 year':
        caps.append('Funds required within one year')
    if capacity['stability'] == 'Irregular or commission-based' and values['buffer'] <= .33:
        caps.append('Variable income and thin buffer')
    capacity_score = min(raw_capacity, nextafter(.4, 0)) if caps else raw_capacity
    raw_tolerance = sum(points)
    tolerance = (raw_tolerance - 13) / 34
    capacity_tier = tier_for_score(capacity_score)
    tolerance_tier = 'Conservative' if raw_tolerance <= 22 else 'Balanced' if raw_tolerance <= 28 else 'Aggressive'
    order = ('Conservative', 'Balanced', 'Aggressive')
    tier = min((capacity_tier, tolerance_tier), key=order.index)
    allowance = min(capacity_score, tolerance)
    axis = 'both' if capacity_score == tolerance else 'capacity' if capacity_score < tolerance else 'tolerance'
    return InvestorProfile(raw_capacity, capacity_score, raw_tolerance, tolerance,
                           tolerance_band(raw_tolerance), capacity_tier, tolerance_tier,
                           tier, allowance, axis, tuple(caps))


def apply_risk_policy(record, profile, *, eligible_model=True):
    """Profile controls abstention, never sentiment weight or market direction."""
    threshold = .80 - .30 * profile.score
    allowed = eligible_model and profile.score > 0 and record.confidence >= threshold
    if not eligible_model:
        action, reason = 'Observe', 'This archived calibration is a diagnosed failure; no directional suggestion is permitted.'
    elif record.decision == 'Hold':
        action, reason = 'Hold', 'The model itself identifies no directional action.'
    elif allowed:
        action, reason = record.decision, 'Model confidence meets this profile confidence requirement.'
    else:
        action, reason = 'Observe', 'Withhold a directional suggestion at this profile allowance/confidence.'
    return {'model_class': record.decision, 'model_probabilities': dict(record.probabilities),
            'profile_action': action, 'risk_allowance': profile.score,
            'minimum_confidence': threshold, 'model_confidence': record.confidence,
            'direction_reversal': False, 'reason': reason, 'profile': profile.to_dict(),
            'scope': 'Transparent project confidence policy; not a brokerage order or validated suitability rule.'}
