import math
import random
from collections import defaultdict
from datetime import date, timedelta
from statistics import median

# ---------- Ontology & Semantic Layer Definitions ----------
SUBCLASS = {
    "Breaker": "ProtectiveDevice",
    "Relay": "ProtectiveDevice",
    "Recloser": "ProtectiveDevice",
    "ProtectiveDevice": "Equipment",
    "PowerTransformer": "Transformer",
    "Transformer": "Equipment",
}
TRANSITIVE = {"partOf"}
INVERSE = {"protectedBy": "protects"}

SAIDI = {
    "name": "saidi_minutes",
    "description": "Customer minutes of sustained interruption per customer served (IEEE 1366)",
    "sustained_only": True,  # interruptions over 5 minutes; blinks are a separate index
    "exclude_major_event_days": True,  # 2.5 beta method on five years of daily SAIDI
}

HISTORY_START = date(2021, 7, 1)
Q3_START = date(2026, 7, 1)
Q3_END = date(2026, 9, 30)


# ---------- Graph Query Helpers ----------
def objects(g, s, p):
    return {o for s2, p2, o in g if s2 == s and p2 == p}


def subjects(g, p, o):
    return {s for s, p2, o2 in g if p2 == p and o2 == o}


def of_type(g, c):
    return subjects(g, "type", c)


# ---------- 1. The knowledge graph: instance facts, typed at the most specific class ----------
def build_knowledge_graph():
    kg = set()  # (subject, predicate, object) triples
    customers = {}  # feeder -> customers served

    for s in range(1, 13):
        sub = f"SUB{s:02d}"
        kg.add((sub, "type", "Substation"))

        for t in range(random.randint(1, 3)):
            kg.add((f"{sub}-T{t}", "type", "PowerTransformer"))
            kg.add((f"{sub}-T{t}", "partOf", sub))

        for b in range(random.randint(2, 4)):
            bay = f"{sub}-BAY{b}"
            kg |= {(bay, "type", "Bay"), (bay, "partOf", sub)}

            for k in range(random.randint(1, 3)):
                brk, fdr = f"{bay}-BRK{k}", f"{bay}-FDR{k}"
                kg |= {
                    (brk, "type", "Breaker"),
                    (brk, "partOf", bay),
                    (fdr, "type", "Feeder"),
                }
                customers[fdr] = random.randint(600, 2400)
                # two source systems: protection records "protects", GIS records "protectedBy"
                kg.add(
                    (brk, "protects", fdr)
                    if random.random() < 0.5
                    else (fdr, "protectedBy", brk)
                )
                for r in range(2):
                    kg |= {
                        (f"{brk}-RLY{r}", "type", "Relay"),
                        (f"{brk}-RLY{r}", "partOf", brk),
                    }
                for d in range(random.randint(0, 2)):
                    kg |= {
                        (f"{fdr}-RCL{d}", "type", "Recloser"),
                        (f"{fdr}-RCL{d}", "partOf", fdr),
                    }

    return kg, customers


# ---------- 2. The ontology: what the classes and relations mean ----------
def reason(triples):
    """Apply the ontology's rules until no new fact appears (forward chaining)."""
    g = set(triples)
    while True:
        new = set()
        for s, p, o in g:
            if p == "type" and o in SUBCLASS:
                new.add((s, "type", SUBCLASS[o]))
            if p in INVERSE:
                new.add((o, INVERSE[p], s))
        parts = defaultdict(set)
        for s, p, o in g:
            if p in TRANSITIVE:
                parts[s].add(o)
        for s, p, o in g:
            if p in TRANSITIVE:
                for o2 in parts.get(o, ()):
                    new.add((s, p, o2))
        if new <= g:
            return g
        g |= new


def apply_ontology_reasoning(kg):
    kg_plus = reason(kg)
    print(
        f"explicit facts: {len(kg):,}   after ontology reasoning: {len(kg_plus):,}   "
        f"entailed: {len(kg_plus) - len(kg):,} (+{(len(kg_plus) - len(kg)) / len(kg):.0%})"
    )
    return kg_plus


# ---------- 3. Shapes: the ontology's rules as checks on incoming data ----------
def validate(g):
    gi = reason(g)
    issues = []
    for b in of_type(g, "Breaker"):  # a breaker sits in exactly one bay
        bays = {x for x in objects(g, b, "partOf") if (x, "type", "Bay") in g}
        if len(bays) != 1:
            issues.append(("breaker-bay", b))
    for f in of_type(g, "Feeder"):  # a feeder has exactly one protecting breaker
        if len(subjects(gi, "protects", f)) != 1:
            issues.append(("feeder-breaker", f))
    for r in of_type(g, "Relay"):  # a relay is part of a breaker
        if not any((x, "type", "Breaker") in g for x in objects(g, r, "partOf")):
            issues.append(("relay-range", r))
    return issues


