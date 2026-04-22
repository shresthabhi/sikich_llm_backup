# Template Settings: Customizing Document Generation

This guide explains how to create and customize templates for document generation.

---

## Overview: Document Templates

A **template** is a pre-built document structure with placeholders for content that gets filled in automatically.

### How Templates Work

```
Template                  +  Variables     =  Generated Document
─────────────────           ──────────────     ─────────────────
[Company Name]            +  "ACME Corp"   →  "ACME Corp"
[Project Overview]        +  Text from doc →  "The platform aims..."
[Budget: $X]              +  "$500,000"    →  "Budget: $500,000"
[Timeline]                +  6 months      →  "Timeline: 6 months"
```

---

## Template Locations

### Where Templates Are Stored

```
File Structure:

templates/
├── docx/                          ← Template files
│   ├── SOW_Template.docx
│   ├── Proposal_Template.docx
│   ├── Report_Template.docx
│   └── your_custom_template.docx
│
└── schemas/                       ← Variable definitions
    ├── sow_schema.json
    ├── proposal_schema.json
    ├── report_schema.json
    └── your_custom_schema.json
```

---

## Using Existing Templates

### Available Templates

| Template | Use For | Key Variables |
|----------|---------|----------------|
| **SOW** | Statement of Work | Project scope, budget, timeline |
| **Proposal** | Business proposals | Client, opportunity, terms |
| **Report** | Project reports | Summary, metrics, recommendations |
| **Contract** | Agreements | Parties, terms, conditions |
| **Custom** | Your own format | Whatever you define |

### Template Selection

**Location**: Frontend or API
```
POST /api/documents/generate
{
  "template_name": "SOW_Template",
  "variables": { ... }
}
```

### Viewing Available Templates

**Via UI**:
```
Menu → Document Generation → Select Template
→ Shows all available templates
→ Shows required variables
→ Preview available
```

**Via API**:
```bash
GET /api/templates/list
→ Returns: Array of available templates
→ Each shows name, description, required variables
```

---

## Understanding Template Variables

### What Are Variables?

**Variables** are placeholders in a template that get replaced with actual content.

```
Example SOW Template:

──────────────────────────────────────────
STATEMENT OF WORK

Client: [CLIENT_NAME]
Project: [PROJECT_NAME]
Duration: [DURATION]
Budget: $[BUDGET_AMOUNT]

Scope:
[PROJECT_SCOPE]

Timeline:
[TIMELINE_DESCRIPTION]
──────────────────────────────────────────

Variables needed:
├─ CLIENT_NAME = "ACME Corp"
├─ PROJECT_NAME = "Cloud Migration"
├─ DURATION = "6 months"
├─ BUDGET_AMOUNT = "500000"
├─ PROJECT_SCOPE = "[Text describing scope]"
└─ TIMELINE_DESCRIPTION = "[Project timeline]"
```

### Variable Types

```
Text Variables
├─ Single line: CLIENT_NAME = "ACME Corp"
└─ Multi-line: PROJECT_SCOPE = "Multi-paragraph description..."

Number Variables
├─ BUDGET_AMOUNT = 500000
└─ TEAM_SIZE = 5

Date Variables
├─ START_DATE = "2024-05-01"
└─ END_DATE = "2024-12-31"

Boolean Variables
├─ INCLUDE_APPENDIX = true
└─ CONFIDENTIAL = false

List Variables
├─ DELIVERABLES = ["Item 1", "Item 2", "Item 3"]
└─ TEAM_MEMBERS = ["John", "Jane", "Bob"]
```

---

## Template Schemas

### What is a Schema?

A **schema** defines what variables a template needs and what type each is.

#### Example Schema

**Location**: `templates/schemas/sow_schema.json`

```json
{
  "template_name": "SOW_Template",
  "description": "Statement of Work template",
  "variables": [
    {
      "name": "CLIENT_NAME",
      "type": "text",
      "required": true,
      "description": "Name of the client"
    },
    {
      "name": "PROJECT_NAME",
      "type": "text",
      "required": true,
      "description": "Name of the project"
    },
    {
      "name": "BUDGET_AMOUNT",
      "type": "number",
      "required": true,
      "description": "Total project budget",
      "currency": "USD"
    },
    {
      "name": "TIMELINE_DESCRIPTION",
      "type": "text",
      "required": true,
      "multiline": true,
      "description": "Detailed project timeline"
    }
  ]
}
```

---

## Creating Custom Templates

