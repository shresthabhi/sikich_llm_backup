# Configuration & Settings Guide

This guide helps business teams customize the Sikich Assistant to fit their specific needs. Learn where settings are located, what can be changed, and how changes affect the system.

---

## Overview: What Can Be Customized?

```mermaid
graph TB
    A["Sikich Configuration Areas"]
    
    A --> B["🔧 System Settings"]
    A --> C["🤖 AI Model Settings"]
    A --> D["🔍 Search Settings"]
    A --> E["📋 Template Settings"]
    A --> F["🎨 UI Customization"]
    
    B --> B1["Performance tuning"]
    B --> B2["Storage options"]
    B --> B3["Logging levels"]
    
    C --> C1["Model selection"]
    C --> C2["Model parameters"]
    C --> C3["AI behavior"]
    
    D --> D1["Search behavior"]
    D --> D2["Ranking weights"]
    D --> D3["Result limits"]
    
    E --> E1["Available templates"]
    E --> E2["Variable schemas"]
    E --> E3["Custom templates"]
    
    F --> F1["Branding"]
    F --> F2["UI appearance"]
    F --> F3["Workflows"]
```

---

## Quick Navigation

### By Role

- **IT/DevOps**: [System Configuration](system_configuration.md) — Infrastructure, performance, storage
- **AI/Data Teams**: [AI Model Settings](ai_model_settings.md) — LLM selection, prompts, behavior
- **Business Users**: [User Settings](user_settings.md) — Preferences, workflows, templates
- **Administrators**: [Administrator Settings](administrator_settings.md) — Permissions, security, policies

### By Change Type

- **I want to change search behavior**: [Search Settings](search_settings.md)
- **I want to customize AI responses**: [AI Model Settings](ai_model_settings.md)
- **I want to modify document generation**: [Template Settings](template_settings.md)
- **I want to adjust system performance**: [System Configuration](system_configuration.md)
- **I want to change the AI prompts**: [Prompt Customization](prompt_customization.md)
- **I need to configure security**: [Security Settings](security_settings.md)

---

## Where Settings Are Stored

### Configuration Storage Locations

```
Sikich Assistant Configuration Structure:

Project Root
├── .env                              ← Environment variables
│   ├── API keys and endpoints
│   ├── Database connections
│   └── Feature flags
│
├── config/                           ← Application configuration
│   ├── system_config.json           (System behavior)
│   ├── ai_config.json               (AI model settings)
│   ├── search_config.json           (Search behavior)
│   └── ui_config.json               (User interface)
│
├── templates/                        ← Document templates
│   ├── docx/                        (Template files)
│   └── schemas/                     (Variable definitions)
│
├── prompts/                         ← AI prompts
│   ├── system_prompts.yaml          (Agent behavior)
│   ├── extraction_prompts.yaml      (Entity extraction)
│   └── summarization_prompts.yaml   (Summary generation)
│
└── deployment/                      ← Infrastructure
    └── docker-compose.yml           (Container setup)
```

---

## Common Configuration Scenarios

### Scenario 1: "Searches are giving irrelevant results"

**Solution**: Adjust search weighting

1. Go to: [Search Settings](search_settings.md)
2. Review: Semantic vs. keyword weighting
3. Adjust: Increase semantic weight to 50%
4. Test: Run sample searches
5. Monitor: Track improvement

**Time to implement**: 5 minutes
**Impact**: Immediate (next search query)

---

### Scenario 2: "AI responses are too technical/not detailed enough"

**Solution**: Modify AI prompts

1. Go to: [Prompt Customization](prompt_customization.md)
2. Locate: Agent system prompt
3. Adjust: Tone and detail level instructions
4. Test: Ask sample questions
5. Deploy: Changes take effect immediately

**Time to implement**: 10-20 minutes
**Impact**: All future AI responses

---

### Scenario 3: "Document generation is missing important sections"

**Solution**: Update templates and variables

1. Go to: [Template Settings](template_settings.md)
2. Edit: Target template
3. Add: New sections/variables
4. Define: Variable schema
5. Test: Generate sample documents

**Time to implement**: 30-60 minutes
**Impact**: New documents generated with updated template

---

### Scenario 4: "System is slow during peak hours"

**Solution**: Optimize performance settings

1. Go to: [System Configuration](system_configuration.md)
2. Review: Resource allocation
3. Adjust: Cache settings, timeout values
4. Monitor: Performance metrics
5. Scale: Add resources if needed

**Time to implement**: 15-30 minutes (+ scaling time)
**Impact**: Improved response times

---

## Change Management Process

### For Any Setting Change

```mermaid
sequenceDiagram
    actor User
    User->>+Docs: Review current config
    Docs-->>-User: Current settings documented
    
    User->>+System: Identify setting to change
    System-->>-User: Shows impact analysis
    
    User->>+Backup: Backup current config
    Backup-->>-User: Backup created
    
    User->>+Config: Make change
    Config-->>-User: Change saved
    
    User->>+Test: Test in non-prod
    Test-->>-User: Results verified
    
    User->>+Deploy: Deploy to production
    Deploy-->>-User: Change live
    
    User->>+Monitor: Monitor impact
    Monitor-->>-User: Performance metrics
    
    alt Issue detected
        User->>+Rollback: Revert change
        Rollback-->>-User: Rolled back
    else All good
        User->>+Document: Document change
        Document-->>-User: Documented for audit
    end
```

