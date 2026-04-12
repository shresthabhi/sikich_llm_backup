# PPTX Template Design Guidelines

Guidelines for creating templates compatible with the Sikich Presentation Generator.

## Why These Rules Matter

The system uses **python-pptx** to read/modify shapes and **LibreOffice** to render slide previews. Templates that follow these guidelines will produce consistent, high-quality output.

---

## Shape Naming (Critical)

Every text box, table, and shape that should receive content **must have a unique, descriptive name**.

- Right-click shape in PowerPoint > "Edit Alt Text" or use Selection Pane (View > Selection Pane)
- Good names: `Title`, `Body`, `LeftColumn`, `RightColumn`, `DataTable`, `MetricValue1`
- Bad names: `TextBox 1`, `Rectangle 3` (auto-generated, meaningless to the LLM)

The LLM uses shape names to decide where to place content. Clear names = better results.

## Slide Structure

Each slide in the template represents a **slide type** (e.g., title, bullet content, table). Include a variety:

| Recommended Types | Purpose |
|---|---|
| Title/Cover | Opening slide with title, subtitle, date |
| Section Header | Divides major sections |
| Bullet Content | Single-column bullet points |
| Two-Column | Side-by-side content |
| Data Table | Structured data in rows/columns |
| Content + Image | Text left, visual right |
| Key Metrics | KPI cards or numbers |
| Comparison | Side-by-side comparison panels |
| Closing | Thank you / contact info |

**9-12 slide types** is ideal. Too few limits flexibility; too many overwhelms the LLM.

## Font Guidelines

- Use **standard fonts** that LibreOffice supports: Calibri, Arial, Segoe UI, Times New Roman
- Avoid proprietary fonts (Aptos, Systemia, etc.) unless you've confirmed LibreOffice has them
- If your brand font isn't available in LibreOffice, the renderer will substitute — which may break layout
- **Check**: Run `fc-list | grep "YourFont"` on the server to verify availability

## Color Guidelines

- Use **explicit RGB colors** in shape fills, not theme-based colors
- Theme colors may render differently in LibreOffice vs PowerPoint
- Solid fills work best. Gradients are supported but may look slightly different
- Ensure sufficient contrast between text and background (WCAG AA minimum)

## Layout Guidelines

- **Slide size**: 13.33" x 7.5" (16:9 widescreen) — this is the default
- **Margins**: Keep content at least 0.5" from edges
- **Text boxes**: Size them generously — the LLM may fill more or less content than your placeholder
- **Don't overlap** text boxes — overlapping shapes cause rendering issues
- **Avoid grouped shapes** where possible — the engine can handle groups but simple flat shapes are more reliable

## What to Avoid

| Don't | Why |
|---|---|
| SmartArt | python-pptx can't modify SmartArt |
| Embedded charts | Charts require data manipulation, not just text replacement |
| Complex animations | Animations don't render in previews |
| Master slide text | Content in the slide master persists across all slides and can't be targeted per-slide |
| Very small text boxes | The LLM may generate more text than fits, causing overflow |
| Overlapping shapes | Causes rendering artifacts and confuses the validator |

## Table Design

- Include a table with **at least 3 columns and 4-5 rows** (including header)
- Name the table shape (e.g., `DataTable`)
- Use a distinct header row color
- The engine will resize rows/columns automatically

## Image Placeholders

- Use a colored rectangle as an image placeholder
- Name it descriptively: `ImagePlaceholder`, `ChartArea`
- The current engine replaces text, not images — image placeholders show the rectangle background

## Testing Your Template

1. Upload via the Template Manager in the Presentations tab
2. The system will analyze each slide with GPT-4 vision
3. Check the slide catalog — verify each slide type was correctly identified
4. Generate a test presentation with sample content
5. Download the PPTX and open in PowerPoint to verify formatting

## LibreOffice Rendering Notes

Previews are rendered via LibreOffice headless at 150 DPI. Known differences from PowerPoint:

- Font rendering may differ slightly (kerning, line breaks)
- Some shadow effects may not render
- Transparency effects may look slightly different
- EMF/WMF images may not render correctly — use PNG/JPEG instead
