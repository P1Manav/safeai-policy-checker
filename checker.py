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

HIGH_OVERLAP = 0.75
SOME_OVERLAP = 0.50

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "i", "in", "is", "it", "my", "of", "on", "or", "our", "the",
    "their", "to", "we", "will", "with", "you", "your",
}
HARD_UNITS = {
    "day", "days", "week", "weeks", "month", "months", "year", "years",
    "hour", "hours", "percent", "usd", "dollar", "dollars",
}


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
        claim_words = content_words(claim)
        ranked = []
        for sentence in references:
            evidence_words = content_words(sentence)
            overlap = len(claim_words & evidence_words) / len(claim_words) if claim_words else 0.0
            jaccard = len(claim_words & evidence_words) / len(claim_words | evidence_words) if claim_words | evidence_words else 0.0
            ranked.append((overlap, jaccard, sentence))
        overlap, _, evidence = max(ranked, key=lambda item: item[:2])
        missing_facts = hard_facts(claim) - hard_facts(evidence)
        if overlap >= HIGH_OVERLAP and not missing_facts:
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
    args = parser.parse_args()
    if args.demo:
        policy = (Path(__file__).parent / "examples" / "policy.txt").read_text(encoding="utf-8")
        for path in sorted((Path(__file__).parent / "examples").glob("answer_*.txt")):
            print(f"\n=== {path.name} ===")
            print(report(check_answer(policy, path.read_text(encoding="utf-8"))))
        return
    if not args.reference or not args.answer:
        parser.error("--reference and --answer are required unless --demo is used")
    results = check_answer(args.reference.read_text(encoding="utf-8"), args.answer.read_text(encoding="utf-8"))
    print(json.dumps([asdict(result) for result in results], indent=2) if args.json else report(results))


if __name__ == "__main__":
    main()
