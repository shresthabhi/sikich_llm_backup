[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Anonymization Logic Flow

This document illustrates the "Human-in-the-loop" logic for discovering, approving, and applying anonymization to documents.

## Discovery & Approval Flow

This flow describes how entities are identified and moved from "Pending" to "Approved" for redaction.

```mermaid
flowchart TD
    Start([Upload File / Trigger Extraction]) --> Text[Extract Text from File]
    Text --> NER[SpaCy NER\nDetect ORG, PERSON]
    Text --> Regex[Regex Detection\nEmail, Phone, IP]
    Text --> LLMDisc[LLM Discovery\nCoded names: Client 1]
    
    NER --> Repair[Span Repair\nLLC, Inc, Dr.]
    Regex --> Merge[Merge All Candidates]
    LLMDisc --> Merge
    Repair --> Merge
    
    Merge --> Verify{LLM Verification\nEnabled?}
    Verify -->|"Yes"| LLMVerify[Prune False Positives]
    Verify -->|"No"| DNRCheck
    LLMVerify --> DNRCheck
    
    DNRCheck{In Do Not\nRedact List?}
    DNRCheck -->|"Yes"| Skip([Skip Candidate])
    DNRCheck -->|"No"| AppCheck{Already\nApproved?}
    
    AppCheck -->|"Yes"| Skip
    AppCheck -->|"No"| Pending([Add to Pending List])
    
    Pending --> User[User Review in UI]
    User -->|Approve| Approved([Move to Approved List])
    User -->|DNR| DNR([Move to DNR List])
    User -->|Delete| Skip
```

## Redaction (Anonymization) Flow

This flow occurs when a file is explicitly anonymized (usually during background jobs).

```mermaid
flowchart TD
    Start([Trigger Anonymization]) --> GetApproved[Fetch All Approved Entities]
    GetApproved --> InitMapper[Initialize EntityMapper\nConsistent ID Counter]
    
    InitMapper --> ReadDoc[Read Document Content]
    ReadDoc --> Replace[Iterative Replacement]
    
    subgraph "Iterative Replacement"
        direction TB
        Find[Find Next Approved Name] --> Map{Existing ID?}
        Map -->|"Yes"| UseExisting[Use Assigned ID\nENTITY_001]
        Map -->|"No"| AssignNew[Assign New ID\nENTITY_002]
        UseExisting --> Sub[Replace with Placeholder]
        AssignNew --> Sub
    end
    
    Replace --> Store[Store Version Mapping\nENTITY_001 -> Acme Corp]
    Store --> Output([Save Anonymized Blob])
```

## Key Decision Points

| Step | Logic |
| :--- | :--- |
| **DNR Check** | If a candidate matches a term in the `donotredactnames` table, it is immediately discarded. This prevents common business terms or the user's own company name from being flagged. |
| **LLM Verification** | A mandatory "sanity check" where the system asks an LLM: "Is 'Apple' in this context a company or a fruit?". This significantly reduces noise in the pending list. |
| **Consistent Mapping** | The `EntityMapper` uses a dictionary to ensure that the same entity string always maps to the same opaque ID across all documents in a single anonymization "run". |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
