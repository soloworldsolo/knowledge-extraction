# SoloWorld Knowledge Engine

Standalone evidence-grounded knowledge discovery proof of concept.

```bash
pip install -e ".[test]"
PYTHONPATH=src python -m knowledge_engine.cli smoke --pdf data/rajkumar.pdf --output outputs
PYTHONPATH=src python -m knowledge_engine.cli run --pdf data/rajkumar.pdf --output outputs
pytest -q
```

Ollama must run locally at `http://127.0.0.1:11434` with `qwen3.5:latest`.
