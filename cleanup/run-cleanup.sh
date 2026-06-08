#!/usr/bin/env bash
set -euo pipefail

# Run this script in a local clone to perform the cleanup commit on branch public-release-clean.
# It assumes you have already fetched origin and that origin/publicize-for-release exists.

# Usage: ./run-cleanup.sh

# Create and switch to the branch (if not already checked out locally)
# git fetch origin
# git checkout -b public-release-clean origin/publicize-for-release

# Remove explicit files (ignore-unmatch avoids errors if not present)

git rm --ignore-unmatch \
  phase1_plan.md \
  phase2_1_plan.md \
  phase2_2_plan.md \
  phase2_3_plan.md \
  phase_2_3_plan_v2.md \
  phase_2_3_plan_v3.md \
  phase_2_3_plan_v4.md \
  phase_2_3_plan_v5.md \
  implementation_plan_v3.md \
  review.md \
  review_phase0.md \
  review_phase2_1.md \
  review_phase2_2.md \
  review_phase2_3.md \
  review_all_v1.md \
  Phase0_report.md \
  phase0_report.md \
  phase0_fix_report.md \
  phase0_final_report.md \
  Phase1_report.md \
  Phase2_1_report.md \
  Phase2_2_report.md \
  Phase2_3_report.md \
  Phase2_3_fix_report.md \
  Phase2_2_report.md || true

# Remove directories (recursively) and common generated files

git rm -r --ignore-unmatch backend/uploads || true
git rm -r --ignore-unmatch uploads || true
git rm -r --ignore-unmatch temp || true
git rm -r --ignore-unmatch logs || true
git rm -r --ignore-unmatch docs_v2 || true

# Remove docs pdfs
for f in $(git ls-files 'docs/*.pdf' || true); do
  git rm --ignore-unmatch "$f" || true
done

# Remove patterns (plan*, review*, phase*_report*, implementation_plan*, *_draft.md, *_wip.md, *memo*.md, *note*.md, *log*.md)
# Use git ls-files to find matching paths to avoid accidentally deleting unrelated files.

git ls-files | grep -E '(^|/)(plan.*\.md|review.*\.md|phase.*_report.*\.md|implementation_plan.*\.md|.*_draft\.md|.*_wip\.md|.*memo.*\.md|.*note.*\.md|.*log.*\.md)$' | xargs -r git rm --ignore-unmatch || true

# Remove build artifacts and OS files
git ls-files | grep -E '(^|/)(node_modules/|dist/|build/|\.DS_Store)$' | xargs -r git rm --ignore-unmatch || true

# Update .gitignore if needed (this will add common ignore entries)
cat > .gitignore <<'EOF'
# Local environment
.env
.env.local

# Python
__pycache__/
*.py[cod]

# Node
node_modules/
dist/
build/

# Uploads / runtime data
uploads/
backend/uploads/
temp/
logs/

# macOS
.DS_Store

# Others
*.log
EOF

# Stage .gitignore
git add .gitignore

# Final commit
git commit -m "Prepare public release: remove internal plans, reviews, reports, uploads and temp files; prune docs_v2 and binaries"

echo "Cleanup commit prepared on branch $(git rev-parse --abbrev-ref HEAD). Review changes with 'git show --name-only HEAD' or 'git status'."