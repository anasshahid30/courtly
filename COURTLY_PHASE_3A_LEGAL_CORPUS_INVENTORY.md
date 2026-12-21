# Courtly Phase 3A Legal Corpus Inventory

Inventory date: 2026-12-16  
Scope: active `courtly-main-merged` checkout only.

## Current source files

The only bundled legal-reference source directory found is `backend/app/data/legal_corpus/`. It contains these twelve Markdown teaching notes:

| File | H1 title | Classification |
| --- | --- | --- |
| `01_contract_formation.md` | Contract Formation | Synthetic educational note |
| `02_offer_and_acceptance.md` | Offer and Acceptance | Synthetic educational note |
| `03_consideration.md` | Consideration | Synthetic educational note |
| `04_contractual_obligations.md` | Contractual Obligations | Synthetic educational note |
| `05_breach_of_contract.md` | Breach of Contract | Synthetic educational note |
| `06_material_breach.md` | Material Breach | Synthetic educational note |
| `07_contractual_damages.md` | Contractual Damages | Synthetic educational note |
| `08_causation_and_loss.md` | Causation and Loss | Synthetic educational note |
| `09_mitigation_of_damages.md` | Mitigation of Damages | Synthetic educational note |
| `10_force_majeure.md` | Force Majeure | Synthetic educational note |
| `11_notice_requirements.md` | Contractual Notice Requirements | Synthetic educational note |
| `12_documentary_evidence.md` | Documentary Evidence and Contract Interpretation | Synthetic educational note |

Each note identifies itself as a fictional educational resource produced for Courtly and says it is not actual legal authority and must not be cited as authority. The notes are conceptual learning material, not statutes, judgments, or a Pakistani legal corpus.

## Provenance and permissions

| Metadata | Finding for these files |
| --- | --- |
| Named individual author | Not stated; recorded as unknown |
| Publisher | Not stated; recorded as unknown |
| Jurisdiction | Educational/synthetic; no jurisdiction-specific authority claim |
| Publication date, year, edition | Not stated |
| Source URL | None recorded |
| License / copyright status | No license statement found; license unknown and copyright unverified |
| Ingestion / processing / indexing permission | Marked not applicable to the synthetic materials; this does not grant rights for other sources |
| Authority level | Non-authoritative synthetic education |

The source metadata now travels with indexed document records and retrieval context. Unknown author, publisher, license, or permissions remain unknown; ingestion does not infer them from file names.

## Other source locations checked

The following paths were absent in the active checkout at inspection time:

- `data/legal_sources/raw/`
- `data/legal_sources/processed/`
- `src/data/raw/`
- `backend/data/legal_sources/raw/`
- `backend/models/multilingual-e5-small/onnx/model.onnx`

The repository has an inventory and reviewed PDF extraction workflow, but no current raw PDFs were available to verify or ingest. Earlier repository notes about PDF extraction do not prove those source files are present now. The existing PDF eligibility checks must continue to be used if real legal sources are added.

## Legal corpus limitation

There is no verified Pakistani primary-law corpus available in this checkout. Courtly may retrieve the synthetic notes for educational discussion, with prominent source labels and provenance. It must not present them as Pakistani law, legal advice, or a verified authority. A separate, rights-cleared and reviewed source set is still needed before the product can make Pakistan-law grounding claims.

## Phase 3A.1 official-source check (retrieved 2026-12-16)

These are verified portal entries, not locally acquired/indexed documents:

| Title | Portal metadata | Source | Local file/checksum | Permission/currentness status |
| --- | --- | --- | --- | --- |
| Contract Act, 1872 | Pakistan Code lists Civil Laws, Act IX of 1872, promulgated 25 April 1872. | https://pakistancode.gov.pk/english/sHyuRiF.php?query=Contract+Law+No&results=10&search=1&start=1&type=or | No local binary in this active checkout; checksum N/A. | Pakistan Code describes its text as revised, but its site carries a copyright notice and an information-only/under-review disclaimer. No explicit RAG indexing/reproduction permission or verified current consolidated file was obtained. Refer to Gazette text for doubt. |
| Sale of Goods Act, 1930 | Pakistan Code lists Civil Laws, Act III of 1930, promulgated 15 March 1930; the listing marks it Under Review. | https://pakistancode.gov.pk/english/LGu0xAD?action=nullactive&page=1&year=1930 | No local binary in this active checkout; checksum N/A. | Amendment/current consolidated text and RAG reproduction/indexing permission remain unverified. |

