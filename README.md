# Task 3: English & Devanagari OCR & Text Preparation

**Parent Project:** Indian-Context-Aware Multilingual and Multimodal Web Retrieval & Summarization (B.Tech Project)

## Problem Statement

Convert webpages, text PDFs, scanned PDFs, and images into clean machine-readable text, with special emphasis on English and Devanagari (Hindi/Sanskrit) material encountered during live web retrieval.

**Research Question:** How accurately and efficiently can open OCR systems extract English and Devanagari text from heterogeneous web documents in an on-the-fly setting?

**Expected Deliverable:** A callable module/API — `extract_and_prepare(document) → passages with provenance and OCR confidence`.

## Main Activities

- Automatically detect whether a PDF already contains usable text or requires OCR
- Evaluate a freely available transformer-based OCR engine against a classical non-transformer baseline
- Process printed Devanagari, scanned Hindi/Sanskrit books, English scans, mixed-script pages, and text embedded in photographs
- Preserve page/image provenance so extracted text can be traced back to its source
- Record OCR confidence when available and flag low-confidence text
- Normalize Unicode, remove obvious OCR artefacts, repair line/paragraph breaks, and prepare clean passages
- Perform basic exact/near-duplicate text removal so copied pages are not over-counted

## Pipeline Architecture

```
Input Document (HTML / PDF / Image)
       │
       ▼
┌──────────────────┐
│     Router       │  Analyzes file type + PDF text-layer density
│   (router.py)    │  Routes to DIRECT_EXTRACTION or OCR_REQUIRED
└────────┬─────────┘
         │
    ┌────┴────┐
    │         │
    ▼         ▼
┌────────┐ ┌────────────────────────────┐
│ Direct │ │ OCR Engine (selectable)    │
│ Extract│ │                            │
│        │ │ --engine tesseract         │
│extrac- │ │   3-Path OpenCV + Tesseract│
│tor.py  │ │   (Otsu / Adaptive / Raw)  │
│        │ │                            │
│        │ │ --engine transformer       │
│        │ │   Surya Vision Transformer │
│        │ │   (native Hindi/English)   │
└────────┘ └────────────────────────────┘
    │         │
    └────┬────┘
         │
         ▼
┌──────────────────┐
│   Normalizer     │  Unicode NFC, artifact cleanup, line-break repair
│ (normalizer.py)  │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│   Linguistics    │  Script detection (Latin / Devanagari / Mixed)
│ (linguistics.py) │  Language detection (English / Hindi / Sanskrit)
└────────┬─────────┘  Lexical markers: Nuqta, Avagraha, Visarga
         │
         ▼
┌──────────────────┐
│ Passage Chunker  │  Splits text into ~250-word overlapping passages
│   (main.py)      │  Tags each with page number, source file, confidence
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Deduplicator    │  MinHash LSH near-duplicate removal
│(deduplicator.py) │  Jaccard similarity threshold (default 0.85)
└────────┬─────────┘
         │
         ▼
  Output JSON (per-document)
  + pipeline_summary.json
```

## Project Structure

```
TASK-3_BTP/
├── src/
│   ├── main.py              # Pipeline orchestrator and extract_and_prepare() API
│   ├── router.py            # Routes documents to correct extraction path
│   ├── extractor.py         # Direct text extraction (HTML via BeautifulSoup, PDF via PyMuPDF)
│   ├── ocr_baseline.py      # Tesseract OCR with 3-path OpenCV preprocessing
│   ├── transformer_ocr.py   # Surya Vision Transformer OCR engine
│   ├── normalizer.py        # Unicode normalization and OCR artifact cleanup
│   ├── linguistics.py       # Script and language detection (lexical heuristics)
│   ├── deduplicator.py      # MinHash LSH near-duplicate removal
│   └── evaluate.py          # Formal CER/WER evaluation suite
├── data/
│   ├── html/simpleHtml/     # Test HTML files (English, Hindi, Sanskrit)
│   ├── images/
│   │   ├── english/         # English test images + ground-truth (.gt.txt)
│   │   ├── hindi/           # Hindi test images + ground-truth
│   │   ├── sanskrit/        # Sanskrit test images + ground-truth
│   │   └── mixed/           # Mixed-script test images
│   └── PDFs/                # Digital and scanned test PDFs
├── DATA_NEW/                # Extended dataset (HTML, images, PDFs from web retrieval)
├── output/                  # Generated pipeline output (JSON per document)
├── requirements.txt
└── README.md
```

## Tech Stack

| Component | Technology |
|---|---|
| Language | Python 3.10+ |
| Classical OCR | Tesseract OCR with 3-path OpenCV preprocessing |
| Transformer OCR | Surya OCR (Vision Transformer, Docker-based inference) |
| PDF Processing | PyMuPDF (`fitz`) |
| HTML Parsing | BeautifulSoup4 |
| Computer Vision | OpenCV, NumPy, Pillow |
| Language Detection | Custom lexical heuristics (Unicode block analysis, Nuqta/Avagraha/Visarga markers, Hindi stopword frequency) |
| Deduplication | `datasketch` (MinHash LSH, 128 permutations, 3-word shingling) |
| Evaluation Metrics | `jiwer` (Character Error Rate, Word Error Rate) |

