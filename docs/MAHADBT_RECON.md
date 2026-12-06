# MahaDBT 2.0 — Initial Reconnaissance (Phase 0)

Date: 2026-12-06 · Scope: reconnaissance only, no extraction · GRs not used.

## 1. Official portal
| Item | Finding | How established |
|---|---|---|
| MahaDBT 2.0 portal | `https://mahadbt2.maharashtra.gov.in` | Web search results citing the portal itself and the official citizen user manual hosted on it |
| MahaDBT 1.0 (legacy) | `https://mahadbt.maharashtra.gov.in` | Fetched directly (HTTP 200). **Not MahaDBT 2.0; not used as a source.** |
| Candidate public listing pages | `/college-student`, `/school-student` | Web search results (secondary). Not yet confirmed from this server. |
| Official manual | `/documents/20118/8641165/Citzen+User+Manuals.pdf/...` | Web search result (secondary). Could not be downloaded (same host). |

## 2. Direct access from this environment — BLOCKED
Probe: `backend/services/mahadbt_recon.py` (polite UA, robots.txt first, 3 s between requests, 20 s timeout).
Saved report: `test-reports/phase0/mahadbt_recon_probe.json`.

| URL | Result |
|---|---|
| `/robots.txt` | ConnectTimeout |
| `/` | ConnectTimeout |
| `/college-student` | ConnectTimeout |
| `/school-student` | ConnectTimeout |

A third-party crawler also failed (`ERR_TUNNEL_CONNECTION_FAILED`). TCP connections to 103.228.150.183:443 time out, which points to network/geo filtering of non-Indian traffic. **Nothing was bypassed.**

## 3. How the "Details" option is presented (secondary sources only — UNVERIFIED)
- Search results summarising the official user manual say that, after **login**, the *Apply for Scheme → Find Eligible Schemes* screen lists schemes with four buttons per scheme: **Details**, **GR**, **Tentative Benefit**, **Apply**.
- Whether the Details content is also reachable **without login** (for example from `/college-student`) is **unknown**.
- Whether Details is plain HTML, loaded by JavaScript/AJAX, a modal, or a PDF is **unknown**.
- Publicly accessible documents linked from Details pages: **unknown**.

## 4. Access restrictions and technical limitations
1. The portal does not accept connections from this hosting environment.
2. Details may sit behind a citizen login. Logging in or bypassing it is **not permitted** under the project policy.
3. Layouts may differ between schemes, so extraction must not assume one template.
4. The **GR** button sits next to Details. It must be ignored (`utils/source_policy.is_gr_link`).

## 5. Decisions needed before Phase 2
- A network path to the portal: for example running the extractor from an Indian network or proxy that the user is permitted to use, or the user supplying saved copies of public Details pages for ingestion.
- Confirmation of whether Details is public. If it is login-only, choose: (a) the user provides their own legitimate export or saved pages, or (b) record every scheme as "Details inaccessible".
