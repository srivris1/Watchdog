# Contributing

Start with a small failing example in a temporary folder. Use fake data, avoid submitting raw traces, and describe the collector, permissions, operating system and Python version. Run `python -m unittest discover -s tests -v` and `python -m benchmarks.planted` from a configured checkout before opening a pull request.

For new patterns, include a positive case and a similar ordinary filename that should stay quiet. For collectors, cover a helper process, an unrelated process, an access denial and shutdown. State whether the source reports attempts, opens or completed operations. Keep the JSONL fields compatible or update the schema version, documentation and fixtures together.

Changes to the model should include the data origin, label definition, held-out groups, precision, recall, false alarm rate and a baseline. Keep credentials and raw user logs out of the repository. Follow the [code of conduct](CODE_OF_CONDUCT.md).
