# Data Flow

1. Ingest images from folder or API upload
2. Compute perceptual hash and cluster duplicates
3. Compute structural similarity from features
4. Compute semantic similarity from embeddings
5. OCR and extract invoice fields
6. Run validation/fraud rules
7. Persist in DB, return results
