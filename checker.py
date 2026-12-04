"""Small, deterministic policy-grounding checker."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re


SUPPORTED = "SUPPORTED"
PARTIAL = "PARTIAL"
UNSUPPORTED = "UNSUPPORTED"
CONTRADICTED = "CONTRADICTED"
OFF_TOPIC = "OFF_TOPIC"

HIGH_OVERLAP = 1.00
SOME_OVERLAP = 0.50
OFF_TOPIC_OVERLAP = 0.10
CONTRADICTION_OVERLAP = 0.75
REQUIRED_COVERAGE = 0.75

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "for",
    "from", "i", "in", "is", "it", "my", "of", "on", "or", "our", "the",
    "their", "to", "we", "with", "you", "your",
}
HARD_UNITS = {
    "day", "days", "week", "weeks", "month", "months", "year", "years",
    "hour", "hours", "percent", "usd", "dollar", "dollars",
}
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20,
}
DURATION_UNITS = {"day", "days", "week", "weeks"}
NEGATIONS = {"not", "no", "never", "cannot", "can't", "non-refundable"}
STANCE_WORDS = {"not", "no", "never", "cannot", "can't",
                "must", "may", "should", "will", "can", "requir", "have", "has"}
FILLER = {"hello", "hi", "hey", "thank", "thanks", "please"}
AUXILIARY = re.compile(r"\b(?:am|are|is|was|were|be|can|cannot|can't|could|may|might|must|shall|should|will|would)\b", re.I)
CLAUSE_SEPARATOR = re.compile(r"\s*;\s*|\s+and\s+", re.I)
REQUIRED_FACTS = (
    "Customers may request a return within 14 days of delivery.",
    "Returned items must be unused.",
    "Final-sale items cannot be returned.",
    "Approved refunds are issued within 5 business days after inspection.",
)


@dataclass(frozen=True)
class ClaimResult:
    claim: str
    verdict: str
    evidence: str | None
    reason: str


def split_sentences(text: str) -> list[str]:
    """Split policy text into sentences without altering its claims."""
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if part.strip()]


def split_claims(text: str) -> list[str]:
    """Split joined clauses only when both have a recognizable predicate."""
    claims = []
    for sentence in split_sentences(text):
        body = sentence.rstrip(".!? ")
        for separator in CLAUSE_SEPARATOR.finditer(body):
            left, right = body[:separator.start()].strip(), body[separator.end():].strip()
            left_aux = AUXILIARY.search(left)
            right_aux = AUXILIARY.search(right)
            if (left_aux and not right_aux and separator.group().strip().lower() == "and"
                    and re.search(r"\bmust\s+be\b", left, re.I)
                    and right.lower().startswith("in ")):
                subject = left[:left_aux.start()].strip()
                right = f"{subject} must be {right}"
                right_aux = AUXILIARY.search(right)
            if not left_aux or not right_aux:
                continue
            if right_aux.start() == 0:
                subject = left[:left_aux.start()].strip()
                if not subject:
                    continue
                right = f"{subject} {right}"
            claims.extend(split_claims(left + "."))
            claims.extend(split_claims(right + "."))
            break
        else:
            claims.append(sentence)
    return claims


def words(text: str) -> list[str]:
    return re.findall(r"\$\d+(?:\.\d+)?|\d+(?:\.\d+)?%?|[a-z]+(?:['-][a-z]+)*", text.lower())


def stem(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ing") and len(word) > 5:
        return word[:-3]
    if word.endswith("ed") and len(word) > 4:
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def normalized_tokens(text: str) -> list[str]:
    """Normalize simple durations while keeping business time distinct."""
    tokens = words(text)
    normalized = []
    index = 0
    while index < len(tokens):
        raw = tokens[index]
        number = str(NUMBER_WORDS[raw]) if raw in NUMBER_WORDS else raw
        if number.isdigit():
            offset = 1
            business = index + 1 < len(tokens) and tokens[index + 1] == "business"
            if business:
                offset += 1
            unit_index = index + offset
            if unit_index < len(tokens) and tokens[unit_index] in DURATION_UNITS:
                unit = tokens[unit_index]
                if business and unit in {"week", "weeks"}:
                    normalized.append(f"duration:{number}:business_week")
                else:
                    days = int(number) * (7 if unit in {"week", "weeks"} else 1)
                    normalized.append(f"duration:{days}:{'business_day' if business else 'day'}")
                index = unit_index + 1
                continue
        normalized.append(number if raw in NUMBER_WORDS and index + 1 < len(tokens) and tokens[index + 1] in HARD_UNITS else raw)
        index += 1
    return normalized


def content_words(text: str) -> set[str]:
    return {stem(w) for w in normalized_tokens(text) if w not in STOPWORDS}


def topic_words(text: str) -> set[str]:
    return {"refundable" if word == "non-refundable" else word
            for word in content_words(text) - STANCE_WORDS}


def subject_words(text: str) -> set[str]:
    auxiliary = AUXILIARY.search(text)
    return content_words(text[:auxiliary.start()]) if auxiliary else set()


def hard_facts(text: str) -> set[str]:
    return {w for w in normalized_tokens(text) if any(c.isdigit() for c in w) or w in HARD_UNITS}


def time_relation(text: str) -> str | None:
    tokens = normalized_tokens(text)
    for first, second in zip(tokens, tokens[1:]):
        if first in {"within", "before", "after"} and second.startswith("duration:"):
            return first
    return None


def is_negative(text: str) -> bool:
    return bool(set(words(text)) & NEGATIONS)


def is_filler(text: str) -> bool:
    return bool(words(text)) and set(words(text)) <= FILLER | STOPWORDS


def find_missing_required(reference: str, answer: str) -> list[str]:
    """Return required policy sentences not closely covered by any answer claim."""
    available = set(split_sentences(reference))
    answer_claims = split_claims(answer)
    missing = []
    for fact in REQUIRED_FACTS:
        if fact not in available:
            continue
        fact_words = content_words(fact)
        covered = any(
            len(fact_words & content_words(claim)) / len(fact_words) >= REQUIRED_COVERAGE
            and hard_facts(fact) <= hard_facts(claim)
            and is_negative(fact) == is_negative(claim)
            and time_relation(fact) == time_relation(claim)
            for claim in answer_claims
        )
        if not covered:
            missing.append(fact)
    return missing


def check_answer(reference: str, answer: str) -> list[ClaimResult]:
    """Classify each answer sentence against its closest reference sentence."""
    references = split_sentences(reference)
    claims = split_claims(answer)
    if not claims:
        return []
    if not references:
        return [ClaimResult(c, UNSUPPORTED, None, "No reference sentence is available.") for c in claims]

    results = []
    for claim in claims:
        if is_filler(claim):
            continue
        claim_words = content_words(claim)
        ranked = []
        for sentence in references:
            evidence_words = content_words(sentence)
            overlap = len(claim_words & evidence_words) / len(claim_words) if claim_words else 0.0
            jaccard = len(claim_words & evidence_words) / len(claim_words | evidence_words) if claim_words | evidence_words else 0.0
            ranked.append((overlap, jaccard, sentence))
        overlap, _, evidence = max(ranked, key=lambda item: item[:2])
        missing_facts = hard_facts(claim) - hard_facts(evidence)
        conflicting_facts = bool(missing_facts and hard_facts(evidence))
        conflicting_negation = is_negative(claim) != is_negative(evidence)
        topic = topic_words(claim)
        subject = subject_words(claim)
        same_topic_and_subject = (
            bool(topic) and topic <= topic_words(evidence)
            and (not subject or subject <= subject_words(evidence))
        )
        claim_time, evidence_time = time_relation(claim), time_relation(evidence)
        time_topic = topic - {"within", "before", "after"}
        time_conflict = (
            (claim_time, evidence_time) in {("after", "within"), ("within", "after"),
                                            ("after", "before"), ("before", "after")}
            and bool(subject) and subject <= subject_words(evidence)
            and bool(time_topic) and time_topic <= topic_words(evidence) - {"within", "before", "after"}
            and hard_facts(claim) == hard_facts(evidence)
        )
        if overlap >= CONTRADICTION_OVERLAP and conflicting_facts:
            verdict = CONTRADICTED
            reason = "The closest policy sentence conflicts on a hard fact."
        elif same_topic_and_subject and conflicting_negation:
            verdict = CONTRADICTED
            reason = "The closest policy sentence conflicts on negation."
        elif time_conflict:
            verdict = CONTRADICTED
            reason = "The closest policy sentence conflicts on the time window."
        elif overlap < OFF_TOPIC_OVERLAP:
            verdict = OFF_TOPIC
            reason = "The claim has almost no content overlap with the policy."
        elif overlap >= HIGH_OVERLAP and not missing_facts and not conflicting_negation:
            verdict = SUPPORTED
            reason = "The reference sentence covers the claim and its hard facts."
        elif overlap >= SOME_OVERLAP:
            verdict = PARTIAL
            reason = "Some content matches, but details are missing or differ." if missing_facts else "Only part of the claim matches this sentence."
        else:
            verdict = UNSUPPORTED
            reason = "No reference sentence has enough matching content."
        results.append(ClaimResult(claim, verdict, evidence if overlap else None, reason))
    return results


def report(results: list[ClaimResult]) -> str:
    if not results:
        return "No claims found."
    lines = []
    for index, result in enumerate(results, 1):
        lines.extend([
            f"{index}. {result.verdict}: {result.claim}",
            f"   Evidence: {result.evidence or 'None'}",
            f"   Reason: {result.reason}",
        ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--answer", type=Path)
    parser.add_argument("--json", action="store_true", help="Print results as JSON")
    parser.add_argument("--demo", action="store_true", help="Run all bundled answers")
    parser.add_argument("--missing", action="store_true", help="Show omitted required facts")
    args = parser.parse_args()
    if args.demo:
        policy = (Path(__file__).parent / "examples" / "policy.txt").read_text(encoding="utf-8")
        cases = []
        for path in sorted((Path(__file__).parent / "examples").glob("answer_*.txt")):
            answer = path.read_text(encoding="utf-8")
            results = check_answer(policy, answer)
            if args.json:
                case = {"name": path.name, "claims": [asdict(result) for result in results]}
                if args.missing:
                    case["missing_required"] = find_missing_required(policy, answer)
                cases.append(case)
                continue
            print(f"\n=== {path.name} ===")
            print(report(results))
            if args.missing:
                print("Missing required facts: " + "; ".join(find_missing_required(policy, answer)))
        if args.json:
            print(json.dumps(cases, indent=2))
        return
    if not args.reference or not args.answer:
        parser.error("--reference and --answer are required unless --demo is used")
    reference = args.reference.read_text(encoding="utf-8")
    answer = args.answer.read_text(encoding="utf-8")
    results = check_answer(reference, answer)
    missing = find_missing_required(reference, answer) if args.missing else None
    payload = {"claims": [asdict(result) for result in results], "missing_required": missing} if args.missing else [asdict(result) for result in results]
    print(json.dumps(payload, indent=2) if args.json else report(results))
    if args.missing and not args.json:
        print("Missing required facts: " + "; ".join(missing))


if __name__ == "__main__":
    main()
