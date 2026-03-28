# Intelligent Visual Deduplication & Document Validation System (Offline AI)

## Overview

Python project implementing image duplicate detection, tamper validation, OCR extraction and analysis.

## Quickstart

1. Install dependencies:
   - `pip install -r requirements.txt`
2. Start API server:
   - `uvicorn app.main:app --reload --port 8000`
3. Run pipeline script:
   - `python scripts/run_pipeline.py --input samples`

## Endpoints

- `POST /api/v1/dedupe` - upload images to detect groups
- `POST /api/v1/validate` - upload a document for OCR/fraud checks
