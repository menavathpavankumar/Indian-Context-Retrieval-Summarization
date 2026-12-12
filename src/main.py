"""
Task 3: English & Devanagari OCR & Text Preparation
====================================================
Main pipeline orchestrator. Implements the full extract_and_prepare() API contract.

Usage:
    python src/main.py                          # Batch process with Tesseract (baseline)
    python src/main.py --engine transformer     # Batch process with Surya Transformer OCR
"""
import os
import sys
import json
import argparse
import pymupdf as fitz  # PyMuPDF - used for page-level provenance

from router import route_document
from extractor import extract_text_direct
from ocr_baseline import run_tesseract_ocr, run_ocr_with_confidence, _process_image_3path
from linguistics import detect_script, detect_language
from normalizer import normalize_text
from deduplicator import Deduplicator

# Optional: Transformer OCR engine (Surya)
try:
    from transformer_ocr import TransformerOCREngine, SURYA_AVAILABLE
except ImportError:
    SURYA_AVAILABLE = False


# ---------------------------------------------------------------------------
# Passage Chunker: splits a wall of text into granular passages (~150-300 words)
# ---------------------------------------------------------------------------
def chunk_into_passages(text, max_words=250, overlap_words=30):
    """
    Splits extracted text into overlapping passages for downstream Task 4 
    vector embedding. Each passage is a semantically meaningful chunk.
    
    Strategy:
      1. Try to split on paragraph boundaries (double newlines) first.
      2. If a paragraph exceeds max_words, split it on sentence boundaries.
      3. Add a small word overlap between chunks for retrieval continuity.
    """
    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]
    
    passages = []
    current_chunk = []
    current_word_count = 0
    
    for para in paragraphs:
        para_words = para.split()
        
        # If adding this paragraph would exceed the limit, flush the current chunk
        if current_word_count + len(para_words) > max_words and current_chunk:
            passage_text = '\n'.join(current_chunk)
            passages.append(passage_text)
            
            # Overlap: carry the last few words into the next chunk
            last_words = passage_text.split()[-overlap_words:]
            current_chunk = [' '.join(last_words)]
            current_word_count = len(last_words)
        
        current_chunk.append(para)
        current_word_count += len(para_words)
    
    # Don't forget the last chunk
    if current_chunk:
        passages.append('\n'.join(current_chunk))
    
    # If the text was too short to chunk, return it as a single passage
    if not passages and text.strip():
        passages = [text.strip()]
    
    return passages


# ---------------------------------------------------------------------------
# Core OCR extraction with confidence (page-level for PDFs)
# ---------------------------------------------------------------------------
def _extract_with_confidence_tesseract(file_path):
    """
    Runs Tesseract OCR with per-page confidence tracking.
    Returns: list of (page_text, confidence, page_number) tuples
    """
    from PIL import Image
    ext = os.path.splitext(file_path)[1].lower()
    pages = []
    
    if ext in ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']:
        image = Image.open(file_path)
        text, conf, reliability = run_ocr_with_confidence(image, lang='hin+eng')
        text = normalize_text(text)
        pages.append((text, conf, 1))
        
    elif ext == '.pdf':
        doc = fitz.open(file_path)
        for i in range(len(doc)):
            page = doc[i]
            zoom = 2.0
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat)
            mode = "RGBA" if pix.alpha else "RGB"
            img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
            
            text, conf, reliability = run_ocr_with_confidence(img, lang='hin+eng')
            text = normalize_text(text)
            pages.append((text, conf, i + 1))
    
    return pages


def _extract_with_confidence_transformer(file_path, engine):
    """
    Runs Surya Transformer OCR with confidence tracking.
    Returns: list of (page_text, confidence, page_number) tuples
    """
    from PIL import Image
    ext = os.path.splitext(file_path)[1].lower()
    pages = []
    
    if ext in ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']:
        text, conf = engine.extract_document(file_path)
        text = normalize_text(text)
        pages.append((text, conf * 100 if conf <= 1.0 else conf, 1))  # Normalize to 0-100 scale
        
    elif ext == '.pdf':
        doc = fitz.open(file_path)
        for i in range(len(doc)):
            page = doc[i]
            zoom = 2.0
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat)
            mode = "RGBA" if pix.alpha else "RGB"
            img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
            
            # Save temp image for Surya
            temp_path = f"_temp_page_{i}.png"
            img.save(temp_path)
            try:
                text, conf = engine.extract_document(temp_path)
                text = normalize_text(text)
                pages.append((text, conf * 100 if conf <= 1.0 else conf, i + 1))
            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
    
    return pages


