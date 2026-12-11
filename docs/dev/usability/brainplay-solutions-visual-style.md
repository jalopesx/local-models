# BrainPlay Solutions Visual Style

## Purpose

This guide defines the visual system for BrainPlay Solutions across presentations, reports, proposals, websites, and future HTML documents. The system is based on the light version of the **Intelligence in Depth** direction: serious, precise, innovative, and confident without relying on heavy black surfaces.

## Brand Character

The visual language combines four ideas:

- **Intelligence** through connected nodes, structured grids, and precise typography.
- **Movement** through a single golden signal line and flowing data landscapes.
- **Trust** through warm neutral backgrounds, strong contrast, and disciplined spacing.
- **Innovation** through asymmetric layouts, technical details, and selective red emphasis.

The overall impression should be premium and forward-looking, with enough restraint for enterprise consulting and enough energy for sports technology.

## Core Colour Palette

| Role | Colour | Hex | Use |
| --- | --- | --- | --- |
| Text | Deep Graphite | `#2B2B2B` | Headings, body copy, navigation, primary icons |
| Surface | Warm Stone | `#C7C1B6` | Secondary panels, rules, subtle backgrounds |
| Brand | Neural Red | `#D14233` | Key emphasis, nodes, active states, major accents |
| Signal | Signal Gold | `#F5B800` | Signal line, highlights, selected data, small accents |
| Paper | Warm Ivory | `#F6EFE3` | Main background for documents and light web sections |
| Canvas | Soft White | `#FFFDF9` | Reading surfaces, tables, cards, content areas |
| Muted Text | Slate | `#68645E` | Captions, metadata, secondary copy |
| Border | Pale Stone | `#DED8CF` | Dividers, table borders, form controls |

### Colour Proportions

- Warm Ivory and Soft White: 65 to 80 percent.
- Deep Graphite and Warm Stone: 15 to 25 percent.
- Neural Red: 5 to 10 percent.
- Signal Gold: below 5 percent.

Avoid large black backgrounds. Dark areas should anchor a composition rather than dominate it. Gold must remain an accent and should never become a large background field.

## Typography

### Office Documents

- **Headings:** Aptos Display Semibold or Aptos Semibold.
- **Body:** Aptos Regular.
- **Technical labels and data:** Consolas Regular or Aptos Mono when available.

### Website and HTML Documents

- **Headings:** Inter, Aptos Display, Arial, sans-serif.
- **Body:** Inter, Aptos, Arial, sans-serif.
- **Technical labels:** IBM Plex Mono, Consolas, monospace.

### Type Scale

Use a clear scale with generous line spacing:

- Display: 56 to 72 px on web, 36 to 46 pt in presentations.
- Page title: 38 to 48 px on web, 26 to 32 pt in documents.
- Section heading: 28 to 36 px on web, 20 to 26 pt in documents.
- Subheading: 20 to 24 px on web, 14 to 18 pt in documents.
- Body: 16 to 18 px on web, 10.5 to 12 pt in documents.
- Metadata: 12 to 14 px on web, 8.5 to 10 pt in documents.

Use sentence case. Avoid all caps except for short technical labels. Headings should be direct and should not end with a full stop.

## Graphic Language

### Neural Network

Use thin red lines with circular red nodes. The network should feel structured rather than decorative. Keep it near an edge, within a hero image, or in the lower third of a cover. Do not place dense network lines behind body text.

### Signal Line

Use one restrained golden curve or straight highlight to represent progress and activation. It should guide the eye through the composition. Avoid multiple competing gold lines.

### Data Landscape

A field of small red dots may form a gentle wave or horizon. Use it on covers, section dividers, or hero areas. Keep the pattern subtle on light surfaces and never reduce text contrast.

### Geometry

Prefer broad angled planes, asymmetric grids, and generous open space. Rounded corners should be modest, normally 6 to 12 px on web and 2 to 4 mm in print. Avoid glass effects, heavy shadows, and dense card grids.

