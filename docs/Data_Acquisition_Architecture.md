
# ScholarAI – Live MahaDBT 2.0 Data Acquisition Architecture

## 1. Overview

ScholarAI uses the official Maharashtra Direct Benefit Transfer (MahaDBT 2.0) portal as its primary source for discovering scholarship and welfare schemes.

Instead of depending entirely on manually uploaded documents or predefined scheme records, ScholarAI implements an automated web discovery and data extraction pipeline to retrieve publicly accessible scheme information from the official portal.

**Official Source:** https://mahadbt2.maharashtra.gov.in/

The objective is to automatically discover scheme categories, retrieve individual scheme Details pages, identify linked official documents and extract relevant information for further AI-based processing.

The extracted information is passed to the PDF processing, semantic retrieval, LLM-based rule extraction and eligibility verification modules.

---

## 2. Live MahaDBT Data Acquisition Workflow

The system follows the workflow described below.

### Stage 1: Connect to the Official Portal

The discovery service initiates a connection to the MahaDBT 2.0 portal.

- Establishes asynchronous HTTP connections using HTTPX.
- Retrieves and checks the portal's `robots.txt`.
- Validates whether requested URLs are permitted.
- Implements request throttling.
- Restricts requests to the approved MahaDBT domain.

**Implementation:**
`backend/services/mahadbt/http_client.py`

### Stage 2: Automatic Scheme Category Discovery

After accessing the portal, the system identifies available scheme categories from the homepage.

- Parses the homepage HTML.
- Identifies category links dynamically.
- Extracts category names and corresponding URLs.
- Uses configured listing paths as supplementary discovery seeds.

This avoids depending entirely on manually maintained scheme category lists.

**Implementation:**
`backend/services/mahadbt/discovery.py`

### Stage 3: Retrieve Scheme Listing Pages

For every discovered category, the system retrieves the corresponding listing pages.

The parser performs the following operations:

1. Fetches scheme listing pages.
2. Extracts individual scheme entries.
3. Identifies scheme names and department information.
4. Identifies the corresponding Details controls.
5. Detects pagination links.
6. Retrieves subsequent listing pages within configured limits.

**Implementation:**
`backend/services/mahadbt/parser.py`

### Stage 4: Retrieve Individual Scheme Details

The discovery service identifies the Details control associated with each scheme.

It retrieves the corresponding information using:

- HTTP requests for directly accessible pages.
- Playwright browser rendering for JavaScript-dependent content.
- Modal extraction when scheme information is displayed inside a dialog.

The retrieved content is associated with its respective scheme to avoid mixing information between different schemes.

**Implementation:**
- `backend/services/mahadbt/discovery.py`
- `backend/services/mahadbt/browser.py`
- `backend/services/mahadbt/parser.py`

### Stage 5: Extract Linked Official Documents

After retrieving the scheme Details content, the parser identifies relevant linked documents.

The system registers document metadata for subsequent processing.

The PDF processing pipeline:

1. Retrieves permitted linked PDF documents.
2. Extracts text using PyMuPDF.
3. Preserves page-level information.
4. Records document metadata.
5. Makes extracted content available for AI-based rule extraction.

**Implementation:**
- `backend/services/mahadbt/discovery.py`
- `backend/services/processing/pipeline.py`

### Stage 6: Store Retrieved Information

The discovered scheme information and source records are stored in MongoDB.

The stored information includes:

- Scheme name and identifier.
- Department and category.
- Original source URL.
- Retrieved source content.
- Retrieval timestamp.
- Extraction method.
- Content hash.
- Linked document metadata.
- Retrieval and extraction status.

Content versions help track changes in retrieved information.

**Database:** MongoDB

**Implementation:**
`backend/services/mahadbt/discovery.py`

---

## 3. Technical Architecture

| Component | Technology | Responsibility |
|---|---|---|
| HTTP Retrieval | HTTPX | Retrieve portal pages |
| Request Validation | urllib.robotparser | Check robots.txt permissions |
| HTML Parsing | BeautifulSoup | Extract categories and scheme details |
| PDF Extraction | PyMuPDF | Extract PDF text and page information |
| Backend | FastAPI | Coordinate discovery and processing |
| Database | MongoDB | Store schemes and source records |

---

## 4. Integration with the AI Processing Pipeline

