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

Each sentence is a claim. The checker lowercases words, removes common words, lightly stems suffixes, then selects the policy sentence with the largest share of matching claim words (Jaccard breaks ties). `SUPPORTED` requires **100%** content-word overlap and exact matches for any numbers, units, durations, or currency tokens. `PARTIAL` starts at **50%** overlap; lower overlap is `UNSUPPORTED`. A hard-fact or negation conflict becomes `CONTRADICTED` at **75%** overlap. Less than **10%** overlap is `OFF_TOPIC`. Short greetings are ignored. With `--missing`, four explicitly selected policy sentences are checked for coverage at **75%**, with matching hard facts and negation. These thresholds are named constants in `checker.py`.

## Where it gets things wrong

I ran these claims against `examples/policy.txt` with `check_answer`. These are the actual returned results:

```text
ClaimResult(claim='You can send it back in a fortnight.', verdict='UNSUPPORTED', evidence='Our team sends return instructions within 2 business days.', reason='No reference sentence has enough matching content.')
ClaimResult(claim='Customers may request a return within two weeks of delivery.', verdict='CONTRADICTED', evidence='Customers may request a return within 14 days of delivery.', reason='The closest policy sentence conflicts on a hard fact or negation.')
ClaimResult(claim='Returned items must be unused and are not required to have original packaging.', verdict='PARTIAL', evidence='Returned items must be in their original packaging.', reason='Only part of the claim matches this sentence.')
```

| Claim | Actual verdict | Why that is wrong |
| --- | --- | --- |
| “You can send it back in a fortnight.” | `UNSUPPORTED` | It can mean a return within 14 days, but the words barely match. |
| “Customers may request a return within two weeks of delivery.” | `CONTRADICTED` | Two weeks equals 14 days; the checker compares literal unit and number tokens. |
| “Returned items must be unused and are not required to have original packaging.” | `PARTIAL` | The packaging condition conflicts with the policy, but the combined sentence dilutes the negation check. |

Evidence is a lexical match, not a citation guaranteed to be relevant.

## One thing I'd change

I would add a small number-and-unit normalizer, so “two weeks” can be compared with “14 days” before assigning a contradiction verdict. That directly addresses an observed false positive without adding a paid service.

## Where I stopped

The core and all four stretches are implemented. This remains a word-overlap prototype: it does not reliably understand paraphrases or split complex sentences into independent claims. The example policy and answers are original fictional content.