def validate_shapes(kg):
    dirty, planted = set(kg), set()
    breakers, feeders, relays = (
        sorted(of_type(kg, "Breaker")),
        sorted(of_type(kg, "Feeder")),
        sorted(of_type(kg, "Relay")),
    )

    for b in random.sample(breakers, 5):  # bay link lost in a migration
        dirty -= {t for t in dirty if t[0] == b and t[1] == "partOf"}
        planted.add(("breaker-bay", b))

    for f in random.sample(feeders, 3):  # a second breaker keyed to the same feeder
        dirty.add((random.choice(breakers), "protects", f))
        planted.add(("feeder-breaker", f))

    for r in random.sample(relays, 4):  # relay attached to a feeder by mistake
        dirty -= {t for t in dirty if t[0] == r and t[1] == "partOf"}
        dirty.add((r, "partOf", random.choice(feeders)))
        planted.add(("relay-range", r))

    found = set(validate(dirty))
    print(
        f"planted errors: {len(planted)}   flagged: {len(found & planted)}   false alarms: {len(found - planted)}   "
        f"clean graph flags: {len(validate(kg))}"
    )
    return breakers, feeders


# ---------- 4. Outage history: five years of interruptions plus the reporting quarter ----------
def simulate_outage_history(customers):
    days = [
        HISTORY_START + timedelta(n)
        for n in range((Q3_END - HISTORY_START).days + 1)
    ]
    storm_days = set(random.sample([d for d in days if d < Q3_START], 20)) | {
        date(2026, 7, 19)
    }
    events = []  # (day, feeder, minutes, customers out)
    for d in days:
        storm = d in storm_days
        for f, n in customers.items():
            if random.random() < (0.45 if storm else 2.2 / 365):  # sustained outage
                mins = random.lognormvariate(math.log(420 if storm else 100), 0.6)
                events.append(
                    (d, f, max(mins, 5.5), round(n * random.uniform(0.05, 0.6)))
                )
            if random.random() < 4 / 365:  # momentary blink
                events.append(
                    (d, f, random.uniform(0.3, 4.9), round(n * random.uniform(0.2, 1.0)))
                )
    total_customers = sum(customers.values())
    return events, storm_days, total_customers


# ---------- 5. The semantic layer: one governed definition of SAIDI ----------
def daily_system_saidi(evts, total_customers):
    by_day = defaultdict(float)
    for d, f, mins, out in evts:
        if mins > 5:
            by_day[d] += mins * out / total_customers
    return by_day


def saidi(evts, feeders_in_scope, customers, med_q3, sustained_only, drop_med):
    n = sum(customers[f] for f in feeders_in_scope)
    cm = sum(
        m * o
        for d, f, m, o in evts
        if f in feeders_in_scope
        and (m > 5 or not sustained_only)
        and not (drop_med and d in med_q3)
    )
    return cm / n if n else float("nan")


def evaluate_semantic_layer(events, customers, total_customers):
    hist = daily_system_saidi(
        [e for e in events if e[0] < Q3_START], total_customers
    )
    logs = [math.log(v) for v in hist.values() if v > 0]
    alpha = sum(logs) / len(logs)
    beta = (sum((x - alpha) ** 2 for x in logs) / (len(logs) - 1)) ** 0.5
    t_med = math.exp(alpha + 2.5 * beta)
    q3 = [e for e in events if Q3_START <= e[0] <= Q3_END]
    med_q3 = {
        d for d, v in daily_system_saidi(q3, total_customers).items() if v > t_med
    }
    print(
        f"T_MED = {t_med:.2f} minutes/day; major event days in Q3 2026: {sorted(str(d) for d in med_q3)}"
    )

    readings = {
        "all interruptions, storm days in": (False, False),
        "sustained only, storm days in": (True, False),
        "momentary included, storm days out": (False, True),
        "governed: sustained, storm days out": (True, True),
    }
    for label, (so, dm) in readings.items():
        print(
            f"  system SAIDI Q3 2026, {label:<38} "
            f"{saidi(q3, customers, customers, med_q3, so, dm):7.1f} min"
        )

    return hist, t_med, q3, med_q3


# ---------- 6. Forty-eight questions, answered by a literal-minded agent ----------
def ask(kind, target, g, customers, q3, med_q3, metric=None):
    """Turn the question's own words into one graph pattern, as an agent with no extra context would."""
    if kind == "bay of breaker":
        return {x for x in objects(g, target, "partOf") if (x, "type", "Bay") in g}
    if kind == "protective devices in substation":
        return of_type(g, "ProtectiveDevice") & subjects(g, "partOf", target)
    if kind == "breaker protecting feeder":
        return subjects(g, "protects", target)
    if kind == "SAIDI for substation":
        brks = of_type(g, "Breaker") & subjects(g, "partOf", target)
        fdrs = {f for b in brks for f in objects(g, b, "protects")}
        # with no governed definition, the agent reads "SAIDI" as all outage minutes per customer
        so, dm = (
            (metric["sustained_only"], metric["exclude_major_event_days"])
            if metric
            else (False, False)
        )
        return round(saidi(q3, fdrs, customers, med_q3, so, dm), 1)


