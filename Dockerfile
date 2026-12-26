# The flood model's computer-in-a-box: Python and the exact package versions in requirements.txt.
# Works on ordinary (x86-64) and ARM PCs. The project folder is attached when it runs, so the image
# holds no code, data or results.
# (the full image, not "slim", which lacks a system library the terrain reader needs)
FROM python:3.13-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg NUMBA_CACHE_DIR=/tmp/numba
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
WORKDIR /work
# Fail here, not halfway through a run, if anything is missing
RUN python -c "import rasterio, numba, pyarrow.dataset, scipy.optimize, shapely, matplotlib.pyplot, pandas, requests"
