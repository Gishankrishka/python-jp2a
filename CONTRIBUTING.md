# Contributing to python-jp2a

Thank you for considering contributing to **python-jp2a**! Bug reports, feature requests, documentation improvements, and pull requests are all welcome.

## Ways to Contribute

- **Report bugs** using the [Bug Report](.github/ISSUE_TEMPLATE/bug_report.yml) issue template.
- **Suggest features** using the [Feature Request](.github/ISSUE_TEMPLATE/feature_request.yml) issue template.
- **Improve documentation** in `README.md`, `CONTRIBUTING.md`, or inline docstrings.
- **Submit code fixes or enhancements** via pull requests.

Please note that this project follows the [Code of Conduct](CODE_OF_CONDUCT.md). For security vulnerabilities, see [SECURITY.md](SECURITY.md) instead of opening a public issue.

## Local Development Setup

1. Fork and clone the repository:

   ```bash
   git clone https://github.com/<your-username>/python-jp2a.git
   cd python-jp2a
   ```

2. Create a virtual environment and install dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python3 -m pip install --upgrade pip
   python3 -m pip install -e ".[video]" pytest build
   ```

   For image-only development (without OpenCV):

   ```bash
   python3 -m pip install -e . pytest build
   ```

3. (Optional) Install **FFmpeg** (`ffmpeg`, `ffplay`, `ffprobe`) so audio extraction and video diagnostic tests run end-to-end instead of being skipped.

## Running Tests & Checks

Before opening a pull request, please run:

```bash
# Run the test suite
python3 -m pytest test -v

# Check the Linux installer syntax and preview commands
bash -n install.sh
./install.sh --dry-run

# Verify package metadata and wheel/sdist build
python3 -m build --no-isolation --outdir /tmp/jp2a-dist
```

## Guidelines

- Keep changes focused and minimal; avoid unrelated refactoring.
- Keep `jp2a/jp2a.py` compatible with Python 3.9+ and avoid unnecessary dependencies.
- Route CLI errors and verbose/debug messages to `stderr`, and exit with a non-zero status code on failure.
- Avoid `shell=True` when invoking external commands (`ffmpeg`, `ffplay`, `ffprobe`).
- Add or update tests in `test/` for any bug fix or new feature.
- Update `README.md` if CLI flags, installation steps, or behavior change.
- Keep `VERSION` in `jp2a/jp2a.py` and `version` in `pyproject.toml` in sync.

## Pull Request Process

1. Create a feature or fix branch from `main`:

   ```bash
   git checkout -b fix/short-description
   ```

2. Make your changes and write clear commit messages.
3. Ensure all checks in [Running Tests & Checks](#running-tests--checks) pass.
4. Push your branch and open a pull request filling out the PR template.
5. Respond to review feedback; once approved, a maintainer will merge it.

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
