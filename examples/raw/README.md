# Invented raw files of `examples/my_study.py`

Every value here is invented (a rise with a 10 min time constant, written by hand for the example): no measurement,
no paper. The accessions and gene names are real so that the names in the script read naturally.

- `sites.txt`: a MaxQuant-like `Phospho (STY)Sites.txt`, three sites, ten samples.
- `design.tsv`: the samples' condition, replicate and time (`ptmcurve convert --design`).
- `protein.csv`: total protein, one column per time (minutes), linear fold change.
- `rna.csv`: mRNA as a long table (`time`, `value`; hours), linear fold change.
- `mapping.csv`: a ptmweave mapping table for these four proteins, so that `ptmweave map` runs offline in CI. A real
  study leaves it out: ptmweave then uses its cached UniProt table.
