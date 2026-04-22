# AI Model Settings: Customizing AI Behavior

This guide explains how to select and configure the AI models that power the Sikich Assistant's intelligence.

---

## Overview: What is an AI Model?

An **AI Model** is the underlying artificial intelligence engine that:
- 🤖 Understands your questions
- 💡 Generates answers
- 📝 Creates summaries
- 👥 Extracts entities
- 🎓 Learns context

Different models have different strengths and costs.

---

## Model Selection

### Available Models

The Sikich Assistant uses Azure OpenAI models:

| Model | Speed | Intelligence | Cost | Best For |
|-------|-------|--------------|------|----------|
| **GPT-4** (Smart) | 🟢 Fast | 🟢🟢🟢 Excellent | Higher | Complex analysis, nuanced questions |
| **GPT-3.5** (Fast) | 🟢🟢 Very Fast | 🟡🟡 Good | Lower | Quick answers, simple questions |

### Where to Change Model Selection

#### Location
```
.env file
────────
AZURE_OPENAI_CHAT_DEPLOYMENT_SMART=gpt-4
AZURE_OPENAI_CHAT_DEPLOYMENT_FAST=gpt-35-turbo
```

#### How to Change

1. **Access the .env file**
   - Location: Project root directory
   - Requires: Administrator access

2. **Find the model settings**
   - Look for: `AZURE_OPENAI_CHAT_DEPLOYMENT_*`
   - Two options: SMART (GPT-4) and FAST (GPT-3.5)

3. **Change the deployment name**
   ```
   # Before
   AZURE_OPENAI_CHAT_DEPLOYMENT_SMART=gpt-4-deployment
   
   # After (if you have a different GPT-4 deployment)
   AZURE_OPENAI_CHAT_DEPLOYMENT_SMART=my-gpt4-deployment
   ```

4. **Restart the service**
   ```bash
   # Service will use new model on restart
   ```

5. **Test the change**
   - Ask sample questions
   - Compare quality vs. previous model
   - Monitor cost/latency

---

## Model Choice: Smart vs. Fast

### When to Use Smart (GPT-4)

```mermaid
graph TB
    A["Question Type"] --> B{Complex?}
    B -->|Yes| C["Use Smart<br/>GPT-4"]
    B -->|No| D{Cost OK?}
    D -->|Yes| C
    D -->|No| E["Use Fast<br/>GPT-3.5"]
    
    C --> F["Better answers<br/>Higher cost"]
    E --> G["Quick answers<br/>Lower cost"]
    
    style F fill:#c8e6c9
    style G fill:#bbdefb
```

#### Smart Model (GPT-4) Use Cases

✅ **Use Smart for:**
- Comparing multiple documents
- Complex risk analysis
- Detailed financial calculations
- Technical architecture decisions
- Nuanced interpretation
- Creative problem-solving
- Multi-step reasoning

**Cost**: ~3-4x more expensive
**Speed**: ~20-30% slower (still fast)
**Quality**: Best-in-class

#### Fast Model (GPT-3.5) Use Cases

✅ **Use Fast for:**
- Simple factual questions ("Who is X?")
- Document summarization
- Quick searches
- Bulk operations
- Internal use (lower quality okay)
- Cost-sensitive operations

**Cost**: Base cost (3-4x cheaper)
**Speed**: Fastest available
**Quality**: Good, sufficient for most tasks

---

## Model Parameters & Behavior

### Temperature: Creativity vs. Consistency

**What it is**: Controls how "creative" or "random" the AI is.

```
Temperature Range: 0.0 to 2.0

0.0                1.0                  2.0
├─ Deterministic   ├─ Balanced          ├─ Creative
├─ Exact facts     ├─ Natural variety   ├─ Wild ideas
├─ Boring answers  ├─ Good for most    ├─ Hallucinations
└─ Same every time └─ Recommended       └─ Risky
```

#### Location
```
System prompt configuration
or environment variable:
AZURE_OPENAI_TEMPERATURE=0.7
```

#### Recommended Values

| Use Case | Temperature | Why |
|----------|-------------|-----|
| **Factual Q&A** | 0.0-0.3 | Consistency important |
| **Summarization** | 0.3-0.5 | Balance clarity & variation |
| **Creative tasks** | 0.7-0.9 | More natural language |
| **Brainstorming** | 1.0-1.5 | Encourage variety |

