# Leave out the whole row when any field is invalid

A row with any Field Error is excluded from every production figure, even when only its temperature is wrong. Using its valid fields would keep slightly more data, but each metric would then cover a different set of records. Every excluded row is listed with all of its errors.

## Consequences

- One row can have several errors but counts once towards the Error Rate, which therefore never exceeds 100%.
- Values are trimmed but never corrected: `completed` is an unknown status, not a guess at `Completed`.
- An Unusable File fails once with a clear error instead of reporting every row.