Pakistan Code FAQ/source policy: https://www.pakistancode.gov.pk/english/Rki82H.php . It identifies the site as the Ministry of Law and Justice's official bilingual legislation site, says the legislation is held in revised form, and also states that the content is for information, currently under review, and points users to Gazette notifications where in doubt; the page displays a Ministry copyright notice. Portal availability alone is not recorded as an affirmative license for Courtly's RAG storage or redistribution.

The existing inventory JSON has an older raw_directory pointing outside this active merged checkout and records a Sale of Goods PDF as present in that older scan. The active merged checkout has no data/legal_sources/raw directory and the PDF is absent here. Do not treat the older scan's present_on_disk flag as proof that a source file exists in this checkout. The Indian Contract Act-named ICAI educational extract is not Pakistani primary law and is excluded.

Status for both priority sources: official listing verified; local document not acquired; SHA-256 not available; amendments/currentness not reconciled; ingestion permission NEEDS_REVIEW; not ingested. No source PDF or legal text was added by this Phase 3A.1 attempt.


## Phase 3A.2 local statute inspection (2026-12-16)

The two PDFs are present under `backend/legal sources/`. These are the actual local files inspected; their local filenames and embedded metadata do not establish who supplied or licensed them.

| Local file | Size / SHA-256 | PDF and legal markers | Extraction check | Provenance, currency, permission |
| --- | --- | --- | --- | --- |
| `Contract Act, 1872.pdf` | 868,059 bytes; `930c60f67216530fab28f37d439ad3c3ae941dc918c914f2e7c18ddbabb7bfbd` | 65 pages; Act IX of 1872; printed date 12-02-2025; section references through 238, with amendment/repeal notes. PDF metadata creation/modification 2025-02-12. | Text layer extracted with PyMuPDF; printed page markers run 1–65 in sequence; minimum 816 extracted characters/page; no replacement-character or NUL signal. No OCR was needed for the extracted text layer. | Local PDF does not identify a verifiable download URL, issuing publisher, license, or RAG permission. Pakistan Code lists Act IX of 1872, promulgated 25 April 1872, and its chronological entry is marked Under Review. The local PDF's 2025 date does not establish consolidation through 2026. Permission/currentness remain unresolved. |
| `Sale of Goods Act, 1930.pdf` | 395,246 bytes; `ac89374529aa0d4929fa1feb5fefc6106c0513187dfde2d8b05ce9042e2a5fd8` | 19 pages; Act III of 1930; printed date 20-08-2024; sections through 66, with §65 marked repealed; amendment notes refer to 1940 and 1956 and repeal note to 1938. PDF metadata creation/modification 2024-08-21. | Text layer extracted with PyMuPDF; printed page markers run 1–19 in sequence; minimum 657 extracted characters/page; no replacement-character or NUL signal. No OCR was needed for the extracted text layer. | Local PDF does not identify a verifiable download URL, issuing publisher, license, or RAG permission. Pakistan Code lists Act III of 1930, promulgated 15 March 1930, and marks the entry Under Review. The 2024 file date does not establish consolidation through 2026. Permission/currentness remain unresolved. |

The complete printed page sequences and usable text layers are positive extraction-quality checks only. They do not establish legal completeness: no page-by-page comparison against an authoritative Gazette or reviewed consolidated text was completed. Amendment references were observed, not reconciled against later amendments. No missing printed page marker or sparse/extraction-empty page was found in these checks.