# ---------------------------------------------------------------------------
# Main API Contract: extract_and_prepare()
# ---------------------------------------------------------------------------
def extract_and_prepare(document_path, engine_type="tesseract", 
                        transformer_engine=None, deduplicator=None):
    """
    Main entry point for Task 3 text extraction.
    
    API Contract (as per Task 3 Problem Statement):
        extract_and_prepare(document) -> passages with provenance and OCR confidence
    
    Args:
        document_path: Path to the input document (HTML/PDF/Image)
        engine_type: "tesseract" (classical baseline) or "transformer" (Surya)
        transformer_engine: Pre-loaded TransformerOCREngine instance (if using transformer)
        deduplicator: Deduplicator instance for near-duplicate removal
    
    Returns:
        dict with structured passages, metadata, and provenance
    """
    filename = os.path.basename(document_path)
    print(f"--- Processing: {filename} ---")
    
    # Step 1: Route the document
    route = route_document(document_path)
    print(f"  Route: {route}")
    
    # Step 2: Extract text with confidence scores
    all_passages = []
    
    if route == 'DIRECT_EXTRACTION':
        # Direct extraction (HTML/text-PDFs) -- no OCR confidence needed
        raw_text = extract_text_direct(document_path)
        raw_text = normalize_text(raw_text)
        
        # Detect script and language on the full text
        script = detect_script(raw_text)
        language = detect_language(raw_text)
        
        # Chunk into passages
        chunks = chunk_into_passages(raw_text)
        for idx, chunk in enumerate(chunks):
            passage = {
                "passage_id": f"{filename}_p1_chunk{idx+1}",
                "source_file": filename,
                "source_path": document_path,
                "page_number": None,  # Not applicable for HTML
                "extraction_method": "DIRECT_EXTRACTION",
                "ocr_engine": None,
                "detected_script": detect_script(chunk),
                "detected_language": detect_language(chunk),
                "ocr_confidence": 100.0,  # Direct extraction = perfect confidence
                "reliability": "HIGH",
                "text": chunk,
                "word_count": len(chunk.split())
            }
            all_passages.append(passage)
    
    elif route == 'OCR_REQUIRED':
        # OCR extraction with per-page confidence
        if engine_type == "transformer" and transformer_engine and SURYA_AVAILABLE:
            pages = _extract_with_confidence_transformer(document_path, transformer_engine)
            ocr_engine_name = "SURYA_TRANSFORMER"
        else:
            pages = _extract_with_confidence_tesseract(document_path)
            ocr_engine_name = "TESSERACT_BASELINE"
        
        for page_text, page_conf, page_num in pages:
            if not page_text.strip():
                continue
                
            # Determine reliability flag
            if page_conf >= 80.0:
                reliability = "HIGH"
            elif page_conf >= 60.0:
                reliability = "MEDIUM"
            else:
                reliability = "LOW"
            
            # Chunk the page text into passages
            chunks = chunk_into_passages(page_text)
            for idx, chunk in enumerate(chunks):
                passage = {
                    "passage_id": f"{filename}_p{page_num}_chunk{idx+1}",
                    "source_file": filename,
                    "source_path": document_path,
                    "page_number": page_num,
                    "extraction_method": "OCR",
                    "ocr_engine": ocr_engine_name,
                    "detected_script": detect_script(chunk),
                    "detected_language": detect_language(chunk),
                    "ocr_confidence": round(page_conf, 2),
                    "reliability": reliability,
                    "text": chunk,
                    "word_count": len(chunk.split())
                }
                all_passages.append(passage)
    
    # Step 3: Near-duplicate removal via MinHash LSH
    unique_passages = []
    duplicates_removed = 0
    
    for passage in all_passages:
        if deduplicator:
            is_unique = deduplicator.process_document(
                passage["passage_id"], passage["text"]
            )
            if not is_unique:
                duplicates_removed += 1
                continue
        unique_passages.append(passage)
    
    # Step 4: Compute document-level summary statistics
    total_words = sum(p["word_count"] for p in unique_passages)
    avg_confidence = 0.0
    if unique_passages:
        conf_scores = [p["ocr_confidence"] for p in unique_passages]
        avg_confidence = round(sum(conf_scores) / len(conf_scores), 2)
    
    # Determine dominant script and language
    dominant_script = "Unknown"
    dominant_language = "Unknown"
    if unique_passages:
        from collections import Counter
        scripts = Counter(p["detected_script"] for p in unique_passages)
        languages = Counter(p["detected_language"] for p in unique_passages)
        dominant_script = scripts.most_common(1)[0][0]
        dominant_language = languages.most_common(1)[0][0]
    
    # Step 5: Package the final output
    result = {
        "document_id": filename,
        "source_path": document_path,
        "extraction_method": route,
        "ocr_engine": unique_passages[0]["ocr_engine"] if unique_passages and unique_passages[0].get("ocr_engine") else None,
        "dominant_script": dominant_script,
        "dominant_language": dominant_language,
        "total_passages": len(unique_passages),
        "duplicates_removed": duplicates_removed,
        "total_words": total_words,
        "avg_ocr_confidence": avg_confidence,
        "reliability": "HIGH" if avg_confidence >= 80 else ("MEDIUM" if avg_confidence >= 60 else "LOW"),
        "passages": unique_passages
    }
    
    print(f"  Engine: {result.get('ocr_engine', 'DIRECT')}")
    print(f"  Passages: {result['total_passages']} | Duplicates removed: {duplicates_removed}")
    print(f"  Script: {dominant_script} | Language: {dominant_language}")
    print(f"  Confidence: {avg_confidence}% ({result['reliability']})")
    
    return result


