# Courtly Phase 3A — Viva Notes

## Easy English

**What is RAG?**  
RAG searches approved documents for useful passages and supplies them as labeled context to a model. The model still generates the answer; retrieval helps it see relevant material.

**What did Courtly already have?**  
It already had SQLite vector storage, document chunking, hybrid search, source labels, prompt-injection handling, and retrieval in the Judge and Opposing Counsel services. The Witness was intentionally kept separate.

**What did Phase 3A add?**  
The Evaluator can now receive optional retrieved educational context. It still scores only the student's saved transcript and requires exact student-word evidence for every criterion. The system records source provenance and no longer silently defaults to fake hash embeddings. An empty index is reported as unavailable.

**What sources are available?**  
There are twelve synthetic business-contract teaching notes. They are educational material created for Courtly, not real law or Pakistani legal authority. No verified Pakistani legal corpus is present in this checkout.

**Did the real benchmark finish?**  
No. The backend environment lacked the pinned E5 dependencies and model. Dependency wheels were downloaded to a temporary directory, but model download was blocked by Windows socket permissions. The real semantic benchmark must still run when the model is available. No fake retrieval result was reported.

**What is the main limitation?**  
The current notes can support general classroom discussion but cannot establish Pakistani law. Real sources require provenance, rights, jurisdiction, and human review checks before ingestion.

## Roman Urdu

**RAG kya hota hai?**  
RAG approved documents mein relevant passages dhoondta hai aur unhein model ko labeled context ke taur par deta hai. Model phir jawab banata hai; retrieval usay relevant material dikhata hai.

**Courtly mein pehle se kya tha?**  
SQLite vector store, document chunking, hybrid search, source labels, prompt-injection safety, aur Judge aur Opposing Counsel ke liye retrieval pehle se maujood thay. Witness ko jaan boojh kar RAG se alag rakha gaya.

**Phase 3A mein kya add hua?**  
Evaluator ab optional educational references dekh sakta hai. Scoring phir bhi sirf student ke saved transcript se hoti hai aur har score ke liye student ke asal alfaaz ka exact quote chahiye. Source provenance save hoti hai aur fake hash embeddings ab chupke se default nahi hoti. Khali index unavailable dikhaya jata hai.

**Kaun se sources available hain?**  
Barah synthetic business-contract teaching notes hain. Yeh Courtly ke educational notes hain, asal qanoon ya Pakistani legal authority nahi. Is checkout mein verified Pakistani law corpus maujood nahi.

**Kya real benchmark complete hua?**  
Nahi. Backend environment mein E5 dependencies aur model file nahi thi. Dependencies temporary folder mein rakhi gayin, lekin Windows socket permission ne model download roka. Model milne ke baad real semantic benchmark chalana abhi baqi hai. Fake result report nahi kiya gaya.

**Sab se bari limitation kya hai?**  
Yeh notes general classroom discussion ke liye hain, Pakistani law establish karne ke liye nahi. Asal sources ingest karne se pehle unki origin, usage rights, jurisdiction, aur human review verify karna zaroori hai.

## Phase 3A.1 viva addendum: actual status and concepts (2026-12-16)

### Easy English
- **E5** turns text into a numeric vector for meaning-based search. Courtly's code uses multilingual-e5-small and prefixes indexed text with passage: and searches with query:. Its configured vector size is 384. That is the expected size from source configuration; this run did not measure a real model output because the ONNX file is missing.
- **E5 and Qwen do different jobs.** E5 finds text that is semantically close to a question. Qwen2.5:3b writes a response using the question, transcript and any retrieved text. Qwen is not an embedding substitute.
- **ONNX** is a portable model format. ONNX Runtime executes the exported encoder locally on CPU, so it does not need to compete with the 4 GB GPU used by Ollama.
- **Embedding inference** means running the encoder on text and receiving a vector. It has not yet succeeded in this checkout because the pinned ONNX and tokenizer files are unavailable.
- **Semantic similarity** compares vectors, usually with cosine similarity. A high score means vectors point in similar directions; it does not prove a legal statement is correct.
- **Documents to vectors:** reviewed source text is split into chunks, each chunk is prefixed and embedded, and the vector plus source/provenance metadata is stored. A query is embedded with its query prefix and used to rank chunks.
- **Metadata** tells us which source produced a passage, its jurisdiction, title, publisher/author, date, license/permission and review status. Unknown metadata stays unknown.
- **RAG** retrieves passages at request time and supplies them to a model. Fine-tuning changes model weights during training; RAG supplies reference text without changing weights.
- **Authentic legal sources matter** because a convincing answer can still cite a nonexistent or outdated statute. The Pakistan Code pages identify the two Acts, but currentness and RAG-use permissions are unresolved; Sale of Goods is marked Under Review. No claim of Pakistani-law accuracy is warranted.
- **Verified in this attempt:** backend RAG tests 5 passed. The persistent RAG database is intact but empty. Model inference, semantic retrieval, and paired Ollama evaluation remain blocked.