### Step 1: Create the DOCX Template

1. **Start with Word**
   - Open Microsoft Word
   - Create document structure
   - Write static text that doesn't change

2. **Add Placeholders**
   - Use this format: `[VARIABLE_NAME]`
   - Example: `Client: [CLIENT_NAME]`
   - Use consistent naming (ALL_CAPS)

3. **Save the File**
   - Location: `templates/docx/MyTemplate.docx`
   - Naming: Use underscores for spaces (My_Template.docx)

#### Example Custom Template

```
──────────────────────────────────────────
QUARTERLY BUSINESS REVIEW

Period: [REVIEW_PERIOD]
Reviewed By: [REVIEWER_NAME]
Date: [REVIEW_DATE]

Executive Summary
[EXECUTIVE_SUMMARY]

Key Metrics
├─ Revenue: $[TOTAL_REVENUE]
├─ Growth: [GROWTH_PERCENTAGE]%
└─ Customer Count: [CUSTOMER_COUNT]

Highlights
[KEY_HIGHLIGHTS]

Challenges
[KEY_CHALLENGES]

Recommendations
[RECOMMENDATIONS]

Approved: [APPROVER_NAME]
──────────────────────────────────────────
```

### Step 2: Create the Schema

1. **Define Variables**
   ```json
   {
     "template_name": "QBR_Template",
     "variables": [
       {
         "name": "REVIEW_PERIOD",
         "type": "text",
         "required": true,
         "example": "Q1 2024"
       },
       {
         "name": "TOTAL_REVENUE",
         "type": "number",
         "required": true,
         "currency": "USD"
       }
     ]
   }
   ```

2. **Save Schema**
   - Location: `templates/schemas/qbr_schema.json`
   - Match filename to template

### Step 3: Register Template

1. **Place Files**
   - DOCX: `templates/docx/QBR_Template.docx`
   - Schema: `templates/schemas/qbr_schema.json`

2. **Restart Service**
   - System auto-discovers templates
   - Available immediately after restart

3. **Test Template**
   - Generate sample document
   - Verify all variables filled correctly
   - Check formatting

---

## Variable Extraction

### Auto-Extracting Variables

The system can automatically extract content from documents:

```
Feature: extract_sow_variables
Usage: Before generating document

Process:
1. System analyzes source document
2. Identifies relevant information
3. Extracts into variable format
4. User reviews/edits extracted values
5. Pass to template generation
```

#### How to Use

**Via UI**:
```
1. Open document detail view
2. Click "Generate Document"
3. Select template
4. Click "Auto-Extract Variables"
5. System fills in variables from document
6. Review and adjust as needed
7. Generate document
```

**Via API**:
```bash
POST /api/documents/extract-variables
{
  "file_hash": "abc123",
  "template_name": "SOW_Template",
  "focus_area": "billing and scope"
}
→ Returns extracted variables as JSON
```

#### Focus Areas

The extraction can be customized by focus:

| Focus Area | Emphasizes | Ignores |
|-----------|-----------|---------|
| **billing and scope** | Budget, payment terms, deliverables | Timelines, risks |
| **project summary** | Goals, scope, team, timeline | Financial details |
| **financial terms** | Budget, costs, payment schedule | Scope details |
| **Custom area** | Whatever you define | Whatever you define |

---

## Template Management

### Listing Available Templates

**Via UI**:
```
Menu → Settings → Templates
→ Shows: All templates with descriptions
→ Actions: Edit, delete, preview
```

**Via API**:
```bash
GET /api/templates/list
→ Returns JSON with all template metadata
```

### Editing Existing Templates

```
For DOCX template:
1. Download from templates/docx/
2. Edit in Microsoft Word
3. Re-upload (replaces file)
4. Restart service

For Schema:
1. Edit templates/schemas/schema.json
2. Update variable definitions
3. Changes take effect immediately
```

### Deleting Templates

```
To delete a template:
1. Remove DOCX file from templates/docx/
2. Remove Schema file from templates/schemas/
3. Restart service
4. Template no longer available
```

---

## Advanced: Conditional Content

### Variable Conditions

Include content conditionally based on variables:

**Template with conditions**:
```
──────────────────────────────────────
STATEMENT OF WORK

[BASIC CONTENT]

{if INCLUDE_TERMS}
Special Terms & Conditions:
[SPECIAL_TERMS]
{/if}

{if IS_CONFIDENTIAL}
⚠ CONFIDENTIAL
{/if}
──────────────────────────────────────

Schema:
"INCLUDE_TERMS": boolean (show/hide terms section)
"IS_CONFIDENTIAL": boolean (show/hide confidential marking)
```

