The model follows Domain-Driven Design: the classes use the same words as the people who read the figures.

![Class diagram: a Plant Snapshot owns its metadata, its Machines and its Invalid Rows. Each Machine owns its Product Outputs.](images/domain-model.svg)

The hierarchy mirrors the factory. A `PlantSnapshot` holds Machines, and each `Machine` tracks a `ProductOutput` for every Product it makes. Every incoming row is checked against `ValidationRules`. A valid one becomes a `CycleEvent` and is counted by its Machine; the others are listed as Invalid Rows. The `PlantSnapshot` works out how many there were of each from its Machines and Invalid Rows, so the counts can't disagree.

## How Domain-Driven Design is used

| Idea | In this project |
| --- | --- |
| One shared language | The [glossary](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/GLOSSARY.md) defines each word, and the code uses the same ones. |
| Value objects | `CycleEvent`, `InvalidRow`, `FieldError`, `ValidationRules` and `BatchMetadata` can't be changed after they are created. |
| Aggregate root | `PlantSnapshot`. Records are only added through it, and it is saved and found whole. |
| Entities inside it | `Machine`, known by its ID, holds a `ProductOutput` for each Product it makes. |
| Rules inside the model | A `CycleEvent` knows if it made a Good Part or a Defective Part. A `Machine` adds up its own Products. |
| Repository | `SnapshotStore` saves and finds whole Plant Snapshots, and lists where they come from. |
| Independent domain | The core knows nothing about the API, the database or the web page. |

## The classes

| Class | What it is |
| --- | --- |
| `CycleEvent` | One valid record. It can't be changed, and it is dropped after it is counted. |
| `PlantSnapshot` | The aggregate root: everything that is saved about one source file. |
| `Machine` | An entity inside the snapshot: it holds the counts for each Product it makes. |
| `ProductOutput` | What one Machine made of one Product. |
| `InvalidRow` | A record that was left out, with all its errors. |
| `FieldError` | One reason why a record can't be trusted. |
| `ValidationRules` | The limits that a record is checked against. They are not saved. |
| `BatchMetadata` | The source file's name, when it was analyzed and the version of the format. |

## Rules

| Production Status | Defects | Result |
| --- | --- | --- |
| Completed | 0 | Good Part |
| Completed | 1 or more | Defective Part |
| Rejected | Any number | Defective Part |
| Downtime | Any number | No part |

- Production Count is the number of Good Parts.
- Total Parts = Good Parts + Defective Parts.
- A Defective Part counts once, however many defects it has.
- Total Defects adds up the defects of every valid record.

The sample shows why Total Defects and Defective Parts are different: 233 Defective Parts have 382 defects between them. They come from 167 Rejected cycles and 66 Completed ones with at least one defect.

Why the counts belong to Machines is explained in [Design Decisions](https://github.com/rodrigofdzr/manufacturing-data-intelligence/wiki/Design-Decisions#three-examples).

## The five metrics

`total_records` and `total_defects` are counts on the `PlantSnapshot`. Each of the other three is one small function in [`metrics.py`](https://github.com/rodrigofdzr/manufacturing-data-intelligence/blob/main/src/manufacturing_data_intelligence/core/metrics.py) that takes a Plant Snapshot and returns a Figure.

| Required metric | Field in `results.json` | How it is calculated | Sample |
| --- | --- | --- | --- |
| Total number of input records | `total_records` | Valid records + Invalid Rows | 2,500 |
| Average cycle time | `average_cycle_time` | Sum of cycle times ÷ number of cycles, for valid records that are not Downtime | 60.67 |
| Total defects | `total_defects` | Sum of `Defect Count` over the valid records | 382 |
| Production count by machine | `production_count_by_machine` | Good Parts of each Machine | 2,136 in total |
| Percentage of records with errors | `error_rate_percentage` | Records with at least one error ÷ total records × 100 | 18 ÷ 2,500 × 100 = 0.72 |

Without any records, the Error Rate is 0. Without any cycles to average, the Average Cycle Time is empty (`null`), not 0.

### Choices that change a metric

The names of three metrics leave room for more than one reading. This is what each choice does to the sample:

| Metric | This project | The other reading | Why |
| --- | --- | --- | --- |
| Average cycle time | 60.67, without Downtime | 57.90, with Downtime | No part is made during Downtime. All 113 Downtime records in the sample have a cycle time of 0.0, which would lower the average. |
| Production count | 2,136 Good Parts | 2,369 Total Parts | Defective Parts are not production. The report has both. |
| Total defects | 382, from valid records | 381, from every record | Two Invalid Rows have a count of -1 and one has 1. A negative count can't be trusted. |