## Setup and Installation

### Prerequisites

- Python 3.10+
- Tesseract OCR installed and on system PATH
- Docker Desktop (required for Surya transformer OCR inference)

### 1. Install Tesseract OCR

Download from: https://github.com/UB-Mannheim/tesseract/wiki

During installation, enable the following language packs:
- English (`eng`)
- Hindi (`hin`)
- Sanskrit (`san`)
- Devanagari script (`script/Devanagari`)

### 2. Install Python Dependencies

```bash
# Create and activate virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux/Mac

# Install all dependencies
pip install -r requirements.txt
```

### 3. Docker (for Surya Transformer OCR)

Surya OCR v0.22.1 delegates model inference to Docker. Ensure Docker Desktop is running before using `--engine transformer`.

## Usage

### Batch Processing with Tesseract (Classical Baseline)

```bash
cd src
python main.py
```

### Batch Processing with Surya (Transformer)

```bash
cd src
python main.py --engine transformer
```

### Formal Evaluation (Tesseract vs Transformer)

```bash
cd src
python evaluate.py                    # Tesseract only
python evaluate.py --transformer      # Side-by-side comparison
```

### CLI Options

| Flag | Description | Default |
|---|---|---|
| `--engine` | OCR engine: `tesseract` or `transformer` | `tesseract` |
| `--data-dir` | Input document directory | `DATA_NEW/` |
| `--output-dir` | Output JSON directory | `output/` |
| `--dedup-threshold` | MinHash similarity threshold for deduplication | `0.85` |

## Output Format

Each document produces a structured JSON file in `output/`. A `pipeline_summary.json` aggregates statistics across all documents.

**Per-document JSON structure:**

```json
{
  "document_id": "hin1.jpeg",
  "extraction_method": "OCR_REQUIRED",
  "ocr_engine": "TESSERACT_BASELINE",
  "dominant_script": "Devanagari",
  "dominant_language": "Hindi",
  "total_passages": 3,
  "duplicates_removed": 0,
  "total_words": 487,
  "avg_ocr_confidence": 72.15,
  "reliability": "MEDIUM",
  "passages": [
    {
      "passage_id": "hin1.jpeg_p1_chunk1",
      "page_number": 1,
      "detected_script": "Devanagari",
      "detected_language": "Hindi",
      "ocr_confidence": 72.15,
      "reliability": "MEDIUM",
      "text": "...",
      "word_count": 189
    }
  ]
}
```

**Reliability levels** (based on OCR confidence):
- **HIGH** (confidence >= 80%): Text can be used directly
- **MEDIUM** (confidence 50-80%): Text is usable but may contain errors
- **LOW** (confidence < 50%): Text is unreliable and flagged for review

## How Each Module Works

### Router (`router.py`)
Examines the file extension and, for PDFs, checks the density of the embedded text layer. If the extracted text exceeds 50 characters, the document is routed to direct extraction; otherwise, it is sent through the OCR pipeline.

### HTML Extraction (`extractor.py`)
Strips structural boilerplate (`<nav>`, `<footer>`, `<script>`, `<style>`, sidebar elements) using BeautifulSoup to isolate the primary body text.

### Classical OCR Baseline (`ocr_baseline.py`)
Applies a 3-path OpenCV preprocessing strategy to maximize character recognition accuracy:
1. **Otsu Thresholding** — Global binarization for uniformly lit scans and signs.
2. **Adaptive Gaussian Thresholding** — Localized binarization for uneven lighting and shadows.
3. **Raw Grayscale** — Unprocessed path for clean digital screenshots.

All three paths are run in parallel. The engine evaluates output quality (prioritizing average word length to filter background noise) and selects the highest-fidelity result. Tesseract is invoked with multiple Page Segmentation Modes (PSM 3, 6, 4) for robustness.

### Transformer OCR (`transformer_ocr.py`)
Uses Surya OCR, a Vision Transformer that natively supports 90+ languages including Hindi and English. Unlike Tesseract, it uses attention-based language context to predict word boundaries, which solves the Devanagari Shirorekha (connected headline) spacing problem that classical OCR struggles with.

The engine also includes an EasyOCR fallback (ResNet + BiLSTM + Attention) for environments without Docker.

### Normalization (`normalizer.py`)
Applies Unicode NFC normalization to properly compose Devanagari combining characters (matras, halants). Also collapses erratic whitespace, strips common OCR border hallucinations, and repairs broken line/paragraph boundaries.

