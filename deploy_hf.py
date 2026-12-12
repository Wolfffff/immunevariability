'''Upload the shiny app, with its data, to a Hugging Face Docker Space.

Usage: python deploy_hf.py <user-or-org>/<space-name> [--public]
Needs a write token from `hf auth login`.
'''

import argparse
import sys
from pathlib import Path

from huggingface_hub import HfApi

APP_DIR = Path(__file__).parent

# The preprocess scripts read the cluster's data directory, which the Space
# does not have, and the planning notes are for developers only.
IGNORE_PATTERNS = [
    '**/__pycache__/**',
    'preprocess.py',
    'preprocess_results.py',
    'deploy_hf.py',
    'DESIGN.md',
    'STATUS.md',
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo_id', help='Space id, for example my-user/variability-atlas')
    parser.add_argument('--public', action='store_true',
                        help='make the Space public when this script creates it')
    args = parser.parse_args()

    # The data files are gitignored, so a fresh clone does not have them.
    # Importing the app's data modules loads every file the app reads at
    # startup, so a missing, empty or broken file fails here, before upload.
    sys.path.insert(0, str(APP_DIR))
    import modules.data, modules.results_data  # noqa: F401, E401

    api = HfApi()
    api.create_repo(args.repo_id, repo_type='space', space_sdk='docker',
                    private=not args.public, exist_ok=True)
    # upload_folder stores large files with Git LFS without a local clone.
    # delete_patterns removes files that no longer exist here, so the Space
    # mirrors this directory.
    commit = api.upload_folder(
        repo_id=args.repo_id,
        repo_type='space',
        folder_path=APP_DIR,
        ignore_patterns=IGNORE_PATTERNS,
        delete_patterns=['*'],
        commit_message='Deploy shiny app',
    )
    print(f'Uploaded: {commit.commit_url}')
    print(f'Space: https://huggingface.co/spaces/{args.repo_id}')


if __name__ == '__main__':
    main()
