# Contributing to multicolor-name-sign

Contributions are welcome — bug fixes, new printer templates, tracing
improvements, additional tests, and documentation refinements all help.

## Development Setup

Python 3.10+ is required.

```bash
git clone https://github.com/spatchip/multicolor-name-sign.git
cd multicolor-name-sign
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python3 -m pip install -e ".[dev]"
```

## Running Tests

```bash
pytest -v
# or without pytest:
python3 -m unittest discover -s tests -v
```

If you have Bambu Studio installed locally, you can also run an end-to-end slice
check against an example config:

```bash
python3 signkit/sign.py configs/emma_journal_pen.json --out-dir /tmp/sign_test --slice
```

## Guidelines

- **Keep geometry reliable:** Changes to `signkit/sign.py` must preserve single
  connected piece output (`connected pieces: 1`), watertight meshes per colour
  slot, centred hanger lugs (`hanger hole centre x=0.000 mm`), and valid 3MF
  metadata (`Metadata/model_settings.config` XML and resized
  `flush_volumes_matrix` / `flush_volumes_vector`).
- **Keep `SKILL.md` concise:** Put detailed guides and edge-case notes in
  `references/` and link to them from `SKILL.md`.
- **Fonts & artwork licensing:** Only submit fonts with permissive open
  licences (e.g., SIL OFL 1.1) along with their licence text and an entry in
  `NOTICE.md`. Clearly disclose any AI-generated sample imagery in
  `assets/art/README.md` and `NOTICE.md`.
- **Add tests:** Include unit/integration tests in `tests/test_signkit.py` for
  new config options or bug fixes.

## Pull Requests

1. Fork the repository and create a topic branch from `main`.
2. Make focused commits with clear messages.
3. Verify `pytest -v` passes locally.
4. Open a Pull Request describing the change and how you tested it.