### Roman Urdu
- **E5** text ka meaning numbers ki vector form mein banata hai taa ke similar passages dhoonde ja saken. Courtly documents ke liye passage: aur sawal ke liye query: prefix use karta hai. Configured size 384 hai, lekin is run mein asal model output check nahi hua kyun ke ONNX file missing hai.
- **E5 aur Qwen ka kaam alag hai.** E5 relevant text dhoondta hai; Qwen2.5:3b jawab banata hai. Qwen ko embedding model ka badal nahi samajhna chahiye.
- **ONNX** model file ka portable format hai. ONNX Runtime encoder ko CPU par chala sakta hai, is se Ollama ke GPU par load nahi barhta.
- **Embedding inference** ka matlab text ko model se chala kar vector lena hai. Model files na honay ki wajah se yeh abhi verify nahi hua.
- **Semantic similarity** vectors ki similarity compare karti hai. Bara score relevance ka ishara hai, legal correctness ka saboot nahi.
- **Document se vector tak:** reviewed text chunks mein split hota hai, har chunk embed hota hai, aur vector ke saath source metadata save hota hai. Sawal ka vector bana kar relevant chunks rank kiye jate hain.
- **Metadata** batata hai passage kis source se aya, jurisdiction kya hai, date/permission/review status kya hai. Jo maloom nahi, usay unknown hi rakha jata hai.
- **RAG** jawab ke waqt references retrieve karke model ko deta hai. Fine-tuning model ke weights badalti hai; RAG weights badle baghair reference text deta hai.
- **Asal legal source zaroori hai** kyun ke confident jawab phir bhi ghalat ya purane qanoon par ho sakta hai. Pakistan Code ki currentness aur RAG permission verify nahi hui; Sale of Goods Act Under Review hai. Is liye Pakistani-law accuracy ka claim nahi kar sakte.
- **Is attempt mein verify hua:** RAG ke 5 source tests pass hue. Persistent database theek hai magar khali hai. Real model inference, retrieval aur paired Ollama benchmark abhi blocked hain.


## Phase 3A.2 viva notes — verified steps and current limits (2026-12-16)

### Easy English

1. **Inspecting a PDF:** I checked the actual files, their metadata, printed Act/section numbers, page markers, and extracted text. Both have a text layer and consecutive printed page numbers. That tells us extraction is workable; it does not prove the text is the latest official version or complete against the Gazette.
2. **Permission gate:** The local copies do not say where they were downloaded from or grant Courtly permission to store/index them. Pakistan Code identifies the Acts, but its entries are marked Under Review and the local copies cannot be matched to portal files by checksum. So these statutes were not indexed.
3. **E5 embedding:** E5 turns a passage into 384 numbers that represent its language meaning. The tokenizer breaks text into tokens; the ONNX model processes those tokens; vector normalization makes cosine comparisons convenient. Real CPU inference succeeded with the pinned local snapshot. E5 finds similar text; it does not decide if a legal statement is correct.
4. **Chunking and vectors:** The existing pipeline splits reviewed documents into overlapping, searchable chunks. Each chunk keeps source metadata (for example title, section/page, jurisdiction and provenance) beside its vector. A query gets a `query:` vector; indexed passages use `passage:`. Retrieval ranks the stored passage vectors and returns the text plus source details.
5. **What we tested:** In an isolated database, the existing twelve synthetic teaching notes made 90 chunks. Five representative semantic searches returned relevant synthetic-note sections. A second seed added no duplicate documents or chunks. The persistent RAG database is still empty.
6. **Qwen paired run:** Ollama `qwen2.5:3b` produced six answers without RAG and six with synthetic-note context. Recall@3 and MRR were each 1.0 for the expected synthetic document targets. Those numbers measure retrieval only. We did not score legal accuracy; generated examples still introduced assumptions, so this is not proof that RAG improved answers.
7. **What is left:** A rights-cleared, provenance-verified, current legal source is needed before statutory ingestion. The live server environment/import path also needs verification. No Pakistani-law grounding or live role integration is claimed.

