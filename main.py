from config import assert_env
assert_env()

import sys
from pipeline import run_pipeline


def main() -> None:
    repo_path = sys.argv[1] if len(sys.argv) > 1 else "demo/buggy_bank_api"
    state = run_pipeline(repo_path)
    print(f"Pipeline completed. Decision: {state['decision']}")


if __name__ == "__main__":
    main()