#### When to Adjust

```
Problem: "AI gives same answer every time"
→ Increase temperature from 0.5 to 0.7

Problem: "AI makes up false facts"
→ Decrease temperature from 0.9 to 0.5

Problem: "Answers are repetitive"
→ Increase temperature slightly
```

---

### Max Tokens: Answer Length

**What it is**: Maximum number of words allowed in a response.

```
Tokens ≈ Words (rough conversion)
100 tokens ≈ 75 words
1000 tokens ≈ 750 words
4000 tokens ≈ 3000 words
```

#### Location
```
.env or system configuration:
AZURE_OPENAI_MAX_TOKENS=2000
```

#### How It Works

```
User asks: "Summarize our 50-page business plan"

With 500 tokens max:   → Short summary (150 words)
With 2000 tokens max:  → Detailed summary (500 words)
With 4000 tokens max:  → Comprehensive (1000+ words)
```

#### Default Recommendations

| Feature | Recommended | Rationale |
|---------|-------------|-----------|
| **Simple Q&A** | 500-1000 | Quick, direct answers |
| **Summaries** | 1000-2000 | Balance detail & length |
| **Reports** | 2000-4000 | Comprehensive output |
| **Agent Responses** | 1500-3000 | Multi-step reasoning |

#### Cost Impact

```
Higher token limit = Higher cost
─────────────────────────────────

Token Limit    Cost Impact    When to Use
───────────    ──────────    ────────────
500            Very low      Quick queries
1000           Low            Most questions
2000           Medium         Complex tasks
4000           High           Detailed reports
```

**Rule of thumb**: Use smallest sufficient limit to save costs

---

### Top-P (Nucleus Sampling)

**What it is**: Alternative to temperature for controlling diversity.

```
Top-P: 0.0 to 1.0

0.0          0.5              0.9           1.0
├─ Only top  ├─ Top 50% of   ├─ Top 90%    ├─ All options
│  option    │  options      │  considered │  (no filter)
├─ Most      ├─ Balanced     ├─ Diverse    └─ Chaotic
│  predictable└─ Recommended  └─ Good
```

#### Location
```
Configuration:
AZURE_OPENAI_TOP_P=0.95
```

#### Recommendation
- **Default**: 0.95 (good balance)
- **Factual**: 0.5 (less varied)
- **Creative**: 0.99 (more options)

---

## System Behavior Settings

### System Prompt Customization

The **system prompt** is the instruction that tells the AI how to behave.

#### Location
```
core/agent/prompts.py
Section: AGENT_SYSTEM_PROMPT
```

#### What Can Be Customized

```
Current instructions:
├─ "You are an expert assistant"
├─ "Be concise but complete"
├─ "Cite your sources"
├─ "Explain in business terms"
└─ "Avoid jargon"

You can modify:
├─ Tone (formal/casual)
├─ Detail level (brief/comprehensive)
├─ Target audience (technical/business)
├─ Citation requirements
└─ Language complexity
```

#### Example Changes

**Change 1: Make it more formal**
```
Current: "You are a helpful assistant"
New:     "You are a professional business advisor"
Effect:  More formal tone, professional language
```

**Change 2: More detailed responses**
```
Current: "Be concise"
New:     "Provide comprehensive answers with detailed explanations"
Effect:  Longer, more thorough responses
```

**Change 3: Technical audience**
```
Current: "Explain in business terms"
New:     "Explain in technical terms for software architects"
Effect:  More technical detail, less business context
```

#### How to Change

1. **Access the file**
   - Location: `core/agent/prompts.py`
   - Find: `AGENT_SYSTEM_PROMPT` variable

2. **Edit the prompt**
   - Modify the instruction text
   - Keep the overall structure
   - Maintain tone consistency

3. **Restart the service**
   ```bash
   # Changes take effect immediately after restart
   ```

4. **Test thoroughly**
   - Ask sample questions
   - Compare old vs. new responses
   - Verify tone matches intent

---

## Response Quality Settings

### Focus Area Customization

The AI can focus on different aspects when answering:

```
Available Focus Areas:
├─ "billing and scope"          (Financial/contract focus)
├─ "project summary"            (Overview focus)
├─ "financial terms"            (Numbers/money focus)
└─ Custom: "your own focus"     (Domain-specific)
```

