#!/bin/sh
# Container entrypoint: build the warehouse, then serve the dashboard.
#   - DATA_GOV_API_KEY set  -> pull today's real prices from data.gov.in
#   - otherwise             -> generate clearly-labelled sample data
set -e
if [ -n "$DATA_GOV_API_KEY" ]; then
  echo "Fetching today's mandi prices from data.gov.in..."
  python -m mandipulse.pipeline fetch || echo "Fetch failed - continuing with whatever bronze data exists"
fi
if [ -z "$(ls -A "${MANDIPULSE_DATA_DIR:-data}/bronze" 2>/dev/null)" ]; then
  echo "No real data available - generating sample data"
  python -m mandipulse.pipeline sample
fi
python -m mandipulse.pipeline build
exec streamlit run dashboard/app.py \
  --server.port "${PORT:-8501}" --server.address 0.0.0.0 \
  --server.headless true --browser.gatherUsageStats false
