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
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "i", "in", "is", "it", "my", "of", "on", "or", "our", "the",
    "their", "to", "we", "will", "with", "you", "your",
}
HARD_UNITS = {
    "day", "days", "week", "weeks", "month", "months", "year", "years",
    "hour", "hours", "percent", "usd", "dollar", "dollars",
}
NEGATIONS = {"not", "no", "never", "cannot", "can't", "non-refundable"}
FILLER = {"hello", "hi", "hey", "thank", "thanks", "please"}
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
    """Keep sentence-level claims; do not guess whether 'and' joins two claims."""
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if part.strip()]


def words(text: str) -> list[str]:
    return re.findall(r"\$\d+(?:\.\d+)?|\d+(?:\.\d+)?%?|[a-z]+(?:-[a-z]+)*", text.lower())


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


def content_words(text: str) -> set[str]:
    return {stem(w) for w in words(text) if w not in STOPWORDS}


def hard_facts(text: str) -> set[str]:
    return {w for w in words(text) if any(c.isdigit() for c in w) or w in HARD_UNITS}


def is_negative(text: str) -> bool:
    return bool(set(words(text)) & NEGATIONS)


def is_filler(text: str) -> bool:
    return bool(words(text)) and set(words(text)) <= FILLER | STOPWORDS


def find_missing_required(reference: str, answer: str) -> list[str]:
    """Return required policy sentences not closely covered by any answer claim."""
    available = set(split_sentences(reference))
    answer_claims = split_sentences(answer)
    missing = []
    for fact in REQUIRED_FACTS:
        if fact not in available:
            continue
        fact_words = content_words(fact)
        covered = any(
            len(fact_words & content_words(claim)) / len(fact_words) >= REQUIRED_COVERAGE
            and hard_facts(fact) <= hard_facts(claim)
            and is_negative(fact) == is_negative(claim)
            for claim in answer_claims
        )
        if not covered:
            missing.append(fact)
    return missing


def check_answer(reference: str, answer: str) -> list[ClaimResult]:
    """Classify each answer sentence against its closest reference sentence."""
    references = split_sentences(reference)
    claims = split_sentences(answer)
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
        if overlap >= CONTRADICTION_OVERLAP and (conflicting_facts or conflicting_negation):
            verdict = CONTRADICTED
            reason = "The closest policy sentence conflicts on a hard fact or negation."
        elif overlap < OFF_TOPIC_OVERLAP:
            verdict = OFF_TOPIC
            reason = "The claim has almost no content overlap with the policy."
        elif overlap >= HIGH_OVERLAP and not missing_facts:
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
