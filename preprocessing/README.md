# Visual Analysis And Grouping

UniUI assumes visual analysis is completed before DSL synthesis. The required preprocessing outputs are:

- `grouping_json`: first-level functional grouping metadata.
- `grouping_image`: the screenshot with functional group annotations.
- `uied_json`: atomic UI element detection metadata.
- `uied_image`: the screenshot with atomic UI element annotations.

The Web data source used by the paper is Design2Code. The grouping/UIED preprocessing artifact used before UniUI is distributed separately:

```text
https://figshare.com/s/1bae19e8622feba74445
```

Download that tool, follow its own environment setup, and run it on your screenshot dataset before invoking UniUI. Keep the downloaded tool, datasets, and generated grouping outputs outside this repository or under ignored output directories.

## Expected Layout

One convenient layout is:

```text
data/
  screenshots/
    0.png
    1.png
  grouping/
    0.png
    0_function.json
    1.png
    1_function.json
  uied/
    0.png
    0.json
    1.png
    1.json
```

Then pass the corresponding paths into `python -m uniui.pipeline`.

## Wrapper Script

`scripts/run_grouping.py` is a thin command-template wrapper. It does not implement grouping itself; it only helps batch-call an external grouping/UIED tool in a reproducible way.

Example:

```bash
python scripts/run_grouping.py \
  --images data/screenshots \
  --output-dir data/grouping \
  --command "python path/to/grouping_tool/main.py --input {image} --output {output_dir}"
```

Supported placeholders:

- `{image}`: input screenshot path.
- `{output_dir}`: output directory.
- `{sample_id}`: screenshot stem.

Use the same pattern for UIED or any detector that produces the required atomic component JSON/image files.
