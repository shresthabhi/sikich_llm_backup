# Prompt Customization: Fine-Tuning AI Responses

This guide explains how to customize the instructions the AI follows, to make responses better suited to your business needs.

---

## What is a Prompt?

A **prompt** is an instruction you give to the AI. Think of it like directions to an employee.

### Analogy

```
Employee Instructions               AI Prompt
─────────────────────              ──────────
"Be professional and concise"  →   Similar instruction in text
"Focus on risk factors"        →   Tell AI what to emphasize
"Use business terminology"     →   Specify language style
"Cite your sources"            →   Require citations
```

---

## Prompt Locations in Sikich

### Where Prompts Are Stored

```
Project Structure:

core/agent/
├── prompts.py                    ← Main AI prompts
│   ├── AGENT_SYSTEM_PROMPT      (Controls agent behavior)
│   ├── EXTRACTION_PROMPT         (Entity extraction instructions)
│   └── SUMMARIZATION_PROMPT      (Summary generation instructions)
│
├── tools.py
│   ├── extract_sow_variables    (Custom extraction prompts)
│   ├── search_documents         (Search behavior)
│   └── Other tool instructions
│
└── agent_executor.py
    └── Agent behavior rules
```

---

## System Prompt: Overall AI Behavior

### What is the System Prompt?

The **system prompt** controls how the AI behaves overall. It sets the "persona" and rules for all interactions.

#### Location
```
File: core/agent/prompts.py
Section: AGENT_SYSTEM_PROMPT
```

#### Current Structure

```
┌─ Role Definition
│  └─ "You are an expert assistant..."
│
├─ Knowledge Scope
│  └─ "Use only information from documents..."
│
├─ Tone & Style
│  └─ "Be professional, concise, clear..."
│
├─ Behavior Rules
│  └─ "Always cite sources..."
│
└─ Output Format
   └─ "Organize by importance..."
```

### Example: Changing the System Prompt

#### Before (Current)
```
AGENT_SYSTEM_PROMPT = """
You are an expert business assistant. Your role is to help 
users understand their documents and extract insights. Be concise
but complete. Always cite your sources. Explain in business terms,
avoiding technical jargon.
"""
```

#### After (More Detailed)
```
AGENT_SYSTEM_PROMPT = """
You are a senior business consultant with deep domain expertise.
Your role is to provide comprehensive, strategic insights from
documents. Provide detailed explanations with multiple perspectives.
Always cite your sources with exact locations. Use professional
business terminology. When uncertain, say so explicitly.
"""
```

#### Impact

```
User asks: "What are the project risks?"

With original prompt:
→ Brief list of top risks
→ 2-3 sentences each
→ Quick to read

With new prompt:
→ Detailed risk analysis
→ 5-10 sentences each
→ More comprehensive
→ Takes longer to read
```

### How to Change the System Prompt

#### Step 1: Access the File
```bash
# Location: core/agent/prompts.py
# Requires: Text editor, administrator access
```

#### Step 2: Find AGENT_SYSTEM_PROMPT
```python
AGENT_SYSTEM_PROMPT = """
[Long instruction text here]
"""
```

#### Step 3: Edit the Text
```python
# Keep the triple quotes """
# Edit the content between them
# Save the file
```

#### Step 4: Restart the Service
```bash
# Service needs restart to use new prompt
# Changes effective immediately after restart
```

#### Step 5: Test
```
Ask sample questions
Compare old vs. new responses
Verify impact matches intent
```

---

## Customization Examples

### Example 1: Formal vs. Casual Tone

#### Objective
Change from casual to very formal tone for legal documents.

#### Current
```
"Help the user find answers to their questions about documents"
```

#### New
```
"Provide formal, precise analyses of legal documentation in 
accordance with industry standards. Maintain professional tone
throughout all interactions."
```

#### Effect

```
User: "What's the payment terms?"

Casual: "The contract says payment is due in 30 days."
Formal: "According to Section 3.2 of the Agreement, 
         the obligated party shall remit payment 
         within thirty (30) days of invoice receipt."
```

### Example 2: Brief vs. Comprehensive

#### Objective
Change from concise to comprehensive answers for internal documentation.

#### Current
```
"Be concise but complete"
```

#### New
```
"Provide comprehensive, multi-layered analysis. Include context,
examples, related information, and implications. Err on the side
of providing more detail rather than less."
```

#### Effect

