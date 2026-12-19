"""Conservative corrections using only the excerpt that the model saw."""
import re


def matches(pattern, text):
    return re.search(pattern, text, re.IGNORECASE) is not None


def excerpt_summary(body):
    body=" ".join(body.split())
    return "Email excerpt: "+(body if len(body)<=270 else body[:267].rstrip()+"...")


def apply_obvious_signals(excerpt, result):
    body=excerpt["body"]
    subject=excerpt["subject"]
    full=subject+"\n"+body
    given_numbers=set(re.findall(r"\d+",full))
    shown_numbers=set(re.findall(r"\d+",result["summary"]))
    if shown_numbers-given_numbers:
        result=dict(result,summary=excerpt_summary(body or subject))
    no_action=matches(r"\b(?:no (?:action|payment) (?:is )?required|nothing else is required|no (?:order or )?payment is due)\b",body)
    promo=matches(r"\b(?:last chance|flash sale|clearance sale|advertisement|promo(?:tional)? code|save\s+\d+)\b",full)
    balance_zero=matches(r"\b(?:balance due is zero|zero balance|balance due[: ]+(?:[A-Z]{3}\s*)?0(?:\.00)?\b|paid in full|no balance due)\b",body)
    receipt=matches(r"\b(?:receipt|payment received|we received|paid in full)\b",full)
    urgent_account=matches(r"\b(?:unrecognized|unauthorized|suspicious)\b.{0,50}\b(?:payment|transaction|login|card)\b",body)
    prior_payment_problem=matches(r"\b(?:reversed|outstanding|failed|overdue|disputed|not (?:yet )?paid|balance remains)\b",body)
    action=matches(r"(?:^|[.!?]\s+)(?:please\s+)?(?:submit|confirm|reply|complete|pay|verify|send)\s+\S|\b(?:action|payment) is required\b",body)
    deadline=matches(r"\b(?:by|due)\s+(?:tomorrow|today|tonight|noon|midnight|(?:mon|tues|wednes|thurs|fri|satur|sun)day|\d+)",body)
    consequence=matches(r"\b(?:suspend(?:ed|s|ing)?|released|interrupt(?:ion|ed)?|cancell?ed|expire|disconnected)\b",body)
    billing=matches(r"\b(?:invoice|bill|payment)\b",full)
    if promo and no_action and not (urgent_account or prior_payment_problem or (action and consequence)):
        return dict(result,category="Other",importance=1,summary=excerpt_summary(body))
    if receipt and balance_zero and no_action and not (urgent_account or prior_payment_problem or (action and deadline)):
        return dict(result,category="Finance",importance=2)
    normal_notice=matches(r"\b(?:completed|resumed|announced)\b",body)
    if no_action and normal_notice and not (urgent_account or prior_payment_problem or (action and consequence)):
        return dict(result,category="Updates",importance=min(result["importance"],2))
    verify_account=matches(r"\b(?:contact your bank|verify (?:the|this|your) transaction|freeze (?:your|the) card)\b",body)
    today=matches(r"\b(?:today|immediately|right now)\b",body)
    if urgent_account and verify_account and today and not (no_action or promo):
        return dict(result,category="Finance",importance=max(4,result["importance"]),summary=excerpt_summary(body))
    if not no_action and not promo and action and deadline and consequence:
        category="Finance" if billing else result["category"]
        return dict(result,category=category,importance=max(4,result["importance"]),summary=excerpt_summary(body))
    return result