# ---------------------------------------------------------------------------
# Batch Processing CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Task 3: OCR & Text Preparation Pipeline")
    parser.add_argument("--engine", choices=["tesseract", "transformer"], default="tesseract",
                        help="OCR engine to use (default: tesseract)")
    parser.add_argument("--data-dir", default=None,
                        help="Directory containing input documents (default: DATA_NEW/)")
    parser.add_argument("--output-dir", default=None,
                        help="Directory for JSON output (default: output/)")
    parser.add_argument("--dedup-threshold", type=float, default=0.85,
                        help="MinHash LSH similarity threshold for deduplication (default: 0.85)")
    args = parser.parse_args()
    
    # Resolve directories
    project_root = os.path.dirname(os.path.dirname(__file__))
    data_dir = args.data_dir or os.path.join(project_root, 'DATA_NEW')
    output_dir = args.output_dir or os.path.join(project_root, 'output')
    os.makedirs(output_dir, exist_ok=True)
    
    if not os.path.exists(data_dir):
        print(f"Error: Data directory not found: {data_dir}")
        sys.exit(1)
    
    # Initialize deduplicator
    dedup = Deduplicator(threshold=args.dedup_threshold)
    
    # Initialize transformer engine if requested
    transformer_engine = None
    if args.engine == "transformer":
        if SURYA_AVAILABLE:
            transformer_engine = TransformerOCREngine(languages=["hi", "en"])
        else:
            print("Warning: surya-ocr not installed. Falling back to Tesseract.")
            args.engine = "tesseract"
    
    print(f"Pipeline initialized:")
    print(f"  Engine: {args.engine.upper()}")
    print(f"  Data:   {data_dir}")
    print(f"  Output: {output_dir}")
    print(f"  Dedup:  threshold={args.dedup_threshold}")
    print("=" * 60 + "\n")
    
    # Process all files
    all_results = []
    supported_exts = ('.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.html', '.htm', '.pdf')
    
    for root, _, files in os.walk(data_dir):
        for filename in sorted(files):
            if not filename.lower().endswith(supported_exts):
                continue
            
            file_path = os.path.join(root, filename)
            
            try:
                result = extract_and_prepare(
                    file_path,
                    engine_type=args.engine,
                    transformer_engine=transformer_engine,
                    deduplicator=dedup
                )
                all_results.append(result)
                
                # Save individual JSON for Task 4 handoff
                json_filename = os.path.splitext(filename)[0] + "_extracted.json"
                json_path = os.path.join(output_dir, json_filename)
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
                    
            except Exception as e:
                print(f"  ERROR processing {filename}: {e}")
            
            print()
    
    # Write master summary
    summary = {
        "pipeline_engine": args.engine.upper(),
        "dedup_threshold": args.dedup_threshold,
        "total_documents": len(all_results),
        "total_passages": sum(r["total_passages"] for r in all_results),
        "total_duplicates_removed": sum(r["duplicates_removed"] for r in all_results),
        "total_words": sum(r["total_words"] for r in all_results),
        "documents": [
            {
                "file": r["document_id"],
                "script": r["dominant_script"],
                "language": r["dominant_language"],
                "passages": r["total_passages"],
                "confidence": r["avg_ocr_confidence"],
                "reliability": r["reliability"]
            }
            for r in all_results
        ]
    }
    
    summary_path = os.path.join(output_dir, "pipeline_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    
    print("=" * 60)
    print("BATCH PROCESSING COMPLETE")
    print(f"  Documents processed: {summary['total_documents']}")
    print(f"  Total passages:      {summary['total_passages']}")
    print(f"  Duplicates removed:  {summary['total_duplicates_removed']}")
    print(f"  Total words:         {summary['total_words']}")
    print(f"  Output directory:    {output_dir}")
    print(f"  Summary:             {summary_path}")