```
User: "Summarize the project budget"

Concise: "Budget is $500K for 12 months"
Comprehensive: "The project budget of $500,000 spans 
               12 months, allocated as follows:
               - Personnel: $300K (60%)
               - Tools/Software: $100K (20%)
               - Infrastructure: $75K (15%)
               - Contingency: $25K (5%)
               This represents a 20% increase from 
               initial estimate due to scope expansion..."
```

### Example 3: Technical vs. Business Language

#### Objective
Use more technical language for engineering documents.

#### Current
```
"Explain in business terms, avoiding technical jargon"
```

#### New
```
"Use technical terminology appropriate for software engineers.
Include architecture patterns, system design details, and
technical rationale. Assume audience with strong technical background."
```

#### Effect

```
User: "What's the system architecture?"

Business: "The system is built on cloud platforms with multiple
          connected services"
Technical: "Microservices architecture deployed on Azure using
           containerized deployments (AKS) with API gateway
           routing, event-driven communication via Service Bus,
           and distributed caching via Redis"
```

---

## Specialized Prompts

### Extraction Prompts

**What they do**: Tell the AI how to extract specific information from documents.

#### Location
```
File: core/agent/prompts.py
Section: Various extraction prompts
```

#### Common Extraction Types

```
Extraction Type           Prompt Controls
─────────────────────     ────────────────────────────────
Summarization             How long, what to emphasize
Entity Extraction         What entities to find
Financial Extraction      What financial terms matter
Risk Extraction           How to identify risks
Timeline Extraction       How to recognize dates/events
```

#### Example: Customizing Entity Extraction

##### Current
```python
"""
Extract the following entities from the document:
- People (names)
- Organizations (companies)
- Locations (places)
- Dates (time references)
"""
```

##### Custom (Add More Entity Types)
```python
"""
Extract the following entities from the document:
- People (names and titles)
- Organizations (companies and departments)
- Locations (cities and regions)
- Dates (specific and relative)
- Financial Terms (budget amounts, payment terms)
- Technology (tools, platforms, frameworks)
- Risks (potential problems)
"""
```

##### Effect
- Extracts more types of information
- More comprehensive entity database
- Better for advanced search and analysis

---

## Tool-Specific Prompts

### Focus Area Prompts

**What they do**: Tell the AI how to focus on specific aspects when extracting variables.

#### Example: Custom Focus Areas

##### Add Financial Focus
```python
FOCUS_AREA_PROMPTS = {
    "billing and scope": "Extract payment terms, rates, and deliverables",
    "project summary": "Extract goals, timeline, and team",
    "financial terms": "Extract budget, costs, payment schedule",
    "custom_risk_analysis": "Extract risks and mitigation strategies"  # NEW
}
```

##### Usage
```
API Call: extract_sow_variables with focus_area="custom_risk_analysis"
Result: Extracts risk-related variables specifically
```

---

## Agent Behavior Customization

### Decision-Making Instructions

The agent follows rules about how to answer:

#### Current Rules
```
├─ Try to cite sources
├─ Don't make up information
├─ Ask for clarification if needed
├─ Use available tools appropriately
└─ Keep responses concise
```

#### Custom Rules
```
# Example: More aggressive search
├─ Search exhaustively for answers
├─ Try multiple query formulations
├─ Search all document types
├─ Provide confidence scores
└─ Suggest related documents
```

### How to Modify Agent Behavior

#### Location
```
File: core/agent/prompts.py
Section: Agent decision rules or
File: core/agent/agent_executor.py
Section: Agent configuration
```

#### Example: Force Exhaustive Search

##### Current
```python
# Default search behavior
search_documents(query, k=5)  # Get top 5 results
```

##### Custom
```python
# More thorough search
search_documents(query, k=20, exhaustive=True)  # Get top 20, thorough
```

##### Effect
```
- More comprehensive results
- Takes longer (5-10 seconds vs. 1-2 seconds)
- Better for important decisions
- Higher cost (more API calls)
```

---

## Prompt Engineering Best Practices

### ✅ DO's

| Practice | Benefit | Example |
|----------|---------|---------|
| **Be specific** | AI understands better | "Extract 3-5 key risks" not "Find risks" |
| **Set constraints** | Controls output | "Limit to 100 words" |
| **Show examples** | AI copies the style | "Like this: [example]" |
| **Use context** | Better responses | "For a financial audience:" |
| **Be clear** | Less ambiguity | "Always cite page number" |