The live MahaDBT discovery module acts as the initial data acquisition layer of ScholarAI.

The retrieved information is passed through the following processing stages:

1. **Live Data Acquisition:** Retrieve scheme information from MahaDBT 2.0.
2. **Content Extraction:** Parse scheme Details pages and linked PDFs.
3. **PDF Processing:** Extract structured text while preserving page references.
4. **Semantic Search:** Generate embeddings and use FAISS to retrieve relevant eligibility sections.
5. **LLM Rule Extraction:** Convert natural-language eligibility conditions into structured Boolean rules.
6. **Automated Verification:** Validate extracted rules through verification gates.
7. **Verified Rule Storage:** Store approved eligibility rules in MongoDB.
8. **Eligibility Evaluation:** Evaluate student profiles using the deterministic rule engine.
9. **Explainable Results:** Generate eligibility verdicts with supporting source evidence.

### Overall Data Flow

```text
Official MahaDBT 2.0 Portal
           |
           v
   HTTPX / Playwright
           |
           v
   Scheme Category Discovery
           |
           v
   Scheme Listing Extraction
           |
           v
   Individual Details Pages
           |
           v
   Linked PDF Identification
           |
           v
     PDF Text Extraction
           |
           v
      MongoDB Storage
           |
           v
   Embeddings + FAISS Search
           |
           v
      LLM Rule Extraction
           |
           v
   Automated Verification
           |
           v
   Verified Rules in MongoDB
           |
           v
   Deterministic Rule Engine
           |
           v
    Student Eligibility Result
```

---

## 5. Source Reliability and Data Integrity

ScholarAI incorporates safeguards to maintain the reliability of retrieved information.

- **Domain Restriction:** Requests are restricted to the approved MahaDBT 2.0 domain.
- **Robots Compliance:** The crawler checks robots.txt before accessing portal pages.
- **Request Throttling:** Configurable delays prevent excessive requests.
- **Retry Handling:** Temporary network failures are handled through bounded retries.
- **Login Detection:** Login-restricted pages are recorded as inaccessible.
- **Source Traceability:** Retrieved information is associated with source URLs and timestamps.
- **Content Versioning:** Content hashes help identify changes in source information.
- **GR Exclusion:** Government Resolution links are excluded from this discovery workflow.

---

## 6. Handling Network Failures and Snapshot Fallback

Live portal access may occasionally fail because of network restrictions, timeouts or portal-side limitations.

ScholarAI includes a local snapshot fallback for cases where the live portal's robots.txt cannot be retrieved.

However, snapshot-derived records must remain distinguishable from live portal records.

The system should maintain separate provenance information for:

- Live portal retrieval.
- Local snapshot retrieval.
- Unsuccessful retrieval attempts.

Snapshot records must not be presented as freshly retrieved live information.

If live Details content is inaccessible, the system should preserve the retrieval failure status instead of inventing or silently substituting information.

---

## 7. Implementation File Mapping

| File | Responsibility |
|---|---|
| `services/mahadbt/http_client.py` | HTTP retrieval and request handling |
| `services/mahadbt/discovery.py` | Main discovery orchestration |
| `services/mahadbt/parser.py` | HTML and scheme information extraction |
| `services/mahadbt/browser.py` | Browser-based rendering |
| `services/processing/pipeline.py` | PDF processing |
| `services/mahadbt_recon.py` | Portal reconnaissance |
| `docs/MAHADBT_RECON.md` | Portal accessibility findings |

---

## 8. Current Implementation Boundary

The repository contains the live discovery implementation, including HTTP retrieval, category discovery, listing pagination, Details extraction and optional JavaScript rendering.

However, the Phase 0 reconnaissance report records connection timeouts from its tested environment.

Successful end-to-end retrieval from the live portal must therefore be verified in an environment with legitimate portal access.

The system does not bypass authentication, CAPTCHA or other access restrictions.

---

## 9. Conclusion

ScholarAI implements an automated data acquisition architecture designed to retrieve scholarship and welfare scheme information directly from the official MahaDBT 2.0 portal.

By combining asynchronous HTTP retrieval, dynamic HTML parsing, browser rendering, PDF extraction and source traceability, the system establishes a structured data pipeline for downstream AI-powered eligibility analysis.

This reduces dependence on manual scheme data entry while maintaining transparency between live-source information, stored snapshots and inaccessible records.
