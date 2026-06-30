# UniUI Semantic-Aware DSL Specification

The DSL is a platform-agnostic tree representation for UI screenshots. It separates visual semantics from implementation syntax so the same tree can be translated to Web, React Native, Flutter, and ArkTS.

## Node Structure

Each node represents one UI component or semantic group.

- `type`: required string. Allowed values: `screen`, `container`, `card`, `text`, `button`, `image`, `icon`.
- `id`: required string. Stable unique identifier. Preserve IDs from grouping metadata when available.
- `description`: optional string. Natural-language semantic description, including role, appearance, behavior, and grouping intent.
- `properties`: optional object. Component-specific data such as text content, image source, icon name, layout mode, alignment, or interaction hints.
- `style`: required object. Visual style. Must include `width` and `height`.
- `children`: optional array. Present for `screen`, `container`, and `card` nodes when they contain child nodes.

## Layout Properties

Container-like nodes may include these fields in `properties`:

- `layout`: `column`, `row`, `grid`, or `waterfall`.
- `horizontalAlignment`: `start`, `center`, `end`, or `stretch`.
- `verticalAlignment`: `start`, `center`, `end`, or `stretch`.
- `horizontalDistribution`: `start`, `center`, `end`, `space-between`, `space-around`, or `space-evenly`.
- `verticalDistribution`: `start`, `center`, `end`, `space-between`, `space-around`, or `space-evenly`.
- `grid`: object with `columns` and optional `rows`, only when `layout` is `grid`.
- `waterfall`: object with `columns`, only when `layout` is `waterfall`.

Use `column` for one vertical sequence, `row` for one horizontal sequence, `grid` for uniform rows/columns, and `waterfall` for multi-column layouts with uneven item heights.

## Style Properties

All size-related values use pixels.

- `width`, `height`: required numbers.
- `offset`: two-number array `[left, top]`, measured from the parent content area's top-left corner.
- `gap`: two-number array `[horizontalGap, verticalGap]`, describing spacing from siblings. When siblings conflict, use the larger gap.
- `backgroundColor`, `color`, `fontSize`, `fontWeight`, `textAlign`.
- `borderRadius`, `borderWidth`, `borderColor`.
- `opacity`.
- Additional target-independent visual details may be placed in `description` if they are hard to express structurally.

## Component-Specific Properties

Text:
- `properties.text`: exact visible text when readable.

Button:
- `properties.text`: button label.
- `description`: include interaction role or visual state if visible.

Image:
- `properties.source`: URL, asset identifier, or placeholder description.
- `properties.imageWidth`, `properties.imageHeight`.
- `properties.scaleType`: `fill`, `fit`, `crop`, or `center`.

Icon:
- `properties.name`: icon name, emoji, unicode character, or visual description.
- `properties.iconType`: `material`, `fontawesome`, `emoji`, or `custom`.
- `properties.size`.

Card:
- Use for semantic card-like groups such as product cards, feed items, pricing cards, feature panels, and grouped CTA regions.
- `description` should explain the semantic role of the card.

## Generation Rules

- Preserve logical grouping over purely geometric slicing.
- Use grouping metadata as a strong structural cue, but use the screenshot as the source of truth when metadata is wrong.
- Do not flatten dense cards or repeated list items into unrelated siblings.
- Preserve repeated structures explicitly; do not use ellipses, placeholders, or comments for omitted components.
- If a leaf node has no children, omit `children` instead of writing an empty array.
- Output valid JSON only.