### ❌ DON'Ts

| Mistake | Problem | Solution |
|--------|---------|----------|
| **Vague instructions** | Unpredictable output | Be specific and detailed |
| **Conflicting rules** | AI confused | Prioritize clearly |
| **Overly complex prompts** | Hard to change | Keep structured and simple |
| **No examples** | Wrong interpretation | Provide before/after examples |
| **Forgotten negatives** | Wrong behavior | Explicitly say what NOT to do |

---

## Testing Prompt Changes

### Before-and-After Testing

#### Step 1: Document Current Behavior
```
Original Prompt: [current text]
Test Question: "What are the project risks?"
Current Response: [record response]
Characteristics: [note tone, length, detail]
```

#### Step 2: Make Change
```
Modified Prompt: [new text]
Change Type: [tone/detail/focus]
Expected Impact: [what should improve]
```

#### Step 3: Test Identical Questions
```
Same Test Question: "What are the project risks?"
New Response: [record response]
Characteristics: [note tone, length, detail]
Comparison: [better/worse/same]
```

#### Step 4: Document Findings
```
Result: ✓ Improvement / ✗ Regression / → No change
Impact: [specific observations]
Keep Change: [yes/no/maybe]
Next Steps: [adjust further/revert/deploy]
```

### A/B Testing (Advanced)

```
For significant changes:

Group A: Users with old prompt
Group B: Users with new prompt

Track:
├─ User satisfaction scores
├─ Time to answer
├─ Follow-up questions
├─ Error rates
└─ Cost impact

Decide: Keep new or revert based on metrics
```

---

## Common Prompt Customizations

### By Business Need

```
We want better compliance documentation
→ Add: "Always reference regulations explicitly"
→ Add: "Cite legal sources and precedents"

We want more creative solutions
→ Change: Temperature from 0.5 to 0.8
→ Add: "Suggest innovative approaches"

We want faster answers
→ Change: "Keep to 100 words maximum"
→ Add: "Prioritize speed over detail"

We want deeper analysis
→ Add: "Provide multiple perspectives"
→ Add: "Include counterarguments"
→ Increase: Max tokens to 4000
```

---

## Prompt Versioning & Rollback

### Keeping Track of Changes

```
Date         Change                      Status      Who
────         ──────────                  ──────      ───
2024-04-15   Original prompt             Active      System
2024-04-20   Made more formal            Tested      Alice
2024-04-25   Added financial focus       Active      Bob
2024-05-01   Increased detail level      Reverted    Alice
```

### Rolling Back a Bad Prompt

```
If new prompt causes problems:

1. Identify the issue
2. Keep old prompt backed up
3. Switch back to old prompt
4. Restart service
5. Verify fix
6. Debug the new prompt
7. Re-test before redeploying
```

### Version Control

```
Recommended practice:

Before changing: Save current prompt to file
Format: AGENT_SYSTEM_PROMPT_backup_YYYYMMDD.txt
Keep: Last 5 versions
Use: For quick rollback if needed
```

---

## Advanced: Structured Prompting

### Template-Based Prompts

Instead of free-form instructions, use structured templates:

```
[Task Definition]
You are tasked with: [specific action]

[Context]
The user is: [who is asking]
The document type is: [what kind of document]
The use case is: [why this matters]

[Instructions]
1. [First step]
2. [Second step]
3. [Third step]

[Output Format]
Provide results as: [format specification]

[Constraints]
- [Constraint 1]
- [Constraint 2]
- [Constraint 3]
```

### Benefits
- ✓ Clearer structure
- ✓ Easier to modify
- ✓ More consistent output
- ✓ Better for team collaboration

---

## Prompt Engineering Resources

### When to Get Help

| Situation | Recommendation |
|-----------|-----------------|
| **Want better tone** | Start with examples in this guide |
| **Need technical help** | Contact your AI engineering team |
| **Want to experiment** | Try A/B testing with small group |
| **Need validation** | Get business stakeholder feedback |
| **Complex customization** | Consult with prompt engineering team |

---

## Key Takeaways

✅ **Powerful** — Small changes have big impacts

✅ **Flexible** — Can customize for any need

✅ **Safe** — Can rollback if needed

✅ **Testable** — Easy to A/B test changes

✅ **Documented** — Keep records of changes

✅ **Iterative** — Refine over time based on results
