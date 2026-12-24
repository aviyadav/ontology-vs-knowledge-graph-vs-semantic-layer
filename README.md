# Ontology vs. Knowledge Graph vs. Semantic Layer

A self-contained Python example demonstrating the distinct roles of a **knowledge graph**, an **ontology**, **shapes/validation**, and a **semantic layer** using a simulated electric distribution utility domain (IEEE 1366 SAIDI reporting).

The code is based on the article by Brian J. Curry (Vector1, December 12, 2026): [Ontology vs Knowledge Graph vs Semantic Layer: What Each One Lets an AI Agent Answer, Tested in Python](https://vector1.ai/f/ontology-vs-knowledge-graph-semantic-layer?utm_source=medium&utm_medium=article&utm_campaign=ontology-vs-knowledge-graph-semantic-layer).

> **Headline result:** a deliberately literal-minded agent answered **18 of 48** questions from the knowledge graph alone, **36 of 48** once a small ontology was added, and **all 48** once a semantic layer defined SAIDI. Each layer fixed a different kind of question.

## What Each Layer Is

The three terms are often sold under overlapping names. The article distinguishes them by what each one lets an agent answer:

| Layer | What it records | Example |
| --- | --- | --- |
| **Knowledge graph** | Facts about specific things and their relationships | Breaker `BRK0` is part of bay `BAY1`, and `BRK0` protects feeder `FDR0`. |
| **Ontology** | What the classes and relations mean, and which rules always hold | A breaker is a kind of protective device; `partOf` is transitive; `protectedBy` is `protects` read backward. |
| **Semantic layer** | How a business metric is calculated, defined once | SAIDI counts only sustained interruptions and excludes major event days. |

### Knowledge graph

A knowledge graph stores things and the relationships between them as facts. Google brought the term into common use in May 2012 with a graph of real-world entities and their relationships — "things, not strings" — holding more than 500 million objects and more than 3.5 billion facts. Inside a company, the graph is usually assembled from records that already exist: asset registers, GIS layers, ERP tables, and documents.

### Ontology

An ontology is the schema with meaning attached. The W3C standards are the usual reference:

- **RDF Schema 1.1** (Recommendation, February 25, 2014) defines `rdfs:subClassOf` — all instances of one class are instances of another.
- **OWL 2** (Second Edition, December 11, 2012) adds richer axioms such as transitive and inverse properties.
- **SHACL** (Recommendation, July 20, 2017) validates a data graph against a shapes graph of conditions — this is how an ontology's rules become data-quality checks.

In this example the ontology is deliberately small: six subclass statements, one transitive property (`partOf`), and one inverse pair (`protectedBy` / `protects`). In production the rules would live in an OWL file and the checks would be SHACL shapes run by a validator such as pySHACL, rather than Python dictionaries and plain functions.

### Semantic layer

A semantic layer sits between people or agents and the tables and defines each business metric once: which rows count, which filters apply, at what grain, and on which calendar. It rarely knows anything about substations or breakers — it knows that net revenue leaves out test accounts, or that SAIDI counts only sustained interruptions. Tools such as dbt's MetricFlow and Cube keep the same kind of definition in YAML, with joins and time grains attached.

The article cites vendor benchmarks for semantic layers (dbt Labs' April 2026 update: 98.2% vs. 90.0% for text-to-SQL with Claude Sonnet 4.6, and 100.0% vs. 84.1% with GPT-5.3 Codex on 11 insurance questions; a Cube-authored paper reporting 17–23 percentage-point gains on 100 retail questions). Both come from companies that sell semantic layers, and the author has not rerun either — treat them as vendor claims on small question sets, not as results of this example.

## The Test: A Made-Up Utility's Asset Graph

The simulated utility, generated with `random.seed(1366)`:

- **12 substations** (`SUB01`–`SUB12`), **38 bays**, **73 breakers**, **146 protection relays**, **23 power transformers**, **73 feeders**, and **64 reclosers**, serving **102,151 customers**.
- Every item is typed at its most specific class, the way source systems store it: a breaker is a `Breaker`, never a `ProtectiveDevice`. Each breaker sits in a bay and each bay in a substation, so a relay is three `partOf` steps from its substation.
- The breaker–feeder link comes from two systems: the protection database recorded 34 of them as `protects` and the GIS recorded the other 39 as `protectedBy`. In all, **846 explicit facts**.
- Five years of outages sit beside the graph: **3,061 interruptions** from July 2021 to September 2026, about half of them momentary blinks under five minutes, with 20 simulated storm days in the history and one more storm on July 19, 2026.

The agent is deliberately literal. It turns each question's words into one graph pattern and returns whatever matches — roughly what a language model does when it has the schema and nothing else. There are four kinds of question, one of each per substation:

| Question kind | What it tests |
| --- | --- |
| Which bay is this breaker in? | A direct lookup. |
| Which protective devices are in this substation? | A category roll-up through nested parts. |
| Which breaker protects this feeder? | One relation, recorded in two directions. |
| What was this substation's SAIDI in Q3 2026? | A metric. |

An answer counts as correct when it matches the true set exactly, or — for SAIDI — when it is within 1% of the number computed under the IEEE 1366 rules.

## What the Ontology Adds

Applying the ontology to the 846 facts until nothing new appears adds **1,016 entailed facts (+120%)**. Nothing is guessed: every new fact follows from a stored fact and a rule.

- **Protective devices in a substation: 0 of 12 → 12 of 12.** On the bare graph the agent asked for things typed `ProtectiveDevice` that are part of the substation and got nothing back — no record says `ProtectiveDevice`, and no relay is directly part of a substation. With the ontology, the same query returns the 219 breakers and relays across the 12 substations.
- **Breaker protecting a feeder: 6 of 12 → 12 of 12.** The inverse rule turns every `protectedBy` record into a `protects` fact.
- **Bay lookups were right from the start** (12 of 12 in every setup).

The ontology also checks the data. Three rules written as shapes — a breaker sits in exactly one bay, a feeder has exactly one protecting breaker, a relay is part of a breaker — flagged all 12 errors planted in a copy of the graph, raised no false alarms, and found nothing wrong in the clean graph. A knowledge graph with no schema accepts a relay attached to a feeder as readily as any other fact.

## What the Semantic Layer Adds

SAIDI (System Average Interruption Duration Index) is the minutes of interruption the average customer experienced:

```
SAIDI = (Σ_i r_i · N_i) / N_T
```

where `r` is the length of each interruption, `N` the customers it reached, and `N_T` the customers served. The IEEE 1366 guide counts only sustained interruptions (longer than five minutes) and sets aside major event days — days whose system SAIDI exceeds a threshold computed from five years of daily values:

```
T_MED = e^(α + 2.5β)
```

with `α` and `β` the mean and standard deviation of the natural log of daily SAIDI, leaving out days with no interruptions. The choice moves the number a lot in real data: EIA's 2025 table for utilities using the IEEE method shows a SAIDI of 269.2 minutes with major event days and 125.3 without.

The knowledge graph and the ontology know which feeders and customers belong to each substation. They know none of these rules. Asked for SAIDI, the agent summed every outage minute per customer — a fair reading of the words. The governed definition, written once in the semantic layer, counts sustained interruptions only and drops major event days. In the simulation the threshold came out at **12.50 customer minutes per day**; all 20 historical storm days crossed it and no other day did. July 19, 2026 was the one major event day in the quarter, at 63.3 minutes for the system in a single day.

For the whole system, the four readings of "SAIDI for Q3 2026" were 89.8 minutes (everything counted), 88.0 (sustained only, storm left in), 26.4 (blinks left in, storm out), and **24.6, the governed number**. Substation by substation, the ungoverned answers ran 2.0 to 245.6 minutes too high, with a median of 52.3, and none of the 12 landed within 1%. The closest miss, 47.4 against 45.4 minutes at `SUB03`, came from momentary blinks alone — so a loose definition fails even in a quarter when the storm missed that substation. With the semantic layer, the agent called the metric instead of improvising it, and all 12 answers were right.

## Results

| Question kind | Graph only | + Ontology | + Semantic layer |
| --- | --- | --- | --- |
| Which bay is this breaker in? | 12 of 12 | 12 of 12 | 12 of 12 |
| Which protective devices are in this substation? | 0 of 12 | 12 of 12 | 12 of 12 |
| Which breaker protects this feeder? | 6 of 12 | 12 of 12 | 12 of 12 |
| What was this substation's SAIDI in Q3 2026? | 0 of 12 | 0 of 12 | 12 of 12 |
| **All 48 questions** | **18 of 48** | **36 of 48** | **48 of 48** |

## Code Structure

`main.py` runs a seven-step pipeline orchestrated by `main()` (the article's original was a single top-to-bottom script; this repository refactors it into one function per section, passing data explicitly instead of relying on module-level state):

1. **`build_knowledge_graph()`** — Generates instance facts as `(subject, predicate, object)` triples for the 12 substations, transformers, bays, breakers, feeders, relays, and reclosers, along with feeder customer counts. Source systems intentionally record protection links in two directions (`protects` vs. `protectedBy`).
2. **`apply_ontology_reasoning(kg)` / `reason()`** — Applies forward-chaining rules for `SUBCLASS`, `TRANSITIVE` (`partOf`), and `INVERSE` (`protectedBy` -> `protects`) until fixpoint, entailing implicit facts (+120% in the default seeded run).
3. **`validate_shapes(kg)` / `validate()`** — Injects 12 data-quality errors (missing breaker-bay links, duplicate feeder-breaker protection, relays attached to feeders) and validates the graph against cardinality and range rules using the reasoned graph.
4. **`simulate_outage_history(customers)`** — Simulates five years of daily sustained outages and momentary blinks (`2021-07-01` through `2026-09-30`), including 20 historical storm days and one Q3 2026 storm day (`2026-07-19`).
5. **`evaluate_semantic_layer(events, customers, total_customers)`** — Encodes a single governed `SAIDI` definition: sustained interruptions only (> 5 minutes) and major event days excluded using the IEEE 1366 2.5-beta threshold (`T_MED`).
6. **`evaluate_questions(...)`** — Evaluates 48 questions (4 kinds across 12 substations) across three setups: `graph only`, `graph + ontology`, and `graph + ontology + semantic layer`.
7. **`report_ungoverned_gaps(...)`** — Compares ungoverned vs. governed per-substation SAIDI in Q3 2026 and reports min, median, and max overstatement alongside storm-day detection accuracy.

## Which One to Build First

For an agent that answers questions about assets, parts, people, or documents, the order in the test is a sensible build order:

1. **Build the graph first** — nothing works without the facts.
2. **Add a small ontology next** — in this test, eight statements more than doubled the facts the agent could reach and caught every planted error.
3. **Then add a semantic layer entry for each metric** someone will ask about — no amount of graph structure says how a number is computed.

An agent that answers only metric questions over a warehouse can skip the graph and start with the semantic layer. The ontology does not need to be large: most of the value here came from kinds of things, parts of things, and relations recorded in both directions. Start with the classes that questions roll up to and the relations that two systems record differently, then add a shape for every error the data team has fixed by hand more than once.

## Limitations

The utility is simulated and the agent is a stand-in:

- A real language model knows that a relay is a kind of protective device without being told, so it would do better than 0 of 12 on the roll-up question. It would also guess, and guess differently from one run to the next — which is the problem an ontology removes.
- The accuracy figures show the mechanism, not a production result: they depend on how the data was typed and on the mix of questions, and a test with more lookups would flatter the graph alone.
- The SAIDI code follows the IEEE 1366 rules as summarized in public excerpts and simplifies two details: it counts each interruption on the day it starts, and it sets the threshold once for the quarter rather than for a reporting year.
- The vendor benchmarks quoted above are vendor claims on small question sets.

## Requirements

- Python `>=3.15` (see `pyproject.toml`)
- Standard library only (no external dependencies)

## Running

With `uv`:

```bash
uv run main.py
```

Or with the virtual environment directly:

```bash
.venv/bin/python main.py
```

## Output (seeded with `random.seed(1366)`)

```text
explicit facts: 846   after ontology reasoning: 1,862   entailed: 1,016 (+120%)
planted errors: 12   flagged: 12   false alarms: 0   clean graph flags: 0
T_MED = 12.50 minutes/day; major event days in Q3 2026: ['2026-07-19']
  system SAIDI Q3 2026, all interruptions, storm days in          89.8 min
  system SAIDI Q3 2026, sustained only, storm days in             88.0 min
  system SAIDI Q3 2026, momentary included, storm days out        26.4 min
  system SAIDI Q3 2026, governed: sustained, storm days out       24.6 min

question kind                          graph    + ontology  + semantic layer
bay of breaker                      12 of 12      12 of 12          12 of 12
protective devices in substation     0 of 12      12 of 12          12 of 12
breaker protecting feeder            6 of 12      12 of 12          12 of 12
SAIDI for substation                 0 of 12       0 of 12          12 of 12
all 48 questions                    18 of 48      36 of 48          48 of 48
  SUB01: ungoverned  168.6 min   governed  18.5 min
  SUB02: ungoverned   80.1 min   governed  13.4 min
  SUB03: ungoverned   47.4 min   governed  45.4 min
  SUB04: ungoverned  102.6 min   governed  26.9 min
  SUB05: ungoverned   81.6 min   governed   8.9 min
  SUB06: ungoverned  225.0 min   governed  35.9 min
  SUB07: ungoverned  314.2 min   governed  68.6 min
  SUB08: ungoverned   50.3 min   governed  21.2 min
  SUB09: ungoverned   37.9 min   governed   0.0 min
  SUB10: ungoverned   23.1 min   governed  16.4 min
  SUB11: ungoverned   29.0 min   governed  26.1 min
  SUB12: ungoverned   70.8 min   governed  46.7 min
ungoverned minus governed: min 2.0, median 52.3, max 245.6 minutes
simulated storm days before Q3: 20, above T_MED: 20; other days above T_MED: 0
```

## Project Structure

- `main.py` — Complete simulation, reasoning, validation, metric evaluation, and reporting script.
- `pyproject.toml` — Project metadata and Python version requirement.
- `uv.lock` — Lockfile for `uv`.

## Sources

- Amit Singhal, [Introducing the Knowledge Graph: things, not strings](https://blog.google/products-and-platforms/google-search/introducing-the-knowledge-graph-things-not-strings/), Google, May 16, 2012
- W3C, [RDF Schema 1.1](https://www.w3.org/TR/rdf-schema/), Recommendation, February 25, 2014
- W3C, [OWL 2 Web Ontology Language Document Overview (Second Edition)](https://www.w3.org/TR/owl2-overview/), Recommendation, December 11, 2012
- W3C, [Shapes Constraint Language (SHACL)](https://www.w3.org/TR/shacl/), Recommendation, July 20, 2017
- Jason Ganz and Benoit Perigaud, [Semantic Layer vs. Text-to-SQL: 2026 Benchmark Update](https://www.getdbt.com/blog/semantic-layer-vs-text-to-sql-2026-benchmark-update), dbt Labs, April 7, 2026
- Michael Rumiantsau and Ivan Fokeev, [Semantic Layers for Reliable LLM-Powered Data Analytics](https://arxiv.org/abs/2604.25149) (arXiv 2604.25149)
- IEEE Std 1366-2003 excerpt on major event day classification, Missouri Public Service Commission EFIS
- USDA Rural Utilities Service, Bulletin 1730A-119: Interruption Reporting and Service Continuity Objectives, March 24, 2009
- U.S. Energy Information Administration, Electric Power Annual Table 11.1: Reliability Metrics of U.S. Distribution System
- The simulation, the tables, and every figure not attributed above come from the code in the article, run on December 12, 2026.
