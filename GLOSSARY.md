# Manufacturing Data Intelligence

Turns raw production-line records into trustworthy production figures, and shows which records could not be trusted and why.

## Language

### Production

**Cycle Event**:
One validated record of what a machine did in one cycle: which product, how long, with what outcome.
_Avoid_: Row, reading, log entry

**Machine**:
A piece of production equipment that runs cycles and makes parts of one or more products.
_Avoid_: Station, device, asset

**Product**:
A type of part a machine can make, identified by its product ID.
_Avoid_: Item, SKU, article

**Production Status**:
The outcome of a cycle: Completed, Rejected or Downtime.
_Avoid_: State, result

**Downtime**:
A cycle in which the machine made no part.
_Avoid_: Idle, stoppage

**Total Parts**:
All parts made, good or defective. Every cycle that is not Downtime makes exactly one part.
_Avoid_: Produced parts, output

**Good Part**:
A part from a Completed cycle with zero defects.
_Avoid_: OK part, passed part

**Defective Part**:
A part that is not good: its cycle was Rejected, or was Completed with at least one defect. It counts once, however many defects it has.
_Avoid_: Bad part, scrap, reject

**Total Defects**:
The sum of the defect counts of all valid records. One Defective Part can add several.
_Avoid_: Defective parts, failures

**Production Count**:
The number of Good Parts. Defective Parts are not production.
_Avoid_: Throughput, good production

**Average Cycle Time**:
The mean cycle time of all valid cycles that are not Downtime.
_Avoid_: Takt time, mean time

### Data quality

**Invalid Row**:
A source record with at least one Field Error. It is left out of every production figure.
_Avoid_: Bad record, rejected row

**Field Error**:
One reason a source record cannot be trusted, usually tied to a single field.
_Avoid_: Defect, issue

**Duplicate Record**:
A record with the same timestamp and machine as an earlier valid one. The first is kept.
_Avoid_: Repeat, copy

**Error Rate**:
Invalid Rows as a percentage of all source records. It measures data quality, not part quality.
_Avoid_: Defect rate, failure rate

**Unusable File**:
A source file that cannot be analyzed at all, because it is empty, unreadable or lacks required columns.
_Avoid_: Invalid file, bad upload

### Results

**Plant Snapshot**:
A picture of the plant's production as recorded in one source file: the counts for every Machine and Product, together with the file's Invalid Rows. It covers the period of the file's records, not the moment the file was analyzed.
_Avoid_: Report, dump, state

**Figure**:
A number worked out from the counts in a Plant Snapshot. A production figure, such as Total Parts, covers valid records only; a data quality figure, such as Error Rate, also covers Invalid Rows.
_Avoid_: Statistic, KPI, result

**Results Report**:
The figures derived from a Plant Snapshot for people to read.
_Avoid_: Snapshot, summary file

**Analysis**:
One Plant Snapshot kept under its own ID so that its figures can be looked up later.
_Avoid_: Job, session, upload
