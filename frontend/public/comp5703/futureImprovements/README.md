# Future Improvement Demos

This folder contains three static front-end demos that explore how Safeguard could evolve from a financial dashboard into a richer intelligence system. The demos are illustrative only: they use local fixture data, run directly in the browser, and are not connected to the backend, database, or production scoring pipeline.

## Demos

| Demo | Path | High-Level Functionality |
| --- | --- | --- |
| Scenario Stress Lab | `scenario-stress-lab/index.html` | Lets analysts test forward-looking shocks and see how fragility scores, confidence, drivers, and monitoring decisions could change under different stress scenarios. |
| Relationship & Contagion Flow | `relationship-contagion-flow/index.html` | Lets analysts inspect how suppliers, buyers, financing channels, and market dependencies could explain or transmit company fragility through a wider relationship network. |
| Financial Ontology Layer | `ontology-layer-demo/index.html` | Shows how free-form analyst language could be resolved to typed financial objects, validated against allowed attributes, routed to mock evidence, and turned into grounded visual answers. |

## Why These Improve The Intelligence System

The current system is strongest at collecting financial data, computing fragility outputs, and presenting company-level risk signals. These future demos suggest two ways to make the platform more intelligence-driven:

- **Forward-looking reasoning:** Scenario stress testing would help Safeguard move beyond current-state scoring by showing how risk may evolve under refinancing pressure, demand weakness, supplier disruption, FX movement, or country risk.
- **Relationship-aware explanations:** Contagion and dependency mapping would help explain why a company is fragile by connecting score movement to operational, financial, and market relationships.
- **Ontology-grounded retrieval:** A financial ontology layer would help distinguish companies, securities, currencies, pairs, and contracts before evidence is selected or model answers are generated.
- **Decision support:** The demos turn raw signals into analyst-facing actions, such as escalation thresholds, monitoring templates, dominant drivers, and the most exposed relationships.
- **Earlier warning capability:** By combining stress assumptions with network context, Safeguard could identify fragile companies before deterioration is fully visible in reported financial statements.
- **Clearer explainability:** These features would make the platform better at answering analyst questions like "what could worsen this score?", "which relationship matters most?", and "where might risk spread next?"

## Current Scope

- Static HTML, CSS, and JavaScript only.
- No external libraries are required.
- No backend API calls are made.
- No real persistence is included.
- Outputs should be treated as product prototypes, not validated analytics.

## How To Open

Open any demo file directly in a browser:

```text
futureImprovements/scenario-stress-lab/index.html
futureImprovements/relationship-contagion-flow/index.html
futureImprovements/ontology-layer-demo/index.html
```

## Production Direction

If implemented in the main Safeguard system, these concepts would likely require backend scenario endpoints, relationship graph data contracts, calibrated model outputs, audit logging, saved analyst templates, and evidence/provenance links for every generated explanation.