## Logo Usage

- Use the original BrainPlay Solutions logo files without redrawing or recolouring them.
- Preserve the logo aspect ratio and clear space equal to the height of the letter B around the mark.
- Place the full logo on Warm Ivory, Soft White, or very light neutral backgrounds whenever possible.
- Use the symbol-only logo for favicons, page markers, and compact applications.
- Do not place the full-colour logo on red, gold, photographic, or visually busy backgrounds.
- Do not add shadows, outlines, glows, or effects to the logo.

## Layout Principles

1. Start with generous margins and a clear reading column.
2. Use typography and spacing before using borders or boxes.
3. Align content to a consistent grid.
4. Use Neural Red for decisions, highlights, and active states.
5. Use Signal Gold for one key visual cue per composition.
6. Keep large reading surfaces light.
7. Use charcoal only where stronger contrast or hierarchy is necessary.

## PowerPoint Guidance

- Use a 16:9 format.
- Keep titles at 30 pt or larger and body text at 17 pt or larger.
- Use one clear message per slide.
- Use the network motif on covers, section dividers, and closing slides only.
- Keep charts editable. Use Neural Red for the primary series, Warm Stone for context, and Signal Gold for a single highlighted value.
- Place the BrainPlay Solutions logo in the top-left or bottom-left corner, consistently throughout a deck.
- Use a small confidentiality footer on all content slides.

## Word Guidance

- Use Letter portrait pages unless a client requires A4.
- Use generous margins and a restrained header.
- Keep titles and headings in Deep Graphite.
- Use Neural Red for short labels, table headers, and selected emphasis.
- Use Signal Gold for a small page marker or accent only.
- Tables should use Deep Graphite or Neural Red headers, pale borders, and alternating warm neutral rows.
- Keep the confidentiality notice in the footer and include the full legal notice near the beginning of formal documents.

## Website and HTML Guidance

- Default to Warm Ivory or Soft White page backgrounds.
- Use Deep Graphite for text and navigation.
- Use Neural Red for primary calls to action and active states.
- Use Signal Gold for focus rings, selected metrics, and small highlights.
- Use broad sections and clear hierarchy instead of dense card layouts.
- Animate the signal line or nodes only when movement supports comprehension. Respect reduced-motion preferences.

## Accessibility

- Maintain a minimum contrast ratio of 4.5:1 for body text.
- Never use gold as body text on a light background.
- Do not rely on colour alone to communicate status.
- Keep focus indicators visible and use a two-colour focus treatment where possible.
- Provide alternative text for informative images and mark decorative patterns as decorative.
- Keep line lengths between 45 and 75 characters for sustained reading.

## Photography and Imagery

Use authentic enterprise technology, sports performance, and collaboration imagery. Prefer natural lighting, candid moments, and focused compositions. Avoid generic handshakes, artificial holograms, excessive blue lighting, and imagery that suggests science fiction rather than practical technology.

## Do and Avoid

### Do

- Use warm light surfaces and disciplined contrast.
- Keep layouts calm, precise, and purposeful.
- Let the logo, red nodes, and gold signal provide brand recognition.
- Use real data and realistic examples.

### Avoid

- Dominant black pages or slides.
- Blue and purple technology gradients.
- Neon effects, glassmorphism, or heavy shadows.
- Crowded dashboards and unnecessary cards.
- Decorative patterns behind long-form text.
- Recreating the logo with a different typeface or symbol.

## Reference Design Tokens

```css
--bps-graphite: #2b2b2b;
--bps-stone: #c7c1b6;
--bps-red: #d14233;
--bps-gold: #f5b800;
--bps-ivory: #f6efe3;
--bps-white: #fffdf9;
--bps-muted: #68645e;
--bps-border: #ded8cf;
```

## Consistency Check

Before publishing, confirm that the work uses the original logo, stays predominantly light, preserves strong text contrast, uses red and gold sparingly, and feels credible in both enterprise and sports contexts.