### Roman Urdu

1. **PDF check:** Maine actual files, metadata, Act/section numbers, printed page numbers aur extracted text check kiya. Dono PDFs mein selectable text aur musalsal page numbers hain. Is se extraction workable lagti hai; yeh prove nahi hota ke text Gazette ke mutabiq latest aur mukammal hai.
2. **Permission pehle:** Local PDFs mein download source ya Courtly ke liye indexing permission wazeh nahi. Pakistan Code Acts ko list karta hai, lekin entries Under Review hain aur local files ke hashes portal copies se match nahi kiye gaye. Is liye statutes index nahi kiye.
3. **E5 embedding:** E5 passage ko 384 numbers mein badalta hai jo text ka meaning represent karte hain. Tokenizer text ke tokens banata hai, ONNX model un par inference karta hai, aur normalized vectors ki cosine similarity se milte-julte passages dhoonde jate hain. Real CPU inference pass hui. E5 relevant text dhoondta hai; legal correctness decide nahi karta.
4. **Chunks aur vectors:** Existing pipeline reviewed text ko chhote overlapping chunks mein split karti hai. Har chunk ke saath source metadata aur vector save hota hai. Sawal ka `query:` vector banta hai; document text `passage:` prefix ke saath embed hota hai. Search relevant chunks aur unka source context wapas deti hai.
5. **Test mein kya hua:** Isolated database mein 12 synthetic teaching notes se 90 chunks bane. Semantic queries ne synthetic notes ke relevant sections dikhaye. Dobara seed karne par koi duplicate add nahi hua. Persistent RAG database abhi bhi khali hai.
6. **Qwen comparison:** Ollama `qwen2.5:3b` ne synthetic context ke baghair 6 aur saath 6 answers banaye. Recall@3 aur MRR dono 1.0 thay, magar yeh sirf expected synthetic documents ki retrieval measure karte hain. Legal accuracy score nahi hua; model ne kuch assumptions bhi shamil kiye. Is se RAG ki legal behtari sabit nahi hoti.
7. **Abhi baqi:** Statutes ingest karne se pehle source, current version aur indexing permission verify honi chahiye. Live backend ka Python environment/import path bhi verify karna hai. Pakistani-law grounding ya live Judge/Counsel/Evaluator integration ka claim nahi hai.

## Phase 3A.3 viva notes — what now runs and what remains limited (2026-12-17)

### Easy English

- We reused eight original PDF extraction packages. Their manifest source hashes match all eight local PDFs. They contain extracted Markdown and page text, not indexed legal chunks or embeddings. The previous original-checkout index contains mock-hash vectors, so it was not copied into the active index.
- The PDFs were not added as law because origin, reuse permission, jurisdiction, or current version is unresolved; one textbook explicitly restricts database storage, and one Act is India-specific. The two new local Act PDFs also lack verified provenance and indexing permission. The active RAG index contains only twelve synthetic teaching notes.
- The existing backend virtual environment was fixed to the pinned Tokenizers and Hugging Face Hub versions. `pip check` is clean. Real E5 inference returns 384 numbers per text. E5 finds similar passages; it cannot establish that a passage is legally authoritative or correct.
- The twelve synthetic notes become 90 overlapping chunks. Each chunk stores its text, a real E5 vector, and source labels. A question gets a `query:` vector; stored notes use `passage:` vectors. SQLite ranks similar vectors and returns the source-labeled passages.
- The active merged RAG database is healthy and idempotent: 12 notes, 90 chunks, 384 dimensions; repeating the seed adds none. Its pre-seed backup remains intact outside the repository.
- Real local Qwen checks and isolated API flows generated Judge/Counsel replies and an eight-criterion evaluation report. Focused source tests: 280 passed, 1 skipped. The live port-8001 process and browser are not verified; do not present the isolated checks as a completed browser demonstration.
- Retrieval examples are synthetic sections, not statute citations. Mitigation ranked below a less-specific note in one query. This system makes no claim of Pakistani-law accuracy.

