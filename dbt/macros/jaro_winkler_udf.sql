{% macro jaro_winkler_python_body() -%}
if a is None or b is None:
    return None
if not a or not b:
    return 0.0
if a == b:
    return 1.0
window = max(max(len(a), len(b)) // 2 - 1, 0)
matched_a = [False] * len(a)
matched_b = [False] * len(b)
matches = 0
for i, char in enumerate(a):
    for j in range(max(0, i - window), min(i + window + 1, len(b))):
        if not matched_b[j] and char == b[j]:
            matched_a[i] = True
            matched_b[j] = True
            matches += 1
            break
if not matches:
    return 0.0
left = [char for char, matched in zip(a, matched_a) if matched]
right = [char for char, matched in zip(b, matched_b) if matched]
transpositions = sum(x != y for x, y in zip(left, right)) // 2
score = (matches / len(a) + matches / len(b) + (matches - transpositions) / matches) / 3.0
if score > 0.7:
    prefix = 0
    for x, y in zip(a[:4], b[:4]):
        if x != y:
            break
        prefix += 1
    score += prefix * 0.1 * (1.0 - score)
return score
{%- endmacro %}

{% macro create_jaro_winkler_udf() -%}
{%- if target.type == 'databricks' -%}
CREATE OR REPLACE FUNCTION {{ adapter.quote(target.catalog) }}.{{ adapter.quote(target.schema) }}.jaro_winkler_similarity(a STRING, b STRING)
RETURNS DOUBLE
LANGUAGE PYTHON
AS $$
{{ jaro_winkler_python_body() }}
$$
{%- endif -%}
{%- endmacro %}