### Language Detection (`linguistics.py`)
Custom lexical heuristics to distinguish between English, Hindi, and Sanskrit:
- **Script Detection:** Unicode block analysis to classify text as Latin, Devanagari, Mixed, or Other.
- **Hindi vs Sanskrit Disambiguation:**
  - **Nuqta (&#x093C;):** Present in Hindi (Perso-Arabic loanwords like &#x0958;, &#x095B;), absent in classical Sanskrit.
  - **Avagraha (&#x093D;), Visarga (&#x0903;), Double Danda (&#x0965;):** Sanskrit-specific orthographic markers.
  - **Hindi Stopword Frequency:** Statistical count of common Hindi function words (&#x0915;&#x093E;, &#x0915;&#x0947;, &#x0915;&#x0940;, &#x0939;&#x0948;, &#x092E;&#x0947;&#x0902;, &#x0938;&#x0947;, etc.).

### Deduplication (`deduplicator.py`)
Uses MinHash Locality-Sensitive Hashing (LSH) to detect near-duplicate passages across documents. Text is shingled into 3-word n-grams, compressed into 128-permutation MinHash signatures, and compared using approximate Jaccard similarity (default threshold: 0.85).

### Passage Chunking (`main.py`)
Splits extracted text into ~250-word passages with a 30-word overlap between consecutive chunks, optimized for downstream vector embedding (Task 4). Each passage carries full provenance metadata: source file, page number, extraction method, OCR engine, confidence score, and reliability flag.

## Evaluation Results

The evaluation suite (`evaluate.py`) benchmarks both OCR engines against manually transcribed ground-truth files across 7 test images (2 English, 3 Hindi, 2 Sanskrit).

### Metrics

| Metric | Description |
|---|---|
| CER (%) | Character Error Rate — fraction of characters that are wrong |
| WER (%) | Word Error Rate — fraction of words that are wrong |
| Confidence (%) | OCR engine's self-reported confidence score |
| Latency (s) | Wall-clock processing time per image |

### Per-Image Results

| Test | Language | Tesseract CER | Tesseract WER | Surya CER | Surya WER |
|---|---|---|---|---|---|
| eng1 | English | 5.00% | 47.62% | **0.71%** | **4.76%** |
| eng2 | English | 53.01% | 96.67% | **2.41%** | **13.33%** |
| hin1 | Hindi | 3.68% | 21.43% | **0.00%** | **0.00%** |
| hin2 | Hindi | 5.13% | 18.75% | **0.00%** | **0.00%** |
| hin4 | Hindi | 81.25% | 100.00% | **0.00%** | **0.00%** |
| san1 | Sanskrit | 11.18% | 72.22% | **1.86%** | **33.33%** |
| san2 | Sanskrit | 5.95% | 35.71% | **2.38%** | **21.43%** |

### Per-Script Averages

| Engine | Script | Avg CER | Avg WER | Avg Confidence |
|---|---|---|---|---|
| Tesseract (Baseline) | Devanagari | 21.44% | 49.62% | 80.58% |
| **Surya (Transformer)** | **Devanagari** | **0.85%** | **10.95%** | **95.40%** |
| Tesseract (Baseline) | Latin (English) | 29.00% | 72.14% | 94.16% |
| **Surya (Transformer)** | **Latin (English)** | **1.56%** | **9.04%** | **95.43%** |

### Key Findings

1. **Devanagari CER reduced by 96%:** The Vision Transformer reduced Devanagari character error rate from 21.44% to 0.85%.
2. **Robustness on stylized text:** On `hin4` (stylized Hindi in a photograph), Tesseract completely failed (81% CER, 100% WER) while Surya achieved exact match (0% CER, 0% WER).
3. **Sanskrit conjunct handling:** Surya accurately resolved complex ligatures and halant markers, lowering Sanskrit CER from ~8.5% to ~2.1%.
4. **Inference speed:** Surya steady-state inference (~0.8-1.6s per image) was faster than Tesseract's 3-path preprocessing pipeline (~1.5-4.3s).

### Creating Ground-Truth Files

Place a `.gt.txt` file alongside each test image with the manually transcribed text:

```
data/images/english/eng1.gt.txt    # Ground truth for eng1.jpeg
data/images/hindi/hin1.gt.txt      # Ground truth for hin1.jpeg
data/images/sanskrit/san1.gt.txt   # Ground truth for san1.jpeg
```

## Batch Pipeline Run

The pipeline was tested on the full `DATA_NEW/` dataset (15 documents: 3 HTML pages, 3 PDFs, 9 images) covering English, Hindi, Sanskrit, and mixed-script content.

**Results:**
- 15 documents processed
- 965 passages generated
- 6 near-duplicates detected and removed
- 234,473 total words extracted

## Known Limitations

1. **Surya requires Docker:** The transformer OCR engine delegates inference to Docker containers. Docker Desktop must be running.
2. **Tesseract Shirorekha problem:** The classical baseline struggles with Devanagari word spacing due to the connected headline (Shirorekha), leading to high WER on Devanagari text.
3. **Complex photographic backgrounds:** Both engines may misinterpret decorative elements as text in photographs with heavy backgrounds or watermarks.
4. **Short Sanskrit detection:** Very short Sanskrit phrases without explicit markers (Visarga, Avagraha, Double Danda) may be classified as "Sanskrit (Fallback)" with lower confidence.

## Contributors

This module is part of a larger collaborative project: **Indian-Context-Aware Multilingual and Multimodal Web Retrieval & Summarization** (B.Tech Project).

## License

This project is developed as part of an academic B.Tech Project (BTP).
