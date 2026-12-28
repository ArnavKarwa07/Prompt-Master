# Multimodal Prompting

*Category: Techniques | Last verified: 2026-12-27*

Multimodal prompts combine text with images, PDF page renderings, diagrams, audio, or video.

## Best Practices
1. **Name the media type and goal clearly:** Specify what to inspect (UI layout, chart series, table values, spoken action items).
2. **Anchor findings to locations:** Ask for panel positions, labels, axis units, page numbers, or timestamps so claims can be checked by a human.
3. **Require uncertainty reporting:** Small fonts, cropped screenshots, low-resolution scans, and overlapping audio cause silent errors. Instruct the model to mark unclear regions `uncertain` instead of guessing.
4. **Match resolution/detail to the task:** High detail for dense tables, code screenshots, or fine diagrams; lower detail when summarizing broad scenes.
5. **Pair with structured schemas when extracting values:** Include types, units, and `null` defaults for unreadable fields.

## Sources
- [Google Gemini Prompt Design Strategies](https://ai.google.dev/gemini-api/docs/prompting-strategies)
