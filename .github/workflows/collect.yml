name: collect-belib

# GitHub starts scheduled runs only every ~40 min in practice, not every 5.
# So each run keeps collecting every 5 minutes for ~45 minutes, saving after each pass.
# Runs overlap-free (concurrency) and back to back, which gives ~5-minute data all day.
on:
  schedule:
    - cron: "*/10 * * * *"
  workflow_dispatch: {}

permissions:
  contents: write

concurrency:
  group: collect-belib
  cancel-in-progress: false

jobs:
  collect:
    runs-on: ubuntu-latest
    timeout-minutes: 55
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Collect every 5 min for ~45 min
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          for pass in $(seq 1 9); do
            git pull --rebase -q || true
            python collect.py || echo "pass $pass failed, continuing"
            git add data state
            if ! git diff --cached --quiet; then
              git commit -q -m "belib $(date -u +%Y-%m-%dT%H:%MZ)"
              for i in 1 2 3; do git pull --rebase -q && git push -q && break; sleep 5; done
            fi
            [ "$pass" -lt 9 ] && sleep 290
          done