**Effect**:
- Confidential SOWs include "CONFIDENTIAL" marking
- Non-confidential SOWs skip the marking
- Flexible document structure

---

## Template Best Practices

### ✅ DO's

| Practice | Benefit | Example |
|----------|---------|---------|
| **Use descriptive names** | Easy to find | "SOW_Statement_of_Work.docx" not "doc1.docx" |
| **Keep placeholders consistent** | Easy to maintain | Always use [VARIABLE_NAME] format |
| **Document all variables** | Clear for users | Include examples in schema |
| **Test thoroughly** | Catch errors early | Generate samples before publishing |
| **Version control** | Track changes | Keep old versions for rollback |
| **Use professional formatting** | Looks polished | Styles, fonts, spacing matter |

### ❌ DON'Ts

| Mistake | Problem | Solution |
|---------|---------|----------|
| **Mixed placeholder formats** | Confusing, errors | Stick to [VARIABLE_NAME] only |
| **Too many variables** | Overwhelming | Keep to 10-15 variables max |
| **Unclear variable names** | Extraction fails | Use descriptive names |
| **Hardcoded dates** | Always outdated | Use [REVIEW_DATE] variable |
| **Leaving test content** | Looks unprofessional | Remove before publishing |
| **Complex formatting** | Breaks on generation | Keep structure simple |

---

## Common Template Examples

### Template 1: Statement of Work

```json
{
  "template": "SOW_Template",
  "variables": {
    "CLIENT_NAME": "ACME Corp",
    "PROJECT_NAME": "Cloud Migration",
    "DURATION": "6 months",
    "START_DATE": "2024-05-01",
    "END_DATE": "2024-11-30",
    "BUDGET_AMOUNT": 500000,
    "PROJECT_SCOPE": "Multi-paragraph description of what's included",
    "DELIVERABLES": ["Phase 1 Planning", "Phase 2 Build", "Phase 3 Deploy"],
    "TEAM_LEAD": "John Smith",
    "INCLUDE_APPENDIX": true
  }
}
```

### Template 2: Quarterly Report

```json
{
  "template": "QBR_Template",
  "variables": {
    "REVIEW_PERIOD": "Q1 2024",
    "REVIEWER": "Finance Team",
    "TOTAL_REVENUE": 2500000,
    "GROWTH_PERCENTAGE": 15,
    "KEY_HIGHLIGHTS": "Successfully launched new product line...",
    "CHALLENGES": "Supply chain delays impacted Q1...",
    "RECOMMENDATIONS": "Recommend increasing marketing spend...",
    "APPROVED_BY": "CEO Sarah Johnson"
  }
}
```

---

## Troubleshooting Template Issues

| Issue | Cause | Solution |
|-------|-------|----------|
| **Template not found** | File not in right location | Check: `templates/docx/filename.docx` |
| **Variables not filled** | Wrong placeholder format | Use: `[VARIABLE_NAME]` exactly |
| **Schema mismatch** | Schema name doesn't match template | Ensure file naming consistency |
| **Formatting broken** | Complex formatting incompatible | Simplify to basic styles |
| **Extraction failed** | Document doesn't match schema | Check source document content |
| **Missing variables** | Required variable not provided | Schema says required, must provide |
| **Generation timeout** | Very large document | Break into smaller sections |

---

## Template Versioning

### Keeping Track of Template Changes

```
Version tracking:

templates/docx/
├── SOW_Template_v1.docx      (Original, outdated)
├── SOW_Template_v2.docx      (Current version)
└── SOW_Template_v3_draft.docx (In development)

templates/schemas/
├── sow_schema_v1.json        (Old)
├── sow_schema_v2.json        (Current)
└── sow_schema_v3.json        (New)
```

### Upgrade Process

When updating templates:

```
1. Create new version (v2)
2. Test thoroughly
3. Switch to v2 (rename/update)
4. Keep v1 as backup
5. Test generation end-to-end
6. Delete v1 after 30 days if v2 stable
```

---

## Key Takeaways

✅ **Flexible** — Create any template you need

✅ **Automatable** — Auto-extract variables from documents

✅ **Customizable** — Define variables and structure

✅ **Maintainable** — Easy to update and version

✅ **Professional** — Generate polished documents

✅ **Scalable** — Handle unlimited template variations
