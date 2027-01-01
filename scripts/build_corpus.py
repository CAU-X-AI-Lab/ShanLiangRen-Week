"""Rebuild assets/corpus.json.gz from the public USDA CSV downloads.

usage: python scripts/build_corpus.py <FNDDS 2021-2023 csv folder> <SR Legacy csv folder> <out.json.gz>
Both archives are at https://fdc.nal.usda.gov/download-datasets
"""
import sys

from weekplate.corpus import build_corpus

fndds, sr, out = sys.argv[1:4]
corpus = build_corpus(fndds, sr)
corpus.save(out)
print(len(corpus), "dishes written to", out)