def truth(kind, target, kg, customers, q3, med_q3):
    if kind == "bay of breaker":
        return {target.rsplit("-", 1)[0]}
    if kind == "protective devices in substation":
        return {
            x
            for x in of_type(kg, "Breaker") | of_type(kg, "Relay")
            if x.startswith(target + "-")
        }
    if kind == "breaker protecting feeder":
        return {target.replace("FDR", "BRK")}
    if kind == "SAIDI for substation":
        return round(
            saidi(
                q3,
                {f for f in customers if f.startswith(target + "-")},
                customers,
                med_q3,
                True,
                True,
            ),
            1,
        )


def correct(kind, ans, tru):
    if kind == "SAIDI for substation":
        return (
            not math.isnan(ans) and abs(ans - tru) <= 0.01 * tru
        )  # within 1% of the governed number
    return ans == tru


def evaluate_questions(kg, kg_plus, breakers, feeders, customers, q3, med_q3):
    subs = sorted(of_type(kg, "Substation"))
    questions = []
    for s in subs:
        questions += [
            ("bay of breaker", random.choice([b for b in breakers if b.startswith(s)])),
            ("protective devices in substation", s),
            (
                "breaker protecting feeder",
                random.choice([f for f in feeders if f.startswith(s)]),
            ),
            ("SAIDI for substation", s),
        ]

    setups = {
        "graph only": (kg, None),
        "graph + ontology": (kg_plus, None),
        "graph + ontology + semantic layer": (kg_plus, SAIDI),
    }
    kinds = [
        "bay of breaker",
        "protective devices in substation",
        "breaker protecting feeder",
        "SAIDI for substation",
    ]
    print(f"\n{'question kind':<34}{'graph':>10}{'+ ontology':>14}{'+ semantic layer':>18}")
    totals = defaultdict(int)
    for k in kinds:
        row = f"{k:<34}"
        for (name, (g, metric)), w in zip(setups.items(), (10, 14, 18)):
            n = sum(
                correct(
                    k,
                    ask(k, t, g, customers, q3, med_q3, metric),
                    truth(k, t, kg, customers, q3, med_q3),
                )
                for kk, t in questions
                if kk == k
            )
            totals[name] += n
            row += f"{n:>{w - 6}} of {len(subs)}"
        print(row)
    print(
        f"{f'all {len(questions)} questions':<34}"
        + "".join(
            f"{totals[n]:>{w - 6}} of {len(questions)}"
            for n, w in zip(setups, (10, 14, 18))
        )
    )
    return subs


# ---------- 7. How far off the ungoverned answers were ----------
def report_ungoverned_gaps(subs, kg, kg_plus, customers, q3, med_q3, storm_days, hist, t_med):
    rows: list[tuple[str, float, float]] = []
    for s in subs:
        a = ask("SAIDI for substation", s, kg_plus, customers, q3, med_q3)
        t = truth("SAIDI for substation", s, kg, customers, q3, med_q3)
        assert isinstance(a, float) and isinstance(t, float)
        rows.append((s, a, t))

    for s, a, t in rows:
        print(f"  {s}: ungoverned {a:6.1f} min   governed {t:5.1f} min")

    gaps = sorted(a - t for _, a, t in rows)
    print(
        f"ungoverned minus governed: min {gaps[0]:.1f}, median {median(gaps):.1f}, max {gaps[-1]:.1f} minutes"
    )

    hist_storms = [d for d in storm_days if d < Q3_START]
    print(
        f"simulated storm days before Q3: {len(hist_storms)}, above T_MED: {sum(hist[d] > t_med for d in hist_storms)}; "
        f"other days above T_MED: {sum(v > t_med for d, v in hist.items() if d not in storm_days)}"
    )


def main():
    random.seed(1366)

    kg, customers = build_knowledge_graph()
    kg_plus = apply_ontology_reasoning(kg)
    breakers, feeders = validate_shapes(kg)
    events, storm_days, total_customers = simulate_outage_history(customers)
    hist, t_med, q3, med_q3 = evaluate_semantic_layer(events, customers, total_customers)
    subs = evaluate_questions(kg, kg_plus, breakers, feeders, customers, q3, med_q3)
    report_ungoverned_gaps(subs, kg, kg_plus, customers, q3, med_q3, storm_days, hist, t_med)


if __name__ == "__main__":
    main()
