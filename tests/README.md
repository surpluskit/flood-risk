# Tests

    docker run --rm -v "${PWD}:/work" flood-risk python -m unittest discover -s tests

GitHub runs the same tests on every push (`.github/workflows/tests.yml`). They take seconds and use no internet.

`samples/` holds a few real records from each source, for each state, as the source gave them in December 2026.
The `streams_*.gpkg` files are cut-down copies of USGS's state files with each file's own table layout: CT and NJ
name the key column `OBJECTID`, NY and PA name it `fid`. When a source changes its columns, add a sample of the
new kind beside the old one: the old one stays, because saved data still looks like that.