Pakistan Code search/listing pages identify the Contract Act and Sale of Goods Act and their Act numbers/promulgation dates. Its FAQ describes the site as managed by the Ministry of Law and Justice and the legislation as revised, while the live listing flags the two entries Under Review; portal availability is not a clear permission grant for Courtly to copy/store/index the text. The local PDFs cannot be tied to those specific portal files by URL or checksum. **Do not index these PDFs until source identity, permission for indexing/storage, and currentness are established.**

Sources checked: [Pakistan Code Contract Act listing](https://pakistancode.gov.pk/english/sHyuRiF); [Pakistan Code Contract Act chronological entry](https://pakistancode.gov.pk/alpha/LGu0xBD?action=inactive&page=1&year=1872); [Pakistan Code Sale of Goods Act listing](https://pakistancode.gov.pk/english/LGu0xAD?action=inactive&alp=S&page=1); [Pakistan Code FAQ](https://pakistancode.gov.pk/alpha/Rki82H.php).

**Index status:** 0 authentic Pakistani statute documents; 0 statute chunks. The 12 existing synthetic educational notes remain separately labelled as synthetic and non-authoritative.

## Phase 3A.4 eligibility and index result (2026-12-17)

All eight recovered extraction packages were reused without rewriting their PDFs, package text, or manifests. `Chunks / real E5 vectors` below means chunks actually added to the active index; unresolved or excluded material remains at zero.

| Source | Extraction / eligibility result | Chunks / real E5 vectors | Index status / blocker |
| --- | --- | ---: | --- |
| International Business Law and Regulations (Hassan; JSSR) | Package reused. Publisher work metadata and CC BY-NC 4.0 matched; local binary checksum/acquisition chain unknown. International secondary material. | 80 / 80 | Indexed with noncommercial scope, attribution, training/commercial restrictions; not Pakistani law. |
| Case Study on Selected Cases (Justice Shabbir Ahmed) | Package reused; source/copy rights and mixed-jurisdiction coverage unresolved. | 0 / 0 | Deferred pending provenance and reuse clearance. |
| `case_studies.pdf` | Package reused; source, jurisdiction and permission unresolved. | 0 / 0 | Deferred. |
| Original Sale of Goods Act, 1930 package | Package reused; extraction includes unrelated Partnership Act text on PDF pages 20-21; local source/currentness/permission unresolved. | 0 / 0 | Deferred; do not index contaminated pages. |
| Companies Act, 2017 (local 2022 consolidation) | Package reused; subsequent amendments exist and local version is not reconciled; permission unresolved. | 0 / 0 | Deferred pending current official text and reuse clearance. |
| Indian Contract Act, 1872 | Package reused; India jurisdiction, not Pakistani law; source/reuse clearance unresolved. | 0 / 0 | Excluded from Pakistan-law retrieval. |
| Partnership Act, 1932 | Package reused; provenance, currentness and indexing permission unresolved. | 0 / 0 | Deferred. |
| Business Law (Cheema) | Package reused; text expressly restricts retrieval/database storage without prior written permission. | 0 / 0 | Excluded pending written permission. |
| Local `Contract Act, 1872.pdf` | 65-page text layer readable; Pakistan Code listing is Under Review; local bytes/source and indexing permission not verified. | 0 / 0 | Deferred; no Pakistani statute indexed. |
| Local `Sale of Goods Act, 1930.pdf` | 19-page text layer readable; Pakistan Code listing is Under Review; local bytes/source and indexing permission not verified. | 0 / 0 | Deferred; no Pakistani statute indexed. |

Current active index: **13 documents / 170 chunks** = 12 synthetic teaching documents / 90 chunks + one foreign comparative article / 80 chunks. `integrity_check=ok`; all inspected vectors are 384D E5. Zero authentic Pakistani statute documents/chunks are indexed. Pakistan Code sources: [Contract Act](https://pakistancode.gov.pk/english/LGu0xAD?action=null&alp=C&page=1), [Sale of Goods Act](https://pakistancode.gov.pk/english/LGu0xAD?action=null&alp=S&page=1), [FAQ and review notice](https://pakistancode.gov.pk/alpha/Rki82H.php). The portal is informational and under review; availability alone does not grant reuse permission.