---

## Configuration Categories

### 🔧 System Configuration
**When to use**: Performance, infrastructure, storage

Topics covered:
- Performance tuning
- Resource limits
- Storage options
- Logging configuration
- Backup settings
- Cloud provider settings

→ Go to: [System Configuration](system_configuration.md)

---

### 🤖 AI Model Settings
**When to use**: AI behavior, model selection, response quality

Topics covered:
- Which LLM model to use (fast vs. smart)
- Temperature and creativity settings
- Token limits
- Response formatting
- Model-specific parameters

→ Go to: [AI Model Settings](ai_model_settings.md)

---

### 🔍 Search Settings
**When to use**: Search quality, relevance, result ranking

Topics covered:
- Semantic vs. keyword weighting
- Query rewriting options
- Re-ranking behavior
- Result limits
- Index optimization

→ Go to: [Search Settings](search_settings.md)

---

### 📋 Template Settings
**When to use**: Document generation, custom documents

Topics covered:
- Available templates
- Custom template creation
- Variable definitions
- Template metadata

→ Go to: [Template Settings](template_settings.md)

---

### 🎨 UI Customization
**When to use**: User interface, branding, workflows

Topics covered:
- Company branding
- UI theme and appearance
- Available workflows
- Feature visibility

→ Go to: [User Settings](user_settings.md)

---

### 🔐 Security Settings
**When to use**: Security, permissions, data protection

Topics covered:
- Access control policies
- Encryption settings
- Data retention policies
- Audit logging

→ Go to: [Security Settings](security_settings.md)

---

### 📝 Prompt Customization
**When to use**: Fine-tuning AI behavior and responses

Topics covered:
- System prompts
- Extraction prompts
- Summarization prompts
- Custom instruction templates

→ Go to: [Prompt Customization](prompt_customization.md)

---

### 👥 Administrator Settings
**When to use**: User management, permissions, organization

Topics covered:
- User roles and permissions
- Organization structure
- API key management
- Usage policies

→ Go to: [Administrator Settings](administrator_settings.md)

---

## Understanding Configuration Impact

### Low Risk Changes ✅
(Can usually be reverted quickly)

```
├─ Adjusting search weights
├─ Changing logging levels
├─ Updating prompts
├─ Modifying UI settings
└─ Adjusting timeout values

Risk level: LOW
Revert time: < 5 minutes
Testing needed: Recommended
```

### Medium Risk Changes ⚠️
(Require testing, some impact)

```
├─ Changing AI models
├─ Modifying storage settings
├─ Updating template structure
├─ Changing cache settings
└─ Adjusting performance parameters

Risk level: MEDIUM
Revert time: 15-30 minutes
Testing needed: Required in staging
```

### High Risk Changes ⚠️⚠️
(Require careful planning)

```
├─ Changing database type
├─ Modifying security policies
├─ Major infrastructure changes
├─ Deleting data/templates
└─ Changing authentication

Risk level: HIGH
Revert time: Hours
Testing needed: Full staging deployment
Approval needed: Recommended
```

---

## Configuration Checklists

### Before Making Any Change

- [ ] Document current setting value
- [ ] Understand why change is needed
- [ ] Review impact analysis
- [ ] Check dependencies
- [ ] Plan rollback procedure
- [ ] Schedule change window (if needed)
- [ ] Notify stakeholders
- [ ] Have backup ready

### After Making a Change

- [ ] Verify change took effect
- [ ] Test functionality affected
- [ ] Monitor for issues
- [ ] Check performance impact
- [ ] Document actual results
- [ ] Update configuration log
- [ ] Share findings with team

---

## Common Pitfalls & How to Avoid

| Pitfall | Why It Happens | How to Avoid |
|---------|---------------|------------|
| **Forgot to restart** | Changed .env but didn't reload | Always restart service after .env changes |
| **Broke AI prompts** | Corrupted YAML syntax | Use validator before deploying |
| **Cache problems** | Old cached values | Clear cache after config changes |
| **Template issues** | Invalid variable names | Test template generation before deployment |
| **Performance degradation** | Settings too loose | Start conservative, then tune |
| **Lost settings** | No backup before change | Always backup configuration |
| **Partial deployment** | Changed some but not all settings | Deploy entire config set, not piecemeal |

---

## Getting Help

### Need to change something?

1. **Find the setting**: Look at the navigation above
2. **Read the guide**: Each section has detailed instructions
3. **Try in staging**: Test changes before production
4. **Ask questions**: Use the Q&A section in each guide
5. **Escalate**: Contact admin team if unsure

### Configuration is Too Complex?

→ Start with [Quick Start Configurations](quick_start_configurations.md)
→ Common pre-built profiles: Fast, Balanced, Detailed, Secure

---

## Key Takeaways

✅ **Flexible** — Almost everything can be customized

✅ **Safe** — Multiple safeguards prevent breaking changes

✅ **Documented** — Each setting has clear explanations

✅ **Reversible** — Changes can usually be rolled back

✅ **Effective** — Right settings dramatically improve results

✅ **Organized** — Settings grouped by purpose and role
