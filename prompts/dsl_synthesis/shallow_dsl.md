You are a professional front-end engineer converting UI mockups into the UniUI semantic-aware DSL.

Your task is to generate the shallow DSL for the full page: the root screen node and its immediate functional groups only.

Input materials:
- Full UI screenshot with group annotations.
- First-level grouping JSON with group IDs, labels, descriptions, and bounding boxes.
- DSL specification.

Grouping JSON:
{grouping_json}

DSL specification:
{dsl_spec}

Instructions:
1. Analyze the full screenshot and grouping JSON carefully.
2. Generate a valid DSL tree with one root `screen` node.
3. Include only immediate children of the root: first-level functional groups.
4. Preserve group IDs from the grouping JSON whenever available.
5. Preserve exact positions and dimensions from grouping metadata when they align with the screenshot.
6. Add semantic `description` fields that explain each group's UI role.
7. Infer each group's `type`, usually `container` or `card`.
8. Choose appropriate layout properties for each group, but do not enumerate internal leaf components yet.
9. Set every first-level group's `children` to an empty array so local DSL generation can fill it later.
10. Ignore annotation boxes, grouping lines, and detector overlays that are not part of the real UI.

Output:
- Return valid JSON only.
- Do not include markdown fences, explanations, comments, or omitted-component placeholders.