### Roman Urdu

- Original checkout ke 8 PDFs ke extracted text/page packages dobara use kiye; har manifest ka source hash apni PDF se match karta hai. Yeh files text extraction hain, indexed legal chunks ya embeddings nahi. Original index mein mock hash vectors thay, is liye unhein active index mein copy nahi kiya.
- PDFs ko law ke taur par index nahi kiya kyun ke source, permission, jurisdiction ya latest version clear nahi. Ek textbook database storage se mana karti hai, aur ek Contract Act India ka hai. Do naye local Acts ke liye bhi source aur indexing permission verify nahi. Active index mein sirf 12 synthetic teaching notes hain.
- Existing backend virtual environment mein pinned Tokenizers aur Hugging Face Hub versions theek kiye. `pip check` clean hai. Real E5 har text ke liye 384-number vector deta hai. E5 milta-julta matn dhoondta hai; yeh legal authority ya correctness prove nahi karta.
- 12 synthetic notes pipeline se 90 overlapping chunks bante hain. Har chunk ke saath text, real E5 vector aur source labels save hotay hain. Sawal ka `query:` vector banta hai; notes ke `passage:` vectors se SQLite similarity rank karti hai aur source-labeled passages wapas deti hai.
- Active merged RAG database theek aur repeat-safe hai: 12 notes, 90 chunks, 384 dimensions. Dobara seed karne se naye records nahi bante. Seed se pehle ka backup repository ke bahar mehfooz hai.
- Local Qwen ke real isolated checks mein Judge/Counsel responses aur 8-criterion evaluation report bani. Focused tests mein 280 pass, 1 skipped. Port 8001 ka live source aur browser verify nahi hua; isolated test ko live browser demo na kahen.
- Retrieved examples synthetic notes ke sections hain, qanoon ke citations nahi. Mitigation query mein ek kam-specific note upar rank hua. Pakistani-law accuracy ka claim nahi hai.

## Phase 3A.4 viva update - simple explanation

### Easy English

We reused the eight saved PDF text/page packages instead of extracting everything again. The existing pipeline cleans text, makes overlapping chunks, adds source/page labels, and sends each chunk through real multilingual E5. E5 returns a 384-number vector. SQLite stores that vector with the chunk and its source metadata. A question is embedded with the E5 query format; the stored passage vectors are ranked and relevant text is returned.

Only one source passed a reuse gate: a JSSR comparative article under CC BY-NC 4.0, with attribution and noncommercial restrictions. It is secondary international material, not Pakistani law. Its 80 chunks have real E5 vectors. Twelve synthetic teaching notes and their 90 chunks remain unchanged. Neither local Pakistani Act was indexed because file provenance and reuse permission were not established and Pakistan Code marks both listings Under Review. The index is healthy at 13 documents and 170 chunks. Retrieval can find similar text; it cannot prove law or correctness. Pakistan-only retrieval returns no results because there is no verified Pakistani statute in this index.

### Roman Urdu

Hum ne 8 purane PDF extraction packages dobara use kiye; PDFs ya packages ko overwrite nahi kiya. Pipeline text ko clean karke overlapping chunks banati hai, phir har chunk ke saath source aur page number rakhti hai. Real multilingual E5 har chunk ka 384-number vector banata hai. SQLite text, vector aur source metadata save karta hai. Sawal ka query-vector banta hai, phir milte-julte passage rank ho kar wapas aate hain.

Sirf JSSR ka comparative article noncommercial CC BY-NC 4.0 license ke sath index hua; attribution zaroori hai. Yeh international secondary material hai, Pakistani qanoon nahi. Is ke 80 chunks ke real E5 vectors hain. 12 synthetic notes aur un ke 90 chunks bilkul preserve hain. Dono local Pakistani Acts index nahi kiye kyun ke local source/reuse permission clear nahi aur Pakistan Code par dono entries Under Review hain. Database mein 13 documents aur 170 chunks hain. Similarity ka matlab legal correctness nahi. Pakistan-only query ka result zero hai kyun ke verified Pakistani statute index mein nahi.
