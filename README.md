# Policy answer checker

I built a small checker for answers about a fictional returns policy. It labels each answer sentence, shows the closest policy sentence, and explains the verdict; it uses only Python's standard library.

## Run

From the repository root with Python 3.10 or later:

```sh
python -m unittest && python checker.py --demo
```

For one answer:

```sh
python checker.py --reference examples/policy.txt --answer examples/answer_supported.txt
python checker.py --reference examples/policy.txt --answer examples/answer_supported.txt --json
python checker.py --reference examples/policy.txt --answer examples/answer_supported.txt --missing
python checker.py --demo --json --missing
```

## Method

The checker starts with answer sentences, then splits on “and” or semicolons when both sides have a recognizable predicate. It also handles “must be … and in …” and carries a shared subject into the second claim. It lowercases words, removes common words, lightly stems suffixes, and normalizes simple number-word day/week durations (so “two weeks” and “14 days” both become 14 calendar days). Business days stay separate. It selects the policy sentence with the largest share of matching claim words (Jaccard breaks ties). `SUPPORTED` requires **100%** content-word overlap and exact matches for remaining hard facts. `PARTIAL` starts at **50%** overlap; lower overlap is `UNSUPPORTED`. A conflicting number becomes `CONTRADICTED` at **75%** overlap; negation needs a matching subject and topic, and “after” versus “within” or “before” conflicts for the same duration. Less than **10%** overlap is `OFF_TOPIC`. Short greetings are ignored. With `--missing`, four selected policy sentences are checked for coverage at **75%**, with matching hard facts, negation, and time relation.

## Where it gets things wrong

I ran these claims against `examples/policy.txt` with `check_answer`. These are the actual returned results:

```text
ClaimResult(claim='You can send it back in a fortnight.', verdict='UNSUPPORTED', evidence='Our team sends return instructions within 2 business days.', reason='No reference sentence has enough matching content.')
ClaimResult(claim='Approved refunds are issued within five working days after inspection.', verdict='PARTIAL', evidence='Approved refunds are issued within 5 business days after inspection.', reason='Some content matches, but details are missing or differ.')
ClaimResult(claim='Refunds go back to the card you paid with.', verdict='UNSUPPORTED', evidence='Approved refunds go to the original payment method.', reason='No reference sentence has enough matching content.')
```

| Claim | Actual verdict | Why that is wrong |
| --- | --- | --- |
| “You can send it back in a fortnight.” | `UNSUPPORTED` | It can mean a return within 14 days, but the words barely match. |
| “Approved refunds are issued within five working days after inspection.” | `PARTIAL` | It uses “working” instead of “business,” which the checker does not recognize as equivalent. |
| “Refunds go back to the card you paid with.” | `UNSUPPORTED` | It paraphrases the original-payment-method rule without enough shared words. |

Evidence is a lexical match, not a citation guaranteed to be relevant.

## One thing I'd change

I would add a small set of policy-specific paraphrase equivalents, such as “card you paid with” for “original payment method.” The observed unsupported verdict above shows why lexical matching alone misses valid answers.

## Where I stopped

The core and all four stretches are implemented. This remains a word-overlap prototype: it does not reliably understand paraphrases or every complex sentence. Duration normalization handles simple whole-number days and weeks, not every phrasing or calendar unit. The example policy and answers are original fictional content.