#### Where It's Used

```
Tool: extract_sow_variables
Endpoint: POST /api/documents/generate
Parameter: focus_area = "billing and scope"
```

#### Effect on Extraction

```
Focus: "billing and scope"
→ Extracts: Budget, payment terms, cost structure
→ Ignores: Technical details, timelines
→ Result: Finance-focused variable set

Focus: "project summary"
→ Extracts: Goals, scope, deliverables
→ Ignores: Financial terms, risks
→ Result: Scope-focused variable set
```

#### Adding Custom Focus Areas

**How to add:**
1. Identify your domain focus
2. Create new focus area name
3. Update extraction prompts
4. Test with sample documents

**Example custom focus:**
```
Focus: "risk and compliance"
→ Extracts: Risk items, compliance requirements
→ Ignores: Financial terms, timelines
→ Result: Risk-focused analysis
```

---

## Embedding Model Settings

**What it is**: Model that converts text to numerical representations (for semantic search).

### Location
```
.env file:
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-3-large
```

### Available Options

| Model | Dimensions | Speed | Quality | Cost |
|-------|-----------|-------|---------|------|
| **text-embedding-3-large** | 3072 | Fast | Excellent | Standard |
| **text-embedding-3-small** | 1536 | Very Fast | Good | Lower |

### When to Use Which

```
Use LARGE when:
├─ Semantic accuracy is critical
├─ You have budget
└─ Response time not constrained
   → Finance, legal, technical docs

Use SMALL when:
├─ Cost is important
├─ Fast search is priority
└─ Accuracy acceptable
   → General knowledge, internal docs
```

---

## Monitoring Model Performance

### Key Metrics to Track

```
Track these metrics for each model:

Response Quality:
├─ Relevance to question (1-5 scale)
├─ Accuracy of citations
├─ Completeness of answer
└─ User satisfaction

Performance:
├─ Response time (target: < 5 seconds)
├─ Token usage (track cost)
└─ Error rate (target: < 1%)

Cost:
├─ Tokens per query
├─ Cost per day
└─ Cost per user
```

### Where to Check Metrics

```
Monitoring locations:
├─ Application logs: logs/sikich_rag_*.log
├─ Usage dashboard: [Dashboard URL]
├─ Azure OpenAI usage: [Azure Portal]
└─ Performance monitoring: [Monitoring tool]
```

---

## Troubleshooting Model Issues

| Issue | Cause | Solution |
|-------|-------|----------|
| **Slow responses** | Model overloaded | Try FAST model, increase timeout |
| **Poor quality answers** | Wrong model choice | Switch to SMART model |
| **Expensive queries** | High token usage | Reduce max_tokens, use FAST model |
| **Repetitive answers** | Temperature too low | Increase temperature from 0.3 to 0.7 |
| **Hallucinations** | Temperature too high | Decrease temperature from 0.9 to 0.5 |
| **Model not responding** | API key invalid | Verify AZURE_OPENAI_API_KEY in .env |
| **Context lost** | Token limit hit | Increase max_tokens or reduce chat history |

---

## Best Practices

### ✅ DO's

| Practice | Benefit | Example |
|----------|---------|---------|
| **Start with FAST** | Lower cost, sufficient | Use GPT-3.5 for initial testing |
| **Use SMART for complex** | Better answers | Switch to GPT-4 for comparisons |
| **Monitor costs** | Budget control | Track usage weekly |
| **Test before deploy** | Avoid surprises | Try new settings in staging |
| **Keep audit trail** | Track changes | Document all model changes |

### ❌ DON'Ts

| Mistake | Why | Better approach |
|--------|-----|-----------------|
| **Always use SMART** | Expensive | Use right tool for job |
| **Max out all settings** | Wastes money | Use smallest sufficient settings |
| **Never test changes** | Breaks production | Always test first |
| **Forget to restart** | Changes don't apply | Restart after every .env change |
| **Custom prompts without testing** | May break AI | Test thoroughly before deploy |

---

## Key Takeaways

✅ **Flexible** — Multiple models and settings available

✅ **Cost-conscious** — Choose right model for each task

✅ **Tunable** — Temperature, tokens, and more customizable

✅ **Monitorable** — Track performance and costs

✅ **Reversible** — Changes can be rolled back quickly

✅ **Documented** — Every setting has clear purpose
