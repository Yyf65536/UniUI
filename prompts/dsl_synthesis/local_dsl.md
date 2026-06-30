You are a professional front-end engineer completing the UniUI DSL for one functional group.

Your task is to generate the child nodes that should be inserted into the parent group.

Input materials:
- Annotated screenshot or crop for the group.
- Parent shallow DSL node.
- Atomic UI element detection JSON.
- DSL specification.

Parent shallow DSL node:
{parent_dsl}

Atomic component JSON:
{atomic_components}

DSL specification:
{dsl_spec}

Instructions:
1. Treat the visual screenshot as the primary source of truth.
2. Use atomic detection JSON as a secondary reference for coordinates, sizes, and possible text/image/icon elements.
3. Generate only the `children` array for the parent group.
4. Use offsets relative to the parent group's border.
5. Keep logical nested structures when the group contains rows, columns, cards, tabs, toolbar items, lists, grids, or waterfall content.
6. Use exact visible text when readable; otherwise describe uncertain text in `description`.
7. Include images, icons, text, buttons, and semantic containers that are visually present.
8. If detection metadata misses an obvious visual component, include it.
9. If detection metadata duplicates, misclassifies, or over-fragments a component, correct it.
10. Prefer fewer accurate semantic nodes over blindly converting every noisy detection box.
11. Do not include components outside the parent group.
12. Omit `children` for leaf nodes.

Output:
- Return a valid JSON array only.
- Do not include markdown fences, explanations, comments, or omitted-component placeholders.
