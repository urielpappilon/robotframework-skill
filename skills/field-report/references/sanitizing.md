# Field report — sanitizing

> Load before a report is "done". This is a hard gate, not a suggestion: a report
> that names its source project must never be submitted. Generic lessons are
> shippable; attribution is not.

## Strip or generalize

- Organization / client / employer names.
- Product / platform names and domain specifics (what the system *is*).
- Repository paths and URLs.
- Personal names and email addresses.
- Distinctive scale or metrics — exact test counts, bespoke timeout values, anything
  that fingerprints the suite. Replace with an anonymized ratio ("~half the suite").
- Internal conventions that fingerprint the project — custom tag slugs, naming schemes.
  Keep the *pattern*; drop the project-specific naming.
- Internal document paths and ticket IDs.

## Keep

- The generic lesson or failure mode.
- References to the *public* skill's own rules.
- Anonymized ratios in place of identifying exact numbers.
- The suggested fix.

## The stranger test

Re-read the whole draft and ask: *could a reader name the project, employer, or product
from this?* If yes, it is not done.

A finding that cannot be sanitized without losing its meaning is **dropped**, never
shipped in identifying form.

## Worked example

**Before (do not submit):**
> On Acme Retail's "Northstar" order-management platform (repo `acme/northstar-qa`,
> ~750 tests), the `id=`-first locator rule collided with our framework-generated ids;
> our `INGEST=25m` warehouse-load timeout has no equivalent in the skill.

**After (sanitized, submit this):**
> On a data-heavy web platform (~mid-size suite), the `id=`-first locator rule collided
> with framework-generated, render-unstable ids. The suite also needed a long-running
> async/ETL timeout category the skill's named-timeout set lacks.
